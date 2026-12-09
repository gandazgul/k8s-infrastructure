# Rafag Fedora 45 downgrade disposition — 2026-12-08

Status: **REVIEW FINDINGS / PROPOSED POLICY, NOT EXECUTION APPROVAL**.
Production remains on `stable/rafag`; these documents live on the unwatched
`test/rafag-fedora45-security` branch. No installed package changed.

## Result: the ten items are classified, not blindly accepted

Nine have newer Fedora 45 builds already in **updates-testing**:

- freeipa-client, freeipa-client-common, freeipa-common, freeipa-selinux,
  python3-ipaclient, python3-ipalib: `0:4.13.7-2.fc45`.
- cups-filesystem (noarch), cups-libs (x86_64): `1:2.4.20-1.fc45`.
- libtevent (x86_64): `0:0.17.4-2.fc45`.

These avoid their nine numerical downgrades and preserve the installed upstream
versions. Package availability is verified via the target repository metadata;
Fedora stable promotion, Bodhi karma and production qualification are NOT
established. No testing repository was persistently enabled. Do not enable all
of updates-testing on this server as an implicit fix.

The tenth, libgsf, is a reviewed **packaging-release transition**, not an
upstream source rollback. Signed source inputs establish that limited result.
It still needs an exact proposed exception and owner review; it is not proof
of binary/runtime equivalence or a general permission to downgrade packages.

## Why the older stable builds are not automatically accepted

- OpenPrinting's exact 2.4.20 release notes contain security fixes in scheduler,
  library and other components. Do not assume the Fedora 45 2.4.19 build has
  every backport without source evidence. This does NOT establish an exposed
  CUPS server on Cerebro: the observed candidates are libs/filesystem packages.
- FreeIPA's official 4.13.7 notes include additional security fixes. Many concern
  server/AD trust components, not an unconfigured client; do not misreport
  Cerebro as running an affected IPA server. The testing build matches the
  newer installed upstream release; the lower stable build's parity remains
  unproven. Inactive SSSD/IPA and missing enrollment files do not authorize
  removing the installed package family.
- libtevent testing matches upstream 0.17.4. The older stable 0.17.2 build is
  not made equivalent by declaring a blanket no-downgrade flag or skipping
  dependencies.

Upstream fixes already exist; no replacement CUPS/FreeIPA/libtevent code or
custom cross-release build was created as part of this review.

## libgsf: signed-source parity evidence

Compared the exact Fedora source packages:

- `libgsf-1.14.61-3.fc44.src.rpm`:
  SHA256 `b8c5193594a3c5d18b4d5362ab5a754372204decc0462d66b1c6323803234957`.
- `libgsf-1.14.61-2.fc45.src.rpm`:
  SHA256 `22eff4fdeb4b68b5fdff8b2ecf2743a9cf7eb31caa6cbefa8d5c6fc6b2df2687`.

Fetched small SOURCE archives over verified HTTPS from Fedora's canonical
package host for analysis, not binary upgrade staging or installation.
Both authenticated successfully before their contents were relied on:

- Fedora 44 source signature verified with the installed RPM trust database.
- The target Fedora 45 source initially reported **NOKEY**, not a bad signature.
  Its key already exists in the installed `fedora-gpg-keys-44-1` package, whose
  file verification passed. Imported that public key into a NEW disposable
  audit-only RPM database and verified the target OpenPGP/header/payload there.
  No system key import, trust change or signature-check bypass occurred.

Each payload contains only `./libgsf-1.14.61.tar.xz` and `./libgsf.spec`:

- Tarball SHA256 is identical:
  `59698b8fdf3db2dae03bb492826168dd9073ff762ccc11e980306aabe97087aa`.
- No additional downstream patch payload is present in either source package.
- Complete spec-body comparison (before `%changelog`) differs ONLY in the
  rpmautospec release counter, 3 versus 2. After normalizing exactly that line,
  the build recipe bytes match; normalized SHA256:
  `7fa57a0c73e5b68e934885f822907011637701f6e5b256079fea2c1a1a37cc25`.
- Changelog representation also differs (the 44 autospec history had an
  unresolvable-merge entry). That does not change the verified upstream tarball
  or recipe. Builds still use different distribution macros/toolchains/libraries.

Thus propose ONLY this triage exception:
`libgsf`, x86_64, `0:1.14.61-2.fc45` from the observed target stable repository.
`rafag-fedora45-libgsf-proposed-exception.json` is a separate review candidate,
NOT the default policy and NOT an owner-approved execution manifest.
The original `rafag-fedora45-downgrade-policy.json` stays empty/deny-by-default.
A new version, source hash or patch set invalidates this review.

