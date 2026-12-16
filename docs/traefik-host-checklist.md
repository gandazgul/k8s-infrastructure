# Traefik host checklist

Use this list with the [edge operations note](traefik-operations.md). Repeat the
checks at each edge stage, after each route batch, and after a rollback. Rafa
must capture a separate live inventory before deploying the final Epic revision.

## S0: gandazgul, 2026-12-12

`kubectl --context home get ingress -A` listed 35 Ingresses and 35 distinct
hosts. The class of each Ingress was `nginx`, set through `spec.ingressClassName`
or the legacy class annotation. The table records direct HTTPS responses from
nginx at `10.1.1.2:443` with each original hostname and SNI, without following
redirects unless the row shows a second path. All hosts in the table use the
suffix `.dumbhome.uk`.

| Namespace / Ingress | Host prefix | Path and status | Application response | Forecastle entry |
| --- | --- | --- | --- | --- |
| `default/actualbudget` | `budget` | `/` → 200 | Title `Actual` | ActualBudget |
| `default/berenstain-bears` | `bears` | `/` → 401 | Basic challenge, realm `berenstain-bears` | Berenstain Bears |
| `default/bitwarden-vaultwarden` | `pass` | `/` → 200 | Title `Vaultwarden Web` | Bitwarden |
| `default/bookorbit` | `read` | `/` → 200 | Title `BookOrbit` | BookOrbit |
| `default/cinephage` | `cinema` | `/` → 302 to `/login`; `/login` → 200 | Title `Login - Cinephage` | Cinephage |
| `default/codex` | `comics` | `/` → 200; `/static/img/logo.svg` → 200 | Codex frontend links to its SVG logo; logo returns SVG | Comics |
| `default/daybook` | `puzzle` | `/` → 200 | Title `Daybook — a little space to think` | Daybook |
| `default/drawing-game` | `drawing` | `/` → 200 | Title `Our Drawing World · The painted harbor` | Our Drawing World |
| `default/flower-shop` | `flowers` | `/` → 200 from LAN with no credentials | Title `Flower Shop · Olivia & Keila` | Flower Shop |
| `default/forecastle` | `home` | `/` → 200; `/api/apps` → 200 | Title `Forecastle`; inventory is a JSON array | None |
| `default/headlamp` | `dashboard` | `/` → 200 | Title `Headlamp` | Headlamp |
| `default/home-assistant` | `ha` | `/` → 200 | Title `Home Assistant` | Home Assistant |
| `default/home-assistant-codeserver` | `configs` | `/` → 200 | HTML references the code-server VS Code workbench | Config Editor |
| `default/immich` | `immich` | `/` → 200; `/api/server/ping` → 200 | Ping JSON contains `"res":"pong"` | Immich |
| `default/lidarr` | `music` | `/` → 302 to `/login`; `/login` → 200 | Title `Login - Lidarr` | Music |
| `default/mealie` | `recipes` | `/` → 200 | Title `Mealie` | Mealie |
| `default/mousehole` | `mousehole` | `/` → 302 to `/web`; `/web` → 200 | Title `Mousehole` | Mousehole |
| `default/outline` | `wiki` | `/` → 200 | Title `Outline` | None |
| `default/overture` | `overture` | `/` → 200 | Title `Overture` | Overture |
| `default/paperless` | `paperless` | `/` → 302 to `/accounts/login/`; login path → 200 | Title `Paperless-ngx sign in` | Paperless |
| `default/prowlarr` | `seedbox` | `/` → 302 to `/login`; `/login` → 200 | Title `Login - Prowlarr` | Prowlarr |
| `default/radarr` | `movies` | `/` → 302 to `/login`; `/login` → 200 | Title `Login - Radarr` | Movies |
| `default/rdiffweb` | `backups` | `/` → 303 to `/login/`; `/login/` → 200 | Title `Login - Rdiffweb` | Backups (rdiffweb) |
| `default/resilio-resilio-sync` | `resilio` | `/` → 301 to `/gui/`; `/gui/` → 401 | Basic challenge, realm `Resilio Sync` | Resilio |
| `default/seerr` | `media` | `/` → 307 to `/login`; `/login` → 200 | Title `Sign In - Seerr` | Seerr |
| `default/sonarr` | `tv` | `/` → 302 to `/login`; `/login` → 200 | Title `Login - Sonarr` | TV |
| `default/tdarr` | `encoder` | `/` → 200 | Title `Tdarr` | Tdarr |
| `default/tow` | `todo` | `/` → 302 to `/login`; `/login` → 200 | Title `Tow` | Tow |
| `default/transmission` | `transmission` | `/` → 302 to `/transmission/web/`; web path → 200 | Title `Transmission Web Interface` | Transmission |
| `default/ytzero` | `youtube` | `/` → 200 | Title `YT Zero` | YT Zero |
| `default/zwavejs-zwave-js-ui` | `zwave` | `/` → 200 | Title `Z-Wave JS UI` | ZWaveJS |
| `kube-system/harbor-ingress` | `harbor` | `/` → 200 | Title `Harbor` | Harbor |
| `monitoring/alertmanager` | `alerts` | `/` → 200 | Title `Alertmanager` | Alert Manager |
| `monitoring/grafana-ingress` | `grafana` | `/` → 302 to `/login`; `/login` → 200 | Title `Grafana` | Grafana |
| `monitoring/prometheus` | `prometheus` | `/` → 302 to `/query`; `/query` → 200 | Title `Prometheus Time Series Collection and Processing Server` | Prometheus |

