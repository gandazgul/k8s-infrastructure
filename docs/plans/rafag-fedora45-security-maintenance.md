# Rafag Fedora 45 security-maintenance procedure

Status: **DRAFT FOR OWNER REVIEW — NOT APPROVED TO STAGE OR EXECUTE**.
Prepared 2026-12-08 from production `stable/rafag` at
`79ca4bcea188c998ca215b82edfe281c53ec2b19`.
Work branch: `test/rafag-fedora45-security` (not watched by Flux).

## Scope and non-goals

Prepare an auditable Fedora 44 -> 45 path for the existing Cerebro hypervisor,
then an additive SSH transition using the reviewed upstream implementation.
This document is not an executable upgrade runner. Reading it, passing its
receipt checker, or pushing this draft does NOT authorize package downloads,
installation, offline transaction creation, downtime or key migration.

- Production stays on `stable/rafag`; never point Flux at this test branch.
- No wholesale merge from upstream main or its SSH branch. No root reconcile,
  application/image upgrade, storage-owner repair or certificate rotation.
- Preserve Kubernetes/CRI-O 1.36 and their exact installed packages during the
  distribution transaction. Any patch/minor change is a different proposal.
- Keep existing SSH identities and Bitwarden Ed25519 access until every client
  has a tested replacement. Do not enable Strict or delete RSA keys now.
- Traefik is already deployed and Ready. Do not duplicate ingress migration.
- n8n/Grafana persistence, saved kernel default and temporary-snapshot removal
  remain final housekeeping by owner decision. Preserve live group patches and
  the exact n8n digest. Do not silently bundle them into this procedure.

## What was actually verified

No host packages were changed. DNF metadata was refreshed; all solver commands
used `--assumeno` and ended at the expected user-decline prompt. RPM inventory
hashes before/after match and no offline transaction is stored.

The default Fedora 45 solve would replace CRI-O 1.36.7 with 1.32 and cri-tools
1.36 with 1.29: **reject it**. Their former temporary repository definitions
are absent. Kubernetes packages are installed but no Kubernetes/CRI-O repository
files remain. This is not evidence that they can safely be removed or changed.

A normal solve with the five explicit exclusions below, also tested with
`--best`, preserves these packages and proposes 54 installs, 1249 upgrades and
10 downgrades, about 2 GiB inbound. `--no-downgrade` was tried separately and
still produced five FreeIPA-family downgrades plus five skipped candidates and
Python/FreeIPA dependency diagnostics. It is NOT the solution here.

A separate full Fedora 44 prerequisite preview, with the same runtime
exclusions, still proposes **281 upgrades + 12 installs / 657 MiB**. Today's
completed security-only update was not a complete distribution update.
These counts are observations, not a frozen future execution manifest.
Any approved full-44 transaction changes the baseline and invalidates the
current 45 candidate receipt: repeat all subsequent checks.

Target metadata currently selects kernel/devel 7.3.8-300.fc45, NVIDIA
620.85.02, Container Toolkit 1.20.2, OpenSSH 10.6p1, OpenSSL 4.0.3,
libvirt 12.6.0-4 and QEMU 11.1.3. This is much more than an SSH update.

## Explicit downgrade policy — unresolved, deny by default

Follow-up: [package disposition and signed-source audit](rafag-fedora45-downgrade-review.md)
classifies all ten candidates. Nine updated builds exist in Fedora 45 testing;
libgsf source/build-recipe parity is now verified except for packaging counter
and changelog. A separate proposed one-package exception is supplied for review.
The DEFAULT policy below is unchanged and no testing/installation approval is
implied. The earlier stable-only snapshot remains evidence, not a new policy.

`rafag-fedora45-downgrade-policy.json` deliberately has an EMPTY allowlist.
Do not populate it from observed candidates automatically. The offline checker
will reject all current receipts; that is the expected safe result.

The normal protected preview contains these exact proposed regressions:

