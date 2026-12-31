# Traefik edge operations

Stages S0–S3 and S4 staging apply to gandazgul. Keep rafag on its existing
revision until the [final-tree handoff](#rafag-final-tree-handoff). Use the
[host checklist](traefik-host-checklist.md) for live checks. Do not run
`install-flux.sh` or regenerate sealed secrets on either existing cluster for
this change.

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
# Dry-run only: Helm owns the live fields. Bypass ownership conflicts to
# check admission without persisting a write or changing field ownership.
yq 'select(.kind != null and .kind != "Secret")' "${scratch}/rendered.yaml" |
  "${k[@]}" apply --server-side --force-conflicts --dry-run=server -f -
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

### Manual S1 checks

Run the credential check from a LAN terminal. Enter the existing Flower Shop
username and then the password at curl's prompt. Do not put the password in
an argument or paste it into chat. Expect HTTP 200 and the Flower Shop title.

```bash
printf 'Flower Shop username: '
IFS= read -r FLOWER_USER
curl --noproxy '*' -sS --max-time 15 --user "${FLOWER_USER}" \
  --connect-to flowers.dumbhome.uk:443:10.1.1.2:18443 \
  --write-out '\nHTTP %{http_code}\n' https://flowers.dumbhome.uk/ |
  grep -ioE '<title>[^<]*Flower Shop[^<]*</title>|^HTTP [0-9]{3}$'
unset FLOWER_USER
```

For the external checks, use a terminal on a different network (for example,
a laptop tethered to a phone). Disconnect from the home LAN and VPN. Set
`EDGE_IP` to the router's public IPv4 address, not a Cloudflare IP. The router
must forward public TCP 18443 to `10.1.1.2:18443` and preserve the client
source address. Keep the existing 443 forward unchanged. Do not add dashboard
DNS or relax its allowlist. All four dashboard checks must return 403.

```bash
EDGE_IP='REPLACE_WITH_PUBLIC_IPV4'
for path in /dashboard/ /api/version; do
  for mode in direct forged; do
    headers=()
    if [ "${mode}" = forged ]; then
      headers=(-H 'X-Forwarded-For: 10.1.1.99')
    fi
    printf '%s %s: ' "${path}" "${mode}"
    curl --noproxy '*' -sS --max-time 15 \
      --connect-to "ingress.dumbhome.uk:443:${EDGE_IP}:18443" \
      "${headers[@]}" -o /dev/null -w '%{http_code}\n' \
      "https://ingress.dumbhome.uk${path}"
  done
done

# No credentials: expect 401 and a WWW-Authenticate: Basic header from nginx.
curl --noproxy '*' -sS --max-time 15 \
  --connect-to "flowers.dumbhome.uk:443:${EDGE_IP}:443" \
  -D - -o /dev/null https://flowers.dumbhome.uk/ |
  grep -iE '^HTTP/|^WWW-Authenticate: Basic'
```

A timeout, DNS or TLS error does not pass. Record only the statuses, title or
challenge, and the network used. Do not record credentials or cookies.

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
  S1 publish must preserve that change. No S1 resources were applied during
  pre-deployment verification.

### S1 live evidence — 2026-12-12

**S1 gate passed after the Z-Wave JS UI repair and owner checks below.** nginx
remains on 80/443 until the owner approves the S2 maintenance window.

- Applied both setup declarations from commit
  `a009577ea12d5cc59d83dd375689b8e3e4d305e6` before selecting branch
  `worktree/migrate-ingress-nginx-to-traefik-gateway-api-tra-99718de3`.
  The commit includes the previous live `main` revision `c00733b`.
- Flux applied the S1 revision. Observed and desired generations matched:
  `gateway-api-crds` 1, `kube-system` 2, `gandazgul` 8, and
  `default/flower-shop` 2. All four were `Ready=True`. The 10 Gateway API
  CRDs were Established before the kube-system reconcile gate passed.
  The kube-system inventory contains the Traefik HelmRelease and
  HelmRepository, not the chart-owned Gateway or routing resources.
- HelmReleases were current and Ready: `ingress-nginx` generation 2
  (4.12.0), `traefik` generation 1 (43.2.0) and `coredns-lan` generation 9
  (1.47.1). Traefik Middleware and TLSStore CRDs were Established. Gateway
  `traefik` was `Accepted=True` and `Programmed=True` at generation 1. Its
  `websecure` listener had one attached route. The dashboard HTTPRoute was
  `Accepted=True` and `ResolvedRefs=True` for this listener at generation 1.
- Admission passed for all 37 non-secret chart objects from the deployed
  HelmRelease values. The first dry-run reported field conflicts with
  `helm-controller`; the repeat used `--force-conflicts` with
  `--dry-run=server`. It did not change live objects or their ownership.
- Both Services retain `externalTrafficPolicy: Local` and external IP
  `10.1.1.2`. The nginx Service and its EndpointSlice still match S0. The
  Traefik Service selects `app.kubernetes.io/name=traefik` and
  `app.kubernetes.io/instance=traefik-kube-system`. EndpointSlice
  `traefik-vjgfc` matched ready pod `traefik-6b749c4946-vr2nx` on
  `k8s-control-plane`. Its ports 18080/18443 target 8000/8443; its assigned
  NodePorts are 3821/13695. No other Service owns these exposed ports at
  `10.1.1.2`, and no NodePort conflicts with 18080/18443.
- The primary and side HTTPS ports both served the S0 leaf fingerprint. All
  35 side-port HTTP probes returned 301 to the original host on 18443.
  The [initial host checks](traefik-host-checklist.md#s1-gandazgul-2026-12-12-lan)
  found one compatibility failure, now repaired, and the Flower Shop credential
  exception.
- Forecastle restarted successfully after API installation at
  `stakater/forecastle:v2.0.2`. Its API returned the same 34 S0 entries on
  both edges. LAN DNS returned the expected A and empty AAAA/HTTPS answers
  for flowers, bears, and ingress. LAN dashboard and API returned 200 with
  the Traefik Proxy title and version 3.8.1. The Traefik Service has only the
  two edge ports. A temporary route outside `kube-system` could not resolve
  `api@internal` (`RefNotPermitted`, HTTP 404). The test route and namespace
  were deleted.
#### S1 Z-Wave JS UI repair

- Deployed `82c8464d55e6101241b57416e75e16d1c21b1522` on the same branch.
  The patch changes only the chart's Ingress backend from 8091 to 80. The
  Helm render and live comparison confirmed that the Service and Deployment
  did not change. The new Ingress passed a server dry-run. The staged hook
  passed for the repair file.
- `gateway-api-crds`, `kube-system`, and `gandazgul` applied the repair
  revision and were Ready at the same generations. The `zwavejs` HelmRelease
  was Ready at generation 2; its live Ingress referenced Service port 80.
- The site returned HTTP 200 with title `Z-Wave JS UI` through both controllers.
  The repeat [host checks](traefik-host-checklist.md#s1-repair-gandazgul-2026-12-12-lan)
  matched all 34 hosts other than Flower Shop and all 35 entrypoint redirects.
  Both Services kept their ready, correctly selected pods and ports. Both edges
  still served the S0 certificate and the same 34 Forecastle entries. The LAN
  dashboard and API remained available.

#### Owner-reported S1 checks

On 2026-12-12 the owner confirmed that all [manual S1 checks](#manual-s1-checks)
matched their expected results on the repaired S1 revision:

- From the LAN on Traefik port 18443, valid Flower Shop credentials returned
  HTTP 200 and the Flower Shop title. The separate unauthenticated LAN check
  on nginx port 443 still returned 200.
- From outside the LAN via the public edge, the dashboard and API returned 403
  with and without a forged LAN `X-Forwarded-For` address (four requests).
- From outside the LAN on nginx port 443, Flower Shop returned 401 with a Basic
  challenge when the request had no credentials.

The live branch and Service recheck still showed the repaired S1 revision,
nginx on 80/443, and Traefik on 18080/18443. No S2 resources were published.

## S2: move Traefik to the primary ports

Start only after the live S1 gate and explicit maintenance approval. Use the
same `home` context and deployment branch as S1. Verify no other operator or
automation will change the branch, Flux suspension fields, or edge Services.
Have the LAN and off-LAN clients, Flower Shop credentials, and application test
data ready for S2, rollback, and the second S2. Do not change either port
forward during the sequence. During rollback, test the dashboard on 18443 again.

Expect an interruption when neither controller owns 80/443. Both Services can
briefly use 18080/18443. Do not probe those ports for acceptance until the
Services have separate ports again. Flower Shop can remain unavailable until
its Flux Kustomization applies the correct route for the stage.

### Set up the maintenance gates

Run the blocks in the same Bash shell. Record the redacted output and its UTC
time at every gate. Keep a copy of these commands outside the checkout: the
rollback commit restores the S1 documentation as well as the manifests.

```bash
set -eo pipefail
: "${S1_BRANCH:?Set the deployed S1 branch}"
S1_SHA=82c8464d55e6101241b57416e75e16d1c21b1522
k=(kubectl --context home --request-timeout=20s)
f=(flux --context home --timeout=10m)
ks=(-n kube-system)
[ "$(git branch --show-current)" = "${S1_BRANCH}" ]
"${k[@]}" "${ks[@]}" get ks gandazgul -o json |
  jq -e '.spec.path == "./clusters/gandazgul/"'

source_is() {
  "${k[@]}" "${ks[@]}" get gitrepository k8s-infrastructure -o json |
    jq -e --arg b "${S1_BRANCH}" --arg sha "$1" '
      select(.spec.ref == {branch:$b} and .metadata.generation == .status.observedGeneration and
        any(.status.conditions[]; .type == "Ready" and .status == "True") and
        .status.artifact.revision == ($b + "@sha1:" + $sha)) |
      {generation:.metadata.generation,revision:.status.artifact.revision}'
}

ready_at() {
  "${k[@]}" -n "$1" get "$2" "$3" -o json |
    jq -e --arg rev "${4:-}" '
      .metadata.generation as $gen |
      select(.spec.suspend != true and $gen == .status.observedGeneration and
        any(.status.conditions[]; .type == "Ready" and .status == "True" and .observedGeneration == $gen) and
        ($rev == "" or .status.lastAppliedRevision == $rev)) |
      {name:.metadata.name,generation:.metadata.generation,observed:.status.observedGeneration,
       revision:(.status.lastAppliedRevision // .status.lastAttemptedRevision),ready:true}'
}

edge_service() {
  local service=$1 http=$2 https=$3 selector uids target_ports
  if [ "${service}" = traefik ]; then
    target_ports='[["web",8000],["websecure",8443]]'
  else
    target_ports='[["http",80],["https",443]]'
  fi
  selector=$("${k[@]}" "${ks[@]}" get svc "${service}" -o json |
    jq -er --argjson http "${http}" --argjson https "${https}" --argjson targets "${target_ports}" '
      select(.spec.type == "NodePort" and .spec.externalIPs == ["10.1.1.2"] and
        .spec.externalTrafficPolicy == "Local" and
        ([.spec.ports[].port] | sort) == [$http,$https] and
        ([.spec.ports[].targetPort] | sort) == ($targets | map(.[0]) | sort) and
        .spec.selector["app.kubernetes.io/name"] == (if .metadata.name == "traefik" then "traefik" else "ingress-nginx" end)) |
      .spec.selector | to_entries | map(.key+"="+.value) | join(",")')
  uids=$("${k[@]}" "${ks[@]}" get pods -l "${selector}" -o json |
    jq -c '[.items[] | select(.spec.nodeName == "k8s-control-plane" and
      any(.status.conditions[]; .type == "Ready" and .status == "True")) | .metadata.uid]')
  "${k[@]}" "${ks[@]}" get endpointslice -l "kubernetes.io/service-name=${service}" -o json |
    jq -e --argjson uids "${uids}" --argjson targets "${target_ports}" '
      [.items[] | select(any(.endpoints[]; .conditions.ready)) |
       select(([.ports[] | [.name,.port]] | sort) == $targets) | .endpoints[] | select(.conditions.ready)] |
      select(length > 0 and all(.[]; .conditions.serving and .targetRef.kind == "Pod" and
        .nodeName == "k8s-control-plane" and (.targetRef.uid as $uid | $uids | index($uid) != null))) |
      map(.targetRef.name)'
  "${k[@]}" "${ks[@]}" get svc "${service}" -o json |
    jq '{name:.metadata.name,selector:.spec.selector,ports:.spec.ports}'
}

primary_ports_free() {
  "${k[@]}" get svc -A -o json | jq -e '
    [.items[] | select((.spec.externalIPs // []) | index("10.1.1.2")) |
     .spec.ports[] | select(.port == 80 or .port == 443)] | select(length == 0)'
}

edge_owners() {
  "${k[@]}" get svc -A -o json | jq -ec --arg primary "$1" --arg side "$2" '
    [.items[] as $svc | $svc.spec.ports[] |
     select(.nodePort == 18080 or .nodePort == 18443 or
       ((($svc.spec.externalIPs // []) | index("10.1.1.2")) != null and
        (.port == 80 or .port == 443 or .port == 18080 or .port == 18443))) |
     [$svc.metadata.namespace,$svc.metadata.name,.port]] | sort |
    select(. == ([["kube-system",$primary,80],["kube-system",$primary,443],
                  ["kube-system",$side,18080],["kube-system",$side,18443]] | sort))'
}

wait_skip() {
  local controller=$1 ns=$2 name=$3 found deadline=$((SECONDS+600))
  while (( SECONDS < deadline )); do
    found=$("${k[@]}" -n flux-system logs "deployment/${controller}" --since-time="${SINCE}" |
      jq -Rrc --arg ns "${ns}" --arg name "${name}" '
        fromjson? | select(.namespace == $ns and .name == $name and
          (.msg | ascii_downcase) == "reconciliation is suspended for this object") |
        {ts,namespace,name,reconcileID}') || return 1
    if [ -n "${found}" ]; then printf '%s\n' "${found}"; return 0; fi
    sleep 3
  done
  printf 'No suspension acknowledgement for %s/%s\n' "${ns}" "${name}" >&2
  return 1
}

suspend_stage() {
  SINCE=$(date -u +%FT%TZ)
  "${f[@]}" "${ks[@]}" suspend helmrelease ingress-nginx traefik
  "${f[@]}" -n default suspend kustomization flower-shop
  # These requests wake a controller even if the resource was already suspended.
  "${k[@]}" "${ks[@]}" annotate --overwrite hr ingress-nginx traefik "reconcile.fluxcd.io/requestedAt=${SINCE}"
  "${k[@]}" -n default annotate --overwrite ks flower-shop "reconcile.fluxcd.io/requestedAt=${SINCE}"
  wait_skip helm-controller kube-system ingress-nginx
  wait_skip helm-controller kube-system traefik
  wait_skip kustomize-controller default flower-shop
  "${k[@]}" "${ks[@]}" get hr ingress-nginx traefik -o json |
    jq -e '.items | select(length == 2 and all(.[]; .spec.suspend == true)) |
      map({name:.metadata.name,generation:.metadata.generation,observed:.status.observedGeneration,suspend:.spec.suspend})'
  "${k[@]}" -n default get ks flower-shop -o json |
    jq -e 'select(.spec.suspend == true) |
      {name:.metadata.name,generation:.metadata.generation,observed:.status.observedGeneration,revision:.status.lastAppliedRevision,suspend:.spec.suspend}'
}
```

Flux processes each resource key serially. A new log entry for that key saying
it skipped the reconciliation establishes that any prior reconciliation has
returned. `spec.suspend: true` by itself does not establish this. Do not wait
for `observedGeneration` to include the suspension patch: the controllers skip
it. If a log or command cannot prove a gate, stop; do not publish or resume the
next resource.

### Publish one stage and check the suspended specs

```bash
publish_stage() {
  local prior=$1 next=$2 remote
  source_is "${prior}"
  remote=$(git ls-remote --exit-code origin "refs/heads/${S1_BRANCH}" | cut -f1)
  [ "${remote}" = "${prior}" ]
  [ "$(git rev-parse HEAD)" = "${next}" ]
  [ "$(git rev-parse HEAD^)" = "${prior}" ]
  git push origin "HEAD:refs/heads/${S1_BRANCH}"
  "${f[@]}" "${ks[@]}" reconcile source git k8s-infrastructure
  source_is "${next}"
  TARGET_REVISION="${S1_BRANCH}@sha1:${next}"
  "${f[@]}" "${ks[@]}" reconcile kustomization gateway-api-crds
  ready_at kube-system ks gateway-api-crds "${TARGET_REVISION}"
  # Queue the parent. Do not block on its Traefik health check yet.
  "${k[@]}" "${ks[@]}" annotate --overwrite ks kube-system "reconcile.fluxcd.io/requestedAt=$(date -u +%FT%TZ)"
}

staged_specs() {
  local th=$1 ts=$2 nh=$3 ns=$4 deadline=$((SECONDS+600)) state gate
  while (( SECONDS < deadline )); do
    state=$("${k[@]}" "${ks[@]}" get ks kube-system -o json) || return 1
    gate=$("${k[@]}" "${ks[@]}" get hr traefik ingress-nginx -o json) || return 1
    if jq -e --arg rev "${TARGET_REVISION}" '.status.lastAttemptedRevision == $rev' <<< "${state}" >/dev/null &&
      jq -e --argjson th "${th}" --argjson ts "${ts}" --argjson nh "${nh}" --argjson ns "${ns}" '
        .items | length == 2 and all(.[]; .spec.suspend == true) and
        any(.[]; .metadata.name == "traefik" and .spec.values.ports.web.exposedPort == $th and
          .spec.values.ports.websecure.exposedPort == $ts) and
        any(.[]; .metadata.name == "ingress-nginx" and
          (if $nh == 80 then (.spec.values.controller.service.ports == null and
            .spec.values.defaultBackend.enabled == true and .spec.values.controller.config["custom-http-errors"] != null)
           else (.spec.values.controller.service.ports == {http:$nh,https:$ns} and
            (.spec.values.defaultBackend.enabled // false) == false and .spec.values.controller.config["custom-http-errors"] == null) end))' \
        <<< "${gate}" >/dev/null; then
      jq '{generation:.metadata.generation,observed:.status.observedGeneration,attempted:.status.lastAttemptedRevision,applied:.status.lastAppliedRevision}' <<< "${state}"
      jq '.items[] | {name:.metadata.name,generation:.metadata.generation,observed:.status.observedGeneration,
        suspend:.spec.suspend,ports:(.spec.values.ports // .spec.values.controller.service.ports),
        defaultBackend:.spec.values.defaultBackend.enabled}' <<< "${gate}"
      "${k[@]}" -n default get ks flower-shop -o json |
        jq -e 'select(.spec.suspend == true) |
          {generation:.metadata.generation,observed:.status.observedGeneration,applied:.status.lastAppliedRevision,suspend:.spec.suspend}'
      return
    fi
    sleep 3
  done
  printf 'The expected suspended specs were not observed for %s\n' "${TARGET_REVISION}" >&2
  return 1
}

resume_flower_shop() {
  "${f[@]}" "${ks[@]}" reconcile kustomization kube-system
  ready_at kube-system ks kube-system "${TARGET_REVISION}"
  "${f[@]}" "${ks[@]}" reconcile kustomization gandazgul
  ready_at kube-system ks gandazgul "${TARGET_REVISION}"
  "${f[@]}" -n default resume kustomization flower-shop
  ready_at default ks flower-shop "${TARGET_REVISION}"
}
```

### First S2 cutover

Review and commit the complete S2 changes locally as one deployment commit if
not already committed. Use `git diff "${S1_SHA}" HEAD` to review it. Do not push
it before `suspend_stage` has passed. Evidence-only changes can follow final
testing. At the first cutover, nginx must move first.

```bash
cutover_s2() {
  local prior=$1 next=$2 old_ingress
  source_is "${prior}"
  edge_owners ingress-nginx-controller traefik
  suspend_stage
  publish_stage "${prior}" "${next}"
  staged_specs 80 443 18080 18443
  edge_owners ingress-nginx-controller traefik

  "${f[@]}" "${ks[@]}" resume helmrelease ingress-nginx
  ready_at kube-system hr ingress-nginx
  edge_service ingress-nginx-controller 18080 18443
  edge_service traefik 18080 18443
  primary_ports_free
  "${f[@]}" "${ks[@]}" resume helmrelease traefik
  ready_at kube-system hr traefik
  edge_service traefik 80 443
  edge_owners traefik ingress-nginx-controller

  resume_flower_shop
  old_ingress=$("${k[@]}" -n default get ingress flower-shop --ignore-not-found -o name)
  [ -z "${old_ingress}" ]
  kubectl --context home -n default wait --timeout=2m \
    --for='jsonpath={.status.parents[0].conditions[?(@.type=="ResolvedRefs")].status}=True' httproute/flower-shop
  "${k[@]}" -n default get httproute flower-shop -o json |
    jq -e '.metadata.generation as $g | .status.parents[] |
      select(.controllerName == "traefik.io/gateway-controller" and
        .parentRef.namespace == "kube-system" and .parentRef.name == "traefik" and .parentRef.sectionName == "websecure" and
        (.conditions as $c | all("Accepted", "ResolvedRefs"; . as $t |
          any($c[]; .type == $t and .status == "True" and .observedGeneration == $g)))) |
      {parentRef,conditions:[.conditions[]|{type,status,observedGeneration}]}'
  [ "$("${k[@]}" -n default get secret flower-shop-auth -o go-template='{{range $key, $_ := .data}}{{$key}} {{end}}')" = 'users ' ]
}

S2_SHA=$(git rev-parse HEAD)
ACTIVE_S2_SHA=${S2_SHA}
cutover_s2 "${S1_SHA}" "${ACTIVE_S2_SHA}"
```

Repeat the [host checklist](traefik-host-checklist.md) and check the dashboard
from the LAN and off-LAN on 443. Check the current Gateway and dashboard route
conditions as at S1. Forecastle must still show all 34 entries, with just one
Flower Shop entry and the same URL. Confirm HTTP 301 or 308 redirects to HTTPS
on the external port and the original leaf fingerprint. On Flower Shop check
401 with a Basic challenge for missing and invalid credentials, on and off the
LAN, also with a forged LAN forwarded address. Valid credentials must return
the app. Send a known-valid app request below the cap and an authenticated
request above 131072 bytes; confirm 413 comes from the edge by checking the
controller and upstream evidence for that request. For Flower Shop, use the
non-mutating POST `/healthz`. Compare 1024 and 131073 bytes through the
edge with the same requests through a loopback-only Service port-forward.
The Service returns 200 `OK` for both; Traefik with valid credentials must
return 200 `OK` and 413 respectively. Enter the password at the curl prompt.

```bash
for size in 1024 131073; do
  head -c "${size}" /dev/zero | curl --noproxy '*' --max-time 30 \
    --connect-to flowers.dumbhome.uk:443:10.1.1.2:443 \
    --user flowers --data-binary @- -sS -w '\n%{http_code}\n' \
    https://flowers.dumbhome.uk/healthz
done
```

Use disposable app data for the following checks. Verify a >1 GiB upload, a >60-second upload, Home Assistant live WebSocket
state, Outline collaboration, and BookOrbit Kobo sync through the primary
edge. Confirm application-side completion and remove test data.

### Roll back, verify S1, and return to S2

Use the rollback if an S2 gate fails after publication. Also run it after a
successful first S2 acceptance. Do not force-move the branch or revert the
Z-Wave JS UI repair. If publication failed, first confirm both the remote ref
and live source are still on S1. If they are, do not create a rollback commit;
check the S1 specs are intact and resume Traefik, nginx, then Flower Shop with
the same readiness and port checks. If the remote points to S2 but the source
has not fetched it yet, keep all three resources suspended and reconcile the
source before reverting S2. If the remote or source points elsewhere, stop and
identify that revision before changing the cluster or branch.

```bash
source_is "${ACTIVE_S2_SHA}"
suspend_stage
[ "$(git rev-parse HEAD)" = "${ACTIVE_S2_SHA}" ]
git revert --no-edit "${ACTIVE_S2_SHA}"
ROLLBACK_SHA=$(git rev-parse HEAD)
git diff --exit-code "${S1_SHA}" "${ROLLBACK_SHA}"
publish_stage "${ACTIVE_S2_SHA}" "${ROLLBACK_SHA}"
staged_specs 18080 18443 80 443

# Traefik must release 80/443 before nginx can return to them.
"${f[@]}" "${ks[@]}" resume helmrelease traefik
ready_at kube-system hr traefik
edge_service traefik 18080 18443
edge_service ingress-nginx-controller 18080 18443
primary_ports_free
"${f[@]}" "${ks[@]}" resume helmrelease ingress-nginx
ready_at kube-system hr ingress-nginx
edge_service ingress-nginx-controller 80 443
edge_owners ingress-nginx-controller traefik

resume_flower_shop
"${k[@]}" -n default get ingress flower-shop -o name
old_route=$("${k[@]}" -n default get httproute flower-shop --ignore-not-found -o name)
[ -z "${old_route}" ]
[ "$("${k[@]}" -n default get secret flower-shop-auth -o go-template='{{range $key, $_ := .data}}{{$key}} {{end}}')" = 'auth ' ]
```

Repeat the full S1 gate, including nginx Flower Shop access on and off the LAN,
Traefik side-port Flower Shop with valid credentials, Forecastle, TLS, host
checks, and the dashboard boundary. Record results. Only after S1 passes,
restore the S2 commit's tree and repeat the same cutover gates:

```bash
git revert --no-edit "${ROLLBACK_SHA}"
git diff --exit-code "${S2_SHA}" HEAD
ACTIVE_S2_SHA=$(git rev-parse HEAD)
cutover_s2 "${ROLLBACK_SHA}" "${ACTIVE_S2_SHA}"
```

Repeat all S2 checks. Record source revisions, suspension acknowledgements,
observed generations, Service ownership at each release, and live pass/fail
evidence for the two S2 runs and rollback. Do not use success in the final state
to infer the transition order.

### S2 pre-deployment checks — 2026-12-12

- **Pass:** Traefik 43.2.0 rendered only the Service port and redirect changes
  between stages. Both renders retained the pinned v3.8.1 image, provider
  arguments, zero default body cap, timeouts, TLS, RBAC, and LAN dashboard.
  nginx 4.12.0 retained the controller, IngressClass and admission webhook
  without the custom error backend at S2.
- **Pass:** Both cluster app trees, recursive Flux roots, all 27 generic
  overlays, and strict gandazgul substitutions built. The other 26 generic
  overlay renders were unchanged. Flower Shop retained its Service,
  Deployment and storage configuration. Its S2 render has one HTTPRoute
  and no Ingress, with Basic auth before the request cap. A reverse patch in
  a temporary copy restored the exact S1 Flower Shop render and edge specs.
- **Pass:** On `home`, Traefik's 37 non-secret chart objects passed server
  dry-run with `helm-controller` as the field manager. The nginx Service
  passed with a dry-run of Helm's client-side three-way patch; the other 18
  nginx objects passed admission in dry-run. A generic server-side apply
  of the port changes produced duplicate port names because it did not
  remove ports managed by the live Helm release. Both Flower Shop Middleware
  objects, its HTTPRoute, and the two HelmRelease specs passed server dry-run.
- **Pass:** The runbook's read-only source, readiness, Service selector and
  EndpointSlice checks passed against the running S1 revision. No S2 commit
  was published and no resources were suspended or changed.

### First live S2 cutover — 2026-12-12 UTC

- Published `9335c9c4f42c49795e2024e9310ef108eb3a8858` after Flux
  acknowledged suspension of `ingress-nginx`, `traefik`, and `flower-shop`
  at 21:47:52–53. Both release specs showed the intended new ports while
  suspended at 21:48:46; Service ports were still at S1. The CRD owner
  was Ready at generation 1 on S2. Flower Shop was still suspended on S1.
- At 21:49:31 nginx was Ready at generation 5 with its selected ready pod
  `ingress-nginx-controller-6596bf4dd5-rwvwt` on 18080/18443. No Service
  on `10.1.1.2` owned 80/443. Traefik was still on side ports. At 21:49:53
  Traefik was Ready at generation 4 with its selected ready pod
  `traefik-7c9d58d657-qcttq` on 80/443. Both Services kept their assigned
  NodePorts, target ports, and local traffic policy. nginx retained its
  IngressClass and admission webhook; its custom backend and global error
  settings were absent.
- `kube-system` and `gandazgul` reported S2 Ready at generations 2 and 8.
  After they passed, Flower Shop resumed and was Ready at generation 4 on
  S2 at 21:50:03. Its Ingress was gone; its `users` Secret key and two
  Middleware resources were present. The HTTPRoute was Accepted with
  ResolvedRefs on `kube-system/traefik` listener `websecure`. Traefik's
  API showed the enabled Gateway router and auth then body limit. The
  Deployment, Service and `yasr-volume` PVC UIDs and specs were unchanged.
- On direct origin port 443, all 34 remaining apps matched their S0 status,
  markers and HTTPS redirect paths. All 35 hosts returned HTTP 301 to the
  same host on 443. Both edges returned the S0 leaf fingerprint. Forecastle
  listed the same 34 entries and URLs, including one Flower Shop entry.
  The Gateway and dashboard route were current, the LAN dashboard returned
  its title and its API reported version 3.8.1, and Traefik exposed only
  the two edge ports.
- Four Flower Shop LAN probes (absent/invalid credentials, each with and
  without a forged LAN `X-Forwarded-For`) returned 401 with Basic challenges.
  Direct loopback Service probes to POST `/healthz` returned 200 `OK` with
  both 1024- and 131073-byte bodies; this gives a non-mutating upstream
  comparison for the authenticated edge body-cap test.

The owner confirmed all first S2 manual checks passed: off-LAN dashboard
and API returned 403 and Flower Shop challenged with 401 for absent and
invalid credentials, with and without a forged LAN forwarded address.
Valid credentials opened Flower Shop. POST `/healthz` returned 200 `OK`
with 1024 bytes and 413 with 131073 bytes through Traefik; both sizes
returned 200 directly from the Service. The owner confirmed uploads over
1 GiB and over 60 seconds, Home Assistant live WebSocket updates, Outline
collaboration, and BookOrbit Kobo sync, including app-side completion and
cleanup of disposable test data.

### Live rollback to S1 — 2026-12-12 UTC

- At 22:01:05 Flux acknowledged suspension of the two
  edge releases and Flower Shop. The revert `c09a2a22787b5a2ba3b943029dbc0b1bbb1eac83`
  exactly restored the repaired S1 tree (`git diff --exit-code`). The source
  fetched the revert, the CRD owner was Ready at generation 1 on it, and
  the suspended specs showed S1 ports by 22:01:38. The Services still had
  their S2 ports at that gate.
- At 22:02:18 Traefik was Ready at generation 7 with selected ready pod
  `traefik-6b749c4946-kpsjt` and side ports 18080/18443. No Service owned
  80/443 at `10.1.1.2`. nginx was still on the side ports. At 22:02:49
  nginx was Ready at generation 8 with selected ready pod
  `ingress-nginx-controller-57d9fdd5d5-8wkt6` on 80/443. Assigned NodePorts
  and target ports were unchanged. The nginx custom default backend returned.
- `kube-system` and `gandazgul` were Ready on the revert at generations 2
  and 8. Flower Shop then resumed and was Ready at generation 6 at 22:02:56.
  Its original Ingress and `auth` key returned; the S2 HTTPRoute was gone.
  Flower Shop's Deployment, Service and PVC identities and specs matched the
  pre-cutover snapshots. The Z-Wave JS UI repair stayed in place.
- Direct nginx HTTPS on 443 matched all 35 host statuses and application
  markers, including Flower Shop's unauthenticated LAN 200. Its HTTP checks
  matched 34 S0 308 redirects and Transmission's original 302. On Traefik
  18443, 34 app status/marker checks matched S1 and Flower Shop returned a
  Basic challenge without credentials. All 35 side HTTP redirects returned
  301 to the original host on 18443. Forecastle matched all 34 complete S1
  entries on both edges. Both edge leaf fingerprints still matched
  `internal-ingress-cert` and S0. The Gateway and dashboard route were
  current, the LAN dashboard and API worked on 18443, and the three LAN
  DNS overrides returned their expected records.

The owner confirmed the three rollback checks: valid credentials opened
Flower Shop through Traefik on LAN port 18443; nginx on port 443 returned
401 with a Basic challenge off the LAN without credentials; both dashboard
paths on public port 18443 returned 403 off the LAN, with and without a
forged LAN forwarded address.

### Second live S2 cutover — 2026-12-12 UTC

- Reapply revision `ca4382b352736f0c2478693619c2feaa93c24f16` restored the
  exact first S2 tree (`git diff --exit-code`). Flux acknowledged suspension
  of both edge releases and Flower Shop at 22:06:34–35 before publication.
  At 22:07:03 the source and CRD owner had the reapply revision. Both
  suspended release specs had S2 ports and the live Services still had S1
  ports. Flower Shop remained suspended on the rollback revision.
- At 22:07:44 nginx was Ready at generation 11 and on 18080/18443 with
  selected ready pod `ingress-nginx-controller-6596bf4dd5-9pf8n`. The Service
  check returned `[]` for Services on `10.1.1.2` with ports 80/443. At
  22:08:07 Traefik was Ready at generation 10 and on 80/443 with selected
  ready pod `traefik-7c9d58d657-7k6bt`. Both Services kept their NodePorts
  and target ports. nginx kept the IngressClass and webhook without the
  custom backend or global custom error settings.
- `gateway-api-crds`, `kube-system`, and `gandazgul` were current and Ready
  on the reapply at generations 1, 2, and 8. Flower Shop resumed after
  parent readiness and was Ready at generation 8 at 22:08:14. Its old
  Ingress was absent, the Secret had the `users` key, and the route was
  Accepted with ResolvedRefs on `kube-system/traefik`, listener `websecure`.
  Traefik's API showed the enabled Gateway router with auth before the body
  limit. The Deployment, Service, and PVC still matched the S1 snapshot.
- The [host checks](traefik-host-checklist.md#s2-and-rollback-gandazgul-2026-12-12-lan)
  matched the first S2 results. Both edge fingerprints matched S0 and the
  current public certificate in `internal-ingress-cert`. The Gateway and
  dashboard route were current. The LAN dashboard and API returned the
  expected title and version 3.8.1. Traefik exposed only the two edge ports.
- Four Flower Shop LAN requests with missing or invalid credentials, with
  and without a forged LAN forwarded address, still returned 401 with a
  Basic challenge. Direct Service POST `/healthz` returned 200 `OK` with
  both 1024- and 131073-byte bodies.

The owner confirmed the repeated S2 checks on `ca4382b`. Off the LAN, the
dashboard and API returned 403. Flower Shop returned 401 with a Basic
challenge for missing and invalid credentials. These results held with and
without a forged LAN forwarded address. Valid credentials opened Flower
Shop. Through Traefik, POST `/healthz` returned 200 `OK` for 1024 bytes and
413 for 131073 bytes. The upload over 1 GiB, the upload lasting over 60
seconds, Home Assistant live updates, Outline collaboration, and BookOrbit
Kobo sync all passed. The owner confirmed app-side completion and removal
of disposable test data.

## Standard app route batches on gandazgul

The four batches start from verified S2 `ca4382b`. On context `home`, Flux
source `kube-system/k8s-infrastructure` watches
`worktree/migrate-ingress-nginx-to-traefik-gateway-api-tra-99718de3` on
`origin`. Confirm the live source branch and full artifact revision before
using this procedure. The local worktree and Epic branch are not the source
of the staging deployment. Traefik owns 80/443 at `10.1.1.2`. The
`ingress-nginx-controller` Service stays on 18080/18443. Do not change the
port assignments, force-push, or publish a batch to `main` or `stable/rafag`.

### Verify a batch

1. Before publication, record the last verified source revision and capture
   `kubectl --context home get ingress,httproute -A -o json`. Build both
   cluster app trees and all 27 generic overlays. Expand the affected Flux
   Kustomizations with `--strict-substitute` on gandazgul. Use non-secret
   representative substitutions for offline rafag builds. Render touched
   Helm releases with the effective chart version and post-renderer. Check
   that each route uses a local Service name and numeric Service port. Run a
   server dry-run of the routes on `home`; do not log substituted secrets.
2. Publish one commit to the confirmed staging branch. The commit must remove
   each old Ingress source and add its replacement route together. Reconcile
   the Git source, then the owners below. Confirm the source artifact and
   each affected Kustomization's `lastAppliedRevision` match the published
   SHA. Check `Ready=True` at the current generation for each Kustomization
   and HelmRelease. For Helm releases, also check the deployed chart version
   and the new exposure configuration.
3. Compare the live routing inventory with the prior snapshot. Confirm that
   migrated hosts have no Ingress and exactly one HTTPRoute on
   `kube-system/traefik`, section `websecure`. Check current `Accepted=True`
   and `ResolvedRefs=True` for those routes and `Programmed=True` on the
   listener. Confirm that non-batch hosts kept their sources. Run the
   [direct host checks](traefik-host-checklist.md#standard-app-batches-gandazgul-lan),
   including all 35 certificate checks and the 34 Forecastle name and URL
   comparisons. A passing request alone does not prove that the new route
   serves it.
4. For the generic batch, repeat Kobo sync, two-client Outline edits, an
   Immich upload that takes more than 60 seconds, and the authenticated
   Flower Shop checks. Use the [Flower Shop body-size probes](#first-s2-cutover)
   and compare them with direct Service requests. At the Harbor gate, check
   the ready proxy endpoint, portal, API ping, and registry challenge. From
   the LAN, log in to `harbor.dumbhome.uk` with Podman. In a writable project,
   push a disposable image with one layer over 100 MB after compression (for
   example, a `FROM scratch` image that copies 128 MiB of random data). Use
   `podman push --digestfile` to record the digest, then pull
   `<repository>@<digest>`, preferably from a client without the layer cached.
   Delete the disposable artifact. Record owner results separately from direct
   checks and omit credentials and payloads.

| Batch | Owners to check after the source and root Kustomizations |
| --- | --- |
| Charts | HelmReleases `default/forecastle`, `default/headlamp`, `default/seerr`; Flaresolverr is rafag-only |
| Generic | All enabled `default` Kustomizations with a path under `apps/generic/overlays/`, including Samba and Flower Shop |
| Monitoring | `monitoring` Kustomizations `kube-prometheus-crds`, `alertmanager`, `grafana`, and `prometheus` |
| Harbor | HelmRelease `kube-system/harbor`; chart proxy Service `harbor` must have a ready EndpointSlice endpoint on 8080 |

### Revert one batch

1. Stop publication. Confirm `home` still watches the staging branch above.
   Verify that the failed revision is the remote staging tip and the Flux
   artifact. On a clean checkout of that tip, use `git revert <failed-sha>`
   to make an inverse commit. Review `git diff <last-good-sha> HEAD`: its
   output must be empty for a direct revert of that failed tip. If the remote
   tip changed, stop and review which changes need to stay before reverting.
   Publish the inverse commit as a fast-forward to the same staging branch.
   Do not run the S2 port-swap rollback for an app route failure.
2. Fetch the revert and reconcile the roots:

   ```bash
   set -eo pipefail
   f=(flux --context home --timeout=10m)
   "${f[@]}" -n kube-system reconcile source git k8s-infrastructure
   "${f[@]}" -n kube-system reconcile kustomization gateway-api-crds
   "${f[@]}" -n kube-system reconcile kustomization kube-system
   "${f[@]}" -n kube-system reconcile kustomization gandazgul
   ```

   Reconcile the affected owners from the table if needed. Use
   `flux reconcile kustomization` for directory owners and
   `flux reconcile helmrelease` for chart owners, with `--context home` and
   the owner's namespace. Wait for the revert artifact and current readiness.
3. Compare the live inventory and discovery sources to the last verified
   batch. The restored Ingresses must be present and the routes from the
   failed batch absent. Flower Shop must still have only its protected
   route. For a Harbor revert, verify that `harbor-ingress` returned and the
   `harbor` HTTPRoute is gone. Check the Harbor release and the existing
   bound claim; do not reinstall the release or delete storage. Repeat the
   portal and registry checks. Run the full direct host checklist, compare
   the Gateway leaf and Forecastle entries, and verify the primary and side
   port assignments before trying again.

### Verification record

The [host checklist](traefik-host-checklist.md#standard-app-batches-gandazgul-lan)
records the four revisions, live responses, and owner results. The affected
Flux owners were current and Ready on their batch revisions. Neither `main`
nor `stable/rafag` moved.

- **Charts:** Forecastle 2.1.4 rendered `forecastle:80`; Headlamp 0.40.0
  rendered `headlamp:4466`; Seerr 3.9.1 rendered `seerr:80`. None rendered
  an Ingress. Forecastle retained its three discovery namespaces and the
  configured Plex link. The route ports match the rendered Services, not
  their container ports.
- **Generic:** All 27 before/after overlay renders kept the non-routing
  objects. The strict gandazgul builds checked 18 enabled owners and 18 routes
  (17 replacements plus Flower Shop; Samba has none). Flower Shop's admitted
  route spec matched S2. The Transmission root redirect has no backend;
  forwarding uses `transmission:9091`, while Mousehole uses `transmission:5010`.
- **Monitoring:** The effective renders kept the non-routing objects and
  existing discovery annotations. The three routes point to
  `alertmanager-main:9093`, `grafana:3000`, and `prometheus-k8s:9090` in
  `monitoring`. TLS now comes from the Gateway, not `grafana-tls`. The first
  candidate `c20a4bc` included two unrelated documentation files. Revert
  `03b2971` restored the generic tree, inventory, 35 host responses, leaf
  certificate, and Forecastle entries before the monitoring-only `7b80d9c`.
- **Harbor:** Chart 1.16.2 (Harbor 2.12.2) kept its release identity and
  database post-renderer. The chart proxy is internal nginx, not the
  ingress-nginx controller. Traefik terminates TLS and forwards plain HTTP
  to the `harbor:80` ClusterIP Service, which selects `harbor-nginx` on
  8080. The HTTPS external URL, seven existing component identities and
  images, bound claim, and persistent mounts matched the prior revision.

Both cluster app trees and all 27 generic overlays built at each batch.
Effective routes passed server dry-run against the Gateway API schema on
`home`. The rafag checks were static only: 11 enabled generic owners rendered
12 routes, including the `Exact` match for
`/.well-known/appspecific/com.tesla.3p.public-key.pem` on `tesla-public-key:80`,
not the host root. Flaresolverr rendered one route to `flaresolverr:8191` and
no Ingress with chart 2.6.0 resolved from its unchanged `>=2.0.1` OCI policy.
The rafag Forecastle, monitoring, and Harbor renders used representative
values. Rafa's live checklist is for the final Epic tree.

## S3 starting contract

The integration revision `390e0f96` has the same files as the last verified
staging revision, `4e1e40087a03270dcfc21ac66b6b28be769c545e`. Context `home`
watched `worktree/migrate-ingress-nginx-to-traefik-gateway-api-tra-99718de3`.
The remote staging tip and Flux source artifact matched. The `gandazgul`,
`kube-system`, and `gateway-api-crds` owners were Ready on that artifact.
`websecure` was programmed. Traefik served 80/443 and nginx stayed on
18080/18443. See the [host checklist](traefik-host-checklist.md) for the 10
remaining Ingress hosts. There were 26 HTTPRoutes and 34 unique Forecastle
name and URL pairs, including one configured Plex link.

- **Gandazgul:** The nine affected releases were Ready. The exact packages
  from their Flux HelmChart artifacts passed SHA-256 checks and rendered
  the same object identities as the installed manifests. The nine live
  Deployment selectors matched the installed selectors. Use the installed
  manifests for comparison: Resilio's deployed environment includes `UMASK`,
  which the local Helm render did not emit. Paperless runs `3.4.1` on `home`,
  not the shared Git value `2.20.15`. ActualBudget `1.5.0` rendered identically
  from Git `patch-1` revision `a66cd455c611031dc5dfd8b309d5a807d0f81710` and
  from its Flux package. It does not use the same-named HelmRepository.
- **Rafag (offline):** Build from `stable/rafag` revision `e13612a0` for the
  before comparison. Strict Flux substitution with non-secret inputs and
  exact chart renders covered all 15 affected releases. The generated
  Secret values matched their app input files, including the inputs for
  Plex, Radarr, and the Home Assistant device. Sharry and Resilio both read
  `resilio-values`. The pinned Immich OCI artifact resolved to chart `0.13.4`.
  Rafa must record the running image digests before replacing workloads
  with moving image tags, including Plex's branch-specific `latest` tag.

Compare each new render to the installed or offline contract for its cluster.
For Redis on `home`, the retained identity is StatefulSet
`paperless-redis-master`, bound claim `redis-data-paperless-redis-master-0`,
and Service `paperless-redis-master:6379` with ready endpoint
`paperless-redis-master-0`. The selector uses the `redis` name, `paperless`
instance, and `master` component. Gandazgul Immich uses Redis database 8.
For Home Assistant on both clusters, `/config` in the main container mounts
`yasr-volume` at subpath `configs/hass`; `/config` in the editor has no subpath.
For Plex on rafag, preserve `plex-transcode` and the films mount from
`franken-vault-volume`; compare the rendered mount flag, not just the value
in the input file. The old chart rendered that mount writable.

### Straightforward web apps: offline check

Vaultwarden, Prowlarr, Radarr, and Sonarr use the shared app-template 5.4.0
OCI digest. They keep their HelmRelease, Deployment, and Service names.
`InPlaceUpdate` prevents Flux from uninstalling a release when the chart name
changes. The post-renderers remove the extra app-template controller label
from the Deployment and Service selectors so they match the existing objects.
`Recreate` stops the old pod before the new pod opens the same data.

The digest-pinned chart rendered one route per host and no Ingress on either
cluster. The post-rendered selectors, Service ports, claims, mounts, probes,
and environment matched the old ones. Gandazgul's Prowlarr, Radarr, and Sonarr
use the digests recorded from their running pods. The offline rafag comparison
retained its configured image references and the stable branch's writable
`franken-vault-volume:public/films` mount in Radarr. Rafa must pin the digests
from his running pods before cutover. The old Radarr and Sonarr values inputs
are retained for a revert; the new inputs use the app-template mount schema.
`home` admitted the four rendered routes, Deployments, and Services on server
dry-run, together with the HelmReleases and source declaration. All four
existing Services had ready endpoints. A separate old-chart render retained
prior object identities, selectors, and claims with the recorded images.

### Resilio, Paperless and Redis: offline check

Resilio keeps `resilio-resilio-sync:8888`, the config claim and each
cluster's `/sync` mount. Gandazgul keeps the installed empty `UMASK`.
Resilio's peer listener uses TCP and UDP 55555 inside the pod. The old
release had no Kubernetes peer Service, and this change adds none.
The new Resilio release reads `resilio-app-template-values`. In this batch,
Sharry still read `resilio-values` and rendered without changes. Its later
migration uses a separate input.
When merging into `stable/rafag`, remove the Resilio HelmRelease patch for
`nginx.ingress.kubernetes.io/custom-http-errors`. Leaving it in the tree
makes app-template render an Ingress as well as the HTTPRoute.

Paperless uses a [local chart](../charts/paperless/README.md) with the same
release name and the exact Redis dependency from the old chart. Its render
keeps `paperless-db`, the `paperless-db-app` references and all document and
consume mounts. Gandazgul keeps Paperless `3.4.1` and pins Redis `6.2` to the
running digest. The rafag render keeps Paperless `2.20.15` from its offline
baseline. Rafa must verify the live Paperless version and pin the running
Redis digest in `paperless-app-template-values` before cutover.

Strict Flux builds and exact chart renders passed for both clusters. `home`
admitted the rendered routes and workloads on server dry-run. The Redis
ConfigMaps, StatefulSet, Service selectors and claim template match the
installed release apart from the Gandazgul Redis image pin. The existing
master used its original bound claim and was the one ready endpoint for the
master and headless Services. A read-only `PING` from the running Paperless
container and `SELECT 8` followed by `PING` from the running Immich container
passed before cutover. Repeat the checks after cutover, then process a
disposable Paperless document and complete an Immich background job.

For recovery, keep both old input Secrets. Restore the old chart source and
Ingress together, keeping Resilio's `InPlaceUpdate` and Gandazgul's empty
`UMASK`. When restoring the old Paperless chart, set its app image back to
`3.4.1` and keep the pinned Redis digest on Gandazgul. Both old-chart recovery
renders matched the installed object contracts with those settings.

### Home Assistant and the config editor: offline check

Home Assistant keeps its host-networked Deployment and `Recreate` strategy.
Its route uses `home-assistant:8123` without an access filter and supports
WebSocket upgrades. The `home-assistant` ServiceMonitor still selects the
same HTTP port and scrapes `/api/prometheus` with the same interval and
timeout. On `home`, a request to the running Service returned HTTP 404 from
that metrics path before cutover; the chart change does not enable the
Home Assistant Prometheus integration. Gandazgul pins the `stable` tag to
the running image digest. Rafa must pin his running image before cutover.

The editor opens `/config`, stores its settings and extensions under
`/config/.vscode`, and uses the same root user and image. Its `/config` mount
still uses the whole `yasr-volume` claim; only Home Assistant's `/config`
uses the `configs/hass` subpath. The editor route alone uses the LAN
allowlist in `default`. The LAN resolver adds `configs.${CLUSTER_DOMAIN_NAME}`
without changing flowers, bears, or ingress. Do not forward the existing
host-network editor port from the internet.

On rafag, Traefik uses the editor's `home-assistant-codeserver:12321` Service
IP instead of dialing the host-network endpoint directly. The new values
also render the declared ZBT-2 device at `/dev/ttyACM0` in Home Assistant
only. The old rafag chart render omitted that mapping. Before cutover,
confirm that the source device exists on the node and check the current
Home Assistant device configuration. Keep the old values Secret for recovery.

After cutover, open the editor using ordinary LAN DNS. On a client outside
the allowed subnet, use the same hostname with TLS SNI against the primary
edge and expect HTTP 403. A DNS failure does not pass this check. Confirm
that the normal Home Assistant host is still reachable and that a connection
to `/api/websocket` upgrades and prompts for authentication. Keep Home
Assistant's existing trusted proxies unless the owner verifies that a
specific additional proxy address is necessary. For recovery, retain
`InPlaceUpdate`, restore the old values reference and Ingresses, and keep
the running Home Assistant image pinned in the old chart.

### Rafag Plex and Mosquitto: offline check

Plex keeps TCP NodePort `32400` and the same advertised addresses. The render
keeps `/config`, both media mounts from `main-volume`, and the writable
`franken-vault-volume:public/films` mount at `/data/films`. The `plex-transcode`
claim stays in the same Helm release with the same requested size and access
mode. Plex keeps supplemental groups `39` and `998`; the old chart did not
render a device mount, and the new chart does not add one.

Mosquitto keeps TCP NodePort `1883`, `yasr-volume:configs/mosquitto` at
`/mosquitto/configinc`, and the contents of `mosquitto-config`. Both apps keep
their Deployment and Service selectors, TCP probes, and `Recreate` strategy.
Neither renders an Ingress, HTTPRoute, or Forecastle entry. Gandazgul still
runs neither release and keeps the single configured external Plex link.

When merging into `stable/rafag`, take the new Plex chart definition and
remove the old Plex HelmRelease patch for `persistence.films.subPath` in
`clusters/rafag/apps/kustomization.yaml`. The new `plex-app-template-values`
input already describes the effective writable films mount. Keep the old
`plex-values` input and Secret for recovery. If a revert restores the old
chart, restore that patch and the old values reference too.

Before cutover, Rafa must set the running Plex image digest in
`plex-app-template-values`, regenerate its Secret, and confirm the original
`plex-transcode` claim is bound and still belongs to the `plex` Helm release.
Check the running image and actual device access against the render. After
cutover, check playback from the existing Plex library through `32400` and
publish and receive a test message with the existing MQTT clients on `1883`.
The old and new charts passed offline comparisons; these client checks
require the live cluster.

### Rafag PhotoPrism, Sharry and Overseerr: offline check

The exact app-template renders on the checkout and the offline `stable/rafag`
merge candidate keep the `photos`, `share`, and `media` hosts. The routes
use `photoprism:2342`, `sharry:9090`, and `overseerr:5055` respectively.
Each host keeps its Forecastle annotations and has no Ingress. All three
releases keep their Deployment and Service selectors and use `Recreate`.
None of the three is enabled on gandazgul.

- PhotoPrism keeps the originals on `main-volume` and its SQLite index and
  storage on `yasr-volume:configs/photoprism`. The UID, GID, writable mounts,
  and no-chown setting match the old render. The chart no longer sets the
  unused MariaDB defaults. The admin password comes from the reflected
  `default/secrets` Secret.
- Sharry keeps its H2 settings at `/config`, its `/sync` mount, its closed
  signup policy, and its mail settings. The `sharry-config` ConfigMap no longer
  contains SMTP credentials. Sharry resolves them from its Secret-backed
  environment. The parser used by Sharry 1.8.0 resolved the old and new
  configurations to the same settings with sample credentials.
- Overseerr stays on Overseerr, with `yasr-volume:configs/overseerr` mounted at
  `/app/config`. This change does not migrate its request database to Seerr.

Retain the original `resilio-values` input and Secret for recovery. Sharry now
reads `sharry-app-template-values` for its `/sync` mount. On an old-chart
revert, restore `resilio-values` and keep the new SMTP references: move the
container's `env` entries to `spec.values.env` and the `sharry.conf` content
back to `spec.values.config`. For PhotoPrism, also keep the admin password
Secret reference in `spec.values.env`. The old charts rendered with these
references and their original Ingresses.

Before cutover, Rafa must pin the running PhotoPrism and Overseerr digests
and confirm the reflected Secret keys exist in `default`. After cutover,
open an existing photo, retrieve an existing Sharry share and send a test
mail, and open an existing Overseerr request. These checks require the live
cluster and the original data.

### ActualBudget, ZWaveJS, SFTPGo and Immich: offline check

- ActualBudget uses app-template on both clusters. The old source was Git
  `patch-1:charts/actualbudget` at `a66cd455`, not the same-named HelmRepository.
  `budget` now routes to `actualbudget:5006`. The same `yasr-volume` subpath
  `configs/actualbudget` mounts at `/data`; the app still uses
  `/data/server-files` and `/data/user-files`. Keep `Recreate`. Recovery
  restores the Git chart and values, not the unused HelmRepository.
- Only gandazgul runs ZWaveJS. `zwave` routes to Service
  `zwavejs-zwave-js-ui:80`, which targets pod port `8091`. Its separate
  ClusterIP port `3000` still serves the internal WebSocket. The Deployment
  keeps its control-plane affinity, privileged access, and
  `yasr-volume:configs/zwavejs` store. The old render and live pod have no
  explicit hostPath device mount. The new image uses the running digest;
  use the same digest in a recovery render of `zwave-js-ui` `0.3.9`.
- Only rafag runs SFTPGo. `sftpgo` routes to `sftpgo:80`; `webdav` routes
  to `sftpgo:81`. Only the UI has a Forecastle entry. `sftpgo-sftp` was an
  HTTP Ingress to a native SSH port and has no replacement. The Service
  keeps ClusterIP port `22` to pod port `2022`, without an extra listener,
  NodePort, or change to the existing native client endpoint. SFTPGo keeps
  `/config/db.sqlite`, `/data`, `/yasr`, and their original claims. The new
  Deployment uses `Recreate` so a rollout does not start two SQLite writers.
  If reverting the chart, retain a `Recreate` Deployment post-renderer until
  the revert is healthy. Do not restore the non-working HTTP-to-SSH route.
- Rafag keeps the digest-pinned Immich chart `0.13.4`. Its native HTTPRoute
  uses `immich-server:2283`. The exact chart render changed only the exposure
  object: the Ingress and its nginx body-size annotation are gone. CNPG,
  Valkey, machine learning cache, read-only external photos, and pinned
  app images are unchanged. Gandazgul's Immich is unchanged.

The old and new chart renders passed on the applicable cluster inputs.
ActualBudget, ZWaveJS, and SFTPGo also passed old-chart recovery renders.
Forecastle 2.0.3 appends `/` to the old Ingress URLs but not to HTTPRoute
URLs. An explicit `forecastle.stakater.com/url` keeps each migrated link
exactly the same. It does not add a route match or change a request path.

### S3 batch gate and current evidence

Publish only to the [verified staging ref](#s3-starting-contract), in this
order. Keep one reviewable commit per app or inseparable change. Put the
app-template source before the first consumer and remove `k8s-at-home` only
at the last batch tip, when no enabled release on either cluster uses it.

| Batch | Changes | Owner checks after the direct checks |
| --- | --- | --- |
| Straightforward web | App-template source, Bitwarden, Prowlarr, Radarr, Sonarr, ActualBudget | Open an existing vault item and budget. Check an existing indexer and media libraries. |
| Shared services, hardware, and editor | Resilio, Paperless and its Redis, Home Assistant and editor LAN DNS, ZWaveJS | Open an existing share and test sync. Open an existing document and process a disposable one. Complete an Immich background job. Verify HA state and WebSocket auth, Z-Wave controller connectivity, and editor directory and LAN-only access. |
| Rafag-only | Plex, Mosquitto, PhotoPrism, Sharry, Overseerr, SFTPGo, Immich, then remove the archived source | On gandazgul, repeat the full edge inventory; do not deploy this batch to rafag. Use the final-tree handoff below. |

Before each stateful batch, confirm a usable backup and the original bound
claims and confirm that the old application can open the data the new pod
will write. A successful backup Job is not a restore check. Publish only a
fast-forward from the last verified staging tip. After Flux applies it,
record the SHA, owner and route conditions at current generation, endpoint
readiness, and the [full host checklist](traefik-host-checklist.md#s3-gandazgul-batch-checks).
If a batch fails, stop publication. Use the verified pre-batch and failed
staging SHAs to select all commits in the batch, not just the tip commit.
Prepare their inverse in reverse order. Restore the batch's old sources and
values inputs and retain the safety settings in
[the chart revert procedure](#revert-a-chart-name-change). If recovery
follows a write, open the same disposable record from a fresh client after
recovery. Stop if the old workload's data compatibility is uncertain.

Both cluster app and infrastructure builds and all 27 generic overlays
passed. The final strict Flux builds and exact renders covered 9 gandazgul
and 15 rafag affected releases, including the rafag merge candidate. The
final candidate has no `k8s-at-home` source or consumer on either cluster.
On `home`, all 10 proposed HTTPRoutes and affected HelmRelease changes
passed server dry-run. The renders predicted zero Ingresses, 35 app routes
plus the Traefik dashboard, and the original 34 Forecastle name/URL pairs
on gandazgul. The live checks for that inventory are below.

#### Batch 1: straightforward web

On 2026-12-14 UTC, the verified staging ref fast-forwarded from
`4e1e40087a03270dcfc21ac66b6b28be769c545e` to
`82535a1b19eb7ac0fffe6be89ea1e32e00c57fbb`. The `home` GitRepository and
all three owners (`gandazgul`, `kube-system`, `gateway-api-crds`) reported
Ready at the new revision. The OCI source fetched the pinned digest and
all five app-template upgrades completed in place. Each app kept the
running image digest and the same PVC mounts. `yasr-volume` and
`main-volume` kept their bound volumes and claim identities.

The [live host and Forecastle checks](traefik-host-checklist.md#s3-gandazgul-batch-checks)
passed. The remaining Ingresses and the previous routes did not change.
Traefik still serves `80` and `443`; standby nginx remains on `18080` and
`18443`. The owner confirmed access to an existing vault item and budget,
an existing Prowlarr indexer, and existing Radarr and Sonarr library items.

#### Batch 2: backup coverage before cutover

`incremental-backups` copies `main-volume` to `backup-volume`. A test
restore of one Resilio sync file to a temporary directory matched the backup
bytes. The Paperless and Immich jobs write PostgreSQL dumps to `main-volume`.
The latest dumps were decoded with `pg_restore` from a read-only mount and
copied off the cluster. Both copied checksums matched. A Redis RDB snapshot
was checked and loaded in a separate Redis process on a private Unix socket.
That process responded to `PING` on its default database and DB 8. The
verified database and Redis copies are outside the Git worktree.

The incremental job does not copy `yasr-volume`, which holds Resilio,
Paperless, Home Assistant, the editor, and ZWaveJS state. The owner deferred
the `yasr-volume` backup for gandazgul Batch 2 only. A chart revert cannot
recover lost data on that volume. Use the existing claims for cutover and
any chart revert. Do not restore a backup over newer writes.

#### Batch 2: applied on gandazgul

On 2026-12-15 UTC, the staging ref fast-forwarded from
`82535a1b19eb7ac0fffe6be89ea1e32e00c57fbb` to
`aa470e991e66243c077e15cb652ccb40982a3843`. The `home` source and all three
Flux owners reported Ready at the new revision. A live
`kustomize.toolkit.fluxcd.io/reconcile: disabled` annotation initially
kept Paperless on `8.6.0`. After removal of that annotation from the
Paperless HelmRelease, Flux applied chart `9.0.0` from the same Git artifact.
No revert or uninstall was necessary.

The five routes passed with ready backend endpoints. Traefik stayed on
`80` and `443`; standby nginx stayed on `18080` and `18443`. There are zero
Ingresses and 36 HTTPRoutes, including the dashboard. All 35 host checks
and all 34 Forecastle name/URL pairs matched. The apps kept their running
image digests, original mounts and bound claims.

Paperless kept the same CNPG Cluster and Redis StatefulSet and claim
identities. Both Redis Services had the same one ready endpoint. Paperless
passed `PING`; Immich passed `SELECT 8` and `PING`. Home Assistant received
ZWaveJS's WebSocket version message on internal port `3000`. The HA hostname
returned WebSocket `101` and `auth_required` through the primary edge.
Normal LAN DNS resolved `configs` to the control-plane IP, and the editor
returned HTTP `200`. The owner separately confirmed the existing Resilio
share and sync, an existing and a newly processed Paperless document, and
completion of an Immich background job. The owner also confirmed live HA
state and Z-Wave device connectivity, the editor's `/config` directory,
and off-LAN access to HA with HTTP `403` for the editor.

#### Batch 3: archived source retired

On 2026-12-15 UTC, the staging ref fast-forwarded from
`aa470e991e66243c077e15cb652ccb40982a3843` to
`194a3b76e146b168f25747e348f43b642249137b`. The rafag-only changes did not
change gandazgul's app manifests. Before Flux pruned the old repository, the
unused `kube-system/default-overseerr` HelmChart cache was removed after its
archive checksum and lack of live consumers were verified. The Helm release
history was left in place.

The Git source and all three Flux owners were Ready at the final revision.
No HelmRelease or HelmChart referenced `k8s-at-home`, and the HelmRepository
was gone. All 36 HTTPRoutes retained their specs, hostnames and identities.
Each route had current `Accepted=True` and `ResolvedRefs=True`; every app
Service backend had a ready endpoint. The Gateway, Service, and HelmRelease
specs and identities did not change. `websecure` stayed Programmed. All 35
host, redirect, and certificate checks and all 34 Forecastle name/URL pairs
matched again. Traefik stayed on `80`/`443` and nginx stayed on `18080`/`18443`.
Only the gandazgul staging ref moved; nothing was deployed to rafag.

## S4: remove the standby on gandazgul

### S3 gate before publication

Use `kubectl --context home`. Confirm the root path is `./clusters/gandazgul/`
and that `kube-system/k8s-infrastructure` watches the reviewed staging
branch, not the local worktree or the Epic branch. Record the full last-good
SHA. The live source artifact, remote branch tip and applied revisions of
`gateway-api-crds`, `kube-system`, `gandazgul` and `default/flower-shop` must
agree. Check current Ready conditions and that `kube-system` has pruning
enabled. If a revision moved, review it and repeat the gate.

Repeat the [S3 inventory and primary-port checks](traefik-host-checklist.md#s3-gandazgul-batch-checks):
zero Ingresses, 35 app routes and one dashboard route on a programmed
`websecure`, current route conditions, ready backends, working hosts, and
34 Forecastle name/URL pairs. Traefik must own 80/443 and standby nginx must
own 18080/18443. Stop if a check fails or cannot run. Do not delete live
objects to make the inventory match.

### Publish and verify S4

1. Review the diff from the verified S3 tip. Follow the build procedure in
   [Verify a batch](#verify-a-batch). Require no Ingress provider or
   IngressClass in the Traefik 43.2.0 render and no port, redirect, timeout,
   TLS or dashboard changes. The alternate monitoring installer is gone;
   the active owners and backends are unchanged. Neither app list selects
   Zigbee2MQTT. A separate selection of `apps/Zigbee2mqtt.yaml` must render
   exactly one `websecure` HTTPRoute to `zigbee2mqtt:8080` and no Ingress.
   Do not install it to verify the render.
2. Publish the reviewed SHA as a fast-forward to the confirmed gandazgul
   staging branch only. If the Epic and staging histories diverge, merge the
   reviewed S4 tree on top of the verified staging tip and check the merged
   tree before publication. Do not force-push. Reconcile the Git source, then
   `gateway-api-crds`, `kube-system`, `gandazgul` and `default/flower-shop`
   with `--context home`.
   Use the [batch reconciliation commands](#revert-one-batch). Verify the
   source artifact and owners match the new SHA. Check current Ready
   conditions, then wait for `deployment/traefik` to finish rolling out.
3. Let Flux prune the old HelmRelease and HelmRepository. Check that the
   nginx Deployment, Service, class and admission webhook are gone, along
   with the custom error backend. Confirm no Ingress or IngressClass remains
   and no Service or NodePort binds 18080/18443 on the edge. Check that the
   ready Traefik endpoints still serve 80/443 and that the running arguments
   enable Gateway and CRD providers, not either Ingress provider.
4. Run the [S4 live checklist](traefik-host-checklist.md#s4-live-checks).
   Record the exact applied revision and results. Historical S3 results and
   offline renders do not count as an S4 pass. Keep `main` unchanged until
   both clusters pass.

### Recover the S3 standby

If S4 fails after publication, stop promotion. Confirm the remote staging
tip and Flux artifact are the failed revision. If they differ, identify the
in-flight or intervening revision before changing the branch. On a clean
checkout, prepare a reviewed inverse on the same branch. For a direct revert
of a single S4 commit, `git diff --exit-code <reviewed-s3-sha> HEAD` must show
that the inverse restores S3 exactly. If unrelated changes followed S4,
retain them and review the inverse against the S3 edge configuration.

Publish the inverse as a fast-forward, then reconcile and check the source
and owners as above. Verify that Flux restored the standby chart source and
release on 18080/18443 and the compatibility provider. Verify Traefik still
owns 80/443, S3 still has zero Ingresses, and the S3 host, TLS and Forecastle
checks pass. Record the recovery SHA and results. Do not use the S2 port
swap, put nginx on primary ports, or uninstall stateful apps.

### S4 pre-publication evidence — 2026-12-15 UTC

- **Live S3 baseline:** `home` still watched
  `worktree/migrate-ingress-nginx-to-traefik-gateway-api-tra-99718de3` at
  `194a3b76e146b168f25747e348f43b642249137b`. The remote tip, live artifact,
  and four applied revisions matched. Traefik and standby nginx retained
  their S3 ports. There were zero Ingresses, 36 current HTTPRoutes with
  ready app backends, and a programmed `websecure`. All 35 origin status,
  TLS leaf and HTTP redirect probes and all 34 Forecastle name/URL pairs
  matched. The LAN dashboard and API returned 200; the host root returned
  404. This is a pre-publication check on S3.
- **S4 candidate checks:** Both cluster app lists and all 27 generic overlays
  built. Neither cluster selected Zigbee2MQTT. The opt-in selection rendered
  one route and no Ingress; the chart's non-routing objects were unchanged.
  Strict gandazgul builds passed for the cluster, edge, CRD, generic and
  monitoring owners. The 12 non-secret Traefik chart objects passed server
  dry-run. The active monitoring routes kept `alertmanager-main:9093`,
  `grafana:3000`, and `prometheus-k8s:9090`. No S4 resources were applied by
  these checks.

For the exact applied gandazgul revision and direct results, see
[gandazgul staging evidence](traefik-host-checklist.md#gandazgul-staging-evidence--2026-12-15-utc).
Keep the application and owner results separate from that evidence.

## Rafag final-tree handoff

### Review the merge offline

Build on a test branch from current `origin/stable/rafag`. Refresh the
baseline and rebuild if that ref moves from the reviewed SHA. Merge the
reviewed final Epic tree, not an intermediate route batch.

1. Preserve rafag's source selection, root dependencies, substitutions,
   app list, sealed configuration, backups and storage owners, including
   `franken-vault-volume`. Keep its Home Assistant ZBT-2 mapping, writable
   `franken-vault-volume:public/films` mounts and `TDARR_MEDIA_CLAIM`
   override. Keep branch-only app settings and legacy values inputs for
   recovery. Remove the old Resilio nginx patch and the old Plex
   `persistence.films.subPath` patch; Plex uses `plex-app-template-values`.
2. Keep one `kube-system/traefik` HelmRelease at the existing path and the
   Epic chart source. Do not retain the compatibility class, nginx release,
   or `traefik-default-backend`. Resolve the root, SealedSecret, setup,
   source, node bootstrap and SSH-note differences without changing rafag's
   host policy or substituting gandazgul's configuration.
3. Build and render the resolved tree with representative, non-secret rafag
   substitutions. Match each rafag-only live HTTP host to its replacement
   route or an Epic-approved removal. Render the Flaresolverr chart version
   Flux resolves: one route to `flaresolverr:8191` and no Ingress. Record
   the merge baseline and the exact candidate SHA separately from any live
   result.

#### Offline merge evidence — 2026-12-15 UTC

The local `test/rafag-traefik-s4` merge
`87174ef25b4e875c83ff98dbb104314a20a30765` combines the reviewed
`stable/rafag` baseline `e13612a0a8604ac77d324395ef04c3fd41418b43` and S4 edge
commit `4fbe574`. The rendered source still selects `stable/rafag`.

On that exact merge, 34 strict Flux builds and 25 Helm renders with
representative inputs produced 35 unique HTTP hosts. They included one
`kube-system/traefik` HelmRelease and no Ingress, IngressClass, nginx edge,
error backend, or Zigbee2MQTT. Chart `2.6.0`, selected by Flaresolverr's
`>=2.0.1` rule, rendered one route to `flaresolverr:8191`. The USB mapping,
writable films, Tdarr media claim, and Plex, MQTT and SFTP Service ports
remain. This is offline evidence, not a deployable candidate for the current
branch. `stable/rafag` advanced to `6a99ba7d` after this test. Rafa must merge
and render from the current tip, preserve the Tdarr overlay and Home
Assistant `/media` mount added on his branch, and compare the exact revision
that Flux applies against his live baseline. Do not publish the old test
merge.

### Before Rafa selects the final revision

1. Verify rafag's context and save the current branch and applied SHA.
   Record its live hosts and app responses, exact Forecastle name/URL pairs,
   running image digests, claim identities and mounts, devices, and working
   native endpoint and port pairs. Test them with the normal clients listed
   in the [rafag checklist](traefik-host-checklist.md#rafag-final-tree-live-checks).
2. For chart changes, verify a usable backup by testing a restore separately.
   Check the original bound claims, compatibility with data written by the
   new pod, and the single-writer rollout strategy. Pin any moving image
   tags to the running digests before cutover. The gandazgul Batch 2 backup
   exception does not apply. Review [chart recovery](#revert-a-chart-name-change)
   before the cutover.
3. Preserve the bootstrap-managed `GitRepository` named `k8s-infrastructure`
   in `kube-system`. Commit `2bb53ace` removed its duplicate declaration from
   the rafag root. Confirm the candidate does not restore that file and the
   live source selects the intended branch. Prefer a fast-forward of
   `stable/rafag` to the reviewed tree after Rafa approves publication. Check
   the full remote SHA before selection. Do not run `change-branch.sh` to
   select an intermediate or unpublished branch.
4. Using the verified rafag context, apply the reviewed declarations
   `infrastructure/setup/GatewayApi.yaml` and
   `infrastructure/setup/KubeSystem.yaml` from the final checkout before
   the source advances. The setup directory does not reconcile on merge.
   Confirm `gateway-api-crds` uses the intended Git source and that
   `kube-system` depends on it. If the old revision has no CRD bundle, the
   new owner cannot become Ready until the source advances. Do not rerun
   the bootstrap or overwrite sealed configuration.

### Verify the applied tree and release

1. Reconcile the Git source and `gateway-api-crds` first. Require all pinned
   Gateway API CRDs to be Established and their owner Ready at the intended
   revision. Reconcile `kube-system`, then `rafag` and the affected app
   owners. Check the source branch and artifact again after the rafag root
   applies. Wait for current Ready conditions, the Traefik rollout, and
   ready route backends before running requests.
2. Repeat the [S4 live checks](traefik-host-checklist.md#s4-live-checks) against
   the rafag baseline and all [rafag app and native checks](traefik-host-checklist.md#rafag-final-tree-live-checks).
   Check the running image digests and claims against the baseline. Record
   the exact revision Rafa verifies and his direct and app check results.
   Missing access, a missing owner check, or a failed check leaves the gate
   open.
3. Do not merge the Epic to `main` until the gandazgul S4 and rafag final-tree
   live checks pass. After promotion, verify that remote `main` has the
   approved revision. From a clean checkout on that exact `main`, confirm
   `clusters/gandazgul/secrets.env` names the `home` context, then run
   `./infrastructure/setup/change-branch.sh gandazgul`. Verify the live
   source selects `main` and the affected owners are Ready on that exact
   revision. Repeat the primary-edge checks. Do not point rafag to `main`
   as part of this procedure.

### Revert a chart-name change

Use the [batch revert checks](#revert-one-batch) with this difference: retain
`spec.upgrade.chartNameChangeStrategy: InPlaceUpdate` in the inverse commit.
An exact revert that removes it would make Flux uninstall the replacement
before returning to the old chart. Restore the old chart source, Ingress and
values reference together. Keep the same running image digest in the restored
chart's values for any moving tag. Compare the recovery render with the
last good inventory, then check the same claims and existing records. Do not
uninstall the release, delete a claim, or put a snapshot over current writes.