Forecastle `/api/apps` returned 34 entries: 33 from Ingress and one configured
entry, Plex. No HTTPRoutes were discovered at S0. Forecastle and Outline did not
list themselves as apps in this inventory. Keep the configured Plex link.

### S0 access, limits, and redirects

- Flower Shop's live Ingress requires Basic auth or a direct LAN source in
  `10.1.1.0/24` (`satisfy: any`). The direct LAN request returned 200 without an
  `Authorization` header. No other live Ingress had an edge auth or source-range
  annotation. Berenstain Bears and Resilio challenge for Basic auth in the app.
  The nginx custom error page changed their body to `4xx`; use the challenges
  as the application markers, not that body.
- nginx ConfigMap defaults: 1 GiB body cap, 32 MiB client body buffer,
  response buffering off, and 600-second proxy read/send timeouts. Ingress body
  limits: Flower Shop 128 KiB, BookOrbit 50 MiB, Outline 52 MiB, Harbor unlimited.
  Outline also sets a 3600-second read timeout. These are live configuration
  values, not upload results. Application limits are separate.
- 34 of 35 direct HTTP `/` probes returned 308 to HTTPS on port 443.
  Transmission's `app-root` annotation returned 302 to the HTTP web path first.
  Check the HTTPS root and web-path behavior separately from the Traefik
  entrypoint redirect, which must lead directly to the stage's HTTPS port.

## Record a stage

For each host, record the observed status, application marker, Forecastle
source and pass/fail. Record the date, source revision, edge IP and port, and
whether the test client was on the LAN. Check response bodies locally; retain
only the application marker, not cookies or authenticated content.

For example, from the LAN at S1:

```bash
HOST=read.dumbhome.uk
EDGE_IP=10.1.1.2
curl --noproxy '*' --connect-to "${HOST}:443:${EDGE_IP}:18443" "https://${HOST}/"
```

Use HTTPS port 443 for primary traffic. Flower Shop is an explicit S1 exception:
test it with valid credentials on the Traefik side port, and verify the original
LAN bypass and off-LAN challenge on nginx. At S2, its route must challenge for
Basic auth from both locations, including from the LAN with a forged forwarded
address. It must still accept valid credentials. Never add a password, password
hash, credential option value, or Secret contents to this log.

## S1: gandazgul, 2026-12-12 (LAN)

Revision `a009577ea12d5cc59d83dd375689b8e3e4d305e6`. Direct HTTPS on
`10.1.1.2:18443`, using the original host and SNI. All 35 direct HTTP checks
on 18080 returned 301 to the same host on 18443. When the app returned a
redirect over HTTPS, its destination also matched nginx on 443. The
Forecastle API returned all 34 S0 entries from both edges, with no change
in entry names or sources.

