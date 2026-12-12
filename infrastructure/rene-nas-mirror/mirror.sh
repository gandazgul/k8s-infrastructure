#!/bin/sh
set -eu
umask 077
export LC_ALL=C
mode=$RENE_MIRROR_MODE
base=/mirror
fail() { printf '%s\n' "$1" >&2; exit 1; }
has_mount() {
  awk -v path="$1" -v fs="$2" -v opt="$3" '
    $5 == path && index("," $6 ",", "," opt ",") {
      for (i = 7; i <= NF; i++) {
        if ($i == "-") { if ($(i + 1) == fs) found = 1; break }
      }
    }
    END { exit !found }
  ' /proc/self/mountinfo
}
case "$mode" in preview|pull) ;; *) fail BAD_MODE ;; esac
has_mount /nas/home cifs ro || fail PHOTOS_MOUNT_NOT_READ_ONLY
has_mount /nas/documents cifs ro || fail DOCUMENTS_MOUNT_NOT_READ_ONLY
if [ "$mode" = preview ]; then
  has_mount "$base" ext4 ro || fail PREVIEW_DESTINATION_NOT_READ_ONLY
else
  has_mount "$base" ext4 rw || fail DESTINATION_MOUNT_MISSING
  [ -f "$base/.flux-rene-nas-mirror" ] && [ ! -L "$base/.flux-rene-nas-mirror" ] ||
    fail BOOTSTRAP_OR_CUTOVER_REQUIRED
fi
for path in /nas/home/Photos /nas/documents "$base/Photos" "$base/Documents"; do
  [ -d "$path" ] && [ ! -L "$path" ] || fail DIRECTORY_MISSING
done
for sub in Photos Documents; do
  present=$(find "$base/$sub" -mindepth 1 -type f -print -quit 2>/dev/null) || fail DESTINATION_CHECK_FAILED
  [ -n "$present" ] || fail "DESTINATION_BASELINE_MISSING $sub"
done
for root in /nas/home/Photos /nas/documents; do
  present=$(find "$root" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null) || fail SOURCE_CHECK_FAILED
  [ -n "$present" ] || fail SOURCE_APPEARS_EMPTY
done
[ "$(df -Pk "$base" | awk 'NR == 2 { print $4 }')" -ge 524288000 ] || fail DESTINATION_FREE_SPACE_LOW
printf '%s\n' 'SOURCES_READY read_only=yes'
copy() {
  src=$1
  sub=$2
  set -- -rt --omit-dir-times --delete-delay --max-delete=1000 --exclude=Thumbs.db \
    --timeout=180 --stats --info=stats2,name0
  if [ "$mode" = preview ]; then
    set -- "$@" --dry-run
  fi
  printf 'RSYNC_START %s mode=%s\n' "$sub" "$mode"
  if rsync "$@" -- "$src/" "$base/$sub/" >/tmp/rsync-summary 2>/tmp/rsync-error; then
    awk '/^Number of (files|regular files transferred|deleted files):|^Total (file size|transferred file size):/ {print}' /tmp/rsync-summary
    printf 'RSYNC_DONE %s mode=%s\n' "$sub" "$mode"
  else
    rc=$?
    [ "$rc" -ne 25 ] || fail "DELETE_LIMIT_REACHED $sub"
    fail "RSYNC_FAILED $sub exit=$rc"
  fi
}
copy /nas/home/Photos Photos
copy /nas/documents Documents
printf 'PULL_DONE mode=%s\n' "$mode"
