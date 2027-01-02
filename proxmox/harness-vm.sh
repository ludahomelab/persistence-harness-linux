#!/usr/bin/env bash
# Makes a virtual machine for Persistence Harness on Proxmox VE 9. Type this in the Shell of the Proxmox node:
#
#   bash -c "$(curl -fsSL https://raw.githubusercontent.com/ludahomelab/persistence-harness-linux/main/proxmox/harness-vm.sh)"
#
# It asks a few questions, and makes one new VM with the settings of docs/SETUP-PROXMOX.md: Debian 13 from Debian's
# own ready image, checked against Debian's checksum, and in it the whole harness, or nothing yet if you choose so.
#
# What it does to Proxmox: it makes this one VM, and nothing else. No package, no setting, no storage and no network of
# Proxmox is changed, and nothing of it stays on Proxmox. If it fails or you stop it, it takes away what it made itself.
#
# Your password is asked for in a box. It goes into the VM through Proxmox's guest agent, already scrambled as Linux
# keeps it, and never onto a command line, into a file on Proxmox or into the VM's settings.
#
# License: Apache-2.0, as the rest of this repository. The way it asks and works follows the VM scripts of
# https://github.com/community-scripts/ProxmoxVE (MIT). No code of theirs is in it.

{ set +x; } 2>/dev/null # (so that a password never shows, not even with bash -x)
set -Eeuo pipefail
umask 077

REPO=https://github.com/ludahomelab/persistence-harness-linux
REF=${HARNESS_REF:-main} # (another branch, for the tests)
IMAGES=https://cloud.debian.org/images/cloud/trixie/latest
IMAGE=debian-13-generic-amd64.qcow2 # ("genericcloud" has a kernel without the driver of the SPICE screen)
GUIDE=$REPO/blob/main/docs/SETUP-PROXMOX.md
TITLE="Persistence Harness"

KIND=full NAME='' VMID='' BRIDGE='' VLAN='' STORAGE='' ACCOUNT='' HASH='' DEVICES=''
MEMORY=8192 CORES=4 DISK=40 CPU=host ADMIN=yes ONBOOT=1
WORK='' OURS='' STAGE=asking WHERE='' STATUS_LINE=0 SAID=0 BOOT='' LISTENER='' ANSWER='' WHY='' BOX=''
NODE=$(uname -n)
NODE=${NODE%%.*} # (Proxmox's own name of this node is the same, with its capitals)

# ---- what it says ---------------------------------------------------------------------------------------------------