- FreeIPA family: client, client-common, common, selinux, python3-ipaclient,
  python3-ipalib: installed 4.13.7-2.fc44 -> target 4.13.4-4.fc45.
- cups-filesystem/cups-libs: 2.4.20-1.fc44 -> 2.4.19-4.fc45 (epoch 1).
- libgsf: 1.14.61-3.fc44 -> 1.14.61-2.fc45.
- libtevent: 0.17.4-1.fc44 -> 0.17.2-2.fc45.

Package changelog evidence improves, but does not close, this question:

- Fedora 45 FreeIPA includes the October CVE-2026-14612 and earlier named
  fixes in its changelog, and consolidated post-4.13.4 patches. A lower
  version string alone does not establish a security regression. However,
  the installed December 4.13.7 build has later fixes/rebuilds; parity with
  that build is NOT established by the available changelog text.
- CUPS has an upstream-version difference; libtevent also has an upstream
  difference. libgsf keeps the upstream version but changes release number;
  neither fact by itself proves equal downstream patches.
- IPA/SSSD services are inactive; IPA/SSSD enrollment configuration files were
  absent; RPM reports no direct package requiring freeipa-client. This is
  bounded evidence, NOT proof that the IPA family is unused or safe to remove.

Recommended default: **hold the upgrade** until target package/security parity
is established or the owner approves exact package-specific exceptions after
review. Review applicable Fedora advisories, target source patches and intended
feature use. If retiring IPA is preferred, first produce an exact no-apply
removal preview and an enrollment/authentication impact review, then obtain a
separate approval. Do NOT remove it, disable SSSD, retain Python 3.14 blindly,
mix target RPMs into Fedora 44, or use `--allowerasing` to make the solve pass.

For each approved exception, record the old and target NEVRAs, patch/advisory
rationale and owner decision in the private execution manifest. The tracked
triage allowlist matches `{name, arch, target_evr}` exactly; preserve DNF's epoch
format. The checker cannot grant approval or prove patch parity. A changed
candidate requires review again, even if action counts happen to match.

## Phase 1 — independent operator and fresh read-only preflight

Owner confirmation of working Jetson session, console and Cockpit is already
recorded. Do not re-ask the same confirmations. Refresh actual reachability.
Cerebro is the hypervisor; Jetson is its independent controller. The Lair-hosted
assistant cannot be the sole operator while Lair is down.

From Jetson, prove direct strict trusted SSH + `sudo -n` to Cerebro, without a
Lair jump host. Do not weaken host checks or enable the paused rescue service.
Use one operator and the existing maintenance lock; do not overlap any old job.

Capture privately, with timestamps and hashes:

1. Current 44 release; complete RPM NEVRA inventory; repository identities,
   GPG configuration/trusted keys and effective excludes. No credential output.
2. All five protected package NEVRAs; actual kubeadm/kubelet/CRI-O versions;
   active/boot-enabled state; cluster readiness and runtime health.
3. Root/boot/EFI/device UUIDs and free space; VM UUIDs, inactive XML, disks,
   autostart intent, bridges, guards and all writers. Preserve original domains.
4. Current/saved/available kernels, NVIDIA module vermagic and GPU health;
   Secure Boot state and exact target kernel/devel/driver candidates.
5. Current native backup receipts, snapshot identity/origin/COW health and
   independent recovery media. Keep the VM-backup waiver and crash-consistent
   root limitations explicit; do not claim rehearsed restore coverage.
6. Effective SSH policy and config hashes, source/root stable revision, all
   workload UID/template hashes, live n8n/Grafana group overrides and image pin.

Existing pre-security root backups may not reproduce the current host, and
root includes Lair's active image. NEVER automatically merge/restore that root
snapshot over current guest writes. An old kernel alone does not undo upgraded
userspace. New backup operations, if required, need their exact scope approved.

## Phase 2 — preview only (currently permitted, not staging)

