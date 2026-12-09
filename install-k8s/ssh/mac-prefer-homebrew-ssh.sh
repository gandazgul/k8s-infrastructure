#!/bin/bash
# Puts Homebrew's bin first in the PATH that launchd gives to the apps of each
# user on this Mac, so GUI apps (for example Rex) run Homebrew ssh, not the
# macOS /usr/bin/ssh. /usr/bin is on the sealed system volume and cannot be
# changed. The launchd setting is stored outside it.
#
# Usage: install-k8s/ssh/mac-prefer-homebrew-ssh.sh
#
# Run it again after each macOS update: an update can reset the setting.
# To undo it: sudo launchctl config user path "" and log out.
set -e

MIN_SSH_MAJOR=10
MIN_SSH_MINOR=6
# launchctl config user path writes the value here.
LAUNCHD_USER_CONFIG="/private/var/db/com.apple.xpc.launchd/config/user.plist"

if [[ "$(uname -s)" != "Darwin" ]]; then
    printf "This script is for macOS only.\n"
    exit 1
fi

if [[ ${EUID} = 0 ]]; then
    printf "Don't run this script as root\n"
    exit 1
fi

printf "Check Homebrew OpenSSH ===========================================================================\n"
if ! BREW_PREFIX="$(brew --prefix)"; then
    printf "Homebrew is not installed. Install it, then run: brew install openssh\n"
    exit 1
fi

BREW_SSH="${BREW_PREFIX}/bin/ssh"
if [[ ! -x "${BREW_SSH}" ]]; then
    printf "%s does not exist. Run: brew install openssh\n" "${BREW_SSH}"
    exit 1
fi

SSH_VERSION="$("${BREW_SSH}" -V 2>&1)"
if [[ ! "${SSH_VERSION}" =~ ^OpenSSH_([0-9]+)\.([0-9]+) ]] \
    || (( BASH_REMATCH[1] < MIN_SSH_MAJOR || (BASH_REMATCH[1] == MIN_SSH_MAJOR && BASH_REMATCH[2] < MIN_SSH_MINOR) )); then
    printf "%s is '%s'. It must be OpenSSH %s.%s or later. Run: brew upgrade openssh\n" \
        "${BREW_SSH}" "${SSH_VERSION}" "${MIN_SSH_MAJOR}" "${MIN_SSH_MINOR}"
    exit 1
fi

printf "%s: %s\n" "${BREW_SSH}" "${SSH_VERSION}"

printf "\nSet the launchd user PATH ========================================================================\n"
WANTED_PATH="${BREW_PREFIX}/bin:/usr/bin:/bin:/usr/sbin:/sbin"
CURRENT_PATH=""
if [[ -f "${LAUNCHD_USER_CONFIG}" ]]; then
    CURRENT_PATH="$(plutil -extract PathEnvironmentVariable raw "${LAUNCHD_USER_CONFIG}" 2>/dev/null || true)"
fi

if [[ "${CURRENT_PATH}" = "${WANTED_PATH}" ]]; then
    printf "The launchd user PATH is already set to %s. Nothing to change.\n" "${WANTED_PATH}"
    exit 0
fi

printf "Current value: %s\n" "${CURRENT_PATH:-(not set)}"
printf "New value:     %s\n" "${WANTED_PATH}"
sudo launchctl config user path "${WANTED_PATH}"

printf "\nThe launchd user PATH is set. Log out and in (or restart), then quit and reopen Rex.\n"
