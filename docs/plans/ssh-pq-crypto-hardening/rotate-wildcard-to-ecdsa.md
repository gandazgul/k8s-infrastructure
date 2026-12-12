# Rotate Wildcard to ECDSA

## Context

The shared `internal-ingress-cert` Certificate relies on an implicit RSA private key and requests `key encipherment`. The Cloudflare DNS-01 issuer creates the certificate in `kube-system`; Reflector copies the Secret to `default` and `monitoring`; ingress-nginx serves it. Both `gandazgul` and `rafag` consume the shared manifests with their own domain and credentials. See the [Epic](../ssh-pq-crypto-hardening.md).

## Objective

Replace the wildcard's RSA leaf key with ECDSA P-384 while keeping the same Secret name, ingress consumers, and DNS-01 issuer. Prove the combined controller and certificate revision on `gandazgul` before the merge releases it to `rafag`. Verify the full certificate path again on `rafag` after reconciliation.

## Approach

Rotate in place. Keep the issuer reference, apex and wildcard SANs, Secret name, and reflection annotations. First use the reviewed combined revision on the `gandazgul` canary. Merge only after both the upgrade-only evidence and the combined certificate checks pass and the `rafag` operator is ready to observe the result. The merge can make both TLS changes eligible in the same `rafag` reconciliation window; separate Child Plans do not create two production release points.

## Expected Change Surface

The boundaries this change is expected to touch. This list is guidance, not an allowlist: verify the real footprint during implementation and change whatever the Implementation Steps need, including files not named here. Stop and report only when discovery changes approved intent — the change reaches another subsystem, public behavior or architecture shifts, migration or compatibility risk grows, or the Verification Plan no longer proves the objective.

- `infrastructure/cert-manager/Certificate.yaml` — private-key spec and key usages.

## Reuse Opportunities

- Reuse the existing `letsencrypt-prod-cloudflare` issuer, `internal-ingress-cert` Secret, Reflector annotations, and ingress references.
- Reuse the canary revision and `rafag` preflight from Upgrade Cert-Manager. Use the existing Flux branch-switch workflow on `gandazgul` and verify it returns to the released revision on `main`.

## Implementation Steps

- `infrastructure/cert-manager/Certificate.yaml` specifies `algorithm: ECDSA`, `size: 384`, and `rotationPolicy: Always`, retains `digital signature`, and removes `key encipherment`. The Secret identity, SANs, issuer, and reflection configuration stay unchanged.
- On `gandazgul`, the combined revision issues and serves the new certificate before release. The release checkpoint records the upgrade-only and combined results, the `rafag` preflight, and who checks `rafag` after merge. `gandazgul` returns to `main` once it contains the verified TLS changes.
- On `rafag`, Flux reads the released manifests from `main`, cert-manager uses `rafag`'s own domain and issuer credentials, and the operator verifies issuance, reflection, and serving. A failed check has a named follow-up and a recovery procedure that preserves CRDs and does not delete the current Secret to force issuance. `renepor` is not a rollout target and is not an acceptance check.

## Verification Plan

- Run `yamllint infrastructure/cert-manager/Certificate.yaml`, validate the cert-manager manifests with the repo's Kustomize build or client dry-run against the target CRD schema, and run the Epic check `node scripts/pre-commit.js --all`.
- On `gandazgul` before merge and on `rafag` after the released revision applies, confirm the running chart is 1.21.x and `kubectl get certificate -A` reports `internal-ingress-cert` Ready. Confirm the current issuance used the Cloudflare DNS-01 issuer, not just that an older certificate is still Ready.
- On each cluster, inspect only derived metadata from `tls.key` to confirm EC P-384 and a match to the leaf; never print or retain private-key material. Compare the new certificate fingerprint across `kube-system`, `default`, and `monitoring`. Use `openssl s_client -connect <host>:443 -servername <host>` against the cluster's applicable ingress hostnames to verify the served leaf is the new P-384 certificate, the expected SANs match, and the Let's Encrypt ECDSA chain is trusted. Verify HTTPS continuity for the wildcard's consumers.

## Edge Cases & Considerations

- If reflection lags or ingress serves the old certificate, inspect source, reflected, and served fingerprints before requesting reissuance. Avoid repeated issuance and rate limits.
- If `rafag` is not on `main` or its preflight fails, resolve the release path with its operator before declaring the rollout complete. Do not assume source or DNS readiness from the repository alone.
- PQ TLS, ingress replacement, Cockpit TLS, kubeadm PKI, and `renepor` removal are out of scope.