Run on Cerebro, saving complete private stdout/stderr, not pasted secrets.
Example target receipt wrapper, fixed target release and fail-safe timeout:

```bash
receipt="$(mktemp /var/tmp/rafag-f45-preview.XXXXXX)"
chmod 600 "${receipt}"
inventory_marker() {
    label="${1}"
    inv="$(mktemp /var/tmp/rafag-rpm-query.XXXXXX)" || return 1
    if ! rpm -qa >"${inv}" || ! test -s "${inv}" ||
        ! LC_ALL=C sort -o "${inv}" "${inv}"; then
        printf '%s_EXIT=1\n' "${label}"
        rm -f -- "${inv}"
        return 1
    fi
    if ! digest="$(sha256sum "${inv}")" || ! count="$(wc -l <"${inv}")"; then
        printf '%s_EXIT=1\n' "${label}"
        rm -f -- "${inv}"
        return 1
    fi
    printf '%s %s  -\n' "${label}" "${digest%% *}"
    printf '%s_EXIT=0\n%s_COUNT=%s\n' "${label}" "${label}" "${count}"
    rm -f -- "${inv}"
}
{
    inventory_marker RPM_BEFORE || exit 1
    if LC_ALL=C timeout 180 sudo -n dnf --releasever=45 --assumeno --best \
        --exclude=cri-o,cri-tools,kubelet,kubeadm,kubectl \
        system-upgrade download; then
        rc=0
    else
        rc=$?
    fi
    printf 'SOLVER_EXIT=%s\n' "${rc}"
    inventory_marker RPM_AFTER || exit 1
    LC_ALL=C sudo -n dnf system-upgrade status
} >"${receipt}" 2>&1
printf '%s\n' "${receipt}"
```

Expected: exit marker 1 due to explicit user decline, matching before/after
RPM hashes, positive equal inventory counts, successful query markers, and no stored offline transaction. A timeout, package error or
transport failure is NOT that expected result. The wrapper captures evidence;
it does not itself decide the receipt is safe.

Copy the nonsecret receipt to the reviewer and run this FILE-ONLY triage tool:

```bash
python3 scripts/check-fedora45-preview.py target45-preview.txt \
    --downgrade-policy docs/plans/rafag-fedora45-downgrade-policy.json
python3 scripts/test_check_fedora45_preview.py -v
```

The checker never invokes DNF/SSH or changes the system. It rejects incomplete
receipts, failed/empty inventories, inventory drift, protected-package changes
(including replacements/obsoletions), inconsistent unique replacement-identity counts, removals, skips/problems
and unapproved exact downgrade targets. It is a conservative English DNF5 text
triage aid, NOT an authoritative solver/manifest parser or cryptographic proof.
DNF can reference one old NEVRA from multiple new split packages; replacement
summary checks therefore count unique old identities while inspecting every
replacement reference for protected names.
Manual review of all actions, dependency closure and exact package identities
is mandatory; unfamiliar output must not be waved through. Even a passing
result always says `execution_authorized: false`.

Before proposing the full Fedora 44 prerequisite, use its OWN `--assumeno`
preview with releasever 44 and identical exclusions. Do not feed that update
receipt to a checker expecting the target-release SOLVER_EXIT format. Review
service restart effects and a separate maintenance window before any install.

## Phase 3 — exact transaction and staging approval (NOT granted)

Stop here until the owner reviews the resolved package policy and approves
specified actions. No broad OS/SSH script invocation is part of preparation.

- First approve and complete any required full-44 transaction independently,
  with exact identities, service effects and verified return. Rebaseline 45.
- Freeze approved target candidate NEVRA/action/repository/SHA256/signature
  manifest and before-installed inventory. Review every removal/obsoletion,
  exact downgrade exception and crypto-policy/default change.
- Preserve all five protected NEVRAs. No implicit K8s/CRI-O minor upgrade or
  Fedora replacement. A later runtime patch-repository restoration is separate.
