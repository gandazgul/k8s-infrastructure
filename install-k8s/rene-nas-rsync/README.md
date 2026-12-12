# René’s NAS emergency mirror

The normal Fedora setup runs `prepare-host.sh` from `install-k8s/2-configK8SControlPlane.sh` if the existing mirror disk is present. It checks that `/media/main` is the mounted ext4 data disk, brings up Tailscale, and marks that disk ready for the Flux job. A new tailnet device still needs to be enrolled during bootstrap. No separate systemd backup service or SMB fstab entry is required on a rebuilt host.

Flux installs the Linux SMB CSI driver on the home control plane and runs `default/rene-nas-mirror` at **3 a.m. America/New_York**. The two statically bound SMB volumes use the NAS’s Tailscale address. The backup container has no mount privileges or Kubernetes API token.

| NAS source | Container mount | Home server destination |
| --- | --- | --- |
| `home/Photos` (Synology Photos Personal Space) | `/nas/home/Photos` | `/media/main/renepor-nas-backup/Photos` |
| `Documents` (Synology Drive Team Folder) | `/nas/documents` | `/media/main/renepor-nas-backup/Documents` |

The source volumes are mounted read-only. The job uses incrementally copied files as its baseline, excludes `Thumbs.db`, and mirrors deletions only to the home server, capped at 1,000 per folder per run. The cap is not a rollback. This is an emergency mirror, not a versioned backup; it never targets the original files or the separate rdiff backup.

## Credentials

The gitignored `clusters/gandazgul/secrets.env` holds the private `RENE_NAS_SMB_CONFIG` bundle (base64-encoded JSON with `NAS_TAILSCALE_IP`, `username`, and `password`). Base64 is not encryption. The normal `configure-cluster.sh` seals it separately from the shared, reflected credentials. Commit only `clusters/gandazgul/sealed-secret/ReneNasSmb.yaml`. Its strict scope is `default/rene-nas-smb`. Restore the cluster’s Sealed Secrets controller key on a rebuild or reseal and commit with the new controller’s key as part of the usual secret setup.

## Existing host: one-time cutover

Keep the existing systemd timer until the Flux change reconciles. The CronJob refuses a write without the ready marker on the mirror disk. With the cluster’s admin kubeconfig active on `k8s-control-plane`, run this from the repo:

```bash
./install-k8s/rene-nas-rsync/prepare-host.sh --cutover
```

The script previews both shares with the destination also mounted read-only. It refuses an unexpectedly large transfer or deletion, disables only the legacy timer after the preview passes, and enables writes from the next scheduled Flux run. The older rclone CronJob `default/rene-nas-pull` stays suspended. Do not run two writers.

```bash
kubectl -n default get cronjobs rene-nas-mirror
kubectl -n default get jobs --sort-by=.metadata.creationTimestamp
kubectl -n default logs job/<mirror-job-name>
```

Success includes `SOURCES_READY read_only=yes`, both `RSYNC_DONE` lines, and `PULL_DONE mode=pull`. The live logs include counts, not personal filenames.
