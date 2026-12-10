#!/bin/bash
# Installs the repo-managed sshd drop-ins on this Fedora host.
#
# Usage:
#   apply-ssh-config.sh            Upgrade the SSH packages, check capabilities,
#                                  make the host keys, validate, check the login
#                                  keys, install, reload.
#   apply-ssh-config.sh --restore  Put back the drop-ins from before the last
#                                  install and reload sshd.
#
# Run it as a normal user with sudo rights. deploy-ssh-config.sh runs it on the
# host over SSH, and 1-fedoraPostInstall.sh runs it from a local shell. The
# user's ~/.ssh/authorized_keys must have a login key of an allowed type. A
# restore does not undo the package upgrade.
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
# Every drop-in name that the repo has ever installed. Install, restore and the
# staged validation remove the names that the bundle does not have, so a
# retired drop-in does not stay on the host and keep its values.
MANAGED_FILES=(00-transition.conf 00-hardening.conf)
STAGE_DIR=""
# The effective candidate config from validate_candidate, normalized.
CANDIDATE_CONFIG=""

trap 'if [[ -n "${STAGE_DIR}" ]]; then sudo rm -rf "${STAGE_DIR}"; fi' EXIT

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

# Prints each config line as "<lower-case keyword> <value>". sshd -T prints
# true and false for some yes/no keywords, so both forms become yes and no.
normalize_config() {
    awk '!/^[[:space:]]*(#|$)/ {
        keyword = tolower($1)
        $1 = ""
        value = substr($0, 2)
        if (value == "true") value = "yes"
        if (value == "false") value = "no"
        print keyword, value
    }'
}

# The bundle drop-ins are the only copy of the policy. Each keyword line in them
# must be the effective value, and the effective HostKey set must be their
# HostKey lines.
check_effective_values() {
    local expected keyword value actual failed=""
    expected="$(cat "${BUNDLE_DIR}"/*.conf | normalize_config)"

    while read -r keyword value; do
        if [[ "${keyword}" = "hostkey" ]]; then
            continue
        fi

        actual="$(awk -v keyword="${keyword}" '$1 == keyword' <<< "${CANDIDATE_CONFIG}")"
        if [[ "${actual}" != "${keyword} ${value}" ]]; then
            printf "Expected:  %s %s\nEffective: %s\n" "${keyword}" "${value}" "${actual:-(not set)}"
            failed="yes"
        fi
    done <<< "${expected}"

    if ! diff <(grep '^hostkey ' <<< "${expected}" | sort) <(grep '^hostkey ' <<< "${CANDIDATE_CONFIG}" | sort); then
        printf "The effective HostKey set (>) is not the HostKey set of the drop-ins (<).\n"
        failed="yes"
    fi

    if [[ -n "${failed}" ]]; then
        printf "The effective candidate config does not have the drop-in values. The live config did not change.\n"
        exit 1
    fi
}

