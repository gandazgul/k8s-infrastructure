# Rafag TLS blue/green candidate

**PREPARATION ONLY. No green wildcard issuance or consumer cutover approved.**
The test branch is unwatched. Original RSA Certificate/Secret and all live
references remain unchanged. Canary RSA→P384/reload and Rafa's shown-browser
check already passed; do not repeat that acceptance unnecessarily.

## Stage A — unused parallel certificate

`clusters/rafag/IngressP384Certificate.yaml` is the ONLY new operational resource
in the cluster tree. It creates `kube-system/internal-ingress-cert-p384` and its
separate Secret, with the same wildcard+apex SANs, existing production issuer,
ECDSA384/Always, digitalSignature/serverAuth and reflection ONLY to
`default,monitoring`. Existing RSA source/Secret, shared bases, TLSStore and
consumer references are not edited. Other cluster renders remain non-opted-in.

The superseded in-place `KubeSystemCertificatePolicy.yaml` was removed ONLY from
the unwatched test branch; it never existed on production and was never adopted
live. Do not merge this test branch to stable. After explicit ISSUE-ONLY approval,
prepare a clean stable commit containing ONLY IngressP384Certificate.yaml (and
reviewed non-operational docs if desired). Do not copy activation files yet.
Validate actual SAN substitution/issuer/DNS-01/rate limits, original RSA health
and absence of all live references to the green Secret first. Server dry-run has
passed; successful issuance has NOT occurred. Keep all consumers on RSA while
waiting for green Ready/public chain verification. Do not force renewal/retry or
delete old resources on failure. Unreferenced-certificate non-use must be checked
from actual consumer/provider behavior, not assumed from its name alone.

## Stage B — dormant activation proposal

Everything under this directory is OUTSIDE the watched cluster paths. Component
files do nothing unless referenced. Do not activate these as part of Stage A.

- `consumer-plan.json`: all38 exact live consumers, their source owners and
  reference paths.19 Helm-generated targets belong to18 HelmReleases;19 are
  direct Kustomize/live resources. Names differ from release names in several cases.
- `component/kustomization.yaml`: Kustomize Component with old-reference test
  guards, exact consumer patches,18 HelmRelease post-renderer additions, and
  components-only attachments for13 Flux leaves. A generic-source `ingress`
  alias handles resource renaming before leaf-local patches; tests require final
  expected output for every consumer, not merely selector validity.
- `activation/ClusterKustomization.yaml`: proposed replacement for the Rafag
  cluster Kustomization, adding ONLY its component reference to existing source.
- `activation/KubeSystemTLSConsumers.yaml`: proposed NEW Rafag source declaration
  of the existing bootstrap root. Preserves its whole observed spec and adds the
  component reference. Only copy to clusters/rafag AFTER adoption/cutover approval.
- `activation/LegacyTLSConsumers.yaml`: three EXACT existing live IngressRoutes,
  with domain substitution but no routing/backend/access-policy repair. They
  currently have stale Rafag labels but NO active Flux inventory/source entry.
  Explicit adoption is required; they are not silently treated as source-owned.

Full activation would copy the two activation root manifests and the legacy-route
file into clusters/rafag, together with the reviewed component library. That
would adopt FOUR existing objects: the bootstrap Kustomization plus three routes.
This is a concrete exception to the recovery review's preference to avoid root
adoption: system Helm consumers/monitoring leaves need a Rafag-only parent hook.
It is NOT needed for parallel certificate issuance and is NOT approved now.
No shared-cluster base files were modified. Do not adopt or remove these objects
without a fresh inventory/source/spec/ownership and operational-policy review.
In particular, a route named `sftpgo-owner-http-held` must remain exactly as
observed, not be “fixed,” broadened or retired merely because its name looks old.

## Preservation guarantees tested in preparation

The component changes only source TLS-reference leaves, Helm postRenderers, or
Flux components fields. It does NOT replace Flux `.spec.patches`/`.spec.images`,
so it avoids clobbering n8n's live group999 fix or pinned image. Private evidence
renders with actual captured live Flux patches/images prove those n8n fields and
all source-native workload templates remain unchanged across component injection.
This does not complete deferred housekeeping or remove any override.

Harbor already has a post-renderer configuring its database supervision/probes.
Its WHOLE existing renderer is test-guarded and preserved; the TLS renderer is
appended, not substituted. Unrelated nvidia-device-plugin post-renderers are not
targeted. Home Assistant has two Ingress targets, not one.

Run offline tests from repository root (Python3/PyYAML and kubectl required):

```bash
KUBECTL=/home/cybervoid/.local/bin/kubectl \
  python3 scripts/test_rafag_certificate_policy.py
```

