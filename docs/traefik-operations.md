# Traefik edge operations

Scope: gandazgul only. Keep rafag on its existing branch during this migration.
Use the [host checklist](traefik-host-checklist.md) for live checks. Do not run
`install-flux.sh` or regenerate sealed secrets on the existing cluster for this
change.

## S0 evidence — 2026-12-12, LAN

- `kubectl --context home -n kube-system get gitrepository k8s-infrastructure`
  identified source branch `main` and artifact
  `main@sha1:325878cd7afde4e70d93c8431e950fdaa78d3bbe`. The `gandazgul` and
  `kube-system` Kustomizations confirmed the identity of context `home` and
  applied that artifact. They were Ready at generations 8 and 1, respectively.
  `default/flower-shop` was also Ready at generation 1 on the same revision.
- HelmRelease `kube-system/ingress-nginx` was Ready (`UpgradeSucceeded`) at
  observed generation 2, chart `4.12.0`. Service `ingress-nginx-controller`
  was `NodePort` with `externalTrafficPolicy: Local` and external IP
  `10.1.1.2`. TCP Service ports 80 and 443 targeted the named ports `http`
  and `https`, with assigned NodePorts 7209 and 15056, respectively.
- The Service selectors were `app.kubernetes.io/component=controller`,
  `app.kubernetes.io/instance=ingress-nginx`, and
  `app.kubernetes.io/name=ingress-nginx`. EndpointSlice
  `ingress-nginx-controller-fj9jl` pointed TCP 80/443 to `10.244.0.190`, pod
  `ingress-nginx-controller-57d9fdd5d5-57lzx`, ready and serving on
  `k8s-control-plane`. The pod matched the selectors.
- The all-namespace Service query checked 82 Services. No exposed port on a
  Service with an external IP and no assigned NodePort matched 18080 or 18443.
  Keep this pair. Recheck it before and after Traefik allocates its NodePorts.
- `openssl x509 -noout -sha256 -fingerprint` returned the same SHA-256
  fingerprint for the public leaf in `kube-system/internal-ingress-cert` and the
  leaf served by `10.1.1.2:443` with SNI `flowers.dumbhome.uk`:
  `A2:0B:86:78:FD:E6:95:24:EA:19:4B:56:50:E4:ED:A8:14:F2:9F:60:7D:73:38:B6:16:4C:02:60:73:6B:88:C5`.
- The `gateways.gateway.networking.k8s.io` and `middlewares.traefik.io` CRDs
  were both absent. Forecastle was running `stakater/forecastle:v2.0.2`.

## S1: install Traefik on side ports

Before publishing, verify that `home` still points to gandazgul and repeat the
side-port conflict check. Have the current Flower Shop credentials and an
off-LAN test client available. For the off-LAN dashboard check, the public edge
must forward TCP 18443 to the Traefik Service and preserve the source address.
An unreachable port does not prove the allowlist works. Do not add public DNS
for the dashboard. Keep the existing primary port forwards unchanged at S1.

### Apply the setup declarations and verify the source

Publish only deployment commit 1 on a branch not yet selected by the running
cluster. Set `S1_BRANCH` to that branch and `S1_SHA` to the full reviewed commit
SHA. Run these blocks in Bash. Stop if any command fails. Start from the repository
root, on a checkout of the published commit for the local build commands.