clear_line() { [ "$STATUS_LINE" = 0 ] || printf '\r\033[K'; STATUS_LINE=0; }
say() { clear_line; printf '%s\n' "$*"; }
begin() { clear_line; printf ' ... %s' "$*"; STATUS_LINE=1; [ -t 1 ] || printf '\n'; }
done_() { clear_line; printf ' \033[32mOK\033[0m  %s\n' "$*"; }
note() { # the newest line of a long step, in place of the one before
    [ -t 1 ] || return 0
    local width text=$*
    width=$(tput cols 2>/dev/null || echo 80)
    text=${text//[^[:print:]]/ }
    printf '\r\033[K ... %s' "${text:0:$((width - 7))}"
    STATUS_LINE=1
}
fail() { SAID=1; clear_line; printf '\n \033[31mNot finished:\033[0m %s\n' "$*" >&2; exit 1; }

trap 'WHERE="line $LINENO: $BASH_COMMAND"' ERR

# ---- the boxes ------------------------------------------------------------------------------------------------------

box() { # box <kind> <text> <height> <width> [more]: what was typed or chosen is in ANSWER
    local rc=0
    ANSWER=$(whiptail --backtitle "$TITLE on Proxmox" --title "$BOX" "$@" 3>&1 1>&2 2>&3) || rc=$?
    [ $rc = 0 ] && return 0
    if [ $rc != 1 ] && [ -n "$ANSWER" ]; then fail "The question could not be shown: $ANSWER"; fi
    return 1
}
ask() { BOX=$1; box --inputbox "$2" "${4:-10}" 72 "$3" || stop_here; }
tell() { BOX=$1; box --msgbox "$2" "${3:-10}" 72 || true; }
sure() { BOX=$1; box "${@:4}" --yesno "$2" "${3:-10}" 72; }
stop_here() { say "Stopped. Nothing was made."; exit 0; }

# ---- what is there on Proxmox ---------------------------------------------------------------------------------------

json() { perl -CO -MJSON -0777 -e 'my $d = decode_json(<STDIN>); '"$1"; } # (Proxmox itself is written in Perl, so this is there)

# What Proxmox answers goes to a file, and from there into short lines. If it refuses, or says something that is no
# answer, its own words are shown, so that nobody looks for the fault in the wrong place.
facts() { # facts <file> <Perl: lines of it> <command...>
    local file=$WORK/$1 lines=$2
    shift 2
    if "$@" >"$file.json" 2>"$file.said" </dev/null && json "$lines" <"$file.json" >"$file" 2>>"$file.said"; then return 0; fi
    clear_line
    { head -c 600 "$file.json"; echo; cat "$file.said"; } | grep -v '^ *$' | tail -n 12 | sed 's/^/     /' >&2 || true
    fail "Proxmox did not answer this as it should:  $*"
}

check_host() {
    [ "$(id -u)" = 0 ] || fail "This needs root. Open the Shell of the node in Proxmox, signed in as root."
    command -v pveversion >/dev/null && command -v qm >/dev/null || fail "This is not a Proxmox VE machine. Type it in the Shell of your Proxmox node."
    local version
    version=$(pveversion | sed -n 's|^pve-manager/\([0-9]*\)\..*|\1|p')
    [ "${version:-0}" -ge 9 ] || fail "This needs Proxmox VE 9. Here is $(pveversion | cut -d/ -f1,2)."
    [ "$(dpkg --print-architecture)" = amd64 ] || fail "This needs a 64-bit PC processor (amd64)."
    [ -c /dev/kvm ] || fail "Virtual machines cannot start here: the processor's virtualization (VT-x or AMD-V) is off in the BIOS."
    local tool
    for tool in whiptail perl curl openssl sha512sum genisoimage; do
        command -v "$tool" >/dev/null || fail "The program $tool is not on this Proxmox. It belongs to Proxmox VE 9, and this installs nothing."
    done
    [ -t 0 ] && [ -t 1 ] || fail "This asks questions, so it needs a terminal. Type it in the Shell of the node."
    local lines columns
    read -r lines columns < <(stty size 2>/dev/null || echo 0 0)
    if [ "$columns" -gt 0 ] && { [ "$columns" -lt 80 ] || [ "$lines" -lt 24 ]; }; then
        fail "The window is too small for the questions ($columns x $lines). Make it at least 80 x 24 and try again."
    fi
    # (space for Debian's image, for the few minutes until it is in the VM. Not in /tmp, which is memory.)
    [ "$(df --output=avail -k /var/tmp | tail -1)" -gt 1500000 ] || fail "Proxmox's own disk has less than 1.5 GB free (/var/tmp). Make some room first."
}

check_cluster() {
    [ -d "/etc/pve/nodes/$NODE" ] || fail "This machine is called $NODE, but Proxmox has no node with that name. Is it the Shell of the node itself?"
    facts quorum 'print !$d->{cluster} || $d->{cluster}{quorate} ? "yes" : "no"' cat /etc/pve/.members
    [ "$(cat "$WORK/quorum")" = yes ] || fail "This node has lost its cluster (no quorum), and Proxmox makes no VM then. Are the other nodes on?"
}

read_machines() { facts machines 'print join("\t", $_->{vmid}, $_->{name} // ""), "\n" for @$d' pvesh get /cluster/resources --type vm --output-format json; }

volumes_of() { # volumes with this number on any storage that works, whoever made them
    local store
    while read -r store; do
        timeout 20 pvesm list "$store" --vmid "$1" 2>/dev/null </dev/null | awk 'NR > 1 {print $1}' | grep -v ':backup/' || true
    done <"$WORK/stores"
}

id_is_free() { # says in WHY why not
    WHY=''
    [[ $1 =~ ^[1-9][0-9]{2,8}$ ]] || { WHY="An ID is a number from 100 to 999999999."; return 1; }
    local name
    read_machines
    if name=$(awk -F'\t' -v id="$1" '$1 == id {print $2; found = 1} END {exit !found}' "$WORK/machines"); then
        WHY="The ID $1 is taken${name:+ by \"$name\"}."
        return 1
    fi
    if ! pvesh get /cluster/nextid --vmid "$1" >/dev/null 2>"$WORK/nextid.said" </dev/null; then
        # (also where the datacenter's settings keep numbers of deleted VMs from being used again)
        WHY="Proxmox does not give out the ID $1: $(grep -v '^ *$' "$WORK/nextid.said" | tail -n 1 | sed 's/^vmid: *//' | cut -c1-200)"
        return 1
    fi
    [ -z "$(volumes_of "$1")" ] || { WHY="There is still a disk of an older VM with the ID $1 on a storage. This does not touch it."; return 1; }
}

find_free_id() { # into FREE. Empty if there is none near the one that Proxmox proposes
    local try
    FREE=$(pvesh get /cluster/nextid 2>/dev/null </dev/null | tr -dc 0-9) || true
    [ -n "$FREE" ] || return 0
    for ((try = 0; try < 100; try++)); do
        ! id_is_free "$FREE" || return 0
        FREE=$((FREE + 1))
    done
    FREE=''
}

# One line for each bridge, and for each VNet of Proxmox's SDN: name, whether the VM can have a VLAN tag there, and words
read_bridges() {
    facts bridges 'for (sort { $a->{iface} cmp $b->{iface} } @$d) {
        my $vnet = ($_->{type} // "") eq "vnet";
        my $aware = $_->{bridge_vlan_aware} || $_->{vlanaware};
        my $c = $_->{comments} // $_->{alias} // ""; $c =~ s/\s+/ /g; $c =~ s/^[ -]+//;
        $c = join "  ", ($vnet ? "SDN" : ()), ($aware ? "VLAN aware" : ()), (!$vnet && !$_->{active} ? "(not active)" : ()), substr($c, 0, 50);
        print join("\t", $_->{iface}, ($vnet && !$aware ? "no" : "yes"), $c), "\n" }' \
        pvesh get "/nodes/$NODE/network" --type any_bridge --output-format json
}

# One line for each storage that can hold the VM's disk: name, kind, free GB, whether it takes all of the size at once.
read_storages() {
    facts sparse 'print "$_->{storage}\n" for grep { $_->{sparse} } @$d' pvesh get /storage --output-format json
    facts stores 'print "$_->{storage}\n" for grep { $_->{active} && $_->{type} !~ /^(pbs|esxi)$/ } @$d' \
        pvesh get "/nodes/$NODE/storage" --enabled 1 --output-format json
    json 'for (@$d) {
        next if !$_->{active} || ",$_->{content}," !~ /,images,/ || $_->{type} =~ /^(iscsi|iscsidirect|esxi|pbs)$/;
        printf "%s %s %d %s\n", $_->{storage}, $_->{type}, ($_->{avail} // 0) / 1073741824, $_->{type} eq "lvm" ? "whole" : $_->{type} =~ /^zfs/ ? "zfs" : "thin" }' <"$WORK/stores.json" |
        while read -r name kind free whole; do
            [ "$whole" != zfs ] || { whole=whole; ! grep -qxF "$name" "$WORK/sparse" || whole=thin; }
            printf '%s %s %s %s\n' "$name" "$kind" "$free" "$whole"
        done >"$WORK/storages"
}
storage_fact() { awk -v s="$STORAGE" -v n="$1" '$1 == s {print $n}' "$WORK/storages"; }

# ---- the questions --------------------------------------------------------------------------------------------------

ask_kind() {
    BOX="What to make"
    box --notags --default-item "$KIND" --menu "This makes one new VM. Nothing else on this Proxmox is changed.\n\nWhat should be in it?" 14 76 2 \
        full "The whole harness, ready for your devices and a model" \
        plain "Only Debian, for the tests with two VMs (snapshot \"clean\")" || stop_here
    KIND=$ANSWER
}

ask_name() {
    local names default=$NAME try=1 word base
    read_machines
    names=$(cut -f2 "$WORK/machines")
    if [ -z "$default" ]; then
        if [ "$KIND" = plain ]; then
            default=harness-one
            ! grep -qixF harness-one <<<"$names" || default=harness-two
        else
            default=persistence-harness
        fi
        base=$default
        while grep -qixF "$default" <<<"$names"; do try=$((try + 1)); default=$base-$try; done
    fi
    while :; do
        ask "Hostname" "The VM's hostname. It is also its name in Proxmox, and later in Tailscale.\n\nLetters, numbers and hyphens." "$default" 11
        word=${ANSWER,,}
        word=${word//[[:space:]]/}
        if ! [[ $word =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ ]] || [[ $word =~ ^[0-9]+$ ]]; then
            tell "Hostname" "\"$word\" cannot be a hostname. Use letters, numbers and hyphens, with a letter or number at both ends, and not only numbers."
        elif grep -qixF "$word" <<<"$names" && ! sure "Hostname" "There is a VM or container called \"$word\" already. While both are there, your router may mix them up, and Tailscale calls the new one $word-1. Another name is better, also if you delete the old one later.\n\nUse the name anyway?" 13 --defaultno; then
            continue
        else
            break
        fi
    done
    NAME=$word
}

ask_id() {
    local default=$VMID free
    [ -n "$default" ] || { begin "Looking for a free ID"; find_free_id; clear_line; default=$FREE; }
    free=$default
    while :; do
        ask "Proxmox ID" "The number of the VM in Proxmox.\n\nThe next free one is filled in. Press Enter to take it, or type another." "$default" 11
        default=${ANSWER//[[:space:]]/}
        default=${default:-$free}
        id_is_free "$default" && break
        tell "Proxmox ID" "$WHY\n\nChoose another one."
        default=$free
    done
    VMID=$default
}

ask_bridge() {
    local list=() name words
    read_bridges
    while IFS=$'\t' read -r name _ words; do list+=("$name" "${words:- }"); done <"$WORK/bridges"
    [ ${#list[@]} -gt 0 ] || fail "This Proxmox has no network bridge. Make one first: click the node, Network, Create, Linux Bridge."
    [ -n "$BRIDGE" ] || { BRIDGE=${list[0]}; [[ " ${list[*]} " != *" vmbr0 "* ]] || BRIDGE=vmbr0; }
    BOX="Network bridge"
    box --default-item "$BRIDGE" --menu "Which bridge does the VM's network card go to?" 17 76 8 "${list[@]}" || stop_here
    BRIDGE=$ANSWER
    can_tag || VLAN=''
}
can_tag() { ! awk -F'\t' -v b="$BRIDGE" '$1 == b && $2 == "no" {found = 1} END {exit !found}' "$WORK/bridges"; }

ask_vlan() {
    local word=$VLAN
    can_tag || { tell "VLAN" "$BRIDGE is a VNet of Proxmox's SDN that takes no VLAN tags of VMs. It brings its own."; return 0; }
    while :; do
        ask "VLAN" "The VLAN tag for the VM's network card, a number from 1 to 4094.\n\nLeave it empty for no VLAN tag. The VM takes its address by DHCP, so that network needs DHCP and a way to the internet." "$word" 13
        word=${ANSWER//[[:space:]]/}
        [ -n "$word" ] || break
        if [[ $word =~ ^[1-9][0-9]{0,3}$ ]] && [ "$word" -le 4094 ]; then break; fi
        tell "VLAN" "\"$word\" is not a VLAN tag. Type a number from 1 to 4094, or leave it empty."
        word=$VLAN
    done
    VLAN=$word
}

storage_fits() { # name kind free whole
    WHY=''
    if [ "$4" = whole ] && [ "$3" -lt $((DISK + 1)) ]; then
        WHY="$1 has $3 GB free. This kind of storage sets aside all $DISK GB of the disk at once."
    elif [ "$3" -lt 12 ]; then
        WHY="$1 has only $3 GB free. The VM needs about 10 GB of real space from the start."
    fi
    [ -z "$WHY" ]
}

ask_storage() {
    local list=() name kind free whole words fits=0
    read_storages
    [ -s "$WORK/storages" ] || fail "No storage of this Proxmox takes disks of VMs. Click Datacenter, Storage, and allow \"Disk image\" on one."
    while read -r name kind free whole; do
        words="$kind, $free GB free, "
        [ "$whole" = whole ] && words+="takes all $DISK GB at once" || words+="takes only what is used"
        list+=("$name" "$words")
        if storage_fits "$name" "$kind" "$free" "$whole"; then fits=$((fits + 1)); [ -n "$STORAGE" ] || STORAGE=$name; fi
    done <"$WORK/storages"
    [ $fits -gt 0 ] || fail "No storage has room for this VM. $WHY"
    while :; do
        BOX="Storage"
        box --default-item "$STORAGE" --menu "Which storage does the VM's disk go to?" 17 76 8 "${list[@]}" || stop_here
        read -r name kind free whole < <(awk -v s="$ANSWER" '$1 == s' "$WORK/storages")
        if storage_fits "$name" "$kind" "$free" "$whole"; then break; fi
        tell "Storage" "$WHY\n\nChoose another one."
    done
    STORAGE=$ANSWER
}

ask_account() {
    local word
    while :; do
        ask "Your account in the VM" "A name for your own account, for the text console. It gets administrator rights (sudo). For example your first name.\n\nNot \"user\": that is the AI's name in its own computer." "$ACCOUNT" 12
        word=${ANSWER,,}
        word=${word//[[:space:]]/}
        if ! [[ $word =~ ^[a-z][a-z0-9_-]{0,30}$ ]]; then
            tell "Your account in the VM" "\"$word\" does not work as a name. Use small letters, numbers, - and _, and begin with a letter."
        elif [[ " $TAKEN " == *" $word "* ]] || [[ $word == systemd-* ]]; then
            tell "Your account in the VM" "\"$word\" is taken: the AI, the harness or Debian itself uses that name. Choose another one."
        else
            break
        fi
    done
    ACCOUNT=$word
}
# The names in Debian's image, those of Debian's own groups, and those that the harness uses.
TAKEN="user root persistence persistence-screen ph-screen daemon bin sys sync games man lp mail news uucp proxy www-data backup list irc gnats _apt nobody
 messagebus sshd polkitd uuidd tcpdump debian adm tty disk dialout fax voice cdrom floppy tape sudo audio dip operator src shadow utmp video sasl plugdev staff users
 nogroup kmem input sgx clock kvm render crontab netdev ssh _ssh tss admin landscape dnsmasq _chrony tailscale"
TAKEN=${TAKEN//$'\n'/ }

plain_signs() { local LC_ALL=C; [[ $1 != *[!\ -~]* ]]; }

ask_password() {
    local one two
    while :; do
        BOX="Your password in the VM"
        box --passwordbox "A password for \"$ACCOUNT\", for the VM's consoles and for sudo. At least 8 characters. Use one that you use nowhere else.\n\nNothing shows while you type." 12 72 || stop_here
        one=$ANSWER
        ANSWER=''
        if [ ${#one} -lt 8 ]; then tell "Your password in the VM" "That one is shorter than 8 characters."; continue; fi
        if ! plain_signs "$one"; then
            tell "Your password in the VM" "Use only letters without accents, numbers, spaces and the usual signs. The VM's plain consoles cannot take others."
            continue
        fi
        BOX="Your password in the VM"
        box --passwordbox "The same password once more." 9 72 || stop_here
        two=$ANSWER
        ANSWER=''
        [ "$one" != "$two" ] || break
        tell "Your password in the VM" "The two were not the same. Once more, please."
    done
    HASH=$(printf '%s' "$one" | openssl passwd -6 -stdin)
}

ask_number() { # ask_number <title> <words> <value> <least> <most> [height]
    local word=$3
    while :; do
        ask "$1" "$2" "$word" "${6:-11}"
        word=${ANSWER//[[:space:]]/}
        if [[ $word =~ ^[1-9][0-9]{0,6}$ ]] && [ "$word" -ge "$4" ] && [ "$word" -le "$5" ]; then break; fi
        tell "$1" "Type a number from $4 to $5."
        word=$3
    done
    ANSWER=$word
}

ask_devices() { # the way in for the owner's own computers
    local word=$DEVICES
    while :; do
        ask "Your own devices" "Your devices reach the harness through Tailscale, which is put into the VM too. The VM signs in there later, with an account of its own.\n\nWhich Tailscale account are your own devices signed in with? For example you@example.com.\n\nLeave it empty if it is the VM's account, or to say it later." "$word" 16
        word=${ANSWER,,}
        word=${word//[[:space:]]/}
        [ -n "$word" ] || break
        if [[ $word =~ ^[a-z0-9._%+-]+@[a-z0-9.-]+$ ]] && [ ${#word} -le 200 ]; then break; fi
        tell "Your own devices" "\"$word\" is not the name of a Tailscale account. Type it as Tailscale shows it, such as you@example.com or you@github, or leave it empty."
        word=$DEVICES
    done
    DEVICES=$word
}

least_memory() { [ "$KIND" = full ] && echo 6144 || echo 2048; }

ask_cpu() {
    BOX="Processor type"
    box --notags --default-item "$CPU" --menu "How the VM sees the processor:" 12 76 2 \
        host "host: all of this machine's processor (tested, fastest)" \
        x86-64-v3 "x86-64-v3: the same in a cluster that mixes Intel and AMD" || return 0
    CPU=$ANSWER
}

settle() { # all of it on one page. Each line can be changed, until you say that it is right
    local at=make free words last
    while :; do
        BOX="Is this right?"
        free=$(awk '/^MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
        words="Choose a line and press Enter to change it."
        last=()
        if [ "$KIND" = full ]; then last=(
            devices "Your devices:    ${DEVICES:-the VM account of Tailscale, or said later}"
            admin "The AI:          $([ "$ADMIN" = yes ] && echo "administrator in its own computer" || echo "no administrator rights")"
        ); fi
        [ "$free" -ge "$MEMORY" ] || words="Careful: this Proxmox has only $free MiB of memory free now."
        box --notags --default-item "$at" --cancel-button "Stop" --menu "$words" 24 76 16 \
            make ">>> Yes, make the VM now" \
            kind "In it:           $([ "$KIND" = full ] && echo "the whole harness" || echo "only Debian, with a snapshot \"clean\"")" \
            name "Hostname:        $NAME" \
            id "Proxmox ID:      $VMID" \
            bridge "Bridge:          $BRIDGE" \
            vlan "VLAN:            ${VLAN:-none}" \
            storage "Storage:         $STORAGE" \
            account "Your account:    $ACCOUNT" \
            password "Your password:   (set)" \
            memory "Memory:          $MEMORY MiB" \
            cores "Processor cores: $CORES" \
            cpu "Processor type:  $CPU" \
            disk "Disk:            $DISK GB" \
            onboot "With Proxmox:    $([ "$ONBOOT" = 1 ] && echo "starts by itself" || echo "does not start by itself")" \
            "${last[@]}" || stop_here
        at=$ANSWER
        case $at in
            make)
                # (what was free when it was asked can be taken by now)
                if ! id_is_free "$VMID"; then tell "Proxmox ID" "$WHY"; at=id; continue; fi
                read_storages
                if ! storage_fits "$STORAGE" "$(storage_fact 2)" "$(storage_fact 3)" "$(storage_fact 4)"; then tell "Storage" "$WHY"; at=storage; continue; fi
                return 0
                ;;
            kind) ask_kind; [ "$MEMORY" -ge "$(least_memory)" ] || MEMORY=$(least_memory) ;;
            name) ask_name ;;
            id) ask_id ;;
            bridge) ask_bridge ;;
            vlan) ask_vlan ;;
            storage) ask_storage ;;
            account) ask_account ;;
            password) ask_password ;;
            devices) ask_devices ;;
            memory)
                ask_number "Memory" "How much memory the VM has, in MiB. It is fixed: the harness plans with all of it.\n\n8192 is 8 GB. With 12288 the AI's Firefox has more room.\n\nFor two models in one run, which version 1.3.0 of the harness brings: 12288 or more." "$MEMORY" "$(least_memory)" 1048576 14
                MEMORY=$ANSWER
                ;;
            cores) ask_number "Processor cores" "How many cores of the processor the VM may use." "$CORES" 1 "$(nproc)"; CORES=$ANSWER ;;
            cpu) ask_cpu ;;
            disk) ask_number "Disk" "How big the VM's disk can get, in GB. The AI's own disk never grows past 24 GB in it.\n\nFor two models in one run, which version 1.3.0 of the harness brings: 64. It can also be made bigger later, in Proxmox." "$DISK" 32 4000 14; DISK=$ANSWER ;;
            onboot) ONBOOT=$((1 - ONBOOT)) ;;
            admin) [ "$ADMIN" = yes ] && ADMIN=no || ADMIN=yes ;;
        esac
    done
}

