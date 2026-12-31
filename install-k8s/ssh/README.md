# SSH config for the Fedora host

This directory owns the sshd config of the Fedora host. The owner deploys it
from the workstation, and the bootstrap script installs it on a new host. No
Flux workload changes the host SSH config.

The current state is **Strict**. Strict replaced the temporary Transition state
(`00-transition.conf`). One drop-in, `sshd_config.d/00-hardening.conf`, holds
the policy. The scripts read the expected values from that file, so it is the
only place to change the policy.

## The Strict policy

| Setting                           | Strict value                                                                  | Why                                                                                                                                                                                       |
|-----------------------------------|-------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Key exchange (`KexAlgorithms`)    | `mlkem768x25519-sha256`, `mlkem768nistp256-sha256`, `mlkem1024nistp384-sha384` | The key exchange makes the session keys. A classical key exchange can be broken later from recorded traffic by a quantum computer. All three ML-KEM hybrids that Fedora 45 ships are allowed. |
| Host keys (`HostKey`, `HostKeyAlgorithms`) | `ssh-mldsa44-ed25519`, `ecdsa-sha2-nistp384`                          | The host key proves the server to the client. ML-DSA44-Ed25519 is post-quantum. P-384 is for clients that do not know the ML-DSA name, for example Apple's ssh 10.5.                       |
| Login keys (`PubkeyAcceptedAlgorithms`) | `ssh-mldsa44-ed25519`, `ecdsa-sha2-nistp384`, `ssh-ed25519`, `rsa-sha2-512`, `rsa-sha2-256` | A login key signs once during the login. Recorded traffic does not let an attacker log in later, so Ed25519 (FIPS 186-5 approved) stays allowed. Bitwarden holds RSA-4096 keys, so the two RSA signature types are allowed. Policy: RSA keys must be 4096 bits or larger; sshd cannot enforce a size, only the algorithm name. DSA and P-256 keys are refused. |
| CA signatures (`CASignatureAlgorithms`) | `ssh-mldsa44-ed25519`, `ecdsa-sha2-nistp384`                             | The same types as the host keys.                                                                                                                                                         |
| Ciphers                           | `aes256-gcm@openssh.com`, `aes128-gcm@openssh.com`                            | AES-GCM only. ChaCha20 is refused.                                                                                                                                                        |
| MACs                              | `hmac-sha2-512-etm@openssh.com`, `hmac-sha2-256-etm@openssh.com`               | SHA-2 encrypt-then-MAC only. AES-GCM does not use a separate MAC.                                                                                                                         |
| Login methods                     | `AuthenticationMethods publickey`; password, keyboard-interactive and GSSAPI off | Public key is the only login method. Cockpit still uses a PAM password login over HTTPS.                                                                                                |
| GSSAPI key exchange               | `GSSAPIKeyExchange no`                                                        | Fedora's GSSAPI key exchange adds classical `gss-*` key exchanges outside `KexAlgorithms`.                                                                                                |
| Root login                        | `PermitRootLogin no`                                                          | Log in as a normal user and use `sudo`.                                                                                                                                                   |

The file sorts before Fedora's `40-redhat-crypto-policies.conf` and
`50-redhat.conf`. sshd keeps the first value that it reads for most keywords,
so the values of `00-hardening.conf` win. `HostKey` adds to a list. When it is
set, sshd loads only the listed files. The legacy host-key files (Ed25519,
P-256, RSA) can stay on disk, and Fedora's `sshd-keygen@` can make them again.
sshd does not load or offer them.

The system-wide crypto-policy stays `DEFAULT`. It continues to control OpenSSL,
dnf, kubelet, CRI-O and outbound TLS on the host.

## Files

| File                               | Purpose                                                                                                                                       |
|------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------|
| `sshd_config.d/00-hardening.conf`  | The Strict drop-in. The apply installs it as `/etc/ssh/sshd_config.d/00-hardening.conf`.                                                      |
| `apply-ssh-config.sh`              | Runs on the host. Upgrades packages, checks capabilities, makes host keys, validates, checks login keys, installs, reloads, restores.         |
| `deploy-ssh-config.sh`             | Runs on the workstation. Keeps a recovery connection, runs the apply, proves a new login, restores on failure.                               |
| `mac-prefer-homebrew-ssh.sh`       | Runs on the Mac. Puts Homebrew `bin` first in the PATH that launchd gives to GUI apps, so apps such as Rex use Homebrew ssh.                  |

