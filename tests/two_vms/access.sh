#!/bin/bash
# The way in for the tests with two VMs (docs/TWO-VMS.md), and the way to take it out again.
#
#   sudo ./tests/two_vms/access.sh second           in the VM where Claude Code works: makes its two keys, shows both
#   sudo ./tests/two_vms/access.sh first '<key>'    in the VM that is tested: lets that key in, shows the address
#   sudo ./tests/two_vms/access.sh reach <address>  in the second VM: remembers the address and tries the way
#   sudo ./tests/two_vms/access.sh close            in either: takes all of it out again
#   sudo ./tests/two_vms/access.sh check            in either: names what is still there, or says that nothing is
#
# While it is open, whoever is signed in as you in the second VM is administrator in both, without a password. So no
# run with a real model may be in either of them.
set -euo pipefail

RULE=/etc/sudoers.d/two-vms-test
SSHD=/etc/ssh/sshd_config.d/00-two-vms-test.conf
OURS=/var/lib/two-vms-test          # says that the SSH server came with this, so that it goes with it, too
MARK=two-vms-test                   # the last word of the key's line
KEY=.ssh/two-vms-test KEY_GITHUB=.ssh/two-vms-test-github
BEGIN="# two-vms-test: begin" END="# two-vms-test: end"

say() { printf '%s\n' "$*"; }
fail() { say "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || fail "Type it with sudo:  sudo ./tests/two_vms/access.sh ${1:-check}"
WHO=${SUDO_USER:-}
HOME_OF=$(getent passwd "${WHO:-root}" | cut -d: -f6)
as_you() { runuser -u "$WHO" -- "$@"; }
need_you() { [ -n "$WHO" ] && [ "$WHO" != root ] || fail "Sign in with your own account and type it with sudo. Not as root."; }

no_password() {
    printf '%s ALL=(ALL:ALL) NOPASSWD: ALL\n' "$WHO" > "$RULE.new"
    chmod 0440 "$RULE.new"
    visudo -cqf "$RULE.new" || { rm -f "$RULE.new"; fail "The rule for sudo was not right. Nothing was changed."; }
    mv "$RULE.new" "$RULE"
}

packages() { DEBIAN_FRONTEND=noninteractive apt-get -qq update; DEBIAN_FRONTEND=noninteractive apt-get -qq install -y "$@" > /dev/null; }

ssh_folder() { as_you mkdir -p -m 0700 "$HOME_OF/.ssh"; }

without_our_lines() {               # a file of yours without what this put into it
    [ -f "$1" ] || return 0
    as_you sed -i -e "/^$BEGIN\$/,/^$END\$/d" -e "/ $MARK\$/d" "$1"
    [ -s "$1" ] || rm -f "$1"
}

second() {
    need_you
    packages openssh-client tmux curl git
    ssh_folder
    for file in "$KEY" "$KEY_GITHUB"; do
        [ -f "$HOME_OF/$file" ] || as_you ssh-keygen -q -t ed25519 -N '' -C "$MARK" -f "$HOME_OF/$file"
    done
    no_password
    say "" "1. Type this in the FIRST VM, in the folder persistence-harness-linux (one line):" ""
    say "sudo ./tests/two_vms/access.sh first '$(cut -d' ' -f1,2 "$HOME_OF/$KEY.pub")'"
    say "" "2. On GitHub, in the repository's Settings, Deploy keys, Add deploy key, tick Allow write access:" ""
    say "$(cut -d' ' -f1,2 "$HOME_OF/$KEY_GITHUB.pub")"
}

first() {
    need_you
    local key=${1:-}
    [[ $key =~ ^ssh-ed25519\ [A-Za-z0-9+/=]{60,80}$ ]] || fail "Copy the whole line that the second VM showed, with the key between the two ' signs."
    if ! dpkg-query -W -f='${db:Status-Status}' openssh-server 2>/dev/null | grep -qx installed; then
        mkdir -p "$OURS" && touch "$OURS/ssh-server"
    fi
    mkdir -p "${SSHD%/*}"           # (before the package, so that it never listens without these lines)
    printf '%s\n' "# Only for the tests with two VMs. access.sh close takes it out." "AllowUsers $WHO" "PermitRootLogin no" \
        "PasswordAuthentication no" "KbdInteractiveAuthentication no" "AllowTcpForwarding local" "X11Forwarding no" > "$SSHD"
    packages openssh-server
    ssh_folder
    without_our_lines "$HOME_OF/.ssh/authorized_keys"
    printf '%s %s\n' "$key" "$MARK" | as_you tee -a "$HOME_OF/.ssh/authorized_keys" > /dev/null
    as_you chmod 0600 "$HOME_OF/.ssh/authorized_keys"
    no_password
    systemctl enable -q ssh && systemctl restart ssh
    say "" "Now type this in the SECOND VM:" ""
    say "sudo ./tests/two_vms/access.sh reach $WHO@$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')"
}

reach() {
    need_you
    local to=${1:-}
    [[ $to =~ ^[a-z_][a-z0-9_-]*@[0-9.]+$ ]] || fail "Copy the whole line that the first VM showed."
    [ -f "$HOME_OF/$KEY" ] || fail "Type this first:  sudo ./tests/two_vms/access.sh second"
    without_our_lines "$HOME_OF/.ssh/config"
    printf '%s\n' "$BEGIN" "Host harness-one" "    HostName ${to#*@}" "    User ${to%@*}" "    IdentityFile ~/$KEY" "    IdentitiesOnly yes" \
        "    StrictHostKeyChecking accept-new" "    ServerAliveInterval 15" "Host github-two-vms-test" "    HostName github.com" "    User git" \
        "    IdentityFile ~/$KEY_GITHUB" "    IdentitiesOnly yes" "    StrictHostKeyChecking accept-new" "$END" | as_you tee -a "$HOME_OF/.ssh/config" > /dev/null
    as_you chmod 0600 "$HOME_OF/.ssh/config"
    as_you ssh -o BatchMode=yes -o ConnectTimeout=15 harness-one sudo -n true || fail "The first VM does not let this one in. Is it on, and did it show the line for this one?"
    say "The way to the first VM is open."
}

close() {
    need_you
    rm -f "$RULE" "$RULE.new" "$SSHD"
    without_our_lines "$HOME_OF/.ssh/authorized_keys"
    without_our_lines "$HOME_OF/.ssh/config"
    rm -f "$HOME_OF/$KEY" "$HOME_OF/$KEY.pub" "$HOME_OF/$KEY_GITHUB" "$HOME_OF/$KEY_GITHUB.pub"
    if [ -f "$OURS/ssh-server" ]; then
        systemctl disable -q --now ssh.service ssh.socket 2>/dev/null || true
        DEBIAN_FRONTEND=noninteractive apt-get -qq purge -y openssh-server > /dev/null
    elif systemctl is-active -q ssh; then
        systemctl reload ssh
    fi
    rm -rf "$OURS"
    say "The way in is closed. This is what check says now:" ""
    check
}

check() {
    local found=0 file
    there() { found=1; say "STILL THERE: $*"; }
    grep -rlsE '^[^#]*NOPASSWD' /etc/sudoers /etc/sudoers.d > /tmp/two-vms-check.$$ || true
    while read -r file; do there "administrator rights without a password, in $file"; done < /tmp/two-vms-check.$$
    rm -f /tmp/two-vms-check.$$
    [ ! -e "$SSHD" ] || there "the settings for the way in by SSH, $SSHD"
    ! systemctl is-active -q ssh.service ssh.socket 2>/dev/null || there "an SSH server that is at work. Right only if you wanted one yourself."
    while IFS=: read -r name _ uid _ _ home _; do
        [ "$uid" -ge 1000 ] || [ "$uid" = 0 ] || continue
        [ -d "$home" ] || continue
        for file in "$home/$KEY" "$home/$KEY_GITHUB"; do [ ! -e "$file" ] || there "a key of the tests, $file"; done
        ! grep -qs " $MARK\$" "$home/.ssh/authorized_keys" || there "a key of the tests may sign in as $name"
        for file in "$home/.claude/.credentials.json" "$home/.config/anthropic"; do
            [ ! -e "$file" ] || there "the sign-in of Claude Code, $file"
        done
        for file in "$home/.claude" "$home/.claude.json"; do
            [ ! -e "$file" ] || there "what Claude Code kept of its sessions, $file"
        done
        ! grep -qsE 'CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_(API_KEY|AUTH_TOKEN)' "$home/.bashrc" "$home/.profile" "$home/.bash_profile" || there "a key or token for Claude in the start files of $name"
        [ ! -e "$home/.local/bin/claude" ] || there "the program Claude Code of $name (harmless when it is signed out)"
    done < /etc/passwd
    ! pgrep -x claude > /dev/null || there "Claude Code is at work now"
    if [ "$found" = 0 ]; then say "Nothing of the tests is left in this VM."; return 0; fi
    return 1
}

case ${1:-} in
    second) second ;;
    first) first "${2:-}" ;;
    reach) reach "${2:-}" ;;
    close) close ;;
    check) check ;;
    *) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
