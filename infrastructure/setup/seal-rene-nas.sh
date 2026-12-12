#!/bin/bash
set -euo pipefail
umask 077

if [[ $# -ne 3 ]]; then
  echo "Usage: $0 secrets.env kubectl-context output.yaml" >&2
  exit 64
fi
secret_file=$1
context=$2
output=$3
tmp=$(mktemp "$output.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT

# Never export the bundle or write a decrypted Kubernetes Secret to disk.
awk -F= '
  $1 == "RENE_NAS_SMB_CONFIG" { print substr($0, index($0, "=") + 1); n++ }
  END { if (n != 1) exit 1 }
' "$secret_file" |
jq -eR '
  @base64d | fromjson |
  select(.NAS_TAILSCALE_IP | test("^100\\.(6[4-9]|[7-9][0-9]|1[01][0-9]|12[0-7])\\.[0-9]{1,3}\\.[0-9]{1,3}$")) |
  select(.username | type == "string" and length > 0) |
  select(.password | type == "string" and length > 0) |
  {
    apiVersion: "v1", kind: "Secret", type: "Opaque",
    metadata: {name: "rene-nas-smb", namespace: "default"},
    data: {NAS_TAILSCALE_IP: (.NAS_TAILSCALE_IP | @base64),
           username: (.username | @base64), password: (.password | @base64)}
  }
' 2>/dev/null |
kubeseal --context "$context" --scope strict -o yaml > "$tmp"

kubeseal --context "$context" --validate < "$tmp"
chmod 0644 "$tmp"
mv -f -- "$tmp" "$output"