| Host prefix | Traefik HTTPS result | S0 application marker | Result |
| --- | --- | --- | --- |
| `budget` | 200 | Match | Pass |
| `bears` | 401 | Match | Pass |
| `pass` | 200 | Match | Pass |
| `read` | 200 | Match | Pass |
| `cinema` | 302 → /login /login → 200 | Match | Pass |
| `comics` | 200 /static/img/logo.svg → 200 | Match | Pass |
| `puzzle` | 200 | Match | Pass |
| `drawing` | 200 | Match | Pass |
| `flowers` | 401 Basic challenge; nginx still returns 200 on the LAN | Reached on nginx | Exception: valid side-port credentials and original off-LAN challenge still need checks |
| `home` | 200 /api/apps → 200 | Match | Pass |
| `dashboard` | 200 | Match | Pass |
| `ha` | 200 | Match | Pass |
| `configs` | 200 | Match | Pass |
| `immich` | 200 /api/server/ping → 200 | Match | Pass |
| `music` | 302 → /login /login → 200 | Match | Pass |
| `recipes` | 200 | Match | Pass |
| `mousehole` | 302 → /web /web → 200 | Match | Pass |
| `wiki` | 200 | Match | Pass |
| `overture` | 200 | Match | Pass |
| `paperless` | 302 → /accounts/login/ /accounts/login/ → 200 | Match | Pass |
| `seedbox` | 302 → /login /login → 200 | Match | Pass |
| `movies` | 302 → /login /login → 200 | Match | Pass |
| `backups` | 303 → /login/ /login/ → 200 | Match | Pass |
| `resilio` | 301 → /gui/ /gui/ → 401 | Match | Pass |
| `media` | 307 → /login /login → 200 | Match | Pass |
| `tv` | 302 → /login /login → 200 | Match | Pass |
| `encoder` | 200 | Match | Pass |
| `todo` | 302 → /login /login → 200 | Match | Pass |
| `transmission` | 302 → /transmission/web/ /transmission/web/ → 200 | Match | Pass |
| `youtube` | 200 | Match | Pass |
| `zwave` | 503; nginx returns 200 on the same path | Not reached | Fail: Ingress references target port 8091 instead of Service port 80 |
| `harbor` | 200 | Match | Pass |
| `alerts` | 200 | Match | Pass |
| `grafana` | 302 → /login /login → 200 | Match | Pass |
| `prometheus` | 302 → /query /query → 200 | Match | Pass |

## S1 repair: gandazgul, 2026-12-12 (LAN)

Revision `82c8464d55e6101241b57416e75e16d1c21b1522` changed only the Z-Wave JS
UI Ingress backend port. `zwave` now returns 200 with title `Z-Wave JS UI` on
both edges. The other 33 parity results in the table still pass; all 35 HTTP
redirects still return 301 to 18443. Both edges returned the same 34 Forecastle
entries. Flower Shop remains an explicit exception to parity on the Traefik
side port. The owner confirmed the expected 200 and Flower Shop title with
valid credentials on Traefik from the LAN, and a 401 Basic challenge on nginx
from outside the LAN. nginx still returned 200 without credentials on the LAN.

## S2 and rollback: gandazgul, 2026-12-12 (LAN)

Direct requests to `10.1.1.2` used the original host and SNI. For all 34
hosts other than Flower Shop, the status, representative paths, and
application markers in the S0 table matched on each edge tested. Z-Wave JS
UI returned 200 with its title throughout. The stage differences are below.

| Stage / edge | HTTPS port | Direct HTTP result | Flower Shop LAN result | Forecastle |
| --- | --- | --- | --- | --- |
| First S2 `9335c9c`, Traefik | 443 | 35/35 return 301 to 443 | 401 Basic without valid credentials; owner confirmed valid login | 34 entries, original URLs |
| Rollback `c09a2a2`, nginx | 443 | 34 return 308 to 443; Transmission returns its original 302 | 200 with original title without credentials | 34 complete entries, same as S1 |
| Rollback `c09a2a2`, Traefik | 18443 | 35/35 return 301 to 18443 | 401 Basic without credentials; owner confirmed valid login | 34 complete entries, same as S1 |
| Second S2 `ca4382b`, Traefik | 443 | 35/35 return 301 to 443 | 401 Basic with missing or invalid credentials, with or without a forged LAN header; owner confirmed valid login | 34 complete entries, same as first S2 |

Forecastle lists Flower Shop once at `https://flowers.dumbhome.uk` in each
stage. For off-LAN access, authenticated requests, upload, and live app
checks, see [edge operations](traefik-operations.md).

