#!/usr/bin/env python3
"""Offline projected-resource tests; never applies manifests or reads Secrets.

Requires Python3/PyYAML and kubectl (embedded Kustomize). This tests the nested
Flux patches against source resources, not Flux inventory/SSA or live reload.
"""
import copy
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / 'clusters/rafag/KubeSystemCertificatePolicy.yaml'
KUBECTL = os.environ.get('KUBECTL') or shutil.which('kubectl')
KEY = {'algorithm': 'ECDSA', 'size': 384, 'rotationPolicy': 'Always'}
# Sanitized live-spec fixture captured before this preparation; no Secret data.
BASE_ROOT_SPEC = yaml.safe_load('''
deletionPolicy: Orphan
dependsOn:
- name: sealed-secret
force: false
interval: 10m0s
path: ./infrastructure/kube-system/
postBuild:
  substituteFrom:
  - kind: Secret
    name: secrets
    optional: false
prune: false
retryInterval: 1m0s
sourceRef:
  kind: GitRepository
  name: k8s-infrastructure
  namespace: kube-system
suspend: false
timeout: 5m0s
''')


def load(path):
    return [x for x in yaml.safe_load_all(path.read_text()) if x]


def identity(x):
    return (x['apiVersion'], x['kind'], x['metadata'].get('namespace', ''),
            x['metadata']['name'])


def project(path):
    """All YAML resources in these two source trees (no Kustomize files)."""
    docs = []
    for f in sorted(path.rglob('*.yaml')):
        if f.name.lower() in ('kustomization.yaml', 'kustomization.yml'):
            raise ValueError('Source layout changed; review rendering, do not guess')
        for doc in load(f):
            if not {'apiVersion', 'kind', 'metadata'} <= doc.keys():
                raise ValueError(f'Unexpected non-resource YAML: {f}')
            docs.append(doc)
    if len({identity(x) for x in docs}) != len(docs):
        raise ValueError('Duplicate resource identities')
    return docs


def render(docs, patches):
    if not KUBECTL:
        raise RuntimeError('kubectl with embedded Kustomize is required')
    with tempfile.TemporaryDirectory(prefix='rafag-cert-test-') as d:
        p = Path(d)
        (p / 'resources.yaml').write_text(yaml.safe_dump_all(docs))
        k = {'apiVersion': 'kustomize.config.k8s.io/v1beta1',
             'kind': 'Kustomization', 'resources': ['resources.yaml']}
        if patches:
            k['patches'] = patches
        (p / 'kustomization.yaml').write_text(yaml.safe_dump(k))
        out = subprocess.run([KUBECTL, 'kustomize', str(p)], check=True,
                             capture_output=True, text=True).stdout
        return {identity(x): x for x in yaml.safe_load_all(out) if x}


def cluster_resources(directory):
    for p in sorted(directory.iterdir()):
        if p.is_dir():
            if any((p / f).exists() for f in
                   ('kustomization.yaml', 'kustomization.yml', 'Kustomization')):
                yield p
            else:
                yield from cluster_resources(p)
        elif p.suffix in ('.yaml', '.yml'):
            yield p


def render_cluster(paths, additional_docs=()):
    # Trusted local checkout only. No plugins, API calls or substitutions.
    with tempfile.TemporaryDirectory(prefix='rafag-root-render-') as d:
        config = {'apiVersion': 'kustomize.config.k8s.io/v1beta1',
                  'kind': 'Kustomization',
                  'resources': [os.path.relpath(p, d) for p in paths]}
        if additional_docs:
            Path(d, 'additional.yaml').write_text(yaml.safe_dump_all(additional_docs))
            config['resources'].append('additional.yaml')
        Path(d, 'kustomization.yaml').write_text(yaml.safe_dump(config))
        out = subprocess.run([KUBECTL, 'kustomize', d, '--load-restrictor',
                              'LoadRestrictionsNone'], check=True,
                             capture_output=True, text=True).stdout
        docs = [x for x in yaml.safe_load_all(out) if x]
        if len({identity(x) for x in docs}) != len(docs):
            raise ValueError('Duplicate root resource identities')
        return {identity(x): x for x in docs}


class CertificatePolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = load(POLICY)[0]
        cls.parents = project(ROOT / 'infrastructure/kube-system')
        cls.certs = project(ROOT / 'infrastructure/cert-manager')
        cls.before_parents = render(cls.parents, [])
        cls.after_parents = render(cls.parents, cls.root['spec']['patches'])
        cls.mid_id = ('kustomize.toolkit.fluxcd.io/v1', 'Kustomization',
                      'kube-system', 'cert-manager-certificates')
        cls.leaf_id = ('cert-manager.io/v1', 'Certificate', 'kube-system',
                       'internal-ingress-cert')
        cls.before = render(cls.certs, [])
        cls.after = render(cls.certs, cls.after_parents[cls.mid_id]['spec']['patches'])
        paths = list(cluster_resources(ROOT / 'clusters/rafag'))
        cls.cluster_before = render_cluster([p for p in paths if p != POLICY])
        cls.cluster_after = render_cluster(paths)

    def test_cluster_adds_only_bootstrap_root(self):
        self.assertEqual(set(self.cluster_after) - set(self.cluster_before),
                         {identity(self.root)})
        self.assertEqual(self.cluster_after[identity(self.root)],
                         render([self.root], [])[identity(self.root)])

    def test_existing_cluster_objects_unchanged(self):
        for key, value in self.cluster_before.items():
            self.assertEqual(value, self.cluster_after[key])

    def test_parent_scope_and_count(self):
        self.assertEqual(set(self.before_parents), set(self.after_parents))
        changes = [i for i in self.before_parents
                   if self.before_parents[i] != self.after_parents[i]]
        self.assertEqual(changes, [self.mid_id])

    def test_only_leaf_patches_added(self):
        before = copy.deepcopy(self.before_parents[self.mid_id])
        self.assertNotIn('patches', before['spec'])
        before['spec']['patches'] = self.after_parents[self.mid_id]['spec']['patches']
        self.assertEqual(before, self.after_parents[self.mid_id])

    def test_leaf_scope_and_count(self):
        self.assertEqual(set(self.before), set(self.after))
        changes = [i for i in self.before if self.before[i] != self.after[i]]
        self.assertEqual(changes, [self.leaf_id])

    def test_only_key_policy_changes(self):
        before = copy.deepcopy(self.before[self.leaf_id])
        self.assertNotIn('privateKey', before['spec'])
        before['spec']['privateKey'] = KEY
        self.assertEqual(before, self.after[self.leaf_id])

    def test_other_clusters_do_not_opt_in(self):
        for cluster in ('gandazgul', 'renepor'):
            result = render_cluster(list(cluster_resources(ROOT / 'clusters' / cluster)))
            self.assertNotIn(identity(self.root), result)
            for obj in result.values():
                if obj['kind'] == 'Kustomization':
                    self.assertNotIn('KubeSystemCertificatePolicy', yaml.safe_dump(obj))

    def test_original_rsa_policy_unchanged_without_opt_in(self):
        self.assertNotIn('privateKey', self.before[self.leaf_id]['spec'])
        for x in self.before_parents.values():
            if x['kind'] == 'Kustomization' and x['metadata']['name'] == 'cert-manager':
                self.assertEqual(x, self.after_parents[identity(x)])

    def test_root_retains_recovery_settings(self):
        observed = copy.deepcopy(self.root['spec'])
        del observed['patches']
        self.assertEqual(observed, BASE_ROOT_SPEC)

    def test_exact_nested_target(self):
        target = self.after_parents[self.mid_id]['spec']['patches'][0]['target']
        self.assertEqual(target, {'group': 'cert-manager.io', 'version': 'v1',
                                 'kind': 'Certificate', 'name': 'internal-ingress-cert',
                                 'namespace': 'kube-system'})

    def test_issuer_domains_secret_and_reflector_preserved(self):
        old, new = self.before[self.leaf_id]['spec'], self.after[self.leaf_id]['spec']
        for field in ('dnsNames', 'issuerRef', 'secretName', 'secretTemplate', 'usages'):
            self.assertEqual(old[field], new[field])

    def test_rollback_source_can_retain_root_without_policy(self):
        # Policy removal is NOT restoration of an already-issued old keypair.
        root = copy.deepcopy(self.root)
        del root['spec']['patches']
        paths = [p for p in cluster_resources(ROOT / 'clusters/rafag') if p != POLICY]
        reverted_cluster = render_cluster(paths, [root])
        self.assertEqual(set(reverted_cluster), set(self.cluster_after))
        for key, value in self.cluster_before.items():
            self.assertEqual(value, reverted_cluster[key])
        retained = reverted_cluster[identity(root)]
        self.assertEqual(retained['spec'], BASE_ROOT_SPEC)
        parents = render(self.parents, retained['spec'].get('patches', []))
        self.assertEqual(parents, self.before_parents)
        certs = render(self.certs, parents[self.mid_id]['spec'].get('patches', []))
        self.assertEqual(certs, self.before)
        self.assertNotIn('privateKey', certs[self.leaf_id]['spec'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