Twelve offline tests cover phase-A root62→63 (only new Certificate), other-cluster isolation,
parallel SAN/issuer/key policy, all38 owner mappings/reference transformations,
source-native leaf output,19 projected Helm targets, Harbor prefix preservation,
root recovery settings, retained rollback resources and wrong-old-reference failure.
Set optional RAFAG_LIVE_KS_FIXTURE to a private captured Kustomization-spec JSON
array to repeat the operator live-override render proof; without it the suite
uses source owner settings. No Secret payloads belong in that fixture or Git.
The recorded final run used the actual private fixture, including n8n overrides.
The alias patch count exceeds38; successful final coverage must still be38.
API dry-runs accepted the new Certificate and33 control-resource field proposals
(18 HelmReleases,13 leaves,2 roots). Dry-runs did not persist anything.

## IMPORTANT: remaining activation blockers

**This is NOT production activation-ready.** Post-renderer edits reconcile entire
Helm releases, not just live ingress objects. Source-object rendering and projected
TLS target fixtures are NOT full effective-values Helm chart rendering.

- Helm CLI is absent in both Gateway and Cerebro SSH PATH. No tool installation
  or chart download occurred in this preparation. Use a separately reviewed
  isolated toolchain before execution; missing PATH does not prove Helm unusable
  everywhere or authorize installing arbitrary binaries.
- Six releases use Secret-backed values: Home Assistant, Paperless, Radarr,
  Resilio, Sharry, Sonarr. No live Secret data was read. Full host-private baseline/
  candidate/rollback rendering needs explicitly scoped access, with credentials
  excluded from model/chat/Git/logs. Preserve Sharry's existing resilio-values
  reference rather than correcting an unrelated configuration.
- Flaresolverr is floating semver >=2.0.1, currently resolved to
  2.6.0@sha256:ff7784b7dafbf659ec3af4fa8153085ac392d738fb1b2387da23fa311ef4d900.
  ActualBudget uses mutable Git branch patch-1, currently a66cd455c611031dc5dfd8b309d5a807d0f81710
  with ChartVersion1.5.0. Resolve a reviewed immutable-artifact strategy BEFORE
  activation; checking them once does not prevent a later reconciliation race.
- Some unrelated images use mutable tags. An incidental rollout can pull newer
  content even without an intended image edit. Full rendered workload/Secret/
  chart-version invariants must show NO unrelated changes. Stop if they do not.
- A Kustomize selector matching no objects can silently skip a patch. Full
  rendered outputs must contain all19 expected Helm targets and all38 final
  references. Re-resolve names/namespaces/source owners if anything changed.
- All four adoptions and whole-source SSA/Flux/Helm settlement behavior need
  explicit review. API schema acceptance is not an adoption/reconciliation test.

Do not apply projected live-object patches to bypass source ownership. No live
chart pinning, Helm upgrades, controller scaling or application rollout is granted.
No claim of a fully exercised production rollback or zero downtime.

## Rollback after a separately approved activation

Keep green AND original RSA Certificate/Secrets. Revert only reference activation:
restore the rollback ClusterKustomization.yaml and KubeSystemTLSConsumers.yaml;
retain LegacyTLSConsumers.yaml in the cluster source so old-reference routes remain
managed, rather than being pruned. Root rollback files set components=[]; parents
then stop adding leaf components and Helm renderers, restoring original source
references. Preserve all prior live patches/images and Harbor's old renderer.

Do NOT delete adopted root/legacy-route files as rollback: Rafag prune=true could
delete these pre-existing objects. The bootstrap root's Orphan policy protects
children, not itself. Verify all38 live references actually return to original
Secret and all provider registrations settle; fresh SNI fingerprints must prove
RSA service. TLSStore-only reversal is insufficient when SANs overlap. Validate
both directions with full Helm rendering and source/SSA tests BEFORE execution.
No cert-manager global pause or overwritten-key restoration is required by the
routine design: its two Certificates write different Secrets. Existing independent
etcd/host-backup limitations remain; retained live keys are not disaster recovery.
Any private-key export, recovery rehearsal or cleanup needs its separate authority.

## Closeout gates

1. Explicit issue-only approval; unused green wildcard issuance/chain validation.
2. Resolve full effective-values renders, immutable charts and four adoptions.
3. Explicit consumer cutover approval, source settlement/all-SNI/app acceptance.
4. Keep old certificate for observation/rollback; separately approve retirement
   of old resources and single-name canary. Retained Certificates can auto-renew.

Fedora45 remains stable-only deferred. Final Cerebro housekeeping remains last.
No new watcher/scheduler/cleanup is created or promised by preparation.
