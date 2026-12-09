# Rafag ingress certificate policy — preparation only

Status: **TEST-BRANCH CANDIDATE; NOT APPROVED FOR PRODUCTION ROTATION**.
Owner approved preparation on2026-12-08. Do not merge this entire test branch,
apply this manifest, trigger renewal or delete a Secret from this document.
The next approval should cover an isolated canary, not immediate wildcard rotation.

## Why this change

The direct Cerebro origin already negotiates TLS1.3 X25519MLKEM768 with a
capable client, rejects TLS1.0/1.1 and retains TLS1.2/classical compatibility.
No TLS curve restriction, Traefik upgrade or Fedora45 upgrade is needed to
establish that observed protection. Authentication is still conventional.

The current wildcard certificate is RSA2048, valid through2027-02-16, scheduled
for renewal2027-01-17. Let's Encrypt's Dec3 guidance recommends ECDSA384 or
RSA3072 end-entity keys without declaring RSA2048 broken. This candidate uses:

```yaml
privateKey:
  algorithm: ECDSA
  size: 384
  rotationPolicy: Always
```

ECDSA P384 is NOT PQ authentication. Deployed cert-manager1.17.1 supports these
fields, but defaults to Never when rotationPolicy is omitted. Always matters
when changing algorithm/size and retains the old key until successful signing.
That does not guarantee consumer hot reload or zero downtime.

## Source ownership and exact scope

`clusters/rafag/KubeSystemCertificatePolicy.yaml` declaratively adopts the
existing bootstrap `kube-system/kube-system` Flux Kustomization into Rafag's
cluster inventory, preserving its observed spec and adding only nested patches:

1. Rafag cluster renders the existing bootstrap Kustomization with a patch
   targeting ONLY `kube-system/cert-manager-certificates`.
2. That child receives a patch targeting ONLY Certificate
   `kube-system/internal-ingress-cert`.
3. The Certificate receives ONLY the three privateKey fields above.

The bootstrap Kustomization currently has no active Flux inventory owner.
Its current labels alone are not authoritative ownership proof. Before any
promotion, query ALL active Kustomization inventories again: abort if another
source owns it, if its live spec drifted, or if either parent/leaf now contains
other patches. Merge any newly required patches deliberately; do not replace
an existing patch list blindly.

The candidate preserves root prune=false, deletionPolicy=Orphan, force=false,
suspend=false, sourceRef, path, intervals/timeouts and Secret-reference settings.
These differ from the generic install template intentionally: do not reapply
`infrastructure/setup/KubeSystem.yaml` and overwrite the current recovery settings.
No Secret contents are present. Shared infrastructure/cert-manager or kube-system
base files, other cluster directories, TLSOptions and ingress definitions are
NOT edited. Source issuer, names, usages, Secret name and reflector annotations
are unchanged. The CA-issued ECDSA certificate's actual key usages/chain must
still be checked in the canary; API acceptance is not successful issuance.

Adoption is an explicit part of the later promotion scope, not already done.
Rafag's source must continue to manage this bootstrap object thereafter. The
new inventory/ownership relationship is a reason not to treat this as a blind
three-line live patch.

## Validation completed without rotation

Run from repository root (Python3, PyYAML and kubectl required):

```bash
KUBECTL=/home/cybervoid/.local/bin/kubectl \
  python3 scripts/test_rafag_certificate_policy.py
```

Twelve offline tests pass with kubectl's embedded Kustomize5.4.2. Root resource
projection62->63 adds only the bootstrap Kustomization; all62 prior rendered
objects remain byte-equivalent as parsed YAML. Parent source projection changes
only the certificate child patches; leaf projection changes only privateKey on
the target Certificate. Other source certificates/controllers/issuers and
non-Rafag opt-in checks pass. This is a trusted-local projected render, not a
full Flux-controller1.10.1 reconcile/SSA/inventory simulation.

Actual API server-side dry-runs accepted both the root candidate and a full
Certificate with the proposed key policy, with the kustomize-controller field
manager and no forced conflict override. Live root spec and Certificate stayed
unchanged, generation2/revision1/RSA configuration retained. Production source
remained stable/rafag@79ca4bcea188c998ca215b82edfe281c53ec2b19.

There is no claim of an issued P384 cert, tested phone/browser compatibility,
reflector reload proof, exercised emergency restoration or production deployment.
No packages/tools installed, private key retrieved, canary created or ACME
request sent by this preparation.

## Isolated canary — separate approval FIRST

1. Revalidate branch/source/owner/issuer/controller/certificate state and access.
   Preserve this private baseline and do not print private keys. Review current
   ACME issuance/rate limits before requesting a canary.
