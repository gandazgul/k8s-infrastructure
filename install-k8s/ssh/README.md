# SSH config for the Fedora host

This directory owns the sshd config of the Fedora host. The owner deploys it
from the workstation. No Flux workload changes the host SSH config.

The current state is **Transition**. Transition is temporary compatibility, not
enforcement:

- sshd offers two new host keys first: ML-DSA44-Ed25519
  (`ssh-mldsa44-ed25519`) and ECDSA P-384 (`ecdsa-sha2-nistp384`).
- sshd prefers the post-quantum (PQ) key exchange `mlkem768x25519-sha256`. The
  Fedora 45 DEFAULT crypto-policy already sets this order, so the drop-in does
  not change the key exchange list. The apply stops if the order is different.
- The legacy host keys (Ed25519, ECDSA P-256, RSA), classical key exchange and
  RSA user keys continue to work.
- The system-wide crypto-policy stays `DEFAULT`. It continues to control OpenSSL
  and outbound TLS on the host.

Use Transition to let each client learn the new host keys and move to an
allowed login key (`ssh-mldsa44-ed25519` or `ecdsa-sha2-nistp384`). The Strict
state removes the legacy access later. Do not start Strict before each client
has a verified result in [Client preparation](#client-preparation).

## Files

| File                               | Purpose                                                                                                           |
|------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| `sshd_config.d/00-transition.conf` | The Transition drop-in. The deploy installs it as `/etc/ssh/sshd_config.d/00-transition.conf`.                    |
| `apply-ssh-config.sh`              | Runs on the host. Upgrades packages, checks capabilities, makes host keys, validates, installs, reloads, restores. |
| `deploy-ssh-config.sh`             | Runs on the workstation. Keeps a recovery connection, runs the apply, proves a new login, restores on failure.    |

## Before you deploy

1. Make sure that you can get to the host without SSH: the physical console or
   Cockpit (`https://<host>:9090`). Cockpit uses a PAM password login over
   HTTPS, so it does not depend on SSH keys.
2. Make sure that the host runs Fedora 45 or later and that your account has
   `sudo` rights.
3. Make sure that the workstation `ssh` supports the PQ key exchange. The deploy
   uses it for the test login:

   ```bash
   ssh -Q kex | grep -x mlkem768x25519-sha256
   ```

## Deploy

Run this from the repository root on the workstation. The destination is any
name that `ssh` accepts, for example a `Host` alias from `~/.ssh/config`:

```bash
install-k8s/ssh/deploy-ssh-config.sh <ssh-destination>
```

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
      a temporary directory, adds the candidate drop-in, and runs `sshd -t` on
      that copy. Then it uses `sshd -T` to make sure that the candidate values
      are effective after all includes. If a check fails, the script stops and
      the live config does not change.
   5. Saves the previous managed drop-ins in
      `/var/lib/ssh-config-backup/previous/`, installs the candidate, runs
      `sshd -t` on the live config, and reloads sshd.
   6. Shows the fingerprints of all host keys in the config.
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

## Host-key trust

Transition offers new host keys, so the host fingerprints change for some
clients. Share fingerprints only by a trusted path. Never copy a host private
key (`/etc/ssh/ssh_host_*_key`) off the host, and never commit one.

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

An OpenSSH client can learn the new host keys by itself (`UpdateHostKeys`)
after a login that a known host key verified. It does not learn them when:

- The client does not know the key type. OpenSSH 10.5 and earlier (for example
  the macOS `/usr/bin/ssh`) know only the old name
  `ssh-mldsa44-ed25519@openssh.com`, not `ssh-mldsa44-ed25519`.
- `known_hosts` has the same host key under more than one name, for example the
  IP address and the hostname. `ssh -vvv` then shows
  `host key found matching a different name/address, skipping UserKnownHostsFile update`.

In these cases, add the new keys by hand. Get them over a session that a host
key you already trust verified. That makes the keys trusted. Use the name
that the client looks up, for example `[host.example]:22222` for a port that is
not 22:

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
sudo sshd -T | grep -iE '^(kexalgorithms|hostkeyalgorithms|pubkeyacceptedalgorithms|hostkey) '
sudo fail2ban-client status sshd          # fail2ban still protects sshd
```

Run this on a client to see what it negotiates with the host:

```bash
ssh -v <host> true 2>&1 | grep -E 'kex: algorithm:|Server host key:|Authenticated to'
```

## Client preparation

Record the result for each client. Do not mark a client ready for Strict if
you did not test it.

### Mac: Homebrew OpenSSH with the Bitwarden SSH agent

The macOS `/usr/bin/ssh` (OpenSSH 10.5 with LibreSSL) puts `ecdh-sha2-nistp256`
before `mlkem768x25519-sha256`. The client selects the key exchange, so a login
with it is not post-quantum. It also does not know the `ssh-mldsa44-ed25519`
name. Use Homebrew OpenSSH for logins to the host.

**Tested result (Bitwarden 2026.8.0): Bitwarden cannot hold an allowed key.**
The import of an ECDSA P-384 key failed with "The SSH key type is not
supported". Bitwarden documents Ed25519 and RSA as the only key types of its
SSH agent, and it generates Ed25519 keys only. Bitwarden also has no
ML-DSA support. Steps 3 to 6 below stay valid for a future Bitwarden release.

**Owner decision for the Mac:** the login key is a file key outside Bitwarden:

```bash
ssh-keygen -t mldsa44-ed25519 -C "mac-mldsa44-ed25519" -f ~/Documents/dotfiles/dumbhome_mldsa44
chmod 600 ~/Documents/dotfiles/dumbhome_mldsa44*
ln -s ~/Documents/dotfiles/dumbhome_mldsa44 ~/.ssh/dumbhome_mldsa44
ln -s ~/Documents/dotfiles/dumbhome_mldsa44.pub ~/.ssh/dumbhome_mldsa44.pub
```

The owner chose no passphrase. The folder syncs with Resilio, so every device in
that share holds the private key. Add the `.pub` line to `~/.ssh/authorized_keys`
on the host. In `~/.ssh/config`, the host entries use
`IdentityFile ~/.ssh/dumbhome_mldsa44` and no `IdentityAgent`. ssh tries agent
keys first, so a Bitwarden agent on the same entry would send the Ed25519 key
first. Tested result: Homebrew ssh 10.6p2 logs in with
`mlkem768x25519-sha256`, host key `ssh-mldsa44-ed25519` and this user key. The
macOS `/usr/bin/ssh` 10.5 cannot load the key (`unknown or unsupported key
type`), so tools that call `/usr/bin/ssh` cannot log in to the host.

Two other hosts use Ed25519 file keys in the same folder
(`mac_studio_ed25519`, `github_ed25519`), made with
`ssh-keygen -t ed25519 -N "" -f <name>`. The Mac Studio (10.1.1.6) runs Apple
OpenSSH 10.5, which names the ML-DSA key type `ssh-mldsa44-ed25519@openssh.com`.
Homebrew `ssh-keygen` makes the other name, so that host gets an Ed25519 key.
GitHub accepts only Ed25519, ECDSA, RSA and security keys. Tested: both log in
with the new key through Homebrew ssh and `/usr/bin/ssh`; Homebrew ssh
negotiates `mlkem768x25519-sha256` with both.

1. Install Homebrew OpenSSH and check its version. It must be 10.6 or later:

   ```bash
   brew install openssh
   "$(brew --prefix)/bin/ssh" -V
   ```

2. Check the Bitwarden desktop version in **Bitwarden > About Bitwarden**.
3. Try to put an allowed key in Bitwarden. Make an ECDSA P-384 key, copy the
   private key to the clipboard, and use **New > SSH key > Import key from
   clipboard**. Then delete the local private key file and clear the
   clipboard:

   ```bash
   ssh-keygen -t ecdsa -b 384 -f ~/.ssh/dumbhome_p384 -C "mac-bitwarden"
   pbcopy < ~/.ssh/dumbhome_p384
   ```

4. Make sure that the agent has the key:

   ```bash
   SSH_AUTH_SOCK=~/Library/Containers/com.bitwarden.desktop/Data/.bitwarden-ssh-agent.sock ssh-add -L
   ```

   The output must have a line that starts with `ecdsa-sha2-nistp384`.
5. Add the public key to `~/.ssh/authorized_keys` on the host. Point
   `IdentityFile` in `~/.ssh/config` at the `.pub` file of the new key.
6. Prove that Bitwarden can sign with the allowed key:

   ```bash
   "$(brew --prefix)/bin/ssh" -v -o PubkeyAcceptedAlgorithms=ssh-mldsa44-ed25519,ecdsa-sha2-nistp384 \
       <host> true 2>&1 | grep -E 'kex: algorithm:|Authenticated to|Server accepts key'
   ```

If Bitwarden cannot import the P-384 key or cannot sign with it, record the
Bitwarden version and the error. Then ask the owner to decide about a
user-key-only Ed25519 exception. Do not add the exception without that
decision.

### Android phone: ConnectBot

1. Check the installed ConnectBot version in **Settings > About** or on the
   app store page.
2. In ConnectBot, generate a new key (**Manage Pubkeys > Generate**). Copy its
   public key and add it to `~/.ssh/authorized_keys` on the host. The owner used
   Ed25519 (`Dumbhome - ConnectBot`), because the P-384 key type is not the
   tested path.
3. Connect to the host. Compare the fingerprint that ConnectBot shows with the
   trusted fingerprints from [Host-key trust](#host-key-trust) before you
   accept it.
4. Prove that ConnectBot negotiates the PQ key exchange. Start a one-time debug
   sshd on a spare port on the host. It accepts only the PQ key exchange and
   stops after one connection:

   ```bash
   sudo /usr/sbin/sshd -d -p 2222 -o KexAlgorithms=mlkem768x25519-sha256
   ```

   Connect ConnectBot to port 2222 with the P-384 key. The sshd output must show
   `kex: algorithm: mlkem768x25519-sha256` and an accepted `ecdsa-sha2-nistp384`
   public key. Port 2222 must be reachable from the phone on the LAN.

**Tested result:** the owner logged in with the Ed25519 key through the router
forward (22222 to 22 on 10.1.1.2). The server journal shows
`Accepted publickey ... ED25519 SHA256:Wtri6yiL...` from the public IP. The
owner read the ConnectBot connection log: key exchange `mlkem`, cipher
`chacha20-poly1305`. The server log does not show the key exchange name at the
normal log level, and the debug sshd on port 2222 did not see a phone
connection, so the key exchange comes from the client log only.

If the installed ConnectBot build does not negotiate `mlkem768x25519-sha256`,
use Termux until a ConnectBot release supports it:

```bash
pkg install openssh
ssh -V                                       # must be 10.6 or later
ssh-keygen -t mldsa44-ed25519 -f ~/.ssh/id_mldsa44_ed25519
```

Add the Termux public key to `~/.ssh/authorized_keys` on the host and test it
with the client command in [Check packages and algorithms](#check-packages-and-algorithms).

### The other user

Not tested. No other user has logged in with an allowed key yet.

Send the other user these instructions and the trusted host fingerprints:

1. Use OpenSSH 10.6 or later (`ssh -V`).
2. Make a new key. Use `ssh-mldsa44-ed25519` if the client supports it,
   otherwise ECDSA P-384:

   ```bash
   ssh-keygen -t mldsa44-ed25519      # preferred
   ssh-keygen -t ecdsa -b 384         # fallback
   ```

3. Send only the `.pub` file to the owner. The owner adds it to that user's
   `~/.ssh/authorized_keys` on the host.
4. Log in once and compare the host fingerprint with the trusted fingerprints.
5. Run the client command in
   [Check packages and algorithms](#check-packages-and-algorithms) and send the
   output to the owner.

RSA keys stop working in Strict. The user must not delete the old key from
the host until the new key works.

## Recovery

- During a deploy, the recovery connection and the automatic restore protect
  access. An open session is a recovery path only. It does not prove that sshd
  accepts new logins.
- To restore by hand, use the Cockpit terminal or the console. If
  `/var/lib/ssh-config-backup/previous/00-transition.conf` exists, copy it back.
  If it does not exist, Transition was not active before, so remove the file:

  ```bash
  ls /var/lib/ssh-config-backup/previous/
  sudo cp -p /var/lib/ssh-config-backup/previous/00-transition.conf /etc/ssh/sshd_config.d/   # if it exists
  sudo rm /etc/ssh/sshd_config.d/00-transition.conf                                           # if it does not exist
  sudo sshd -t && sudo systemctl reload sshd
  ```

- If sshd does not start, run `sudo sshd -t` in Cockpit or on the console to see
  the error.
- A restore does not undo the package upgrade. Use `dnf history` if you must
  undo it.
