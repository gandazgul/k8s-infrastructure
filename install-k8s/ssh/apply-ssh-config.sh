#!/bin/bash
# Installs the repo-managed sshd drop-ins on this Fedora host.
#
# Usage:
#   apply-ssh-config.sh            Upgrade the SSH packages, check capabilities,
#                                  make the host keys, validate, install, reload.
#   apply-ssh-config.sh --restore  Put back the drop-ins from before the last
#                                  install and reload sshd.
#
# Run it as a normal user with sudo rights. deploy-ssh-config.sh runs it on the
# host over SSH. A restore does not undo the package upgrade.
set -e

if [[ ${EUID} = 0 ]]; then
    printf "Don't run this script as root\n"
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_DIR="${SCRIPT_DIR}/sshd_config.d"
SSHD="/usr/sbin/sshd"
SSHD_CONFIG="/etc/ssh/sshd_config"
SSHD_DROP_IN_DIR="/etc/ssh/sshd_config.d"
BACKUP_DIR="/var/lib/ssh-config-backup/previous"
PQ_KEX="mlkem768x25519-sha256"
PQ_HOST_KEY_ALGORITHM="ssh-mldsa44-ed25519"
PQ_HOST_KEY="/etc/ssh/ssh_host_mldsa44_ed25519_key"
P384_HOST_KEY="/etc/ssh/ssh_host_ecdsa_nistp384_key"
MIN_FEDORA_VERSION=45
STAGE_DIR=""

trap 'if [[ -n "${STAGE_DIR}" ]]; then sudo rm -rf "${STAGE_DIR}"; fi' EXIT

