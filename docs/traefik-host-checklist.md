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