- Stage only with explicit approval; keep GPG checks enabled. Do not let a
  `-y` accept an unfamiliar repository key. Recheck target repo/key trust.
- `system-upgrade download` WITHOUT `--assumeno` is **staging**, creates stored
  offline state and downloads packages: it is not the preview above. Do not
  run it now. No `--skip-broken`, `--skip-unavailable`, `--allowerasing`,
  `--ignore-*` or signature bypass. Do not treat `--no-downgrade` as a fix.
- After any approved stage, inspect exact stored transaction, installed
  inventory equality, signatures and remaining disk/boot space. Never queue
  a reboot automatically or rerun an uncertain transaction to recover output.

## Phase 4 — GPU/build and outage approval gates (NOT granted)

NVIDIA's exact 620.85.02 support list includes TITAN RTX (1E02). That clears
hardware-family availability, not module ABI or container functionality.
Fedora is not in the Container Toolkit tested-platform table; other Linux
releases can work, but no Fedora 45 certification is claimed here.

Before proposing a production boot, validate the exact Fedora 45 kernel/devel,
akmod source/toolchain and target initramfs in an isolated target-userspace
build environment, or document that this remains unverified and STOP. Do not
claim current Fedora 44 akmods or an installed RPM proves the target build.
Provisioning such an environment/images is a separate authorized step, not
performed by this draft. A successful isolated build cannot prove physical
GPU loading or container operation; those need post-boot acceptance.

A release upgrade applies offline and changes the build userspace. Do not
promise a current-host pre-upgrade akmods invocation validates an as-yet
uninstalled target. The final operator must review the native offline
transaction/scriptlets and the point at which kernel-module/initramfs checks
can actually execute. There is no turnkey reboot runner in this draft.

The separately approved outage plan must have:

1. Durable host-owned, exclusive, single-use execution and independent Jetson
   receipts, with baseline identity and all original mount/guest checks.
2. Original guests gracefully shut down and positively inactive; bounded
   abort, no force-off. Preserve Lair autostart and Workbench manual-start intent.
3. Coordinated native application/database/etcd shutdown. Reuse the verified
   maintenance lessons: Qdrant child identity, native clean DB exits, runtime
   timeout force fallback ONLY for specifically approved non-database apps.
   Old approvals/scripts are NOT authority to repeat another outage.
4. Exact stored offline upgrade replay and native outcome observation. Distinct
   stop/queue/reboot approvals and receipts; an uncertain reboot acknowledgment
   must not trigger a second request. Do not weaken/replace libvirt guards.
5. Old kernel/initramfs/recovery entry retained and reviewed target-boot intent.
   Keep saved-default housekeeping separate. Confirm target module/initramfs
   evidence before declaring readiness; do not rely on a userspace rollback
   from selecting the old kernel after a failed distro transaction.
6. Explicit local-console/rescue escalation for offline-upgrade failure. No
   automatic root rollback, VM recreation, stale-disk boot or snapshot merge.

## Phase 5 — acceptance before promoting any SSH policy

After an independently supervised approved return, verify ALL of:

- Fedora 45 installed identities match frozen transaction, with the original
  five runtime package NEVRAs retained and no unexpected actions.
- Target boot/kernel, boot entries and mount UUIDs; no new failed units.
- Matching NVIDIA vermagic/load, `nvidia-smi`, toolkit and actual GPU workload
  from the original Kubernetes runtime. No driver success inferred from SSH.
- Kubelet/CRI-O/API/etcd, node Ready, data services clean, all active workloads
  Ready and original ingress/health probes. Preserve historical Pod evidence.
- Original Lair and Workbench UUID/XML/disks/network/startup intent and guest
  reachability. Workbench start is explicit after mount/identity validation.
- Production Flux still stable, n8n/Grafana live groups/digest and data ownership
  unchanged, owner-facing application/Discord acceptance. No redundant override
  removal, data rewrite or image migration to force readiness.
