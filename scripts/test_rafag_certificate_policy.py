#!/usr/bin/env python3
"""Offline projected-resource tests; never applies manifests or reads Secrets.

Requires Python3/PyYAML and kubectl (embedded Kustomize). This tests the nested
Flux patches against source resources, not Flux inventory/SSA or live reload.
"""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / 'clusters/rafag/IngressP384Certificate.yaml'
PLAN_DIR = ROOT / 'docs/plans/rafag-tls-bluegreen'
COMPONENT = PLAN_DIR / 'component'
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
    return (x['kind'], x['metadata'].get('namespace', ''), x['metadata']['name'])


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


def sourcebuild(path,components=(),patches=(),images=(),namespace=None):
 path=Path(path)
 def collect(d):
  for p in sorted(d.iterdir()):
   if p.is_dir():
    if (p/'kustomization.yaml').exists():yield p
    else:yield from collect(p)
   elif p.suffix in ['.yaml','.yml']:yield p
 with tempfile.TemporaryDirectory(prefix='bg-build-') as tmp:
  if (path/'kustomization.yaml').exists():
   cfg=yaml.safe_load((path/'kustomization.yaml').read_text())
   for field in ['resources','components','patchesStrategicMerge','transformers','generators']:
    if field in cfg:cfg[field]=[os.path.relpath(path/p,tmp) if isinstance(p,str) else p for p in cfg[field]]
   for field in ['patches','patchesJson6902']:
    for p in cfg.get(field,[]):
     if 'path' in p:p['path']=os.path.relpath(path/p['path'],tmp)
  else:cfg={'apiVersion':'kustomize.config.k8s.io/v1beta1','kind':'Kustomization','resources':[os.path.relpath(p,tmp) for p in collect(path)]}
  if components:cfg.setdefault('components',[]).extend(os.path.relpath(p,tmp) for p in components)
  if patches:cfg.setdefault('patches',[]).extend(copy.deepcopy(patches))
  if images:cfg.setdefault('images',[]).extend(copy.deepcopy(images))
  if namespace:cfg['namespace']=namespace
  Path(tmp,'kustomization.yaml').write_text(yaml.safe_dump(cfg))
  p=subprocess.run([KUBECTL,'kustomize',tmp,'--load-restrictor','LoadRestrictionsNone'],capture_output=True,text=True)
  if p.returncode:raise RuntimeError(str(path)+'\n'+p.stderr)
  docs=[d for d in yaml.safe_load_all(p.stdout) if d];return {identity(x):x for x in docs}

class CertificatePolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.green = load(POLICY)[0]
        cls.plan = json.loads((PLAN_DIR / 'consumer-plan.json').read_text())
        cls.component = load(COMPONENT / 'kustomization.yaml')[0]
        cls.roots = {}
        for name, path in [('rafag', ROOT / 'clusters/rafag'),
                           ('kube-system', ROOT / 'infrastructure/kube-system')]:
            cls.roots[name] = (sourcebuild(path), sourcebuild(path, [COMPONENT]))

    def test_new_certificate_is_parallel(self):
        old = load(ROOT / 'infrastructure/cert-manager/Certificate.yaml')[0]
        self.assertNotEqual(old['metadata']['name'], self.green['metadata']['name'])
        self.assertNotEqual(old['spec']['secretName'], self.green['spec']['secretName'])
        self.assertEqual(old['spec']['dnsNames'], self.green['spec']['dnsNames'])
        self.assertEqual(old['spec']['issuerRef'], self.green['spec']['issuerRef'])
        self.assertNotIn('privateKey', old['spec'])
        self.assertEqual(self.green['spec']['privateKey'], KEY)
        self.assertEqual(self.green['spec']['usages'], ['digital signature', 'server auth'])

    def test_issuance_phase_changes_no_existing_root_objects(self):
        paths = list(cluster_resources(ROOT / 'clusters/rafag'))
        old = render_cluster([p for p in paths if p != POLICY])
        new = render_cluster(paths)
        self.assertEqual(set(new) - set(old), {identity(self.green)})
        self.assertEqual(len(old), 62)
        self.assertTrue(all(new[k] == v for k, v in old.items()))
        self.assertNotIn(('Kustomization', 'kube-system', 'kube-system'), new)

    def test_no_old_root_adoption_candidate(self):
        self.assertFalse((ROOT / 'clusters/rafag/KubeSystemCertificatePolicy.yaml').exists())

    def test_other_clusters_have_no_green_certificate(self):
        for name in ('gandazgul', 'renepor'):
            docs = render_cluster(list(cluster_resources(ROOT / 'clusters' / name)))
            self.assertNotIn(identity(self.green), docs)

    def test_rollback_retains_adopted_root_and_routes(self):
        active = load(PLAN_DIR / 'activation/KubeSystemTLSConsumers.yaml')[0]
        rolled = load(PLAN_DIR / 'rollback/KubeSystemTLSConsumers.yaml')[0]
        expected = copy.deepcopy(active);expected['spec']['components'] = []
        self.assertEqual(expected, rolled)
        retained = copy.deepcopy(rolled['spec']);del retained['components']
        self.assertEqual(retained, BASE_ROOT_SPEC)
        self.assertEqual(len(load(PLAN_DIR / 'activation/LegacyTLSConsumers.yaml')), 3)
        root = load(PLAN_DIR / 'rollback/ClusterKustomization.yaml')[0]
        self.assertEqual(root['spec']['components'], [])

    def test_all_38_targets_have_owner_mapping(self):
        items = self.plan['consumers']
        self.assertEqual(len(items), 38)
        self.assertEqual(len({(x['kind'], x['namespace'], x['name']) for x in items}), 38)
        self.assertEqual(sum(x['ownerType'] == 'HelmRelease' for x in items), 19)
        self.assertEqual(len({(x['ownerNamespace'], x['ownerName']) for x in items
                             if x['ownerType'] == 'HelmRelease'}), 18)
        self.assertFalse(self.plan['executionAuthorized'])
        self.assertTrue(all(x.get('sourcePath') for x in items))

    def test_activation_does_not_replace_leaf_patches_images_or_values(self):
        for old, new in self.roots.values():
            self.assertEqual(set(old), set(new))
            for key, before in old.items():
                after = new[key]
                expected = copy.deepcopy(before)
                if before['kind'] == 'Kustomization' and before != after:
                    expected['spec']['components'] = after['spec']['components']
                elif before['kind'] == 'HelmRelease' and before != after:
                    expected['spec']['postRenderers'] = after['spec']['postRenderers']
                    original = before['spec'].get('postRenderers', [])
                    self.assertEqual(after['spec']['postRenderers'][:-1], original)
                elif before['kind'] == 'Ingress' and before != after:
                    expected['spec']['tls'][0]['secretName'] = 'internal-ingress-cert-p384'
                self.assertEqual(expected, after, key)

    def test_every_source_leaf_and_postrenderer_target_changes_only_reference(self):
        # Source-native leaf builds plus post-renderer projections of 19 chart
        # targets. This is NOT an effective-values full Helm chart render.
        seen = set()
        for consumer in self.plan['consumers']:
            if consumer['ownerType'] == 'HelmRelease':
                before_hr = after_hr = None
                for before, after in self.roots.values():
                    for key, obj in before.items():
                        if obj['kind'] == 'HelmRelease' and obj['metadata']['name'] == consumer['ownerName'] and obj['metadata'].get('namespace') == consumer['ownerNamespace']:
                            before_hr, after_hr = obj, after[key]
                self.assertIsNotNone(before_hr)
                spec = {'defaultCertificate': {'secretName': 'internal-ingress-cert'}} if consumer['kind'] == 'TLSStore' else {'tls': [{'secretName': 'internal-ingress-cert'}]}
                obj = {'apiVersion': 'traefik.io/v1alpha1' if consumer['kind'] == 'TLSStore' else 'networking.k8s.io/v1', 'kind': consumer['kind'], 'metadata': {'name': consumer['name'], 'namespace': consumer['namespace']}, 'spec': spec}
                key = identity(obj)
                patches = after_hr['spec']['postRenderers'][-1]['kustomize']['patches']
                old = render([obj], [])[key];new = render([obj], patches)[key]
            elif consumer.get('adoptionRequired'):
                obj = next(o for o in load(PLAN_DIR / 'activation/LegacyTLSConsumers.yaml') if o['metadata']['name'] == consumer['name'])
                key = identity(obj)
                old = render([obj], [])[key]
                new = self._component_render([obj])[key]
            elif consumer['ownerName'] == 'rafag':
                before, after = self.roots['rafag']
                key = next(k for k in before if k[0] == consumer['kind'] and k[2] == consumer['name'])
                old, new = before[key], after[key]
            else:
                path = ROOT / consumer['sourcePath']
                before = sourcebuild(path);after = sourcebuild(path, [COMPONENT])
                key = next(k for k in before if k[0] == consumer['kind'] and k[2] == consumer['name'])
                old, new = before[key], after[key]
                # All other source-native output must be byte-equivalent as YAML.
                self.assertEqual(set(before), set(after))
                self.assertTrue(all(before[k] == after[k] for k in before if k != key and not (consumer['ownerName'] == 'transmission' and k[0] == 'Ingress')))
            expected = copy.deepcopy(old)
            path = consumer['referencePath'].split('/')[2:]
            cur = expected['spec']
            for part in path[:-1]:cur = cur[int(part)] if isinstance(cur, list) else cur[part]
            self.assertEqual(cur[path[-1]], 'internal-ingress-cert')
            cur[path[-1]] = 'internal-ingress-cert-p384'
            self.assertEqual(expected, new, consumer['name'])
            seen.add((consumer['kind'], consumer['namespace'], consumer['name']))
        self.assertEqual(len(seen), 38)

    @staticmethod
    def _component_render(docs):
        with tempfile.TemporaryDirectory(prefix='bg-components-') as d:
            Path(d, 'resources.yaml').write_text(yaml.safe_dump_all(docs))
            cfg = {'apiVersion': 'kustomize.config.k8s.io/v1beta1', 'kind': 'Kustomization', 'resources': ['resources.yaml'], 'components': [os.path.relpath(COMPONENT, d)]}
            Path(d, 'kustomization.yaml').write_text(yaml.safe_dump(cfg))
            result = subprocess.run([KUBECTL, 'kustomize', d, '--load-restrictor', 'LoadRestrictionsNone'], check=True, capture_output=True, text=True)
            return {identity(x): x for x in yaml.safe_load_all(result.stdout) if x}

    def test_emitted_component_paths_and_owner_fields(self):
        fixture_path = os.environ.get('RAFAG_LIVE_KS_FIXTURE')
        captured = json.loads(Path(fixture_path).read_text()) if fixture_path else []
        count = 0
        for old, new in self.roots.values():
            for key, obj in new.items():
                if obj['kind'] != 'Kustomization' or obj == old[key]:
                    continue
                spec = obj['spec']
                paths = [(ROOT / spec['path'] / rel).resolve()
                         for rel in spec['components']]
                self.assertEqual(paths, [COMPONENT.resolve()])
                live = next((x['spec'] for x in captured
                             if x['metadata']['name'] == obj['metadata']['name']
                             and x['metadata']['namespace'] == obj['metadata'].get('namespace')), spec)
                kwargs = {'patches': live.get('patches', []),
                          'images': live.get('images', []),
                          'namespace': live.get('targetNamespace')}
                before = sourcebuild(ROOT / spec['path'], **kwargs)
                after = sourcebuild(ROOT / spec['path'], paths, **kwargs)
                self.assertEqual(set(before), set(after))
                for resource_key, resource in before.items():
                    expected = copy.deepcopy(resource)
                    if resource['kind'] == 'Ingress' and resource['spec'].get('tls', [{}])[0].get('secretName') == 'internal-ingress-cert':
                        expected['spec']['tls'][0]['secretName'] = 'internal-ingress-cert-p384'
                    self.assertEqual(expected, after[resource_key])
                count += 1
        self.assertEqual(count, 13)

    def test_integrated_rollback_retains_all_67_identities(self):
        before = list(copy.deepcopy(self.roots['rafag'][0]).values())
        old_root = next(x for x in before if x['kind'] == 'Kustomization' and x['metadata']['name'] == 'rafag')
        before.remove(old_root)
        legacy = load(PLAN_DIR / 'activation/LegacyTLSConsumers.yaml')
        active_docs = before + legacy + load(PLAN_DIR / 'activation/ClusterKustomization.yaml') + load(PLAN_DIR / 'activation/KubeSystemTLSConsumers.yaml')
        rollback_docs = before + legacy + load(PLAN_DIR / 'rollback/ClusterKustomization.yaml') + load(PLAN_DIR / 'rollback/KubeSystemTLSConsumers.yaml')
        active = self._component_render(active_docs)
        rolled = render(rollback_docs, [])
        self.assertEqual(set(active), set(rolled))
        self.assertEqual(len(rolled), 67)
        for route in legacy:
            self.assertEqual(rolled[identity(route)], render([route], [])[identity(route)])
            self.assertEqual(active[identity(route)]['spec']['tls']['secretName'], 'internal-ingress-cert-p384')
        self.assertIn(identity(self.green), rolled)
        self.assertIn(('Kustomization', 'kube-system', 'kube-system'), rolled)

    def test_harbor_existing_database_renderer_still_applies(self):
        before, after = self.roots['kube-system']
        key = next(k for k, v in before.items() if v['kind'] == 'HelmRelease' and v['metadata']['name'] == 'harbor')
        old_renderers = before[key]['spec']['postRenderers']
        new_renderers = after[key]['spec']['postRenderers']
        db = {'apiVersion': 'apps/v1', 'kind': 'StatefulSet', 'metadata': {'name': 'harbor-database', 'namespace': 'kube-system'}, 'spec': {'template': {'spec': {'containers': [{'name': 'database', 'image': 'fixture-only'}]}}}}
        def apply_renderers(renderers):
            docs = [db]
            for renderer in renderers:
                docs = list(render(docs, renderer['kustomize'].get('patches', [])).values())
            return docs
        self.assertEqual(apply_renderers(old_renderers), apply_renderers(new_renderers))
        spec = apply_renderers(new_renderers)[0]['spec']['template']['spec']
        self.assertTrue(spec['shareProcessNamespace'])
        self.assertEqual(spec['containers'][0]['startupProbe']['failureThreshold'], 60)

    def test_reference_guard_rejects_unexpected_old_name(self):
        patch = next(p for p in self.component['patches'] if p['target'].get('kind') == 'Ingress' and p['target'].get('name') == 'ingress')
        obj = {'apiVersion': 'networking.k8s.io/v1', 'kind': 'Ingress', 'metadata': {'name': 'ingress'}, 'spec': {'tls': [{'secretName': 'unexpected-secret'}]}}
        with self.assertRaises(subprocess.CalledProcessError):render([obj], [patch])


if __name__ == '__main__':
    unittest.main(verbosity=2)
