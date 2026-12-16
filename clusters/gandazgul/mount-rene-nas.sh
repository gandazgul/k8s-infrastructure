#!/bin/bash
set -euo pipefail

env_file="$(cd "$(dirname "$0")" && pwd)/secrets.env"
get() {
  awk -v key="$1" 'index($0,key "=")==1 {print substr($0,length(key)+2); n++} END {exit n!=1}' "$env_file"
}
nas=$(get NAS_TAILSCALE_IP)
username=$(get username)
password=$(get password)
[[ $nas =~ ^100\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\.[0-9]{1,3}\.[0-9]{1,3}$ && -n "$username" && -n "$password" ]]

{
  printf 'nas=%q\nusername=%q\npassword=%q\n' "$nas" "$username" "$password"
  cat <<'HOST'
set -euo pipefail
umask 077
# Refuse hosts other than the home control plane with the existing mirror disk.
[[ $(hostname -s) == k8s-control-plane ]] &&
  ip -o -4 address show | awk '$4 ~ /^10\.1\.1\.2\// {found=1} END {exit !found}' &&
  findmnt -nr -M /media/main -t ext4 >/dev/null || {
    echo 'Not the Gandazgul control plane with its main disk mounted.' >&2
    exit 1
  }

cred=/root/rene-nas.cred
for share in home Documents; do
  path="/media/rene-nas-$(echo "$share" | tr 'A-Z' 'a-z')"
  source="//${nas}/$share"
  entry=$(findmnt --fstab -nr -M "$path" -o SOURCE,FSTYPE,OPTIONS || :)
  read -r have fs opts <<< "$entry"
  if [[ -n "$entry" && ( "$have" != "$source" || "$fs" != cifs || ",$opts," != *,ro,* || ",$opts," != *",credentials=$cred,"* ) ]]; then
    echo "Unexpected fstab entry for $path; left it alone." >&2
    exit 1
  fi
done
command -v mount.cifs >/dev/null || dnf -y install cifs-utils
printf 'username=%s\npassword=%s\n' "$username" "$password" | install -m 0600 /dev/stdin "$cred"

for share in home Documents; do
  path="/media/rene-nas-$(echo "$share" | tr 'A-Z' 'a-z')"
  source="//${nas}/$share"
  mkdir -p "$path"
  if ! findmnt --fstab -rn -M "$path" >/dev/null; then
    printf '%s %s cifs credentials=%s,vers=3.0,ro,nosuid,nodev,noexec,_netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=15s 0 0\n' \
      "$source" "$path" "$cred" >> /etc/fstab
  fi
  if ! findmnt -rn -M "$path" -t cifs >/dev/null; then
    timeout 20 mount "$path"
  fi
  [[ $(findmnt -rn -M "$path" -t cifs -o SOURCE) == "$source" ]] &&
    [[ ,$(findmnt -rn -M "$path" -t cifs -o VFS-OPTIONS), == *,ro,* ]]
  echo "Mounted $path read-only."
done
HOST
} | ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 sct 'sudo -n /bin/bash -s'