2. Propose a NEW short-lived single-name Certificate and NEW Secret for a unique
   canary hostname under the same owned domain, with ECDSA384/Always and the same
   production issuer. Verify DNS/challenge capability rather than assuming a
   wildcard DNS record exists. Do not request the current wildcard again for a test.
3. Propose an isolated Traefik route using that canary Secret and a safe read-only
   health backend. Restrict access as appropriate. Use only the distinct canary
   SNI name: do not attach a competing cert to an existing application's SNI.
4. Only after owner approves these exact issuance/route mutations, deploy the
   canary without modifying internal-ingress-cert or its reflected copies.
5. Check issued leaf key algorithm/size, chain/CA/hostname/time/key usages and
   cert-manager Ready. Test TLS1.2 ECDHE-ECDSA, TLS1.3 hybrid plus classical
   fallback, and a read-only HTTP health request using trusted verification.
6. Test representative real browsers/phone/apps. Operator CLI success does not
   establish acceptance for clients not tested. Identify old RSA-only clients
   before shared cutover; do not remove their access without a decision.
7. Verify actual Traefik dynamic reload on the canary. Verify reflector behavior
   separately in designated non-production canary copies if required; do not
   infer it solely from cert-manager retaining an old key.
8. If any gate fails, leave the shared RSA certificate untouched. Canary cleanup
   (including Secret/Certificate/route deletion) requires its explicit approved
   scope; no broad cleanup or renewal retries. A failed canary is not permission
   to force shared rotation or weaken TLS verification.

## Shared cutover — another explicit approval

Only after successful canary/client/reload checks:

- Refresh observed specs, inventories and all consumers, including reflector
  copies in default/monitoring and application ingress references. Check every
  consumer's reload behavior, not just Traefik default TLSStore.
- Prepare authorized root-private, durable original Secret/keypair recovery
  receipts and matching public fingerprint before changing anything. Never put
  those credentials in Git/chat/these docs, or treat a public certificate alone
  as a usable old keypair backup. Preparation has not captured these Secrets.
- Finalize and approve an exact emergency controller-concurrency/restoration
  procedure. Suspending Flux alone does NOT stop cert-manager's own issuance
  controller. Do not promise rollback by source revert alone; do not silently
  stop the shared cert-manager controller or interrupt other issuance.
- Review the EXACT three-file preparation commit for selective promotion;
  only the cluster manifest has production behavior. Do not promote Fedora45
  draft tooling/docs by merging the test branch. Re-render/dry-run against current
  source and refresh the ownership/adoption diff; no force conflicts.
- Publishing the policy manifest to stable is a deployment and will cause the
  natural cascade root->child->Certificate, and reissuance/key rotation. Do not
  switch production's source to the test branch or manually patch the Certificate.
- Observe source/rafag/kube-system/certificate-child settlement and preserved
  dependencies. Verify signed P384 replacement, reflected-copy public fingerprint
  equality, all consumer reload/health checks and original TLS protections.
  Compare application workload templates/UIDs to exclude unrelated rollouts.
- No host reboot, TLS1.3-only enforcement, Secret deletion, new issuer, DNS
  credential change, n8n image update, kernel/default or snapshot change is in scope.

## Recovery constraints and closeout

Before rotation, the canary can fail without touching the shared certificate.
After publication, a source rollback can stop enforcing the new policy, but
cannot recover an overwritten keypair or safely cancel an in-flight issuance.
Keep the old valid private keypair through the approved observation period.
Actual restoration must use the separately reviewed concurrency procedure and
verify exact original public fingerprint + trusted application service.

IMPORTANT: after adopting kube-system into Rafag inventory, do NOT delete this
whole cluster manifest as a rollback: Rafag prune=true can delete the bootstrap
Kustomization. Retain it and change only the nested policy under review. Its own
Orphan policy protects children, not its existence or future reconciliation.
A return to bootstrap-only ownership needs a deliberate orphan/adoption migration.

Closeout requires source/reconciled SHAs, certificate key/fingerprint/expiry,
reflector/reload/client checks and explicit owner acceptance. No automatic future
watcher, rotation, rollback or cleanup is scheduled. Fedora45 waits for stable
builds and Cerebro housekeeping remains last.

## Official references checked 2026-12-08

- https://letsencrypt.org/2026/12/03/crypto-algorithms
- https://cert-manager.io/docs/usage/certificate/#private-key-configuration
- https://raw.githubusercontent.com/cert-manager/cert-manager/v1.17.1/pkg/apis/certmanager/v1/types_certificate.go
- https://raw.githubusercontent.com/traefik/traefik/v3.7.16/pkg/tls/tlsmanager.go