# ---- making it ------------------------------------------------------------------------------------------------------

is_ours() { [ -n "$OURS" ] && grep -q "^smbios1:.*$OURS" < <(qm config "$VMID" 2>/dev/null); }

take_away() { # only the VM that this made: it carries a mark that nobody else can have
    say "Taking VM $VMID away again ..."
    local try volume
    for try in 1 2 3 4 5 6; do
        qm stop "$VMID" --skiplock 1 >/dev/null 2>&1 || true
        qm destroy "$VMID" --skiplock 1 >/dev/null 2>&1 && break
        sleep 3
    done
    if qm config "$VMID" >/dev/null 2>&1; then
        say "It could not be removed. In Proxmox, click VM $VMID, More, Remove."
        return 0
    fi
    # (a copy that was cut off in the middle can leave a disk that belongs to no VM. There was none before.)
    for volume in $(pvesm list "$STORAGE" --vmid "$VMID" 2>/dev/null | awk 'NR > 1 {print $1}' | grep -v ':backup/' || true); do
        pvesm free "$volume" >/dev/null 2>&1 || true
    done
    say "Everything that this made is gone."
}

at_the_end() {
    local code=$?
    trap - EXIT
    trap '' INT TERM HUP
    no_more_listening
    [ -z "$WORK" ] || rm -rf "$WORK"
    if [ $code = 0 ] || [ $code -ge 129 ] || [ $SAID = 1 ]; then :; else printf '\n Not finished: something went wrong that this did not expect.\n     %s\n' "$WHERE" >&2 || true; fi
    if [ $code != 0 ] && [ "$STAGE" = making ] && is_ours; then
        take_away || true
    elif [ $code -ge 129 ] && [[ $STAGE =~ ^(asking|making)$ ]]; then
        say "Stopped. Nothing of it is on Proxmox." || true
    fi
    clear_line 2>/dev/null || true
    exit $code
}

