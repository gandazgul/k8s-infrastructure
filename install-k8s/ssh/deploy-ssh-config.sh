#!/bin/bash
# Deploys the repo sshd config to a Fedora host from the workstation.
#
# Usage: install-k8s/ssh/deploy-ssh-config.sh <ssh-destination>
#
# 1. Opens a recovery connection and keeps it open for the whole deploy.
# 2. Copies apply-ssh-config.sh and sshd_config.d/ to the host and runs it.
# 3. Logs in again on a new, non-multiplexed BatchMode connection.
# 4. If that login fails, restores the previous drop-ins through the recovery
#    connection and checks that a new login works again.
set -e

if [[ $# -ne 1 ]]; then
    printf "Usage: %s <ssh-destination>\n" "$0"
    exit 1
fi

DESTINATION="${1}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PQ_KEX="mlkem768x25519-sha256"
LOCAL_DIR="$(mktemp -d)"
CONTROL_PATH="${LOCAL_DIR}/control"
REMOTE_DIR=""
KEEP_RECOVERY_CONNECTION=""

# Commands on the recovery connection. Use -t when sudo can ask for a password.
remote() {
    ssh -S "${CONTROL_PATH}" "${DESTINATION}" "$@"
}

remote_tty() {
    ssh -t -S "${CONTROL_PATH}" "${DESTINATION}" "$@"
}

cleanup() {
    if [[ -n "${KEEP_RECOVERY_CONNECTION}" ]]; then
        printf "\nThe recovery connection stays open. Open a shell on it with:\n"
        printf "  ssh -S %s %s\n" "${CONTROL_PATH}" "${DESTINATION}"
        printf "Close it when you are done with:\n"
        printf "  ssh -S %s -O exit %s\n" "${CONTROL_PATH}" "${DESTINATION}"

        return
    fi

    if [[ -n "${REMOTE_DIR}" ]]; then
        remote rm -rf "${REMOTE_DIR}" || printf "Could not remove %s on the host.\n" "${REMOTE_DIR}"
    fi

    ssh -S "${CONTROL_PATH}" -O exit "${DESTINATION}" 2>/dev/null || printf "The recovery connection was already closed.\n"
    rm -rf "${LOCAL_DIR}"
}

# A new TCP connection and a new key exchange, so it proves that the reloaded
# sshd accepts logins. Extra arguments are ssh options for this login only.
fresh_login() {
    local log="${LOCAL_DIR}/login.log"

    if ssh -v -o ControlMaster=no -o ControlPath=none -o BatchMode=yes -o ConnectTimeout=15 \
        "$@" "${DESTINATION}" true 2>"${log}"; then
        grep -E "kex: algorithm:|Server host key:|Authenticated to" "${log}"

        return 0
    fi

    printf "The new login failed. Last ssh messages:\n"
    tail -n 15 "${log}"

    return 1
}

# Runs after a failed apply or a restore: a working new login means the host is
# safe to leave. Otherwise keep the recovery connection for the operator.
check_recovered() {
    printf "\nCheck that a new login works =====================================================================\n"

    if fresh_login; then
        printf "A new login works with the previous sshd config.\n"

        return
    fi

    KEEP_RECOVERY_CONNECTION="yes"
    printf "A new login does not work. Keep this terminal open. Use the console or Cockpit to repair sshd.\n"
}

trap cleanup EXIT

printf "Open the recovery connection to %s =========================================================\n" "${DESTINATION}"
ssh -M -S "${CONTROL_PATH}" -o ControlPersist=yes -fN "${DESTINATION}"

printf "\nCopy the SSH config bundle =======================================================================\n"
REMOTE_DIR="$(remote mktemp -d)"
scp -q -o ControlPath="${CONTROL_PATH}" -r \
    "${SCRIPT_DIR}/apply-ssh-config.sh" "${SCRIPT_DIR}/sshd_config.d" "${DESTINATION}:${REMOTE_DIR}/"

if ! remote_tty bash "${REMOTE_DIR}/apply-ssh-config.sh"; then
    printf "\nThe apply failed. It did not activate the candidate, or it restored the previous config.\n"
    check_recovered
    exit 1
fi

printf "\nLog in again with %s ==========================================================\n" "${PQ_KEX}"
if fresh_login -o KexAlgorithms="${PQ_KEX}"; then
    printf "\nDeploy complete. The new sshd config accepts logins.\n"
    exit 0
fi

if ! remote_tty bash "${REMOTE_DIR}/apply-ssh-config.sh" --restore; then
    KEEP_RECOVERY_CONNECTION="yes"
    printf "The restore failed. Keep this terminal open. Use the console or Cockpit to repair sshd.\n"
    exit 1
fi

check_recovered
exit 1