## Two entry points, one apply

`apply-ssh-config.sh` is the only installer. Two scripts call it:

| Entry point                            | Where it runs                       | Protection                                                                                                   |
|----------------------------------------|-------------------------------------|--------------------------------------------------------------------------------------------------------------|
| `deploy-ssh-config.sh <destination>`   | The workstation, for a running host | Recovery connection, a new test login, automatic restore when the test login fails, and the login-key gate. |
| `1-fedoraPostInstall.sh` (bootstrap)   | A local shell on a new host         | The login-key gate. The current session stays open after `systemctl reload sshd`.                            |

Prerequisites for both:

1. A way to get to the host without SSH: the physical console or Cockpit
   (`https://<host>:9090`). Cockpit uses a PAM password login over HTTPS, so it
   does not depend on SSH keys.
2. Fedora 45 or later, and an account with `sudo` rights. The apply refuses to
   run as root.
3. A login key of an allowed type (`ssh-mldsa44-ed25519`, `ecdsa-sha2-nistp384`
   or `ssh-ed25519`) in `~/.ssh/authorized_keys` of the account that runs the
   apply. See [The login-key gate](#the-login-key-gate).

For the deploy, the workstation `ssh` must also support the PQ key exchange.
The deploy uses it for the test login:

```bash
ssh -Q kex | grep -x mlkem768x25519-sha256
```

If the login key is in the Bitwarden SSH agent, keep Bitwarden unlocked during
the deploy. The test login uses `BatchMode=yes`. A locked vault fails the test
login, and the deploy then restores the previous config. That restore is safe,
but it is a false failure.

## The login-key gate

Strict refuses RSA, DSA and P-256 login keys. Before the apply changes the live
config, it reads the effective `PubkeyAcceptedAlgorithms` of the candidate
config and checks the `authorized_keys` files:

- If `~/.ssh/authorized_keys` of the account that runs the apply has no key of
  an allowed type, the apply stops with exit code 1. It shows the allowed types
  and the file. The live config does not change.
- For each other account with a login shell and an `authorized_keys` file that
  has no allowed key, the apply shows
  `WARNING: <account>: no allowed login key; SSH login stops` and continues.

The gate reads the key type in front of the base64 key. A line with options
before the key type (for example `from="10.1.1.0/24" ssh-ed25519 AAAA...`)
counts by its key type.

**Tested result:** a temporary `wheel` account with only an RSA key and a P-256
key ran the apply. The apply stopped with exit code 1 before the install. The
drop-in timestamps and `sshd -T` did not change, and sshd did not reload.

## Deploy

Run this from the repository root on the workstation. The destination is any
name that `ssh` accepts, for example a `Host` alias from `~/.ssh/config`:

```bash
install-k8s/ssh/deploy-ssh-config.sh <ssh-destination>
```

A host that never ran Transition offers only its old host keys before the
deploy. Make the new host keys and add them to the `known_hosts` of the
clients first, or the test login fails and the deploy restores the previous
config. [Upgrade the rafag host to Fedora 45 and Strict SSH](../../docs/rafag-host-strict-ssh.md)
shows the steps, including the upgrade to Fedora 45.

The deploy does these steps:

1. Opens a **recovery connection** with the current sshd config and keeps it
   open. A reload of sshd does not stop existing sessions.
2. Copies `apply-ssh-config.sh` and `sshd_config.d/` to a temporary directory
   on the host.
3. Runs `apply-ssh-config.sh` on the host. `sudo` can ask for your password.
   The apply script:
   1. Upgrades `openssh`, `openssh-server`, `openssh-clients`, `openssl`,
      `openssl-libs` and `crypto-policies` from the `fedora` and `updates`
      repositories only, so `-y` cannot accept the GPG key of a third-party
      repository. Then it shows the installed `openssh-server` and `openssl`
      versions and the system crypto-policy.
   2. Stops if the host is not Fedora 45 or later, or if OpenSSH does not
      support `mlkem768x25519-sha256` and `ssh-mldsa44-ed25519`.
   3. Makes `/etc/ssh/ssh_host_mldsa44_ed25519_key` and
      `/etc/ssh/ssh_host_ecdsa_nistp384_key` only if they do not exist. A
      repeated deploy keeps the same host keys and fingerprints.
   4. Copies the live `/etc/ssh/sshd_config` and `/etc/ssh/sshd_config.d/` into
      a temporary directory, removes the managed drop-ins
      (`00-transition.conf`, `00-hardening.conf`) from the copy, adds the
      bundle drop-in, and runs `sshd -t` on the copy. Then it compares each
      keyword line of the drop-in with the effective value in `sshd -T`, and
      the effective `HostKey` set with the `HostKey` lines. If a value is
      different, it shows the expected and the effective line and stops. The
      live config does not change.
   5. Runs the [login-key gate](#the-login-key-gate).
   6. Saves the managed drop-ins in `/var/lib/ssh-config-backup/previous/`,
      installs `00-hardening.conf`, removes `00-transition.conf`, runs
      `sshd -t` on the live config, and reloads sshd.
   7. Shows the fingerprints of the two host keys.
4. Logs in again on a new, non-multiplexed connection with `BatchMode=yes` and
   `KexAlgorithms=mlkem768x25519-sha256`. It shows the negotiated key exchange,
   the server host key and the authentication result.
5. If that login fails, it restores the previous drop-ins through the recovery
   connection, reloads sshd, and tries a new login again. The deploy then exits
   with a non-zero status.

The restore puts back the previous sshd drop-ins only. It does not undo the
package upgrade.

If the restore or the second login also fails, the deploy keeps the recovery
connection open and shows the command to open a shell on it. Keep that
terminal open and repair sshd from it, from the console or from Cockpit.

**Tested result (2026-12-06, Fedora 45, OpenSSH 10.6p1):** the deploy over
Transition exited 0. `00-hardening.conf` on the host is identical to the repo
file, `00-transition.conf` is gone, and the host-key fingerprints did not
change. The apply warned about the two accounts that have only RSA keys.

## Bootstrap

`install-k8s/1-fedoraPostInstall.sh` runs `./ssh/apply-ssh-config.sh` after the
fail2ban step and before the HDD prompt. If the apply fails, the bootstrap
stops. Put an allowed login key in `~/.ssh/authorized_keys` before you run the
bootstrap. The steps before the apply are safe to run again.

**Tested result:** `cd ~/install-k8s && ./ssh/apply-ssh-config.sh`, the command
that the bootstrap runs, exited 0 on the Strict host. `sshd -T` and the
host-key fingerprints were identical to the deploy result. A full bootstrap
run was not done, because the script adds lines to `/etc/fstab` and
`/etc/sudoers`.

## Host-key trust

Strict offers only two host keys: ML-DSA44-Ed25519 and ECDSA P-384. A client
that knows only the old Ed25519, P-256 or RSA host key of the host cannot
connect until it has one of the new keys. Share fingerprints only by a trusted
path. Never copy a host private key (`/etc/ssh/ssh_host_*_key`) off the host,
and never commit one.

Use one of these trusted paths to get the fingerprints:

- The deploy output. The recovery connection already verified the host with a
  host key that you trust, so the fingerprints that it shows are trusted.
- The Cockpit terminal or the physical console:

  ```bash
  for key in /etc/ssh/ssh_host_mldsa44_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_nistp384_key.pub; do
      ssh-keygen -l -f "${key}"
  done
  ```

Send the fingerprints to the other user by a channel that you both trust, for
example an end-to-end encrypted chat or in person. Do not send them by email
only.

**Known limit: Apple's ssh 10.5 can use only the P-384 host key.** OpenSSH 10.5
and earlier (for example the macOS `/usr/bin/ssh`) know only the old name
`ssh-mldsa44-ed25519@openssh.com`, not `ssh-mldsa44-ed25519`. If `known_hosts`
does not have the P-384 key under the name that the client looks up, the login
fails with a host-key error, not an authentication error.

An OpenSSH client can learn new host keys by itself (`UpdateHostKeys`) after a
login that a known host key verified. It does not learn them when:

- The client does not know the key type (see the limit above).
- `known_hosts` has the same host key under more than one name, for example the
  IP address and the hostname. `ssh -vvv` then shows
  `host key found matching a different name/address, skipping UserKnownHostsFile update`.

In these cases, add the keys by hand. Get them over a session that a host key
you already trust verified. That makes the keys trusted. Use the name that the
client looks up, for example `[host.example]:22222` for a port that is not 22:

```bash
ssh <host> cat /etc/ssh/ssh_host_mldsa44_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_nistp384_key.pub \
    | awk -v name='<known-hosts-name>' '{ print name, $1, $2 }' >> ~/.ssh/known_hosts
```

To see the keys that a client knows, and to compare them with the trusted
fingerprints, run this on the client:

```bash
ssh-keygen -l -F <known-hosts-name>
```

## Check packages and algorithms

Run these on the host:

```bash
rpm -q openssh-server openssl
dnf check-update --repo=fedora,updates openssh-server openssl   # exit code 0 means no pending update
update-crypto-policies --show             # must show DEFAULT
ssh -Q kex                                # shows the key exchange names of this build
ssh -Q HostKeyAlgorithms | grep -x ssh-mldsa44-ed25519
sudo sshd -T | grep -iE '^(kexalgorithms|hostkeyalgorithms|pubkeyacceptedalgorithms|ciphers|macs|hostkey) '
sudo fail2ban-client status sshd          # fail2ban still protects sshd
```

Run this on a client to see what it negotiates with the host:

```bash
ssh -v <host> true 2>&1 | grep -E 'kex: algorithm:|Server host key:|Authenticated to'
```

**Tested refusals (from the Mac on the LAN):** a forced
`KexAlgorithms=curve25519-sha256` fails with no matching key exchange method.
A forced ChaCha20 cipher fails with no matching cipher. Forced Ed25519 or RSA
host keys fail with no matching host key type. A password login fails, and the
server lists only `publickey`. An RSA login key is not sent: the server's
`server-sig-algs` list has no RSA type, so OpenSSH 10.6 shows
`Skipping ssh-rsa key ... corresponding algorithm not supported by server`. A
P-256 login key is refused, and the server log shows
`signature algorithm ecdsa-sha2-nistp256 not in PubkeyAcceptedAlgorithms`.

## Client setup

### Readiness checklist

Before you deploy Strict to a host, make sure that each client can log in with
the Strict values. Run the check against the current config of the host. Do
not mark a client ready if you did not test it.

- [ ] The client has a login key of an allowed type, and its `.pub` line is in
      `~/.ssh/authorized_keys` on the host.
- [ ] `known_hosts` of the client has the P-384 or the ML-DSA44-Ed25519 host
      key under the name that the client looks up (see
      [Host-key trust](#host-key-trust)).
- [ ] An OpenSSH client logs in with the Strict values forced on the client
      side:

      ```bash
      ssh -v -o KexAlgorithms=mlkem768x25519-sha256 \
          -o Ciphers=aes256-gcm@openssh.com,aes128-gcm@openssh.com \
          -o HostKeyAlgorithms=ssh-mldsa44-ed25519,ecdsa-sha2-nistp384 \
          -o PubkeyAcceptedAlgorithms=ssh-mldsa44-ed25519,ecdsa-sha2-nistp384,ssh-ed25519 \
          <host> true 2>&1 | grep -E 'kex: algorithm:|Server host key:|Authenticated to'
      ```

      For Apple's ssh 10.5, use `-o HostKeyAlgorithms=ecdsa-sha2-nistp384`.
- [ ] Each account that must keep SSH access has an allowed key. The apply
      warns about the other accounts.
- [ ] The console or Cockpit works, in case the deploy fails.

### Mac: Bitwarden SSH agent

The Mac logs in to the Fedora host with the Ed25519 key in the Bitwarden SSH
agent (`gandazgul - dumbhome`). Bitwarden holds only Ed25519 and RSA keys, so
Ed25519 is the allowed login key type for the Mac.

The `sct` and `10.1.1.2` entries in `~/.ssh/config` use the agent and the
public key of the Bitwarden key:

```text
IdentityAgent "~/Library/Containers/com.bitwarden.desktop/Data/.bitwarden-ssh-agent.sock"
IdentityFile ~/.ssh/dumbhome_bitwarden.pub
IdentitiesOnly yes
```

To see the keys in the agent:

```bash
SSH_AUTH_SOCK=~/Library/Containers/com.bitwarden.desktop/Data/.bitwarden-ssh-agent.sock ssh-add -L
```

`known_hosts` must have the P-384 host key under both names that the Mac looks
up (`[gandazgul.clusters.dumbhome.uk]:22222` and `10.1.1.2`), because Apple's
ssh 10.5 can use only that host key.

The `Host 10.1.1.*` entry adds `carlos_rsa`. `IdentityFile` adds across
matching `Host` blocks, so ssh can offer the RSA key after the Bitwarden key.
The RSA key is refused, but the Bitwarden key is offered first.

**Tested result:** Homebrew ssh 10.6p2 and Apple's `/usr/bin/ssh` 10.5 log in
to `sct` and `10.1.1.2` with `mlkem768x25519-sha256`, AES-GCM, the P-384 host
key and the Bitwarden Ed25519 key, with no weak-crypto warning. Both use the
P-384 host key, because `known_hosts` has that key for the host. The Rex app
opens a session on `sct`.

During Transition, the Mac used an ML-DSA44-Ed25519 file key, because
Bitwarden cannot import a P-384 key. Apple's ssh cannot load that key type, so
Rex could not log in. Strict allows Ed25519 login keys, and the file key is
retired.

### Mac: Homebrew ssh for GUI apps

Homebrew OpenSSH 10.6 or later prefers the ML-KEM key exchange. Apple's
`/usr/bin/ssh` 10.5 also logs in, but it prefers `ecdh-sha2-nistp256` for hosts
that offer it. Use Homebrew ssh where you can:

```bash
brew install openssh
"$(brew --prefix)/bin/ssh" -V      # must be 10.6 or later
```

`/usr/bin` is on the macOS Signed System Volume, so `/usr/bin/ssh` cannot be
replaced. GUI apps such as Rex run the `ssh` that they find on the PATH that
launchd gives them, which is `/usr/bin:/bin:/usr/sbin:/sbin`.
`mac-prefer-homebrew-ssh.sh` puts Homebrew `bin` first in that PATH with
`sudo launchctl config user path`:

```bash
install-k8s/ssh/mac-prefer-homebrew-ssh.sh
```

Then log out and in (or restart), and quit and reopen Rex. A second run shows
that the value is already set and changes nothing. A macOS update can reset
the value, so run the script again after each macOS update.

The setting affects every app that you start. Apps that call `ssh`, `git` or
other tools by name get the Homebrew versions first. To undo it, run
`sudo launchctl config user path ""` and log out.

To see which ssh Rex uses while it is connected to `sct`:

```bash
ps -axo comm,args | grep -E 'ssh .*sct'
```

**Tested result:** the first run set the value, and
`/private/var/db/com.apple.xpc.launchd/config/user.plist` stores
`/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin`. The second run showed
"already set" and did not call `launchctl`. The check after a log-out (Rex
runs `/opt/homebrew/bin/ssh`) was not done during the Strict cutover. Before
the log-out, Rex is connected to `sct` through `/usr/bin/ssh`, which proves
that Rex works with Strict.

### Mac: other hosts

Two other hosts use Ed25519 file keys in `~/Documents/dotfiles`
(`mac_studio_ed25519`, `github_ed25519`), made with
`ssh-keygen -t ed25519 -N "" -f <name>`. The Mac Studio (10.1.1.6) runs Apple
OpenSSH 10.5, which names the ML-DSA key type `ssh-mldsa44-ed25519@openssh.com`.
Homebrew `ssh-keygen` makes the other name, so that host gets an Ed25519 key.
GitHub accepts only Ed25519, ECDSA, RSA and security keys. Tested: both log in
with the new key through Homebrew ssh and `/usr/bin/ssh`; Homebrew ssh
negotiates `mlkem768x25519-sha256` with both. Strict does not change the Mac
Studio.

### Android phone: ConnectBot

ConnectBot uses an Ed25519 login key (`Dumbhome - ConnectBot`). Its library
supports the ML-KEM key exchange and AES-GCM.

1. In ConnectBot, generate a key (**Manage Pubkeys > Generate**, type
   Ed25519). Copy its public key and add it to `~/.ssh/authorized_keys` on the
   host.
2. ConnectBot offers only the host-key type that it saved for a host. If it
   saved the old Ed25519 host key, the login fails, and the server journal
   shows `no matching host key type found. Their offer: ssh-ed25519`. For each
   host entry (LAN and public port), delete the saved host key, or delete the
   host entry and make it again.
3. Connect. Compare the fingerprint that ConnectBot shows with the trusted
   fingerprints from [Host-key trust](#host-key-trust) before you accept it.

The public port is not in the fail2ban `ignoreip` list, so failed attempts can
ban the phone for one hour. To remove the ban, run
`sudo fail2ban-client set sshd unbanip <ip>` on the host.

**Tested result:** after the owner deleted the saved host keys, ConnectBot
logged in on the LAN and through the router forward (22222 to 22 on
10.1.1.2). The server journal shows `Accepted publickey ... ED25519
SHA256:Wtri6yiL...` for both. The server offers only ML-KEM key exchanges and
AES-GCM, so the phone negotiated them.

### The other user

Not tested. No other user has logged in with an allowed key yet. Their RSA keys
are refused.

Send the other user these instructions and the trusted host fingerprints:

1. Use OpenSSH 10.6 or later (`ssh -V`).
2. Make a new key. Use `ssh-mldsa44-ed25519` if the client supports it,
   otherwise ECDSA P-384 or Ed25519:

   ```bash
   ssh-keygen -t mldsa44-ed25519      # preferred
   ssh-keygen -t ecdsa -b 384         # or this
   ssh-keygen -t ed25519              # or this
   ```

3. Send only the `.pub` file to the owner. The owner adds it to that user's
   `~/.ssh/authorized_keys` on the host.
4. Log in once and compare the host fingerprint with the trusted fingerprints.
5. Run the client command in
   [Check packages and algorithms](#check-packages-and-algorithms) and send the
   output to the owner.

## Recovery

- During a deploy, the recovery connection and the automatic restore protect
  access. An open session is a recovery path only. It does not prove that sshd
  accepts new logins.
- If sshd does not start, run `sudo sshd -t` in Cockpit or on the console to see
  the error.
- A restore does not undo the package upgrade. Use `dnf history` if you must
  undo it.

## Rollback to Transition

Use the Cockpit terminal, the console or a live session.

**Right after a Strict deploy over Transition**, the backup holds
`00-transition.conf`. Run the restore from the bundle that the deploy used (or
from a copy of `install-k8s/ssh`):

```bash
ls /var/lib/ssh-config-backup/previous/      # must show 00-transition.conf
./apply-ssh-config.sh --restore
```

The restore puts back each managed drop-in from the backup and removes the
managed drop-ins that are not in the backup. So `00-transition.conf` comes back
and `00-hardening.conf` goes away.

**After a later Strict deploy or bootstrap run**, the backup holds
`00-hardening.conf`, so `--restore` gives Strict again. Then:

1. Remove the Strict drop-in. sshd then uses the Fedora defaults, and all
   legacy access works:

   ```bash
   sudo rm /etc/ssh/sshd_config.d/00-hardening.conf && sudo sshd -t && sudo systemctl reload sshd
   ```

2. Deploy from the last commit that has `00-transition.conf`. Find it with:

   ```bash
   git log --diff-filter=D -- install-k8s/ssh/sshd_config.d/00-transition.conf
   ```

   Use the parent of that commit. The old apply script knows only
   `00-transition.conf`, so step 1 must remove `00-hardening.conf` first.
   Otherwise it stays and its values win.

The live rollback was not tested during the Strict cutover. The restore logic
is the same code that the automatic restore of the deploy uses.