window_closed() {
    # Once Debian is ready, the harness installs itself inside the VM and does not need this window.
    [ "$STAGE" != installing ] || STAGE=kept
    exit 129
}

stopped_by_hand() {
    trap '' INT
    clear_line
    if [ "$STAGE" = installing ]; then
        if sure "Stop?" "The harness is being installed inside VM $VMID.\n\nShould the VM be taken away again? With No it stays, and goes on installing by itself." 12 --defaultno; then STAGE=making; else STAGE=kept; fi
    fi
    exit 130
}

fetch_image() {
    local want got try
    for try in 1 2; do
        say "Loading Debian 13 from Debian (about 400 MB) ..."
        curl -fsSL --retry 3 --connect-timeout 20 -o "$WORK/sums" "$IMAGES/SHA512SUMS" || fail "Debian's server does not answer (cloud.debian.org). Is this Proxmox on the internet?"
        want=$(awk -v f="$IMAGE" '$2 == f || $2 == "*" f {print $1}' "$WORK/sums")
        [[ $want =~ ^[0-9a-f]{128}$ ]] || fail "Debian's list of checksums does not have $IMAGE."
        curl -fL --retry 3 --connect-timeout 20 --progress-bar -o "$WORK/debian.qcow2" "$IMAGES/$IMAGE" || fail "Loading Debian broke off. Nothing was made yet. Try again."
        got=$(sha512sum "$WORK/debian.qcow2" | cut -d' ' -f1)
        if [ "$got" = "$want" ]; then done_ "Debian's image is whole and is Debian's own (SHA-512)"; return 0; fi
        say "The checksum is not right. (Debian may have put a new image there just now.)"
    done
    fail "Debian's image is not what Debian's checksum says. Nothing was made with it."
}

