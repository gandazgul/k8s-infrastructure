# René’s NAS mirror

From the laptop, run `./clusters/gandazgul/mount-rene-nas.sh`. It uses the `sct` SSH alias and this cluster’s existing `secrets.env` to add and mount two read-only SMB shares on the home Fedora control plane. Tailscale must already be connected. The script refuses a different host or a conflicting mount entry. It can be run again without duplicating `/etc/fstab` entries.

| Host mount | NAS share | Mirror destination |
| --- | --- | --- |
| `/media/rene-nas-home` | `home` (copies `Photos/`) | `/media/main/renepor-nas-backup/Photos` |
| `/media/rene-nas-documents` | `Documents` | `/media/main/renepor-nas-backup/Documents` |

Flux runs the single `default/rene-nas-mirror` CronJob at 3 a.m. Eastern. It skips unchanged files and applies deletions only to the local mirror, up to 1,000 per folder per run. It refuses absent or empty source and destination folders. It does not replace René’s separate recovery backup.

**One-time migration on the current server:** Keep the existing backup running until the new CronJob has reconciled. Stop the old host schedule before making both mounts available to the CronJob. The mount script does not manage that schedule. A rebuilt server needs no legacy migration.