## Standard app batches: gandazgul (LAN)

On 2026-12-13 UTC, each batch used direct requests to `10.1.1.2:443` with the
original host and SNI. All 35 hosts matched the S2 paths, app responses, and
redirect destinations.
All 35 HTTP probes on port 80 redirected to the original host on HTTPS without
an internal port. Each host served the leaf from
`kube-system/internal-ingress-cert`. `websecure` was programmed. Each converted
host had no Ingress and one route on `websecure` with current `Accepted=True`
and `ResolvedRefs=True`. Other routing sources matched the prior batch.

| Batch revision | Hosts converted | Live Ingresses / HTTPRoutes | Forecastle changes from the previous batch |
| --- | --- | --- | --- |
| `d2703c21d4024175baf0c4f7aefbd655091f7cff` | Forecastle, Headlamp, Seerr | 31 / 5 | Headlamp and Seerr now come from HTTPRoute |
| `3a0116f93bcc5cf3874f1c4237e743daf1b38e43` | 17 generic hosts, including gandazgul Immich and Mousehole | 14 / 22 | 16 listed generic apps now come from HTTPRoute |
| `7b80d9c423447e8f68b74e1dbe29113feafe79d4` | Alertmanager, Grafana, Prometheus | 11 / 25 | All three monitoring entries now come from HTTPRoute |
| `4e1e40087a03270dcfc21ac66b6b28be769c545e` | Harbor | 10 / 26 | Harbor now comes from HTTPRoute |

HTTPRoute counts include the pre-existing Traefik dashboard and Flower Shop
routes. All batches returned the same 34 unique Forecastle name and URL pairs
as S2: configured Plex at `https://app.plex.tv/desktop/`, one Flower Shop at
`https://flowers.dumbhome.uk`, and no entries for Forecastle or Outline. The
remaining compatibility hosts are `budget`, `configs`, `ha`, `movies`, `pass`,
`paperless`, `resilio`, `seedbox`, `tv`, and `zwave` under `dumbhome.uk`.

### Direct application checks

- Seerr returned a JSON application `404` for a missing API path. An unclaimed
  host returned Traefik's plain-text `404 page not found`.
- Transmission returned `302` to `/transmission/web/`, then its UI returned
  `200`. Mousehole returned `302` to `/web`, then its own UI returned `200`.
- Flower Shop had one route, with Basic auth before the 131072-byte body limit.
  An unauthenticated request returned a `401` Basic challenge. Direct Service
  requests to `POST /healthz` returned `200 OK` for both test sizes.
- Harbor's portal returned `200`. `/api/v2.0/ping` returned `200 Pong`. `/v2/`
  returned the expected `401` Bearer challenge with the HTTPS token URL. This
  checks the registry endpoint, not authenticated access.

### Owner-confirmed checks

- On `3a0116f`, Kobo sync completed and Outline edits appeared in both clients.
  An Immich upload took more than 60 seconds and the assets appeared, although
  the app did not show a completion message. Valid credentials opened Flower
  Shop. Through the edge, `POST /healthz` returned `200 OK` for 1024 bytes and
  `413` for 131073 bytes.
- On `4e1e400`, Harbor login, push of a disposable image with a layer over
  100 MB, pull by the recorded digest, and artifact cleanup succeeded.