seed() { # what Debian's image reads on its first start. No password in it, not even a scrambled one
    mkdir -p "$WORK/seed"
    printf 'instance-id: %s\nlocal-hostname: %s\n' "$OURS" "$NAME" >"$WORK/seed/meta-data"
    cat >"$WORK/seed/user-data" <<SEED
#cloud-config
hostname: "$NAME"
manage_etc_hosts: localhost
ssh_pwauth: false
disable_root: true
ssh_genkeytypes: []
bootcmd:
  - [systemctl, mask, --runtime, --now, --no-block, ssh.service, ssh.socket, apt-daily.timer, apt-daily-upgrade.timer, unattended-upgrades.service]
users:
  - name: "$ACCOUNT"
    gecos: "$ACCOUNT"
    shell: /bin/bash
    groups: [sudo, adm, cdrom, audio, video, plugdev]
    lock_passwd: true
runcmd:
  - |
    export DEBIAN_FRONTEND=noninteractive
    for try in 1 2 3 4 5 6 7 8 9 10; do
      apt-get -q -o DPkg::Lock::Timeout=120 update && apt-get -q -y -o DPkg::Lock::Timeout=120 install qemu-guest-agent && break
      sleep 10
    done
    systemctl start qemu-guest-agent
SEED
    genisoimage -quiet -volid cidata -joliet -rational-rock -o "$WORK/seed.raw" "$WORK/seed" 2>"$WORK/iso.log" || fail "The first settings could not be packed: $(tail -1 "$WORK/iso.log")"
}

quiet() { # quiet <what failed> <command...>: its words only if it fails
    local what=$1
    shift
    "$@" >"$WORK/out" 2>&1 </dev/null || { tail -15 "$WORK/out" | sed 's/^/     /' >&2; fail "$what"; }
}