# Copies the real sshd config layout into a temporary directory, replaces the
# managed drop-ins with the bundle, and points the Include at the copy. sshd
# then reads the candidate in the same include order as the live config, and
# the live files do not change.
validate_candidate() {
    printf "\nValidate the candidate config ====================================================================\n"
    local file name
    for file in "${BUNDLE_DIR}"/*.conf; do
        if ! printf "%s\n" "${MANAGED_FILES[@]}" | grep -qxF "$(basename "${file}")"; then
            printf "%s is not in MANAGED_FILES. Add its name to apply-ssh-config.sh.\n" "$(basename "${file}")"
            exit 1
        fi
    done

    STAGE_DIR="$(sudo mktemp -d)"
    sudo mkdir "${STAGE_DIR}/sshd_config.d"
    sudo cp -a "${SSHD_DROP_IN_DIR}/." "${STAGE_DIR}/sshd_config.d/"
    for name in "${MANAGED_FILES[@]}"; do
        sudo rm -f "${STAGE_DIR}/sshd_config.d/${name}"
    done
    sudo cp "${BUNDLE_DIR}"/*.conf "${STAGE_DIR}/sshd_config.d/"
    sudo sed -E "s#^([[:space:]]*Include[[:space:]]+)${SSHD_DROP_IN_DIR}/#\1${STAGE_DIR}/sshd_config.d/#I" \
        "${SSHD_CONFIG}" | sudo tee "${STAGE_DIR}/sshd_config" >/dev/null

    if ! sudo grep -q "${STAGE_DIR}/sshd_config.d/" "${STAGE_DIR}/sshd_config"; then
        printf "%s has no 'Include %s/...' line. The drop-ins cannot take effect.\n" "${SSHD_CONFIG}" "${SSHD_DROP_IN_DIR}"
        exit 1
    fi

    sudo "${SSHD}" -t -f "${STAGE_DIR}/sshd_config"
    CANDIDATE_CONFIG="$(sudo "${SSHD}" -T -f "${STAGE_DIR}/sshd_config" | normalize_config)"
    check_effective_values

    printf "sshd accepts the candidate config, and its values are effective.\n"
}

# Prints the key type of each authorized_keys line. The key type is the field
# before the base64 key blob, so a line with options counts by its key type.
login_key_types() {
    awk '!/^[[:space:]]*(#|$)/ { for (i = 1; i < NF; i++) if ($(i + 1) ~ /^AAAA/) { print $i; break } }'
}

# Succeeds when the authorized_keys file has a key of an allowed type. A file
# that does not exist or cannot be read has no allowed key.
has_allowed_login_key() {
    local file="${1}" allowed="${2}"

    sudo cat -- "${file}" 2>/dev/null | login_key_types | grep -qxF -f <(tr ',' '\n' <<< "${allowed}")
}

# Stops before the install when the user who applies the config cannot log in
# with it. Other accounts only get a warning: sshd refuses their keys.
check_login_keys() {
    printf "\nCheck the login keys in authorized_keys ==========================================================\n"
    local allowed user name uid home shell
    allowed="$(awk '$1 == "pubkeyacceptedalgorithms" { print $2 }' <<< "${CANDIDATE_CONFIG}")"
    user="$(id -un)"
    home="$(getent passwd "${user}" | cut -d: -f6)"

    if ! has_allowed_login_key "${home}/.ssh/authorized_keys" "${allowed}"; then
        printf "%s/.ssh/authorized_keys has no login key of an allowed type: %s\n" "${home}" "${allowed}"
        printf "Make a key of one of these types on your client, add its .pub line to that file, and run again.\n"
        printf "The live config did not change.\n"
        exit 1
    fi

    printf "%s has a login key of an allowed type: %s\n" "${user}" "${allowed}"

    # Root is skipped because PermitRootLogin refuses it anyway.
    while IFS=: read -r name _ uid _ _ home shell; do
        if [[ "${name}" = "${user}" || "${uid}" = 0 || "${shell}" = */nologin || "${shell}" = */false ]] \
            || ! sudo test -f "${home}/.ssh/authorized_keys"; then
            continue
        fi

        if ! has_allowed_login_key "${home}/.ssh/authorized_keys" "${allowed}"; then
            printf "WARNING: %s: no allowed login key; SSH login stops\n" "${name}"
        fi
    done < <(getent passwd)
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

    local name installed=()
    for name in "${MANAGED_FILES[@]}"; do
        if [[ -f "${BUNDLE_DIR}/${name}" ]]; then
            sudo install -m 0600 -o root -g root "${BUNDLE_DIR}/${name}" "${SSHD_DROP_IN_DIR}/${name}"
            installed+=("${name}")
        else
            sudo rm -f "${SSHD_DROP_IN_DIR}/${name}"
        fi
    done

    if ! reload_sshd; then
        printf "sshd did not accept the installed config.\n"
        restore_previous
        exit 1
    fi

    printf "sshd reloaded with: %s\n" "${installed[*]}"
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
        check_login_keys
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