See [batch verification and recovery](traefik-operations.md#standard-app-route-batches-on-gandazgul)
for Flux checks and rollback.

## S3 gandazgul batch checks

The live checks below matched all 35 original app responses and HTTP
redirects on Traefik's primary ports. Each used the original TLS SNI and
matched the Gateway leaf fingerprint. All 34 Forecastle name/URL pairs
matched, including the configured Plex URL.

| Applied revision | Hosts converted in this batch | Live Ingresses / HTTPRoutes |
| --- | --- | --- |
| `4e1e400` (before Batch 1) | None | 10 / 26 |
| `82535a1` (Batch 1) | `budget`, `pass`, `seedbox`, `movies`, `tv` | 5 / 31 |
| `aa470e9` (Batch 2) | `configs`, `ha`, `paperless`, `resilio`, `zwave` | 0 / 36 |
| `194a3b7` (Batch 3) | None on gandazgul; archived chart source retired | 0 / 36 |

At `82535a1`, the five hosts had no Ingress, and each had one HTTPRoute
with current `Accepted=True` and `ResolvedRefs=True` and a ready backend.
`websecure` was Programmed. The five Forecastle entries now come from
HTTPRoutes. The owner separately confirmed access to existing records.
See [Batch 1 evidence](traefik-operations.md#batch-1-straightforward-web).

At `aa470e9`, all five Batch 2 routes had current `Accepted=True`,
`ResolvedRefs=True` and ready endpoints on the expected ports. The 36 live
routes include the Traefik dashboard. The editor returned HTTP `200` on
the LAN with normal DNS. HA returned WebSocket `101` and `auth_required`
through the primary edge. See [Batch 2 evidence](traefik-operations.md#batch-2-applied-on-gandazgul)
for the internal Redis and ZWaveJS checks and the owner's app, hardware,
and editor checks.

At `194a3b7`, routes, Services, and edge ports matched Batch 2. The archived
source and its references were gone. See
[Batch 3 evidence](traefik-operations.md#batch-3-archived-source-retired).

After each [S3 batch](traefik-operations.md#s3-batch-gate-and-current-evidence):

- Repeat all 35 host checks in the S0 table against the primary edge. Use
  the S2 Flower Shop behavior: HTTP `401` without credentials, and the
  application with valid credentials. Verify the TLS leaf and SNI and the
  HTTP-to-HTTPS redirect separately from app redirects.
- Compare all 34 Forecastle name/URL pairs and their discovery sources.
  Keep exactly one configured Plex entry. Expect one current `Accepted=True`
  and `ResolvedRefs=True` HTTPRoute per migrated host on `websecure`, no
  matching Ingress, and a ready endpoint on the backend Service. At S3,
  confirm 35 app routes plus the Traefik dashboard, zero Ingresses, unchanged
  edge providers, and nginx still on `18080` and `18443`.
- Record authenticated and stateful app checks separately from direct
  responses. For ActualBudget, open a known budget, not a fresh account.
  For ZWaveJS, verify the controller responds and Home Assistant can still
  use the internal Service on port `3000`. Confirm the UI route uses port
  `80`. For Paperless, verify an existing document and process a disposable
  document; verify an Immich background job completes using Redis DB 8.
- At the editor batch, from a LAN client use normal DNS for
  `configs.dumbhome.uk`, open the editor, and verify that it opens `/config`.
  From off-LAN, send the request to the primary edge with TLS SNI for
  `configs.dumbhome.uk` and require HTTP `403`. A DNS lookup failure is not a
  pass. Verify the main Home Assistant hostname is still reachable outside
  the LAN and its WebSocket sends the authentication challenge.

## S4 live checks

Use the [S4 operations procedure](traefik-operations.md#s4-remove-the-standby-on-gandazgul)
for source, owner and edge checks. Record the date, cluster, exact applied
revision and test location. Compare with that cluster's reviewed live
baseline, not just the counts in a build.

- Require no Ingress or IngressClass and no nginx edge controller, chart
  source, admission webhook, or default error backend. Traefik alone serves
  80/443; the previous standby ports are no longer bound. Require a
  programmed `websecure` listener, one current `Accepted=True` and
  `ResolvedRefs=True` route per expected host, and ready app backends.
- Repeat each host's HTTPS path, status and application marker. Use the
  origin IP and original host and TLS name. Compare the public leaf with
  `kube-system/internal-ingress-cert`; require ECDSA P-384 and HTTP 301/308
  to the same HTTPS host. An unknown host gets Traefik's plain-text 404;
  a known missing app path gets the application's own response.
- Compare Forecastle's exact name/URL pairs, including explicitly configured
  entries and no duplicates. On gandazgul, match all 34 pairs, including
  the configured Plex link. Check normal LAN DNS for `flowers` and `bears`.
- From the gandazgul LAN, open `https://ingress.dumbhome.uk/dashboard/`.
  `/api/version` works from the LAN; `/` is not routed. From off-LAN, use
  the origin with the same TLS name and require HTTP 403 for both protected
  paths, even with a forged LAN forwarded address. DNS, TLS and connection
  errors do not pass. Confirm Traefik permits cross-provider references to
  `api@internal` only from `kube-system`.
- Record application and owner checks separately from direct HTTP results.
  Where deployed, repeat [Flower Shop auth and body-size checks](traefik-operations.md#first-s2-cutover),
  Transmission's `/` redirect to `/transmission/web/`, HA live WebSocket
  state, Outline two-client edits, BookOrbit Kobo sync, Harbor's push of a
  layer over 100 MB and pull by digest, and an Immich upload lasting over
  60 seconds. Verify a large upload of at least 1 GB and app-side completion.
  Use disposable data for writes and remove it after verification.

### Gandazgul staging evidence — 2026-12-15 UTC

`home` reconciled S4 revision `f8baf0d0dbb383eb2e39a23f3b026db2980faca9`
from `worktree/migrate-ingress-nginx-to-traefik-gateway-api-tra-99718de3`.
The Git source and the `gateway-api-crds`, `kube-system`, `gandazgul`, and
`default/flower-shop` owners were Ready on that revision. Traefik rolled out
with its Gateway and CRD providers, neither Ingress provider, and one
NodePort Service on 80/443 with `externalTrafficPolicy: Local`. Flux removed
the nginx controller, source, webhook, class, and standby release. Origin
connections to 18080 and 18443 were refused.

From the operator workstation, all 35 app hosts matched the direct origin
status, application marker, TLS leaf, and HTTP-to-HTTPS redirect checks.
The leaf matched the public ECDSA P-384 certificate in
`kube-system/internal-ingress-cert`. All 36 routes were current on programmed
`websecure` with ready app backends. All 34 Forecastle name/URL pairs
matched, including Plex. An unknown host returned Traefik's plain-text 404;
a missing Immich API path returned the app's JSON 404. Transmission returned
302 to `/transmission/web/`.

The LAN resolver at `10.1.1.2` returned the origin for `flowers` and `bears`.
The workstation's default resolver returned public proxy addresses for those
names. Direct origin requests with missing or invalid credentials and a
forwarded LAN address returned Basic 401 for both hosts. The dashboard and
API returned 200 from the operator workstation and the dashboard host root
returned 404. Home Assistant returned WebSocket 101 and `auth_required`.
Harbor returned 200 at the portal and a registry Bearer challenge at `/v2/`.

The gandazgul owner confirmed that the manual checks passed before S4. This
is prior evidence, not a repeat on `f8baf0d`. Before promotion to `main`,
record the owner results on the exact reviewed revision: off-LAN dashboard
denial, normal DNS from a LAN client, authenticated Flower Shop and body-size
checks, HA live state, Outline collaboration, Kobo sync, Harbor push and pull,
and Immich and large uploads.

## Rafag final-tree live checks

Use the [rafag handoff](traefik-operations.md#rafag-final-tree-handoff) first.
Record the live before and after inventory on the final Epic tree, including
previously working endpoint and port pairs. Do not deploy intermediate
batches on rafag. Do not record a live pass from a Helm render.

| App or endpoint | Check with existing data or a normal client |
| --- | --- |
| Shared web apps | Use the same kinds of records and protocol checks as gandazgul. Verify the rafag-specific mounts, including the writable films path, and record the Home Assistant USB device and editor backend. |
| Config editor and Home Assistant | On the LAN, check normal `configs` DNS and the editor directory. From off-LAN, send the TLS request against the primary edge and require `403`. Verify normal public Home Assistant reachability and the WebSocket authentication challenge. |
| PhotoPrism | Open an existing photo through `photos`; verify originals and the existing SQLite index are on the expected mounts. |
| Sharry | Retrieve an existing share through `share` and send a test mail. Check that signup is closed. |
| Overseerr | Open an existing request through `media`. Check that the data is still in Overseerr. |
| Plex `32400` | Play an item from the same library through the existing endpoint. Check the bound transcode claim and the device access used before cutover. |
| MQTT `1883` | Publish and subscribe with the existing clients and endpoint. Use a disposable topic. |
| SFTPGo | Open the UI. Use authenticated WebDAV on `webdav`. Transfer a disposable file via the previously working native SFTP endpoint; do not test native SFTP through the removed HTTP host. |
| Immich | Upload through the HTTPS host with a transfer that takes more than 60 seconds. Verify the asset appears in the existing library and the external photos remain read-only. |
