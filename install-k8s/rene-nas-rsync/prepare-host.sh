#!/bin/bash
set -euo pipefail

if [[ $# -gt 1 || ( $# -eq 1 && $1 != --cutover ) ]]; then
  echo "Usage: $0 [--cutover]" >&2
  exit 64
fi

# The existing mirror disk is the opt-in. Other clusters have no seeded mirror.
base=/media/main/renepor-nas-backup
[[ -d "$base/Photos" && -d "$base/Documents" ]] || exit 0
[[ $(hostname -s) == k8s-control-plane ]] || {
  echo "The NAS mirror belongs on k8s-control-plane." >&2
  exit 1
}
main_device=$(findmnt -rn -M /media/main -t ext4 -o MAJ:MIN)
[[ -n "$main_device" && $(findmnt -rn -T "$base" -o MAJ:MIN) == "$main_device" ]]
for path in "$base" "$base/Photos" "$base/Documents"; do
  [[ ! -L "$path" ]] || exit 1
done

timer=rene-nas-rsync.timer
service=rene-nas-rsync@pull.service
mark_ready() {
  sudo install -o root -g root -m 0644 /dev/null "$base/.flux-rene-nas-mirror"
}
legacy_idle() {
  case "$(systemctl show --property=ActiveState --value "$service")" in
    inactive|failed) return 0 ;;
    *) return 1 ;;
  esac
}

# On the existing host, keep the legacy schedule until a read-only Flux preview passes.
if systemctl is-enabled --quiet "$timer" || systemctl is-active --quiet "$timer" || ! legacy_idle; then
  if [[ $# -eq 0 ]]; then
    echo "Leaving the legacy NAS mirror in charge until the Flux preview passes."
    exit 0
  fi
  if ! systemctl is-enabled --quiet "$timer" || ! systemctl is-active --quiet "$timer" || ! legacy_idle; then
    echo "The legacy timer must be enabled and running with no active copy before cutover." >&2
    exit 1
  fi
  [[ ! -e "$base/.flux-rene-nas-mirror" && ! -L "$base/.flux-rene-nas-mirror" ]] || {
    echo "The Flux marker already exists; check both schedulers before proceeding." >&2
    exit 1
  }

  preview="rene-nas-preview-$(date +%s)"
  kubectl -n default create job "$preview" --from=cronjob/rene-nas-mirror --dry-run=client -o json |
    jq '
      .spec.ttlSecondsAfterFinished = 3600 |
      .spec.activeDeadlineSeconds = 900 |
      (.spec.template.spec.containers[] | select(.name == "mirror")) |=
        ((.env[] | select(.name == "RENE_MIRROR_MODE") | .value) = "preview" |
         (.volumeMounts[] | select(.name == "mirror") | .readOnly) = true)
    ' |
    kubectl -n default create -f -
  kubectl -n default wait --for=condition=complete "job/$preview" --timeout=15m
  log=$(kubectl -n default logs "job/$preview")
  for expected in 'SOURCES_READY read_only=yes' 'RSYNC_DONE Photos mode=preview' \
    'RSYNC_DONE Documents mode=preview' 'PULL_DONE mode=preview'; do
    grep -Fxq "$expected" <<< "$log" || exit 1
  done
  # Refuse a surprising recopy or bulk deletion on migration.
  awk '
    /^Total transferred file size:/ { n++; gsub(/,/, "", $5); if ($5 > 5368709120) exit 1 }
    /^Number of deleted files:/ { d++; gsub(/,/, "", $5); if ($5 > 100) exit 1 }
    END { if (n != 2 || d != 2) exit 1 }
  ' <<< "$log"
  if ! sudo systemctl disable --now "$timer" || ! legacy_idle || ! mark_ready; then
    sudo rm -f -- "$base/.flux-rene-nas-mirror"
    sudo systemctl enable --now "$timer"
    echo "Cutover did not finish. The legacy timer is still in charge." >&2
    exit 1
  fi
  echo "The Flux NAS mirror now owns the nightly schedule."
  exit 0
fi

if [[ $# -ne 0 ]]; then
  echo "No active legacy timer to migrate. Run without --cutover for a rebuilt host." >&2
  exit 1
fi
sudo modprobe cifs
if ! command -v tailscale >/dev/null; then
  sudo dnf -y install tailscale
fi
sudo systemctl enable --now tailscaled.service
if ! sudo tailscale ip -4 >/dev/null 2>&1; then
  echo "Sign the rebuilt control plane into the existing tailnet for the NAS mirror."
  sudo tailscale up --shields-up --accept-dns=false --accept-routes=false
fi
mark_ready
