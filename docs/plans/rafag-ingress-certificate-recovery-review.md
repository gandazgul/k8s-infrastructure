# Rafag shared-certificate recovery review — 2026-12-08

Current preparation: [staged blue/green candidate](rafag-tls-bluegreen/README.md).
It supersedes the old in-place source file and records the newly discovered
Helm-render/adoption gates; no shared rotation is approved.

Status: **REVIEW COMPLETE; RECOMMEND BLUE/GREEN PREPARATION. NOT EXECUTION APPROVAL.**

Owner22:58 proceed authorizes recovery review only. No private-key export,
Certificate/Secret mutation, controller suspension, stable promotion or cleanup
performed. Previous technical canary and Rafa's22:36 shown-browser acceptance
are retained; no need to repeat that browser check.

## Decision recommendation

**Do not promote the in-place candidate in e5c588f as currently written.** Keep
it as historical preparation. Instead prepare a parallel P384 Certificate and
separate Secret while retaining the existing RSA Certificate/Secret unmodified.
Switch source-managed consumer references only after the new certificate is
Ready and verified. Normal rollback then switches references back; it does not
restore an overwritten keypair or pause shared cert-manager issuance.

This also avoids adopting the bootstrap kube-system Kustomization solely to
patch the existing shared Certificate: the new Certificate can be Rafag-owned
in its existing cluster directory. No alternate pattern has been implemented yet.

## Evidence and why a TLSStore-only switch is insufficient

Live inventory: **38 objects /38 references** to internal-ingress-cert:
34 Ingress,3 IngressRoute,1 TLSStore, spanning default/kube-system/monitoring.
The inventory includes Helm-generated resources and Flux leaf-managed resources;
missing Flux labels do NOT prove an object is unmanaged. Resolve Helm annotations,
ownerReferences and source chart values before editing. Exact UID/spec/reference
paths are retained in private consumer-spec-baseline and reference inventory.

Pinned Traefik3.7.16 source certificate_store.go:

- appendCertificate indexes dynamic certificates by sorted SAN set and skips
  adding another certificate for the same set when one is already registered.
- GetBestCertificate checks the dynamic store/cache before returning a match.

Thus do NOT infer that a new Secret is active because one Ingress or just the
TLSStore default changed. When identical RSA/P384 wildcard SAN sets are both
registered, provider/configuration ordering and cached selections matter. Both
may be valid, but the chosen algorithm is not established by reference edits.
All consumers must settle on the intended Secret, old registrations must be
absent, and fresh SNI handshakes must prove the actual served certificate.
Changing the default alone is not a complete deployment OR rollback.

Current cert-manager controller1.17.1 has1replica; its HelmRelease is owned by
the cert-manager Flux child. A direct scale-to-zero could race Helm/Flux desired
state and would interrupt ALL issuance, not merely the wildcard. Suspending
Flux alone does not pause cert-manager. Do not choose this broader recovery path
by default or assume scale/restore is an approved operation.

Shared certificate stillgeneration2/revision1 with privateKey policy absent;
production source remains stable79ca4bc. No new deployment of either design.

## Proposed phases and exact boundaries

### A. Source preparation — next requested scope

1. Prepare a Rafag-only new Certificate, proposed name and Secret name
   internal-ingress-cert-p384, SAME existing wildcard+apex SANs and production
   ClusterIssuer, ECDSA384/Always. Reflect only to existing default/monitoring
   destinations. Do NOT change the old Certificate, old Secret or shared base.
2. Keep this new Secret unreferenced by TLSStore/Ingress/IngressRoutes during
   issuance. Prove provider behavior/source scoping before relying on non-use;
   do not add a competing wildcard canary route as a shortcut.
3. Resolve all38 current reference owners and prepare declarative Rafag-only
   reference changes. For Helm-owned resources, change reviewed values/overrides,
   not generated objects live. Preserve n8n exact digest and current group999
   fixes; do not roll back deferred housekeeping or update images.