## Bounded solver alternatives actually tested (all declined)

All tests retain `--assumeno --best`, the five Kubernetes/runtime exclusions,
RPM query exit/count/hash receipts, signatures/checksums and bounded timeouts.
No `--allowerasing`, `--skip-*` or signature bypass was used.

1. Stable repositories only: original 54 installs / 1249 upgrades /
   **10 downgrades**. Not acceptable as an unreviewed default.
2. Add updates-testing PER COMMAND, with `includepkgs` restricted to EXACTLY
   the nine names above: 54 installs / 1258 upgrades / **one downgrade** (libgsf),
   1266 unique replaced identities, no skipped/removed candidates. All and ONLY
   nine selected actions come from updates-testing. With the proposed libgsf
   policy the file-only triage passes, but `execution_authorized` stays false.
3. Same nine-name restriction, additionally hold installed libgsf: 55 installs /
   1258 upgrades / **zero downgrades**, 1265 replaced identities, no skipped or
   removed candidates. It retains the Fedora 44 libgsf and adds
   `libxml2_2.13-0:2.13.9-4.fc45` as an ABI compatibility library. This is NOT
   inherently safer: mixed-release retention and the added compatibility
   package introduce lifecycle/security/runtime review. Do not adopt it merely
   to get a green numerical downgrade count.

The repository-scoping option was checked in DNF5's installed help and
maintainer docs. Private exact command/transaction receipts are retained outside
Git. No global repo file was changed. Metadata queries included testing/source
repositories only within those invocations; final enabled-repository listing
still excludes updates-testing and source repositories.

## Recommendation and real owner decision

**Recommended default: keep the current working Fedora 44 system and wait for
those nine updated builds to reach Fedora 45 stable, then re-preview using
stable repositories plus the reviewed libgsf release-only exception.**
No schedule or promise of future promotion is implied; recheck when work resumes.

If the owner prefers earlier work, review a **specific nine-package testing
exception**, pinned to the exact listed NEVRAs/repositories/signatures plus
the single libgsf proposal. Do not approve a whole testing-repository upgrade.
This alternative's dependency solve is proven, not its production runtime.
Staging and execution would STILL need the full Fedora 44 prerequisite,
rebaseline, frozen identities/trust, GPU build and independent outage/recovery
approvals from the main procedure. A package-source decision is not permission
for any of those actions.

Do not choose the mixed-release libgsf hold as the default. Do not remove IPA,
weaken validation or rebuild the nine packages merely to bypass stable promotion.
Current hybrid-PQ SSH transport is already in place; this review does not imply
an active compromise or that an emergency untested distro change is required.

## Validation and source limitations

- Added a regression for native DNF's singular `1 package` summary form. Both
  singular and plural counts are now parsed without relaxing action checks.
- 27 synthetic tests pass. Live receipts prove the one- and zero-downgrade
  alternatives without changing the installed inventory or storing an offline
  transaction. Proposed-policy PASS is triage only, not authentication of the log
  or authority to execute it.
- Source web/Bodhi pages returned Anubis challenges; no challenge bypass or
  authenticated-browser takeover. Source-index mirrors also emitted rejected
  checksum/404 warnings; no validation was disabled. Canonical HTTPS downloads
  and verified source signatures supplied the final libgsf proof instead.
- Samba's release-note path returned an administrative 403; did not bypass it.
  Native signed repository metadata/changelogs establish the candidate version,
  not a claim of independent upstream binary qualification.
- An old cups.org page exposed 2019 notes; it was NOT used for current security
  claims. Used the exact OpenPrinting tag and release API instead.
- Early source-inspection attempts had a missing cpio mode and then a `./`
  member-name mismatch. Failed receipts were retained; fixed by verified member
  listing and selective stdout extraction, never executing an RPM spec or build.

Primary public sources opened for this review:

- https://raw.githubusercontent.com/OpenPrinting/cups/v2.4.20/CHANGES.md
- https://api.github.com/repos/OpenPrinting/cups/releases/tags/v2.4.20
- https://www.freeipa.org/release-notes/4-13-7.html
- https://dnf5.readthedocs.io/en/latest/dnf5.conf.5.html (`includepkgs` semantics)

No full environment, private key, source credential or live diagnostic log is
committed. Detailed audit signatures/paths and source archives remain private.