make_vm() {
    local format='' net="virtio,bridge=$BRIDGE,firewall=1${VLAN:+,tag=$VLAN}"
    case $(storage_fact 2) in dir | nfs | cifs | cephfs | glusterfs) format=,format=qcow2 ;; esac
    OURS=$(cat /proc/sys/kernel/random/uuid)
    begin "Making VM $VMID"
    # (first without a disk: from here on the VM is this script's own, and can be taken away again)
    STAGE=making
    quiet "Proxmox did not make the VM." qm create "$VMID" --name "$NAME" --ostype l26 --smbios1 "uuid=$OURS" --tags persistence-harness \
        --description "Being made by the installer of Persistence Harness." \
        --memory "$MEMORY" --balloon "$MEMORY" --cores "$CORES" --sockets 1 --cpu "$CPU" \
        --scsihw virtio-scsi-single --vga qxl --serial0 socket --agent enabled=1 --net0 "$net" \
        --onboot "$ONBOOT" --startup down=300
    note "Copying Debian to the VM's disk"
    quiet "The disk could not be made on $STORAGE." qm set "$VMID" --scsi0 "$STORAGE:0,import-from=$WORK/debian.qcow2,discard=on,iothread=1,ssd=1$format"
    rm -f "$WORK/debian.qcow2"
    quiet "The disk could not get its size." qm disk resize "$VMID" scsi0 "${DISK}G"
    quiet "The first settings could not be put on $STORAGE." qm set "$VMID" --scsi1 "$STORAGE:0,import-from=$WORK/seed.raw$format"
    quiet "The start order could not be set." qm set "$VMID" --boot order=scsi0
    done_ "VM $VMID is made"
}

# ---- inside the VM, through Proxmox's guest agent -------------------------------------------------------------------

guest() { # guest <command...>: as root in the VM. What it says, and its own exit code
    local out
    out=$(qm guest exec "$VMID" --timeout 60 -- "$@" 2>/dev/null </dev/null) || return 125
    printf '%s' "$out" | json 'print $d->{"out-data"} // ""; exit($d->{exited} ? ($d->{exitcode} // 1) : 124)' 2>/dev/null
}
guest_reads() { # the same, with this one's input
    local out
    out=$(qm guest exec "$VMID" --timeout 60 --pass-stdin 1 -- "$@" 2>/dev/null) || return 125
    printf '%s' "$out" | json 'print $d->{"out-data"} // ""; exit($d->{exited} ? ($d->{exitcode} // 1) : 124)' 2>/dev/null
}

is_on() { [[ $(qm status "$VMID" 2>/dev/null) == *running* ]]; }

wait_for_vm() { # wait_for_vm <seconds> <words> [the start before]
    local until=$((SECONDS + $1)) boot='' alone=0
    while [ $SECONDS -lt $until ]; do
        note "$2 ($((until - SECONDS)) s left at most)"
        if boot=$(guest cat /proc/sys/kernel/random/boot_id) && [ -n "$boot" ] && [ "$boot" != "${3:-}" ]; then BOOT=$boot; return 0; fi
        # (without an address nothing more will come. The table shows it after Debian has waited for one.)
        if [ -z "$BOOT" ] && [ "$(its_address)" = none ] && [ $((alone += 1)) -gt 15 ]; then return 1; fi
        is_on || { sleep 5; is_on || fail "The VM went off by itself."; }
        sleep 3
    done
    return 1
}

work_in_vm() { # work_in_vm <words> <minutes> <script>: a long step, which goes on in the VM even without this window
    local words=$1 until=$((SECONDS + $2 * 60)) said silent=0
    guest_reads /bin/sh -c 'umask 077; mkdir -p /run/harness-vm; rm -f /run/harness-vm/*; cat > /run/harness-vm/step.sh' <<<"$3" >/dev/null || fail "The VM does not take orders."
    guest /usr/bin/systemd-run --quiet --collect --unit=harness-vm-step --setenv=HOME=/root --setenv=LC_ALL=C.UTF-8 --setenv=DEBIAN_FRONTEND=noninteractive \
        /bin/bash -c 'bash /run/harness-vm/step.sh > /var/log/harness-vm.log 2>&1 < /dev/null; echo $? > /run/harness-vm/code.new; mv /run/harness-vm/code.new /run/harness-vm/code' >/dev/null || fail "The VM does not take orders."
    while [ $SECONDS -lt $until ]; do
        sleep 4
        if said=$(guest /bin/sh -c 'cat /run/harness-vm/code 2>/dev/null || echo at-work; tail -c 400 /var/log/harness-vm.log | tr "\r" "\n" | grep -v "^ *$" | tail -n 1'); then
            silent=0
            note "$words: $(sed -n 2p <<<"$said")"
            case $(head -1 <<<"$said") in
                at-work) ;;
                0) return 0 ;;
                *) break ;;
            esac
        else
            silent=$((silent + 1))
            [ $silent -lt 45 ] || break
        fi
    done
    clear_line
    { guest tail -n 25 /var/log/harness-vm.log || true; } | sed 's/^/     /'
    return 1
}

listen() { # what Debian says on the VM's text console during its first start, in case it does not get through it
    perl -MIO::Socket::UNIX -e '$| = 1; my $s; for (1 .. 60) { $s = IO::Socket::UNIX->new(Peer => $ARGV[0]) and last; select undef, undef, undef, 0.5 }
        exit 1 unless $s; while (sysread $s, my $words, 4096) { print $words }' "/var/run/qemu-server/$VMID.serial0" >"$WORK/console" 2>/dev/null </dev/null &
    LISTENER=$!
}
no_more_listening() { [ -z "$LISTENER" ] || { kill "$LISTENER" 2>/dev/null; wait "$LISTENER" 2>/dev/null; LISTENER=''; } || true; }

its_address() { # from the table that Debian shows: its address, "none", or nothing while the table is not there yet
    sed -n 's/.*ci-info: | *e[a-z0-9]* *| *\(True\|False\) *| *\([^ |]*\) *|.*/\2/p' "$WORK/console" 2>/dev/null | awk '/^[0-9]+[.]/ {a = $1} END {if (NR) print a ? a : "none"}'
}

