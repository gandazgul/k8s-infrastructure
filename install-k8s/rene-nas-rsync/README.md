# René’s NAS emergency mirror

The Fedora home control plane (`k8s-control-plane`) pulls the NAS over Tailscale at **3:00 a.m. America/New_York**. The timer does not catch up missed runs. This is a host systemd service, not a Flux workload and not the retired `renepor` cluster. It does not replace the NAS’s own restore backup.

## Mounts

| Host path or private mount | Backing storage | Used for |
| --- | --- | --- |
| `/media/main` | Local ext4 disk (`LABEL=MAINDISK`) | Mirror destination; must already be mounted. |
| `/media/rene-nas-home` | `//<NAS_TAILSCALE_IPV4>/home` | Existing SMB automount; the script reads its source and credentials reference from `/etc/fstab`. |
| `/run/rene-nas-rsync-<mode>/home` | Same SMB `home` share | Reads `Photos/` in Synology Photos Personal Space. |
| `/run/rene-nas-rsync-<mode>/docs` | `//<NAS_TAILSCALE_IPV4>/Documents` | Reads the Synology Drive `Documents` Team Folder. |

Keep one `home` entry in `/etc/fstab` on the control plane. Replace the placeholder with the NAS’s actual Tailscale IPv4 address, not its LAN address. Keep the local main disk’s existing entry. This is the SMB entry pattern:

```fstab
//<NAS_TAILSCALE_IPV4>/home /media/rene-nas-home cifs credentials=/root/rene-nas.cred,vers=3.0,ro,_netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=15s 0 0
```

The credentials file must be owned by root, mode `0600`, and not a symlink. Use a non-admin NAS account with access to both shares. Do not commit the file or the actual NAS address. The service does not depend on the `/media/rene-nas-home` mount being active; it creates its own read-only SMB 3.0 mounts (`nosuid,nodev,noexec`) in a private mount namespace and unmounts them on exit.

## What runs

Each subtree uses the same incremental rsync command, with trailing slashes to copy its contents:

```bash
rsync -rt --omit-dir-times --delete-delay --max-delete=1000 \
  --exclude=Thumbs.db --timeout=180 --stats --info=stats2,name0 \
  -- "$src/" "/media/main/renepor-nas-backup/$sub/"
```

`Photos` and `Documents` go into their respective subdirectories under `/media/main/renepor-nas-backup`, not the original photo or document directories. Deletions go only to the mirror. The limit is **1,000 per subtree per run**, not a rollback: a capped run can already have deleted files up to the limit. The script refuses a missing or empty source, missing or empty seeded destinations, the wrong local mount, or insufficient free space.

## Reinstall or verify on the Fedora host

These files capture the running setup. Do not reinstall on a healthy host just because this directory was added to the repo. For a rebuild, make sure Tailscale and the main disk are up, `rsync` and `cifs-utils` are installed, both SMB shares are reachable, and the two destination folders have been seeded. Do not enable a second writer, including the old `default/rene-nas-pull` Kubernetes CronJob.

Run the following from this directory when the old service is not running and away from the scheduled start:

```bash
sudo install -D -o root -g root -m 0755 rene-nas-rsync /usr/local/libexec/rene-nas-rsync
sudo install -o root -g root -m 0644 rene-nas-rsync@.service rene-nas-rsync.timer /etc/systemd/system/
sudo restorecon /usr/local/libexec/rene-nas-rsync /etc/systemd/system/rene-nas-rsync@.service /etc/systemd/system/rene-nas-rsync.timer
sudo systemd-analyze verify /etc/systemd/system/rene-nas-rsync@.service /etc/systemd/system/rene-nas-rsync.timer
sudo systemctl daemon-reload
sudo systemctl start rene-nas-rsync@preview.service
sudo journalctl -u rene-nas-rsync@preview.service -n 35 -o cat --no-pager
```

The preview adds `--dry-run`. Check for `SOURCES_READY read_only=yes`, an `RSYNC_DONE` line for each folder, and `PULL_DONE mode=preview`. Review projected copies and deletions before enabling the timer.

```bash
sudo systemctl enable --now rene-nas-rsync.timer
systemctl list-timers rene-nas-rsync.timer
sudo journalctl -u rene-nas-rsync@pull.service -n 35 -o cat --no-pager
```

To run the actual mirror manually, use `sudo systemctl start rene-nas-rsync@pull.service`. That applies deletions; use the preview first if in doubt.
