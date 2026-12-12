# René’s NAS emergency mirror

The Fedora control-plane installer runs the Gandazgul host setup if the existing mirror disk is present. It checks that `/media/main` is the mounted ext4 data disk, brings up Tailscale, and marks that disk ready for the Flux job. A new tailnet device still needs to be enrolled during bootstrap. No separate systemd backup service or SMB fstab entry is required on a rebuilt host.

The existing Gandazgul Flux config installs the SMB driver and runs `default/rene-nas-mirror` at **3 a.m. America/New_York**. The two statically bound SMB volumes use the NAS’s Tailscale address. The backup container has no mount privileges or Kubernetes API token.

| NAS source | Container mount | Home server destination |
| --- | --- | --- |
| `home/Photos` (Synology Photos Personal Space) | `/nas/home/Photos` | `/media/main/renepor-nas-backup/Photos` |
| `Documents` (Synology Drive Team Folder) | `/nas/documents` | `/media/main/renepor-nas-backup/Documents` |

The source volumes are mounted read-only. The job uses incrementally copied files as its baseline, excludes `Thumbs.db`, and mirrors deletions only to the home server, capped at 1,000 per folder per run. The cap is not a rollback. This is an emergency mirror, not a versioned backup; it never targets the original files or the separate rdiff backup.

## Rebuild

After Fedora base setup and mounting the existing data disk, use the normal two entry points. Run the first on the server and the second from the cluster-admin checkout with its private settings restored. Use the full checkout on the server so the installer can find its cluster config. Run both from the repo root:

```bash
(cd install-k8s && ./2-configK8SControlPlane.sh gandazgul)
./infrastructure/setup/install-flux.sh gandazgul
```

The NAS address, login and password live in the existing, gitignored `clusters/gandazgul/secrets.env` as `NAS_TAILSCALE_IP`, `username`, and `password`. Use literal dotenv values, not shell quoting. The normal setup seals them into the existing `SealedSecret.yaml` (`kube-system/secrets`), along with the other cluster settings. The SMB driver expects the two lowercase login keys. There is no second Secret or credential file to restore.

## Existing host: one-time cutover

Keep the existing systemd timer until the Flux change reconciles. The CronJob refuses a write without the ready marker on the mirror disk. With the cluster’s admin kubeconfig active on `k8s-control-plane`, run this from the repo:

```bash
./clusters/gandazgul/prepare-host.sh --cutover
```

The script previews both shares with the destination also mounted read-only. It refuses an unexpectedly large transfer or deletion, disables only the legacy timer after the preview passes, and enables writes from the next scheduled Flux run. The older rclone CronJob `default/rene-nas-pull` stays suspended. Do not run two writers.

```bash
kubectl -n default get cronjobs rene-nas-mirror
kubectl -n default get jobs --sort-by=.metadata.creationTimestamp
kubectl -n default logs job/<mirror-job-name>
```

Success includes `SOURCES_READY read_only=yes`, both `RSYNC_DONE` lines, and `PULL_DONE mode=pull`. The live logs include counts, not personal filenames.
