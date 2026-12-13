# Traefik host checklist

Use this list with the [edge operations note](traefik-operations.md). Repeat the
checks at S1, S2, the rollback to S1, and the second cutover to S2. Rafa must
capture a separate live inventory before deploying the final Epic revision.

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