4. Render creation, cutover and rollback source states. Require all current
   references covered and exact diff: new Certificate plus TLS Secret references
   only, with all workload templates and unrelated objects unchanged. If chart
   rendering alters a Pod checksum/template, stop and revise scope; no silent rollout.
5. New Certificate creation and reference cutover must be SEPARATE reviewed
   commits/phases, so publication cannot accidentally activate an unissued cert.
   Do not merge the test branch or reuse its in-place root-adoption manifest.

This preparation remains outstanding; no claim these renders are already tested.

### B. New wildcard issuance — explicit approval required

Refresh API/issuer/controller/ownership/production refs and all38consumers. Review
current LE exact-set/account/domain limits; the single-name canary did not test
wildcard authorization for this new request. Reuse existing issuer/account and
DNS-01 automation; no new credentials or persistent DNS edits. Approve one
parallel wildcard issuance, not repeated renewal attempts. Check returned SANs,
P384 chain/usages/expiry and public fingerprint. Keep old certificate serving.
Stop on failure/rate limit; do not delete old resources to force success.

### C. Reference cutover — explicit approval required

Promote only the reviewed reference patch after both original and new certificates
are healthy and original RSA recovery references are freshly recorded. Because
Flux/Helm reconciliation is asynchronous, do not promise an atomic38-object
switch or zero downtime. Keep both valid keypairs during transition.

Verify: all38references actually point to new Secret; no old Secret is registered
by overlooked live consumers; reflector/Traefik settlements; fresh CA/hostname-
verified handshakes for ALL distinct inventoried SNI hosts (plus default/fallback
behavior); public fingerprint/algorithm actually P384; TLS1.2/hybrid/classical
protections retained; real health/application checks and workload invariants.
Do not use the ambiguous global /healthz fallback as proof of app routing.

### D. Routine rollback — reference reversal, not key restoration

If cutover acceptance fails, revert the reviewed CONSUMER-REFERENCE source patch
while retaining both Certificates and keypairs. Reconcile actual owners, inspect
all38references for old Secret restoration, ensure no remaining P384 registration
wins the same SAN set, then use fresh connections to verify the original RSA
certificate/fingerprint and application health. Do not merely flip TLSStore or
assume a Git revert means consumers/certificate cache have settled.

The existing RSA cert-manager object remains on its unchanged issuer/policy and
can renew normally. Use a fresh rollback baseline, not a forever-fixed fingerprint
from November. A legitimate renewal must be distinguished from failed rollback.
No cert-manager controller pause or in-flight-request cancellation is required
for this routine design because its two Certificates write DIFFERENT Secrets.

Retaining the old live Secret supports routine rollback; it is NOT independent
disaster recovery. Existing verified etcd/crash-consistent host backup receipts
and their restore limitations remain recorded. Any new durable private-key export
or recovery rehearsal is separately approval-gated; do not copy secrets into Git,
chat or model-visible output. Do not claim a full host/cluster restore was tested.

### E. Retirement — separate approval

After owner acceptance/observation, explicitly review retirement of old RSA
references/resources and the temporary single-name canary. Until retirement,
retained Certificates can renew automatically and remain a tracked live footprint.
Never delete the old RSA Secret during rollback or clean up certificates broadly.
No timer/automatic deletion is authorized.

## Remaining gates / outcome

Blue/green reduces key-loss/controller-race risk but broadens the required
reference-source preparation. The38-owner mapping, render invariants and live
settlement tests must be completed BEFORE requesting issuance/cutover approval.
This review is complete; execution remains NOT READY. The old in-place policy
must not be promoted accidentally. Fedora45 stable-only deferral and final
housekeeping-last ordering unchanged.

Primary source checked this session:
https://raw.githubusercontent.com/traefik/traefik/v3.7.16/pkg/tls/certificate_store.go