- New strict trusted SSH connections through existing keys, crypto-policy and
  effective-policy comparison, and stale-library scans. Do not rotate keys as
  part of proving that the distribution upgrade succeeded.

Record full results or an exact blocker. A launch, active unit, source Ready or
node Ready is not overall acceptance. Do not install/reboot again merely to
collect missing evidence.

## Reuse upstream SSH work; do not duplicate it

Upstream reference: `epic/ssh-pq-crypto-hardening` at
`a5b1772724bfe403db14775036480089e0e86c4a` (unchanged at draft refresh).
The four `install-k8s/ssh/` files and tested client findings are already there.
Do not reimplement Transition, host-key generation, staged real-include
validation, recovery socket or client compatibility guide from scratch.

Carry only narrowly reviewed corrections in a later patch, not applied here:

- Separate packages from config application; OS/capability/config/identity
  checks before ANY mutation. Do not run upstream upgrade-before-preflight.
- Immutable versioned backup instead of deleting `backup/previous`.
- Locked host-owned timed rollback with owner-visible commit/cancel receipt.
- Preserve actual effective algorithm lists; `^` prepends to built-in defaults,
  not a proof that Fedora's current policy is unchanged. Assert host-key AND
  PubkeyAcceptedAlgorithms deltas exactly, not just first key-exchange entry.
- Force-test new KEX, host signature and intended user signature independently,
  plus old-key fallback, on fresh nonmultiplexed sessions before rollback cancel.
- Preserve every old identity until all real clients/automation have a result.

The branch already records Bitwarden limitations, a Homebrew 10.6p2 hybrid-key
test and ConnectBot observations. Those are upstream device/operator results,
not tests of Rafa's clients. Bitwarden Ed25519 is a compatible classical
signature, not PQ authentication. Do not reproduce unsupported ECDSA imports
or inherit the upstream unencrypted Resilio-synced private-key custody choice.
New key custody and per-purpose key migration require explicit review.

## Go/no-go ledger

- [x] Production stable branch isolated and Ready; test branch unwatched.
- [x] Corrected protected `--best --assumeno` preview evaluated, no host install.
- [x] Offline receipt triage and synthetic rejection tests supplied.
- [ ] Full-44 prerequisite reviewed/approved/applied/rebaselined separately.
- [ ] Exact ten downgrade exceptions/patch parity resolved and owner reviewed.
- [ ] Frozen target identities/trust/signatures reviewed; staging approved.
- [ ] Exact target-userspace NVIDIA build/initramfs evidence obtained.
- [ ] Updated independent recovery procedure and native offline path rehearsed.
- [ ] Exact outage/reboot authority and owner-return acceptance recorded.
- [ ] Upstream SSH safety corrections implemented/tested in a separate patch.

**Current result: NO-GO for installation. The preparation artifact is complete;
open execution prerequisites remain explicit, not silently waived.**

## Sources and evidence

- DNF5 maintainer workflow/options:
  https://dnf5.readthedocs.io/en/latest/commands/system-upgrade.8.html
- CRI-O packaging/minor-version guidance:
  https://github.com/cri-o/packaging and https://github.com/cri-o/cri-o/blob/main/install.md
- Exact GPU-family list:
  https://download.nvidia.com/XFree86/Linux-x86_64/620.85.02/README/supportedchips.html
- Toolkit qualification limits:
  https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/supported-platforms.html
- OpenSSH stable signature behavior: https://www.openssh.com/releasenotes.html
- Bitwarden supported agent key types: https://bitwarden.com/help/about-ssh/

Private full before/after inventories, logs, rollback backups and credential-
bearing configuration remain OUTSIDE Git. Store only sanitized summaries,
reference commit IDs and review tools here. Do not commit live environment,
PKI, tokens, key material or full application diagnostic logs.
