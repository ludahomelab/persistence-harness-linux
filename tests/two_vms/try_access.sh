#!/bin/bash
# Tries access.sh with two Debian 13 containers that have systemd, in the place of the two VMs. Needs Docker.
#     tests/two_vms/try_access.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
bad=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1: $2, not $3"; bad=$((bad + 1)); fi; }
in_one() { docker exec -u owner -w /home/owner/source one bash -c "$1" 2>&1; }
in_two() { docker exec -u owner -w /home/owner/source two bash -c "$1" 2>&1; }
S="echo made-up | sudo -S -p ''"          # (the password, as a person types it; without a terminal it is not remembered)
A="$S ./tests/two_vms/access.sh"

docker build -q -t two-vms-debian - > /dev/null <<'D' || exit 1
FROM debian:trixie
RUN apt-get update -q && apt-get install -y -q --no-install-recommends systemd systemd-sysv dbus sudo iproute2 procps ca-certificates \
 && useradd -m -s /bin/bash -G sudo owner && echo owner:made-up | chpasswd
CMD ["/sbin/init"]
D
trap 'docker rm -f one two > /dev/null 2>&1' EXIT
for name in one two; do
    docker run -d --name "$name" --hostname "harness-$name" --privileged --cgroupns=private --tmpfs /run --tmpfs /tmp two-vms-debian > /dev/null || exit 1
    docker cp . "$name:/home/owner/source" > /dev/null; docker exec "$name" chown -R owner:owner /home/owner/source
done
sleep 8
said=$(in_one "$A check"); check "a new Debian has nothing of the tests" "$?:$said" "0:Nothing of the tests is left in this VM."
in_one "sudo -k; sudo -n true" > /dev/null; check "sudo asks for a password there" "$?" 1
said=$(in_two "$A second"); echo "$said"
line=$(grep -m1 'access.sh first' <<< "$said"); line=${line/#sudo/$S}
check "the second VM shows a line for the first" "$([ -n "$line" ] && echo yes)" yes
in_one "$A first 'ssh-ed25519 nonsense'" > /dev/null; check "a broken key is refused" "$?" 1
said=$(in_one "$line"); echo "$said"
line2=$(grep -m1 'access.sh reach' <<< "$said"); line2=${line2/#sudo/$S}
said=$(in_two "$line2"); echo "$said"
check "the second VM reaches the first" "$(tail -1 <<< "$said")" "The way to the first VM is open."
check "and is administrator there" "$(in_two 'ssh harness-one sudo id -un')" root
check "it is the other one" "$(in_two 'ssh harness-one hostname')" harness-one
in_two "ssh -o IdentitiesOnly=yes -o IdentityFile=/dev/null -o PreferredAuthentications=password,keyboard-interactive -o BatchMode=no owner@\$(ssh -G harness-one | sed -n 's/^hostname //p') true < /dev/null" > /dev/null
check "nobody gets in without the key" "$?" 255
said=$(in_one "$A check"); check "check finds it open" "$?" 1; echo "$said"
in_one "$line" > /dev/null; check "the same line once more does no harm" "$?" 0
check "and lets the key in once, not twice" "$(in_one 'grep -c two-vms-test ~/.ssh/authorized_keys')" 1
in_two 'mkdir -p ~/.claude ~/.local/bin; echo {} > ~/.claude/.credentials.json; echo {} > ~/.claude.json; touch ~/.local/bin/claude; echo "Host mine" > ~/.ssh/config.new; cat ~/.ssh/config >> ~/.ssh/config.new; mv ~/.ssh/config.new ~/.ssh/config'
said=$(in_two "$A check"); echo "$said"
check "check finds the sign-in of Claude Code" "$(grep -c 'sign-in of Claude Code' <<< "$said")" 1
echo "---- close, in the first"; in_one "$A close"; check "after close nothing is left in the first" "$?" 0
check "its SSH server is gone" "$(in_one 'test -e /usr/sbin/sshd; echo $?')" 1
in_one "sudo -k; sudo -n true" > /dev/null; check "sudo asks for a password again" "$?" 1
in_two 'ssh -o ConnectTimeout=5 harness-one true' > /dev/null; check "the second does not reach it any more" "$?" 255
echo "---- close, in the second"; in_two "$A close"; check "close says that Claude Code is still signed in" "$?" 1
check "your own lines stay" "$(in_two 'cat ~/.ssh/config')" "Host mine"
in_two 'rm -r ~/.claude ~/.claude.json ~/.local/bin/claude'
in_two "$A check"; check "and then nothing is left there either" "$?" 0
echo; echo "$bad failed"; exit "$((bad > 0))"
