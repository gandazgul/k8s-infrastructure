# Upgrade the rafag host to Fedora 45 and Strict SSH

This guide is for the owner of the `rafag` host. It tells you how to upgrade
the host to Fedora 45 and then install the **Strict** sshd config from this
repo. Do the parts in order. Do not start a part before the part before it
is complete.

This guide also explains how to check cluster TLS after Flux applies the
reviewed revision. That check is separate from the SSH parts.
See [Cluster TLS: cert-manager 1.21.3 and the ECDSA certificate](#cluster-tls-cert-manager-1213-and-the-ecdsa-certificate).

The `gandazgul` host already runs Strict on Fedora 45, with Kubernetes 1.36.8
and CRI-O 1.36.10. For the policy and the scripts, see
[SSH config for the Fedora host](../install-k8s/ssh/README.md).

## What changes

After this guide, the sshd of your host:

- Accepts only post-quantum (ML-KEM) key exchange.
- Offers only two host keys: ML-DSA44-Ed25519 and ECDSA P-384.
- Accepts only `ssh-mldsa44-ed25519`, `ecdsa-sha2-nistp384` and `ssh-ed25519`
  login keys. **RSA keys and passwords do not work for SSH after this.**
- Refuses root login.

The system crypto-policy stays `DEFAULT`. The SSH parts do not change
Kubernetes, CRI-O, dnf or Cockpit.

## Part 1: Prepare

1. **Get a path to the host that is not SSH.** Use the physical console, or
   Cockpit (`https://<host>:9090`). Log in to Cockpit now and open its
   terminal, to make sure that it works. Cockpit uses a password login over
   HTTPS, so it still works if SSH stops.
2. **Back up the data that you cannot lose.** A release upgrade is a risk.
   Back up at least `/etc/kubernetes`, `/etc/ssh` and your application data.
3. **Get a workstation with a current OpenSSH.** The deploy script is a bash
   script. Run it from Linux, macOS or WSL, with this repo checked out. The
   workstation `ssh` must support the PQ key exchange. This command must print
   one line:

   ```bash
   ssh -Q kex | grep -x mlkem768x25519-sha256
   ```

   On macOS, install Homebrew OpenSSH (`brew install openssh`) and use it.
4. **Make a new login key on the workstation.** Use one of these types:

   ```bash
   ssh-keygen -t ed25519              # works with all current clients
   ssh-keygen -t ecdsa -b 384         # or this
   ```

   Strict also accepts `ssh-mldsa44-ed25519` keys, but the client and the host
   both need OpenSSH 10.6 or later for them. Add one after the host runs
   Fedora 45 if you want it.

   Add the `.pub` line to `~/.ssh/authorized_keys` of your account on the host.
   Log in once with the new key only, and make sure that it works:

   ```bash
   ssh -o IdentitiesOnly=yes -i ~/.ssh/<new-key> <host> true
   ```

5. **Make new keys for the other clients too**, for example a phone app. Each
   person who must keep SSH access needs a key of an allowed type in their
   `authorized_keys`. The apply shows a warning for each account that has no
   allowed key.

## Part 2: Upgrade to Fedora 45

The host reboots two times. Kubernetes and all pods on the host stop during
the upgrade.

1. Find the current release:

   ```bash
   rpm -E %fedora
   ```

   Fedora supports an upgrade over two releases at most (for example 43 to
   45). If the host runs 42 or older, upgrade in steps (for example 41 to 43,
   then 43 to 45). Repeat steps 2 to 5 for each step.

2. Install all updates of the current release, then reboot:

   ```bash
   sudo dnf upgrade --refresh
   sudo reboot
   ```

   Do not skip this step. It installs the signing keys of the new release.

3. Download the packages of the new release:

   ```bash
   sudo dnf system-upgrade download --releasever=45
   ```

   If dnf reports unsatisfied dependencies, read the list of packages that
   `--allowerasing` removes. Stop if the list has `cri-o`, `kubelet`,
   `kubeadm`, `kubectl` or `cockpit`. The Kubernetes and CRI-O repos that
   `install-k8s/configNode.sh` adds do not use the Fedora release number, so
   they do not block the upgrade.

4. Start the upgrade:

   ```bash
   sudo dnf offline reboot
   ```

   On DNF 4 (Fedora 40 and older), use `sudo dnf system-upgrade reboot`. The
   host reboots immediately, installs the packages, and reboots again.

5. Check the result after the host is up again:

   ```bash
   rpm -E %fedora                                # must show 45
   rpm -q openssh-server                         # must be 10.6 or later
   systemctl is-active sshd kubelet crio         # all three must be active
   kubectl get nodes                             # the node must be Ready
   sudo find /etc -name '*.rpmnew' -o -name '*.rpmsave'
   ```

   If `/etc/ssh/sshd_config.rpmnew` exists, do not replace `sshd_config` with
   it without a check. `sshd_config` must keep this line, or the Strict
   drop-in has no effect:

   ```bash
   sudo grep -i '^Include /etc/ssh/sshd_config.d/' /etc/ssh/sshd_config
   ```

Do not continue until the host runs Fedora 45, SSH works, and the node is
Ready.

## Part 3: Make the new host keys

Strict offers only the new host keys. Your client must trust them **before**
the deploy, or the test login of the deploy fails and the deploy restores the
old config. That restore is safe, but the deploy does not complete.

1. Make the two host keys on the host. These are the same commands that the
   apply script uses. The apply keeps host keys that already exist:

   ```bash
   sudo ssh-keygen -q -N "" -C "" -t mldsa44-ed25519 -f /etc/ssh/ssh_host_mldsa44_ed25519_key
   sudo ssh-keygen -q -N "" -C "" -t ecdsa -b 384 -f /etc/ssh/ssh_host_ecdsa_nistp384_key
   ```

   If `ssh-keygen` asks `Overwrite (y/n)?`, answer `n`. The key exists, and
   clients may already trust it. If SELinux is on (`getenforce` shows
   `Enforcing`), also run:

   ```bash
   sudo restorecon /etc/ssh/ssh_host_mldsa44_ed25519_key* /etc/ssh/ssh_host_ecdsa_nistp384_key*
   ```

2. Write down the fingerprints. Run this on the host:

   ```bash
   for key in /etc/ssh/ssh_host_mldsa44_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_nistp384_key.pub; do
       ssh-keygen -l -f "${key}"
   done
   ```

3. On each client, add the new public host keys to `known_hosts`. Get them over
   your current SSH session. The old host key that your client already trusts
   verifies that session, so the keys are trusted. Use the name that the client
   looks up: the host name or IP address (for an `~/.ssh/config` entry, its
   `HostName` value), as `[name]:port` if the port is not 22.

   ```bash
   ssh <host> cat /etc/ssh/ssh_host_mldsa44_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_nistp384_key.pub \
       | awk -v name='<known-hosts-name>' '{ print name, $1, $2 }' >> ~/.ssh/known_hosts
   ```

   Do this for each name that you use (for example the LAN address and the
   public name). For a phone app, delete the saved host key of the host. The
   app then shows the new key at the next login, after the deploy. Compare
   its fingerprint with the output of step 2 before you accept it.

## Part 4: Deploy Strict

1. Run the readiness check from the workstation. sshd does not use the new host
   keys yet, so this check uses the old config. It proves your new login key,
   the PQ key exchange and AES-GCM:

   ```bash
   ssh -v -o IdentitiesOnly=yes -i ~/.ssh/<new-key> \
       -o KexAlgorithms=mlkem768x25519-sha256 \
       -o Ciphers=aes256-gcm@openssh.com,aes128-gcm@openssh.com \
       <host> true 2>&1 | grep -E 'kex: algorithm:|Authenticated to'
   ```

   It must show `kex: algorithm: mlkem768x25519-sha256` and `Authenticated to`.

2. Keep Cockpit or the console open in a second window.

3. Run the deploy from the repository root on the workstation. The deploy
   takes only a destination, so give it a `Host` entry in `~/.ssh/config` that
   offers your new key:

   ```text
   Host rafag-host
       HostName <name or IP address>
       User <your account>
       IdentityFile ~/.ssh/<new-key>
       IdentitiesOnly yes
   ```

   ```bash
   install-k8s/ssh/deploy-ssh-config.sh rafag-host
   ```

   `sudo` on the host can ask for your password. The deploy:

   1. Opens a recovery connection and keeps it open.
   2. Upgrades the SSH packages, checks the host, and keeps the host keys from
      Part 3.
   3. Checks the candidate config. It stops before any change if a value is
      wrong.
   4. Stops before any change if your `~/.ssh/authorized_keys` on the host has
      no allowed login key. It shows a warning for each other account that has
      no allowed key.
   5. Installs `/etc/ssh/sshd_config.d/00-hardening.conf` and reloads sshd.
   6. Logs in again on a new connection. If that login fails, it restores the
      previous config and exits with an error.

   The deploy is complete when it shows
   `Deploy complete. The new sshd config accepts logins.`

4. Check the result:

   ```bash
   ssh -v <host> true 2>&1 | grep -E 'kex: algorithm:|Server host key:|Authenticated to'
   ssh -o KexAlgorithms=curve25519-sha256 <host> true   # must fail: no matching key exchange method
   ```

   On the host:

   ```bash
   sudo sshd -T | grep -iE '^(kexalgorithms|hostkey|pubkeyacceptedalgorithms|ciphers|macs) '
   sudo fail2ban-client status sshd
   systemctl is-active kubelet crio
   ```

5. Log in from each other client (for example the phone app) and make sure
   that it works.

You can also run the apply directly on the host, from a local shell or from
Cockpit. Copy the `install-k8s` directory to the host, then run
`cd ~/install-k8s && ./ssh/apply-ssh-config.sh`. It has the same checks, but
it does not do the test login or the automatic restore. Do Part 3 first.

## If something goes wrong

- **The deploy stops before the install** (a wrong value, or no allowed login
  key). The live config did not change. Fix the cause and run the deploy
  again.
- **The deploy restores the previous config.** The test login failed. The most
  frequent cause is a client that does not trust the new host keys (Part 3,
  step 3). The ssh messages then show `Host key for <name> has changed` and
  `Host key verification failed`. Add the new host keys to `known_hosts`, and
  run the deploy again. Read the last ssh messages that the deploy shows.
- **The restore or the second login also fails.** The deploy keeps the
  recovery connection open and shows the command to use it. Repair sshd from
  that connection, from Cockpit or from the console. `sudo sshd -t` shows
  config errors.
- **A client is banned by fail2ban** after failed logins. Remove the ban from
  Cockpit or the console:

  ```bash
  sudo fail2ban-client set sshd unbanip <ip>
  ```

## Roll back

Use Cockpit, the console or an open SSH session.

- **Right after the first deploy**, the backup has no managed drop-ins, because
  the host never had one. The restore removes `00-hardening.conf`, and sshd
  uses the Fedora defaults again (RSA keys and passwords work):

  The deploy deletes its copy of the scripts on the host, so copy them again
  first (`scp -r install-k8s/ssh <host>:~/`):

  ```bash
  cd ~/ssh && ./apply-ssh-config.sh --restore
  ```

- **After a later deploy**, the backup holds Strict. Remove the drop-in by hand:

  ```bash
  sudo rm /etc/ssh/sshd_config.d/00-hardening.conf && sudo sshd -t && sudo systemctl reload sshd
  ```

A rollback does not undo the package upgrades or the Fedora 45 upgrade. The
new host keys stay on disk.

## Cluster TLS: cert-manager 1.21.3 and the ECDSA certificate

This change is separate from the SSH parts. Flux applies it from the branch
selected by the rafag Git source (`stable/rafag`). For the Gateway API
cutover, follow the [rafag final-tree handoff](traefik-operations.md#rafag-final-tree-handoff).
Do not switch the cluster to `main` for these checks.

### What changes

When Flux reconciles the revision that contains the TLS change:

- cert-manager goes from 1.17.1 to 1.21.3. The six cert-manager CRDs stay.
  Helm keeps them (`helm.sh/resource-policy: keep`).
- The wildcard certificate `internal-ingress-cert` gets a new ECDSA P-384
  key in place of the RSA-2048 key. cert-manager requests a new certificate
  from Let's Encrypt with the same Cloudflare DNS-01 issuer
  (`letsencrypt-prod-cloudflare`) and your Cloudflare token.
- The Secret name, the domain names and the copies in `default` and
  `monitoring` stay the same. The old certificate stays in use until the new
  one is ready. On the final Gateway API tree, Traefik uses the Secret in
  `kube-system` for the Gateway's `websecure` listener. App HTTPRoutes do not
  select their own certificate.

The owner tested this change on the `gandazgul` cluster first.

### Before the merge: check the Kubernetes version

cert-manager 1.21.3 supports only Kubernetes 1.33 to 1.36. On a different
version, cert-manager can stop working after the merge.

1. Run this command and read the `Server Version` line:

   ```bash
   kubectl version
   ```

   It must be `v1.33.x`, `v1.34.x`, `v1.35.x` or `v1.36.x`.

2. Make sure you are using the rafag context. Check that `k8s-infrastructure`
   follows the reviewed branch. The `REVISION` column must start with
   `stable/rafag@` when using the default branch for rafag:

   ```bash
   flux get sources git -n kube-system
   ```

3. Tell the owner the Kubernetes version, and that you are ready to do the
   checks below after the merge. **The owner does not merge until you
   confirm.** If the version is not 1.33 to 1.36, tell the owner. Upgrade
   Kubernetes first.

### After the merge: check the result

Flux can need some minutes to apply the change. The new certificate can need
some more minutes, because Let's Encrypt must see the DNS-01 record. Run the
commands on a machine with `kubectl` and `openssl` 3 or later. Replace
`<domain>` with your cluster domain.

1. cert-manager runs 1.21.3. The HelmRelease must be `Ready` on `v1.21.3`.
   The three Deployments must be available and show `v1.21.3` images:

   ```bash
   flux get hr -n kube-system cert-manager
   kubectl get deploy -n kube-system -l app.kubernetes.io/instance=cert-manager -o wide
   ```

2. The certificate is ready, and a new request was issued. `READY` must be
   `True`. The newest request must be `Ready`, with the issuer
   `letsencrypt-prod-cloudflare`. If this revision changes the key from RSA
   to ECDSA, the request must be newer than that change. The Gateway API
   cutover alone does not require a new certificate:

   ```bash
   kubectl get certificate -n kube-system internal-ingress-cert
   kubectl get certificaterequest -n kube-system --sort-by=.metadata.creationTimestamp
   kubectl get order -n kube-system --sort-by=.metadata.creationTimestamp
   ```

   The newest order must be `valid`. To see that it used DNS-01, read its
   authorizations. Replace `<order>` with the name of the newest order. Each
   authorization must show `Type: dns-01`:

   ```bash
   kubectl describe order -n kube-system <order> | grep -E 'Type:|Initial State:|State:'
   ```

   `Initial State: valid` is correct. It tells you that Let's Encrypt used a
   DNS-01 validation of your domain from the last 30 days again. Then
   cert-manager makes no Challenge object. `Initial State: pending` tells you
   that cert-manager made a new DNS-01 challenge through Cloudflare.

3. The public certificate has the correct names and key. It must show
   `Public-Key: (384 bit)`, `NIST CURVE: P-384`, `*.<domain>` and `<domain>`,
   `Digital Signature`, and a Let's Encrypt ECDSA intermediate as the issuer.
   The name of an ECDSA intermediate has an `E` (for example `YE1` or `E7`).
   The name of an RSA intermediate has an `R` (for example `YR2` or `R10`).
   It must not show `Key Encipherment`:

   ```bash
   kubectl get secret -n kube-system internal-ingress-cert -o jsonpath='{.data.tls\.crt}' \
       | base64 -d | openssl x509 -noout -text \
       | grep -E 'Issuer:|Public-Key:|NIST CURVE|DNS:|Digital Signature|Key Encipherment'
   ```

4. The copies have the same certificate. The three fingerprints must be the
   same:

   ```bash
   for ns in kube-system default monitoring; do
       printf '%s ' "${ns}"
       kubectl get secret -n "${ns}" internal-ingress-cert -o jsonpath='{.data.tls\.crt}' \
           | base64 -d | openssl x509 -noout -fingerprint -sha256
   done
   ```

5. Check the leaf that Traefik serves on port 443 for each host in the
   rafag baseline. Replace the example IP and hostname below. Connect to the
   cluster origin IP and set the app's normal hostname as the TLS name. Do
   not connect through Cloudflare; it can serve a different public leaf.

   ```bash
   (
       set -e -o pipefail
       origin_ip=192.0.2.10
       host=grafana.example.com
       expected=$(kubectl get secret -n kube-system internal-ingress-cert -o jsonpath='{.data.tls\.crt}' \
           | base64 -d | openssl x509 -noout -fingerprint -sha256)
       observed=$(openssl s_client -connect "${origin_ip}:443" -servername "${host}" \
           -verify_hostname "${host}" -verify_return_error </dev/null \
           | openssl x509 -noout -fingerprint -sha256)
       printf 'Secret: %s\nOrigin: %s\n' "${expected}" "${observed}"
       test -n "${observed}" && test "${observed}" = "${expected}"
   )
   ```

   TLS verification and the fingerprint comparison must both pass. This
   compares the public leaf only.

6. Open some of your sites in a browser and in your apps. Make sure that no
   certificate warning shows.

Send the results to the owner.

### If something goes wrong with TLS

- **No new certificate request after 15 minutes.** Read the certificate
  status and the cert-manager log:

  ```bash
  kubectl describe certificate -n kube-system internal-ingress-cert
  kubectl logs -n kube-system deploy/cert-manager --since=30m | grep -iE 'error|cloudflare'
  ```

- **The request or the order fails.** The old certificate stays in use, so
  HTTPS continues to work. Send the output above to the owner.
- **A copy or a host shows the old fingerprint.** Wait for the copy and
  Traefik to update, then repeat the check at the origin. If it still differs,
  check the Gateway listener and its Secret reference. Do not request a new
  certificate for this.
- **Do not delete the cert-manager CRDs.** If you delete them, Kubernetes
  deletes all Certificates, Issuers and ClusterIssuers.
- **Do not delete the Secret `internal-ingress-cert`.** The Gateway uses it
  for HTTPS. Its absence can stop HTTPS for all app routes.
- Contact the owner for all other problems. Make changes through the reviewed
  branch that Flux follows.

### Roll back TLS

Only the owner can roll back, on the reviewed branch that Flux follows:

- **Back to an RSA key:** the owner reverts the change to
  `infrastructure/cert-manager/Certificate.yaml`. cert-manager then requests a
  new certificate with an RSA key. The Secret name stays the same.
- **cert-manager:** a downgrade to 1.17.x is not a simple revert. The owner
  must review it first.
