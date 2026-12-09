# Rafag ingress certificate policy — preparation only

Current preparation: [staged blue/green candidate](rafag-tls-bluegreen/README.md).
It supersedes the old in-place source file and records the newly discovered
Helm-render/adoption gates; no shared rotation is approved.

Status: **HOLD IN-PLACE CANDIDATE; BLUE/GREEN RECOMMENDED AFTER RECOVERY REVIEW**.

Read [the recovery review](rafag-ingress-certificate-recovery-review.md) before
any promotion. The in-place root-adoption candidate below is historical
preparation, NOT the recommended production design. No shared rotation approved.
Owner approved preparation and then isolated canary testing on2026-12-08.
Do not merge this entire test branch,
apply this manifest, trigger renewal or delete a Secret from this document.
Canary results below do not authorize shared wildcard rotation.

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
No packages/tools installed or private key retrieved by preparation. The subsequent
approved isolated execution below created a canary and sent two ACME orders.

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

## Isolated canary execution — owner approval21:21 on2026-12-08

The new canary Certificate first issued RSA2048/Always, then changed ONLY its
privateKey to ECDSA384/Always. Two successful production ACME issuances for the
same single distinct canary name model the real migration; the shared wildcard
was never requested/reissued. No testing loop, new account, issuer, persistent
DNS record or DNS credential change. Existing DNS-01 automation handled the
challenge. Official LE current rate limits were checked; successful issuance
does not establish the remaining domain/account quota across other operators.

New labelled canary resources are outside watched GitOps paths: origin
Certificate/Secret in kube-system, reflector copy ONLY in default, one exact-host
IngressRoute and two Middleware objects in default. The IP allowlist admits
only the two operator source addresses, not all LAN users or phones. The route
maps a unique canary path through ReplacePath to the existing n8n read-only
health endpoint. It exposes no n8n UI/API. No workload/template/image change.

Initial /healthz routing produced HTTP200 even for methods not matching the
canary rule, so it was rejected as a valid isolation test. Using a distinct path
eliminated that ambiguous existing fallback. The immediate first probe after
route replacement saw404 before config settlement; the settled probes passed.
No production routing/default-backend setting was changed to make the test pass.

Verified results:

- Revision1 RSA2048 fingerprint37514546... changed to revision2 ECDSA P384
  fingerprint062d560a...; both served chains matched their PUBLIC
  CertificateRequest certificates. No Secret/private-key data was extracted.
- Actual target leaf uses secp384r1, digitalSignature and serverAuth, with a
  trusted ecdsa-with-SHA384 chain; API acceptance was followed by real issuance.
- Trusted hostname/CA-verified TLS1.2 ECDHE-ECDSA and TLS1.3 passed. Cerebro's
  OpenSSL3.5.9 negotiated X25519MLKEM768 and retained classical X25519 fallback.
  TLS1.0/1.1 were rejected with server protocol-version alerts.
- Exact canary GET returned200, other path GET and HEAD/POST on canary path404.
  A separate Jetson client validated TLS but received403, including an attempted
  spoofed forwarded-for operator address. Certificate trust was never disabled.
- Traefik loaded the replacement through the SAME new reflected Secret reference;
  its pod UID, containerID and restart counters stayed unchanged across migration.
  This proves this tested default-namespace reflector/reload path, not every
  application's reload behavior or monitoring-namespace consumer acceptance.
- All70 workload UIDs/templates and production source stable79ca4bc remained
  unchanged. The original wildcard stayed generation2/revision1 with its original
  served fingerprint e8ceafea...; original root spec remained unchanged.

Browser limitation: managed host Chromium navigation was blocked by browser SSRF
policy requiring IP-literal URLs when hostname rebinding protections are absent.
No policy bypass, insecure certificate flag, alternate browser-driver bypass or
foreground user-browser takeover was attempted. Its isolated browser was stopped.
This was NOT a certificate failure. Subsequently at22:36, Rafa supplied the
expected Forbidden browser screenshot with no certificate interstitial visible,
passing the requested observable check for that shown client. No allowlist change
was needed to check TLS trust; other clients are not implicitly verified.

Retained canary resources remain for reviewed follow-up, not silently deleted.
The canary cert is valid through2027-03-09 and has controller renewalTime2027-02-07;
retaining its Certificate indefinitely would permit automatic renewal. No new
scheduler/cleanup job was added. Explicit canary retirement should follow its
acceptance or rejection; do not forget this live footprint. Cleanup and shared
rotation/recovery remain separate approval scopes.

Next gates: actual-client acceptance with a scoped test path, authorized durable
old wildcard keypair recovery + exact cert-manager concurrency restoration, then
reviewed selective stable promotion. Technical canary success alone is NOT
permission to rotate the shared wildcard or claim all security scope complete.