no_first_start() {
    no_more_listening
    clear_line
    tr -d '\r' <"$WORK/console" | sed 's/\x1b\[[0-9;?]*[A-Za-z]//g; s/^/     /' | cut -c1-110 | grep -v '^ *$' | tail -n 12 || true
    case $(its_address) in
        none) fail "The VM got no address. Is there DHCP on $BRIDGE${VLAN:+ with VLAN $VLAN}?" ;;
        '') fail "Debian did not get through its first start. Its last words are above. Is there DHCP on $BRIDGE${VLAN:+ with VLAN $VLAN}?" ;;
        *)
            ! grep -q 'Fetched [0-9]' "$WORK/console" || fail "Debian did not get through its first start. Its last words are above. Run the same line once more."
            fail "The VM got the address $(its_address), but could not load a program from Debian. May that network reach the internet?"
            ;;
    esac
}

prepare_debian() {
    local first
    begin "Starting Debian for the first time"
    quiet "The VM does not start." qm start "$VMID"
    listen
    wait_for_vm 600 "Debian's first start" || no_first_start
    local until=$((SECONDS + 300))
    until [[ $(guest cloud-init status || true) =~ status:\ (done|degraded|error|disabled) ]] || [ $SECONDS -gt $until ]; do sleep 2; done
    no_more_listening
    done_ "Debian is up"

    begin "Setting your password"
    printf '%s:%s\n' "$ACCOUNT" "$HASH" | guest_reads /usr/sbin/chpasswd -e >/dev/null || fail "Your password could not be set in the VM."
    HASH=''
    [ "$(guest passwd -S "$ACCOUNT" | cut -d' ' -f2)" = P ] || fail "Your password did not arrive in the VM."
    done_ "Your account $ACCOUNT is ready"

    work_in_vm "Bringing Debian up to date" 60 "$(guest_values)
$DEBIAN_STEP" || fail "Debian could not be brought up to date in the VM."
    # The settings of the first start have done their work: away with that small disk.
    quiet "The disk with the first settings could not be removed." qm disk unlink "$VMID" --idlist scsi1 --force 1
    done_ "Debian is up to date"

    begin "Restarting the VM"
    first=$BOOT
    quiet "The VM did not restart." qm reboot "$VMID" --timeout 300
    wait_for_vm 600 "Restarting the VM" "$first" || fail "The VM did not come back after its restart."
    ! grep -qE '^(scsi1|unused[0-9]+):' < <(qm config "$VMID") || fail "The disk with the first settings is still there."
    done_ "The VM restarts well, and its text console works"
}

guest_values() {
    printf 'ACCOUNT=%q\nREPO=%q\nREF=%q\nZONE=%q\nLAYOUT=%q\nVARIANT=%q\nMORE=%q\n' "$ACCOUNT" "$REPO" "$REF" \
        "$(timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || echo Etc/UTC)" \
        "$(sed -n 's/^XKBLAYOUT="\{0,1\}\([a-z,]*\).*/\1/p' /etc/default/keyboard 2>/dev/null)" \
        "$(sed -n 's/^XKBVARIANT="\{0,1\}\([a-z,_-]*\).*/\1/p' /etc/default/keyboard 2>/dev/null)" \
        "$([ "$ADMIN" = yes ] || echo --ai-without-admin)"
}

# The image of Debian's cloud team, made into the plain Debian that the guide's own way ends with.
DEBIAN_STEP='set -eu
apt="apt-get -q -y -o DPkg::Lock::Timeout=300 -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold"
# (Debian looks for updates by itself at its first start. That was held back until the next one, so that nobody else is at it now.)
echo "Loading the list of programs"
for try in 1 2 3 4 5 6; do ! $apt update || break; sleep 10; done
$apt dist-upgrade
$apt install git curl sudo ca-certificates qemu-guest-agent
[ -z "$ZONE" ] || timedatectl set-timezone "$ZONE" || true
if [ -n "$LAYOUT" ] && [ "$LAYOUT" != us ]; then
    printf "XKBMODEL=\"pc105\"\nXKBLAYOUT=\"%s\"\nXKBVARIANT=\"%s\"\nXKBOPTIONS=\"\"\nBACKSPACE=\"guess\"\n" "$LAYOUT" "$VARIANT" > /etc/default/keyboard
    $apt install console-setup keyboard-configuration