MANAGED_FILES=()
for file in "${BUNDLE_DIR}"/*.conf; do
    MANAGED_FILES+=("$(basename "${file}")")
done

upgrade_packages() {
    printf "\nUpgrade OpenSSH, OpenSSL and crypto-policies =====================================================\n"
    # Only the Fedora repos: -y must not accept the GPG keys of third-party repos.
    sudo dnf -y upgrade --refresh --repo=fedora,updates openssh openssh-server openssh-clients openssl openssl-libs crypto-policies
    rpm -q openssh-server openssl
    printf "System crypto-policy (this script does not change it): %s\n" "$(update-crypto-policies --show)"
}

# ssh -Q reports what the installed OpenSSH build supports. sshd -t on the
# candidate config (validate_candidate) then proves that the daemon accepts it.
check_capabilities() {
    printf "\nCheck the host capabilities ======================================================================\n"
    local id version_id
    id="$(. /etc/os-release && printf "%s" "${ID}")"
    version_id="$(. /etc/os-release && printf "%s" "${VERSION_ID}")"

    if [[ "${id}" != "fedora" || ! "${version_id}" =~ ^[0-9]+$ || "${version_id}" -lt ${MIN_FEDORA_VERSION} ]]; then
        printf "This host is %s %s. The SSH config needs Fedora %s or later.\n" "${id}" "${version_id}" "${MIN_FEDORA_VERSION}"
        exit 1
    fi

    if ! ssh -Q kex | grep -qx "${PQ_KEX}"; then
        printf "OpenSSH on this host does not support the %s key exchange.\n" "${PQ_KEX}"
        exit 1
    fi

    if ! ssh -Q HostKeyAlgorithms | grep -qx "${PQ_HOST_KEY_ALGORITHM}"; then
        printf "OpenSSH on this host does not support %s keys.\n" "${PQ_HOST_KEY_ALGORITHM}"
        exit 1
    fi

    printf "Fedora %s supports %s and %s.\n" "${version_id}" "${PQ_KEX}" "${PQ_HOST_KEY_ALGORITHM}"
}

# Makes a host key only when the file does not exist, so repeated applies keep
# the host identity that clients already trust.
ensure_host_key() {
    local path="${1}"
    shift

    if sudo test -f "${path}"; then
        printf "Keep the existing host key %s\n" "${path}"

        return
    fi

    printf "Make the host key %s\n" "${path}"
    sudo ssh-keygen -q -N "" -C "" "$@" -f "${path}"

    if command -v selinuxenabled >/dev/null && selinuxenabled; then
        sudo restorecon "${path}" "${path}.pub"
    fi
}

# Copies the real sshd config layout into a temporary directory, adds the
# candidate drop-ins, and points the Include at the copy. sshd then reads the
# candidate in the same include order as the live config, and the live files
# do not change.
validate_candidate() {
    printf "\nValidate the candidate config ====================================================================\n"
    local effective
    STAGE_DIR="$(sudo mktemp -d)"

    sudo mkdir "${STAGE_DIR}/sshd_config.d"
    sudo cp -a "${SSHD_DROP_IN_DIR}/." "${STAGE_DIR}/sshd_config.d/"
    sudo cp "${BUNDLE_DIR}"/*.conf "${STAGE_DIR}/sshd_config.d/"
    sudo sed -E "s#^([[:space:]]*Include[[:space:]]+)${SSHD_DROP_IN_DIR}/#\1${STAGE_DIR}/sshd_config.d/#I" \
        "${SSHD_CONFIG}" | sudo tee "${STAGE_DIR}/sshd_config" >/dev/null

    if ! sudo grep -q "${STAGE_DIR}/sshd_config.d/" "${STAGE_DIR}/sshd_config"; then
        printf "%s has no 'Include %s/...' line. The drop-ins cannot take effect.\n" "${SSHD_CONFIG}" "${SSHD_DROP_IN_DIR}"
        exit 1
    fi

    sudo "${SSHD}" -t -f "${STAGE_DIR}/sshd_config"
    effective="$(sudo "${SSHD}" -T -f "${STAGE_DIR}/sshd_config")"

    # OpenSSH 10.4 and later print the keywords in mixed case.
    if ! grep -qiE "^kexalgorithms ${PQ_KEX}(,|$)" <<< "${effective}" \
        || ! grep -qiE "^hostkeyalgorithms ${PQ_HOST_KEY_ALGORITHM}(,|$)" <<< "${effective}" \
        || ! grep -qix "hostkey ${PQ_HOST_KEY}" <<< "${effective}" \
        || ! grep -qix "hostkey ${P384_HOST_KEY}" <<< "${effective}"; then
        printf "The effective candidate config does not have the Transition values. It has:\n"
        grep -iE "^(kexalgorithms|hostkeyalgorithms|hostkey) " <<< "${effective}"
        exit 1
    fi

    printf "sshd accepts the candidate config, and its values are effective.\n"
}

backup_managed_files() {
    sudo rm -rf "${BACKUP_DIR}"
    sudo mkdir -p "${BACKUP_DIR}"

    local name
    for name in "${MANAGED_FILES[@]}"; do
        if sudo test -f "${SSHD_DROP_IN_DIR}/${name}"; then
            sudo cp -p "${SSHD_DROP_IN_DIR}/${name}" "${BACKUP_DIR}/${name}"
        fi
    done

    printf "Saved the previous managed drop-ins in %s\n" "${BACKUP_DIR}"
}

# Chained with && because callers use it in an "if", where set -e is off.
reload_sshd() {
    sudo "${SSHD}" -t && sudo systemctl reload sshd && sudo systemctl is-active --quiet sshd
}

restore_previous() {
    printf "\nRestore the previous sshd config =================================================================\n"

    if ! sudo test -d "${BACKUP_DIR}"; then
        printf "There is no backup in %s. Nothing to restore.\n" "${BACKUP_DIR}"
        exit 1
    fi

    local name
    for name in "${MANAGED_FILES[@]}"; do
        if sudo test -f "${BACKUP_DIR}/${name}"; then
            sudo cp -p "${BACKUP_DIR}/${name}" "${SSHD_DROP_IN_DIR}/${name}"
        else
            sudo rm -f "${SSHD_DROP_IN_DIR}/${name}"
        fi
    done

    if ! reload_sshd; then
        printf "sshd did not reload the restored config. Use the console or Cockpit.\n"
        exit 1
    fi

    printf "sshd uses the previous config again. Package upgrades stay installed.\n"
}

install_candidate() {
    printf "\nInstall the candidate config and reload sshd =====================================================\n"
    backup_managed_files

    local name
    for name in "${MANAGED_FILES[@]}"; do
        sudo install -m 0600 -o root -g root "${BUNDLE_DIR}/${name}" "${SSHD_DROP_IN_DIR}/${name}"
    done

    if ! reload_sshd; then
        printf "sshd did not accept the installed config.\n"
        restore_previous
        exit 1
    fi

    printf "sshd reloaded with: %s\n" "${MANAGED_FILES[*]}"
}

print_host_key_fingerprints() {
    printf "\nHost key fingerprints. Share them only by a trusted path =========================================\n"
    local key
    sudo "${SSHD}" -T | awk 'tolower($1) == "hostkey" { print $2 }' | while read -r key; do
        if [[ -f "${key}.pub" ]]; then
            ssh-keygen -l -f "${key}.pub"
        else
            printf "%s is listed but does not exist. sshd skips it.\n" "${key}"
        fi
    done
}

case "${1}" in
    "")
        upgrade_packages
        check_capabilities
        printf "\nMake the new host keys if they do not exist =======================================================\n"
        ensure_host_key "${PQ_HOST_KEY}" -t mldsa44-ed25519
        ensure_host_key "${P384_HOST_KEY}" -t ecdsa -b 384
        validate_candidate
        install_candidate
        print_host_key_fingerprints
        ;;
    --restore)
        restore_previous
        ;;
    *)
        printf "Usage: %s [--restore]\n" "$0"
        exit 1
        ;;
esac