```bash
set -eo pipefail
: "${S1_BRANCH:?Set the published S1 branch}" "${S1_SHA:?Set the reviewed S1 SHA}"
k=(kubectl --context home --request-timeout=10m)
f=(flux --context home --timeout=10m)
ks=(-n kube-system)

"${k[@]}" "${ks[@]}" get kustomization gandazgul kube-system
LIVE_REVISION=$("${k[@]}" "${ks[@]}" get gitrepository k8s-infrastructure -o json |
  jq -er '.status.artifact.revision | select(test("@sha1:[0-9a-f]{40}$"))')
[ "$(git ls-remote --exit-code origin "refs/heads/${S1_BRANCH}" | cut -f1)" = "${S1_SHA}" ]
[ "$(git rev-parse HEAD)" = "${S1_SHA}" ]
# Do not roll back unrelated changes already deployed by the current source.
git merge-base --is-ancestor "${LIVE_REVISION##*@sha1:}" "${S1_SHA}"

# Install the setup declarations before selecting the branch. Flux does not
# reconcile infrastructure/setup/ from Git. Until the source moves, the new
# dependency cannot find its directory on the S0 revision.
git show "${S1_SHA}:infrastructure/setup/GatewayApi.yaml" | "${k[@]}" apply -f -
git show "${S1_SHA}:infrastructure/setup/KubeSystem.yaml" | "${k[@]}" apply -f -
"${k[@]}" "${ks[@]}" patch gitrepository k8s-infrastructure --type=merge \
  -p "$(jq -cn --arg branch "${S1_BRANCH}" '{spec:{ref:{branch:$branch}}}')"
"${f[@]}" "${ks[@]}" reconcile source git k8s-infrastructure
REVISION="${S1_BRANCH}@sha1:${S1_SHA}"
"${k[@]}" "${ks[@]}" get gitrepository k8s-infrastructure -o json |
  jq -e --arg rev "${REVISION}" '.status.artifact.revision == $rev'
```

Do not use `change-branch.sh` here. It can push an unpublished branch and
immediately reconciles `kube-system` and `gandazgul`. The setup declarations
must be in place before the source selects S1.

### Wait for both CRD owners and the routes

```bash
"${f[@]}" "${ks[@]}" reconcile kustomization gateway-api-crds
kustomize build infrastructure/gateway-api |
  yq 'select(.kind == "CustomResourceDefinition")' |
  "${k[@]}" wait --for=condition=Established --timeout=2m -f -
"${f[@]}" "${ks[@]}" reconcile kustomization kube-system
"${f[@]}" "${ks[@]}" reconcile kustomization gandazgul
"${k[@]}" "${ks[@]}" get kustomization gateway-api-crds kube-system gandazgul -o json |
  jq -e --arg rev "${REVISION}" '.items | length == 3 and all(.[];
    .metadata.generation == .status.observedGeneration and
    .status.lastAppliedRevision == $rev and
    any(.status.conditions[]; .type == "Ready" and .status == "True"))'
"${k[@]}" wait --for=condition=Established --timeout=2m \
  crd/middlewares.traefik.io crd/tlsstores.traefik.io
"${f[@]}" "${ks[@]}" reconcile helmrelease coredns-lan
"${k[@]}" "${ks[@]}" get helmrelease ingress-nginx traefik coredns-lan -o json |
  jq -e '.items | length == 3 and all(.[];
    .metadata.generation == .status.observedGeneration and
    any(.status.conditions[]; .type == "Ready" and .status == "True"))'
"${k[@]}" "${ks[@]}" wait --for=condition=Accepted --timeout=2m gateway/traefik
"${k[@]}" "${ks[@]}" wait --for=condition=Programmed --timeout=2m gateway/traefik
"${k[@]}" "${ks[@]}" get gateway traefik -o json |
  jq -e '.metadata.generation as $gen | .status.conditions as $conditions |
    all("Accepted", "Programmed"; . as $type |
      any($conditions[]; .type == $type and .status == "True" and .observedGeneration == $gen))'
```

After the CRDs exist, server-dry-run the non-secret Helm render. Use the live
Traefik release values for the installed stage, not the defaults. Retain only
redacted summaries. The chart creates its CRDs before its Gateway, HTTPRoute,
TLSStore, and Middleware. These objects must not be separate resources in the
parent `kube-system` inventory.