fi
echo "Taking out what this VM does not need"
# (no SSH server: nothing in this VM listens on your network. And nothing that updates programs during a run.)
# (kept: what makes the file system fill the disk at each start, after you made it bigger in Proxmox)
apt-mark manual netplan.io systemd-resolved systemd-timesyncd cloud-initramfs-growroot cloud-guest-utils locales > /dev/null
$apt purge openssh-server openssh-sftp-server unattended-upgrades cloud-init spice-vdagent
$apt autoremove --purge
rm -rf /etc/cloud /var/lib/cloud /var/log/cloud-init*.log /etc/ssh/ssh_host_* /etc/sudoers.d/90-cloud-init-users /etc/ssh/sshd_config.d/*cloud*
rm -f /etc/netplan/50-cloud-init.yaml
# (whatever network card Proxmox gives it, also after a restore as another VM)
printf "network:\n  version: 2\n  ethernets:\n    card:\n      match: {name: \"e*\"}\n      dhcp4: true\n      dhcp6: true\n" > /etc/netplan/60-harness-vm.yaml
chmod 600 /etc/netplan/60-harness-vm.yaml
netplan generate
# (names of machines at home are asked of your router, not shouted into the network, and nothing listens for such calls)
mkdir -p /etc/systemd/resolved.conf.d
printf "[Resolve]\nLLMNR=no\nMulticastDNS=no\n" > /etc/systemd/resolved.conf.d/harness-vm.conf
if [ ! -e /swapfile ] && [ -z "$(swapon --noheadings --show)" ]; then # (as Debian'"'"'s installer gives one. It takes no space until it is used.)
    fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap -q /swapfile
    echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi
systemctl enable serial-getty@ttyS0.service getty@tty1.service fstrim.timer
echo "Fetching the harness"
home=$(getent passwd "$ACCOUNT" | cut -d: -f6)
[ -d "$home/persistence-harness-linux" ] || runuser -u "$ACCOUNT" -- git clone -q --branch "$REF" "$REPO" "$home/persistence-harness-linux"
$apt clean
fstrim -a || true
echo "Ready"'

HARNESS_STEP='set -eu
cd "$(getent passwd "$ACCOUNT" | cut -d: -f6)/persistence-harness-linux"
./install.sh $MORE
if ! command -v tailscale > /dev/null; then
    echo "Installing Tailscale, by its own script"
    for try in 1 2 3; do ! { curl -fsSL https://tailscale.com/install.sh | sh; } || break; sleep 10; done
fi
apt-get clean
fstrim -a || true'

install_harness() {
    STAGE=installing
    say "Now the harness itself. It loads about 2.5 GB, so this takes 5 to 20 minutes."
    until work_in_vm "Installing" 180 "$(guest_values)
$HARNESS_STEP"; do
        BOX="The harness is not installed yet"
        if ! box --notags --menu "Its last words are above this box, and in the VM in /var/log/harness-vm.log. Often it was only the internet connection." 14 76 3 \
            again "Try it again: it goes on where it was" \
            keep "Leave the VM as it is" \
            away "Take the VM away again"; then ANSWER=keep; fi
        case $ANSWER in
            keep)
                STAGE=kept
                fail "The harness is not installed. VM $VMID stays. In its text console, type:  cd ~/persistence-harness-linux && sudo ./install.sh"
                ;;
            away) STAGE=making; fail "The harness could not be installed." ;;
        esac
    done
    done_ "The harness is installed"
    begin "Restarting the VM"
    local before=$BOOT until
    quiet "The VM did not restart." qm reboot "$VMID" --timeout 300
    STAGE=kept
    wait_for_vm 600 "Restarting the VM" "$before" || fail "The VM did not come back after its restart. It stays as it is: look at its console in Proxmox."
    until=$((SECONDS + 120))
    until guest systemctl is-active -q ph-app && guest systemctl is-active -q ph-root; do
        [ $SECONDS -lt $until ] || fail "The harness did not start by itself. The VM stays. Its text console says more:  sudo persistence-harness logs"
        sleep 3
    done
    done_ "The harness starts by itself"
    if guest test -x /usr/bin/tailscale; then done_ "Tailscale is in the VM, and waits for its sign-in"; else say " --  Tailscale could not be loaded. Step 6 of the guide says how to put it in."; fi
    if [ -n "$DEVICES" ]; then
        if guest persistence-harness account "$DEVICES" >/dev/null; then
            done_ "Devices of $DEVICES may ask to connect"
        else
            say " --  Your devices' account was not taken. Type in the VM:  sudo persistence-harness account $DEVICES"
        fi
    fi
}

keep_clean() {
    begin "Taking the snapshot \"clean\""
    STAGE=kept
    quiet "The VM did not shut down." qm shutdown "$VMID" --timeout 300
    facts feature 'print $d->{hasFeature} ? "yes" : "no"' pvesh get "/nodes/$NODE/qemu/$VMID/feature" --feature snapshot --output-format json
    if [ "$(cat "$WORK/feature")" = yes ]; then
        quiet "The snapshot could not be taken. The VM stays." qm snapshot "$VMID" clean --description "An empty Debian, before any test"
        done_ "Snapshot \"clean\" is taken"
    else
        clear_line
        say " --  $STORAGE cannot take snapshots, so there is no snapshot \"clean\". The way back is then to delete this VM and make a new one."
    fi
    quiet "The VM does not start again." qm start "$VMID"
    wait_for_vm 600 "Starting the VM" || true
    clear_line
}

address() { guest /bin/sh -c "ip -4 route get 1.1.1.1 | sed -n 's/.* src \\([0-9.]*\\).*/\\1/p'" || true; }

notes() {
    local words
    if [ "$KIND" = full ]; then
        words="**Persistence Harness**, made by its installer. Text console: the arrow beside Console, xterm.js, as \`$ACCOUNT\`. What to type there and what comes next: [the guide]($GUIDE)."
    else
        words="Debian 13 for the tests of **Persistence Harness** with two VMs: [the plan]($REPO/blob/main/docs/TWO-VMS.md). Text console: the arrow beside Console, xterm.js, as \`$ACCOUNT\`."
    fi
    qm set "$VMID" --description "$words" >/dev/null 2>&1 || true
}

farewell() {
    local ip
    ip=$(address)
    say ""
    say " VM $VMID \"$NAME\" is ready and on.${ip:+ Its address is $ip.}"
    say ""
    if [ "$KIND" = full ]; then
        say " Two things are left, and they are yours:"
        say ""
        say " 1. Your way in. Click VM $VMID in Proxmox, then the little arrow beside Console, xterm.js. Press Enter,"
        say "    sign in as $ACCOUNT, and type this line. You can copy and paste there."
        say ""
        say "      sudo persistence-harness connect"
        say ""
        say "    It signs the VM in to Tailscale, says what to click there, and ends with the address and a code"
        say "    for your computer."
        say " 2. Your model. On the page that opens: Run Management, Models."
        say ""
        say " More on both, in steps 6 and 7:  $GUIDE"
    else
        say " Its text console: click VM $VMID in Proxmox, then the little arrow beside Console, xterm.js. Press Enter"
        say " and sign in as $ACCOUNT. You can copy and paste there."
        say ""
        say " What comes next (part 3, for both VMs):"
        say "   $REPO/blob/main/docs/TWO-VMS.md"
    fi
    say ""
}

main() {
    check_host
    trap at_the_end EXIT
    trap stopped_by_hand INT
    trap window_closed HUP TERM
    WORK=$(mktemp -d /var/tmp/harness-vm.XXXXXX)
    check_cluster
    read_storages
    [ "$CORES" -le "$(nproc)" ] || CORES=$(nproc)
    ask_kind
    ask_name
    ask_id
    ask_bridge
    ! can_tag || ask_vlan
    ask_storage
    ask_account
    ask_password
    [ "$KIND" != full ] || ask_devices
    settle
    clear 2>/dev/null || true
    say ""
    say " Persistence Harness: making VM $VMID \"$NAME\". Leave this window open."
    say ""
    fetch_image
    seed
    make_vm
    prepare_debian
    if [ "$KIND" = full ]; then install_harness; else keep_clean; fi
    STAGE=finished
    notes
    farewell
}

main "$@"