```bash
umask 077
scratch=$(mktemp -d)
"${k[@]}" "${ks[@]}" get helmrelease traefik -o json | jq '.spec.values' > "${scratch}/values.yaml"
helm template traefik traefik --repo https://traefik.github.io/charts \
  --version 43.2.0 --namespace kube-system -f "${scratch}/values.yaml" > "${scratch}/rendered.yaml"
yq 'select(.kind != null and .kind != "Secret")' "${scratch}/rendered.yaml" |
  "${k[@]}" apply --server-side --dry-run=server -f -
"${k[@]}" "${ks[@]}" get httproute traefik-dashboard -o json |
  jq -e '.metadata.generation as $gen | any(.status.parents[];
    .parentRef.name == "traefik" and (.parentRef.namespace // "kube-system") == "kube-system" and
    .parentRef.sectionName == "websecure" and
    any(.conditions[]; .type == "Accepted" and .status == "True" and .observedGeneration == $gen) and
    any(.conditions[]; .type == "ResolvedRefs" and .status == "True" and .observedGeneration == $gen))'
```

Restart Forecastle after installing the APIs; chart 2.1.1 needs no upgrade.

```bash
"${k[@]}" -n default rollout restart deployment/forecastle
"${k[@]}" -n default rollout status deployment/forecastle --timeout=5m
```

### Gate before S2

- Inspect both edge Services (`ingress-nginx-controller`, `traefik`) in
  `kube-system` and their EndpointSlices using the selector
  `kubernetes.io/service-name=<service>`. Match each endpoint to a ready pod
  selected by the Service, on the control-plane node. Confirm nginx still owns
  80/443 and Traefik owns 18080/18443. Recheck assigned NodePorts for conflicts
  with either side port.
- Check the served leaf fingerprint, the permanent HTTP redirect from 18080 to
  18443, all [baseline hosts](traefik-host-checklist.md), and Forecastle's
  `/api/apps` inventory. For Flower Shop, verify the LAN bypass and off-LAN
  challenge on nginx. On the Traefik side port, verify app reachability from
  the LAN with valid credentials; do not expect nginx access-rule parity.
- Check A, AAAA, and HTTPS DNS answers for flowers, bears, and ingress. With
  original hostname and SNI, the dashboard `/dashboard/` and `/api/version`
  must succeed on the LAN. They must return 403 from off-LAN via the public
  edge, including when a request claims a LAN address in `X-Forwarded-For`.
  Confirm Traefik has no separate administration Service port.
- Record the date, revision, generations, ready conditions, Service ownership,
  and pass/fail results. Stop on a failed gate. Leave nginx on primary ports;
  do not publish S2 until S1 passes and the owner approves the maintenance cutover.

### S1 pre-deployment evidence — 2026-12-12

- **Pass:** Kustomize and Flux built the pinned standard bundle: 10 Gateway API
  CRDs and two admission policy resources. The server accepted all 12 with
  `--server-side --dry-run=server`. No CRDs were installed by these checks.
- **Pass:** Helm chart 43.2.0 rendered `docker.io/traefik:v3.8.1`, side Service
  ports 18080/18443, pod targets 8000/8443, and a permanent redirect to 18443.
  The render contained `--providers.kubernetesingressnginx.proxyBodySize=0`,
  the Gateway provider namespace restriction, one HTTPS Gateway listener, and
  the dashboard route with its LAN allowlist. It contained no IngressClass,
  dashboard IngressRoute, separate admin Service port, or metrics scraper.
- **Pass:** Both cluster app trees built with `--load-restrictor
  LoadRestrictionsNone` for their shared app paths. All 27 generic overlays,
  the recursive Flux builds, and strict gandazgul substitutions passed. Flower
  Shop's rendered Ingress and `auth` Secret key were unchanged. The CoreDNS
  chart rendered all three LAN overrides in the same `hosts` block.
- **Pass:** The setup declarations, Traefik HelmRelease, and 30 chart objects
  of types already served by Kubernetes passed server dry-run. Dry-run of the
  custom objects requires the CRDs to be installed first. The pre-commit hook
  checked 11 deliberately staged files in a temporary index.
- Before deployment, `home` advanced to
  `main@sha1:9556350bd25709974b708dddf2da5d4d3ff6a7c6`. Both root
  Kustomizations applied it and were Ready. The change updated two backup
  jobs; the 35 Ingress names and hosts still matched the S0 checklist. The
  S1 publish must preserve that change. No S1 resources were applied.
