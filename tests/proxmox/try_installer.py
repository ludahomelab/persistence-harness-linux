"""proxmox/harness-vm.sh, used as a person uses it: one line typed on a real Proxmox VE, and its boxes answered in a
terminal. The Proxmox is the one of pve.py.

    try_installer.py whole      the harness in a VM, with what is there beside the harness afterwards
    try_installer.py plain      empty VMs one after the other, on each kind of storage, one of them in a VLAN
    try_installer.py stops      stopped and failed at each place: nothing may stay

HARNESS_REF says which branch or commit is tried."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pexpect
import pyte

import pve

REF = os.environ.get("HARNESS_REF", "main")
RAW = f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', 'ludahomelab/persistence-harness-linux')}/{os.environ.get('GITHUB_SHA') or REF}/proxmox/harness-vm.sh"  # (by its number: a branch's file is kept for some minutes there)
PASSWORD = "Made-up: 4 tests"
OUT = Path(os.environ.get("OUT", "/tmp/out"))
DOWN, ENTER, TAB, ESCAPE = "\x1b[B", "\r", "\t", "\x1b"
bad = []


def check(name: str, good, said: object = "") -> bool:
    words = str(said).strip().replace("\n", " | ")[:900]
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + words if words else ''}", flush=True)
    if not good:
        bad.append(name)
    return bool(good)


class Person:
    """Somebody at Proxmox's Shell: sees the screen, types."""

    def __init__(self, line: str, lines: int = 40, columns: int = 110):
        self.screen, self.all = pyte.Screen(columns, lines), ""
        self.stream = pyte.Stream(self.screen)
        self.shell = pexpect.spawn("ssh", ["-tt", *pve.SSH, "-p", str(pve.PORT), "root@127.0.0.1", line],
                                   dimensions=(lines, columns), encoding="utf-8", codec_errors="replace",
                                   env={**os.environ, "TERM": "linux", "LANG": "C.UTF-8"}, timeout=5)  # fmt: skip
        self.began = time.monotonic()

    def look(self, seconds: float = 0.3) -> str:
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            try:
                text = self.shell.read_nonblocking(65536, 0.1)
                self.all += text
                self.stream.feed(text)
                for step in re.findall(r"OK\x1b\[0m  ([^\r\n]+)", text):
                    print(f"      {time.monotonic() - self.began:5.0f} s  {step}", flush=True)
            except pexpect.TIMEOUT:
                pass
            except pexpect.EOF:
                break
        return "\n".join(line.rstrip() for line in self.screen.display).strip()

    def see(self, words: str, seconds: float = 40) -> str:
        """Waits until the screen has this."""
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            now = self.look()
            if re.search(words, now):
                return self.look(0.3)
            if not self.shell.isalive():
                self.look(1)
                if re.search(words, self.words()):
                    return self.words()
                break
        raise AssertionError(f"not seen in {seconds} s: {words}\n--- the screen:\n{self.look()}\n--- the last words:\n{self.words()[-2500:]}")

    def words(self) -> str:
        return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\r", " ", self.all)

    def type(self, keys: str) -> None:
        self.shell.send(keys)

    def fill(self, words: str, text: str | None) -> str:
        """An input box: what stands in it is replaced, or left with None. Gives the screen back as it was."""
        was = self.see(words)
        if text is not None:
            self.type("\x7f" * 40)
            self.type(text)
            self.look(0.4)
        self.type(ENTER)
        self.look(0.6)
        return was

    def choose(self, words: str, line: str) -> str:
        """A menu: the line with these words."""
        was = self.see(words)
        self.type("\x1b[A" * 20)  # (to the top)
        self.look(0.4)
        for _ in range(30):
            marked = self.marked()
            if re.search(line, marked):
                self.type(ENTER)
                self.look(0.6)
                return was
            self.type(DOWN)
            self.look(0.25)
        raise AssertionError(f"no line {line} in\n{was}\n(marked last: {marked})")

    def marked(self) -> str:
        """The words of the menu that are marked: they stand on another colour than the lines around them."""
        rows = {}
        for y in range(self.screen.lines):
            row = self.screen.buffer[y]
            for x in range(self.screen.columns):
                cell = row[x]
                if cell.bg == "red" or cell.reverse:
                    rows.setdefault(y, []).append(cell.data)
        found = ["".join(cells) for cells in rows.values()]
        return "\n".join(row for row in found if "<" not in row)

    def end(self, seconds: float = 60) -> int:
        if self.shell.closed:
            return -1
        until = time.monotonic() + seconds
        while time.monotonic() < until and self.shell.isalive():
            self.look(0.5)
        self.look(0.5)
        self.shell.close()
        return self.shell.exitstatus if self.shell.exitstatus is not None else -1


def line(before: str = "") -> str:
    """What the guide says, with the branch that is tried."""
    return f'{before} HARNESS_REF={REF} bash -c "$(curl -fsSL {RAW})"'


def answer(kind: str = "full", name=None, vmid=None, bridge=None, vlan=None, storage=None, account="maria", devices="owner@example.com", upto="", lines=40, before="") -> Person:
    """Goes through the questions, up to the page with all of them."""
    person = Person(line(before), lines=lines)
    steps = [
        ("kind", lambda: person.choose("What should be in it", "whole harness" if kind == "full" else "Only Debian")),
        ("name", lambda: person.fill("The VM's hostname", name)),
        ("id", lambda: person.fill("The number of the VM", vmid)),
        ("bridge", lambda: person.choose("Which bridge", bridge or "vmbr0")),
        ("vlan", lambda: vlan is False or person.fill("The VLAN tag", vlan)),  # (False: it must not be asked)
        ("storage", lambda: person.choose("Which storage", storage or r"local-lvm")),
        ("account", lambda: person.fill("A name for your own account", account)),
        ("password", lambda: person.fill("A password for", PASSWORD)),
        ("again", lambda: person.fill("The same password once more", PASSWORD)),
        ("devices", lambda: kind != "full" or person.fill("Which Tailscale account", devices)),
    ]
    for word, act in steps:
        if word == upto:
            return person
        act()
    person.see("Is this right")
    return person


def picture(person: Person, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.txt").write_text(person.look())
    print(person.look(), flush=True)


def out(command: str, seconds: float = 600) -> str:
    return pve.out(command, seconds)


def guest(vmid: str, command: str, seconds: int = 60) -> str:
    try:
        said = out(f"qm guest exec {vmid} --timeout {seconds} -- /bin/bash -c {json.dumps(command).replace('$', chr(92) + '$').replace('`', chr(92) + '`')}", seconds + 60)
    except subprocess.TimeoutExpired:
        return ""  # (a slow test machine: the one who asked asks again)
    try:
        now = json.loads(said)
        return (now.get("out-data", "") + now.get("err-data", "")).strip()
    except ValueError:
        return f"(no answer: {said})"


def host_now() -> dict:
    """All of Proxmox that a script could have changed: its settings, programs, network, storages, files and VMs."""
    return {
        "VMs": out("qm list | awk 'NR>1{print $1, $2}'; pct list; ls /etc/pve/qemu-server /etc/pve/firewall 2>/dev/null"),
        "volumes": out("for s in $(pvesm status | awk 'NR>1{print $1}'); do pvesm list $s; done; lvs --noheadings -o lv_name; zfs list -H -o name 2>/dev/null; ls -R /mnt/thin 2>/dev/null"),
        "programs": out("dpkg-query -W | sha256sum"),
        "settings": out("find /etc -xdev -type f ! -path '/etc/pve/*' ! -path '/etc/lvm/backup/*' ! -path '/etc/lvm/archive/*' ! -name '*.lock' -exec sha256sum {} + | sort -k2; cat /etc/pve/storage.cfg /etc/pve/datacenter.cfg /etc/pve/jobs.cfg 2>/dev/null"),
        "network": out("ip -o link | awk '{print $2}' | sort; ip -o -4 addr | awk '{print $2, $4}'; bridge vlan | grep -v tap"),
        "left files": out("ls -A /var/tmp /tmp /root /var/lib/vz/images /var/lib/vz/template/iso /var/lib/vz/import 2>/dev/null | grep -v systemd-private | grep -vE 'pve-reserved-ports'; ls -A /dev/shm | grep -v '^qb-'"),  # (qb-: Proxmox's own cluster service, whoever asks it)
    }


def same_host(name: str, before: dict, but: tuple = ()) -> None:
    now = host_now()
    other = {key: sorted(set(before[key].splitlines()) ^ set(now[key].splitlines())) or "(in another order)" for key in before if before[key] != now[key] and key not in but}
    check(f"{name}: Proxmox is as it was", not other, other)


def secrets(name: str, vmid: str) -> None:
    """The password, or what it was scrambled to, must be nowhere on Proxmox and in nothing that Proxmox keeps of the VM."""
    scrambled = guest(vmid, "getent shadow maria | cut -d: -f2")
    check(f"{name}: the password is in the VM, scrambled", scrambled.startswith("$6$"), scrambled[:3])
    pve.WORK.joinpath("words").write_text(f"{PASSWORD}\n{scrambled}\n")
    pve.copy(str(pve.WORK / "words"), "root@127.0.0.1:/run/words")
    found = out("grep -rlaF -f /run/words /etc /var/log /var/tmp /tmp /root /run/log /var/lib/pve-cluster /var/lib/pve-manager /var/lib/vz 2>/dev/null; journalctl --no-pager | grep -cF -f /run/words; rm /run/words")
    check(f"{name}: neither is in a file or a log of Proxmox", found == "0", found)
    # (by the grain in it, which no command here names)
    found = guest(vmid, "journalctl --no-pager | grep -cE 'Made-[u]p: 4'; grep -rlaF \"$(getent shadow maria | cut -d'$' -f3)\" /etc /var /run /root /home /tmp 2>/dev/null | grep -vx '/etc/shadow-*'", 300)
    check(f"{name}: nor in a log of the VM", found == "0", found)


def settings(title: str, vmid: str, **wanted) -> None:
    config = out(f"qm config {vmid}")
    has = dict(row.split(": ", 1) for row in config.splitlines() if ": " in row)
    disk = has.get("scsi0", "")
    good = {
        "name": has.get("name") == wanted["name"], "memory": has.get("memory") == has.get("balloon") == "8192", "cores": has.get("cores") == wanted.get("cores", "4"),
        "cpu": has.get("cpu") == "host", "vga": has.get("vga") == "qxl", "serial": has.get("serial0") == "socket", "agent": "1" in has.get("agent", ""),
        "scsihw": has.get("scsihw") == "virtio-scsi-single", "disk": all(word in disk for word in ("discard=on", "iothread=1", "ssd=1", f"size={wanted.get('disk', '40')}G", wanted.get("storage", "local-lvm") + ":")),
        "net": has.get("net0", "").startswith("virtio=") and f"bridge={wanted.get('bridge', 'vmbr0')}" in has["net0"], "vlan": (f"tag={wanted['vlan']}" in has["net0"]) if wanted.get("vlan") else "tag=" not in has.get("net0", ""),
        "onboot": has.get("onboot") == "1", "startup": has.get("startup") == "down=300", "nothing left over": not re.search(r"(?m)^(scsi1|unused\d|ide\d|args|ci\w+):", config),
    }  # fmt: skip
    check(f"{title}: the VM has the settings of the guide", all(good.values()), {key for key, value in good.items() if not value} or disk)
    if not all(good.values()):
        print(config)


def inside(name: str, vmid: str, hostname: str) -> dict:
    said = guest(vmid, "hostname; cat /etc/machine-id; cat /sys/class/net/e*/address; ls /etc/ssh/ssh_host* 2>/dev/null | wc -l; ss -Hltn | awk '{print $4}' | tr '\\n' ' '; echo; "
                       "dpkg-query -W -f '${db:Status-Status} ${Package}\n' openssh-server cloud-init spice-vdagent unattended-upgrades 2>/dev/null | grep ^installed | tr '\n' ' '; echo; df -BG --output=size / | tail -1; "
                       "systemctl is-active serial-getty@ttyS0 getty@tty1 | tr '\\n' ' '; echo; systemctl --failed --no-legend | wc -l; systemctl --failed --no-legend; id maria; grep 127.0.1.1 /etc/hosts; "
                       "lsblk -dno NAME,ROTA,DISC-GRAN | grep ^sd; cat /proc/swaps | wc -l; timedatectl show -p Timezone --value; resolvectl query deb.debian.org | head -1; grep -rn NOPASSWD /etc/sudoers.d /etc/sudoers | grep -v '#'; uname -r; ls /boot/vmlinuz*")  # fmt: skip
    print(said, flush=True)
    rows = said.splitlines()
    check(f"{name}: its hostname", rows[0] == hostname, rows[0])
    check(f"{name}: no SSH server, no cloud-init, nothing that listens on the network", rows[3] == "0" and not re.search(r"(0\.0\.0\.0|\*|\[::\]):", rows[4]) and not rows[5].strip(), rows[3:6])
    check(f"{name}: the file system fills the disk", int(re.sub(r"\D", "", rows[6]) or 0) >= 30, rows[6])
    check(f"{name}: both consoles have a login", rows[7].split() == ["active", "active"], rows[7])
    check(f"{name}: no service of Debian failed", rows[8] == "0", rows[8:10])
    check(f"{name}: the disk is an SSD to Debian, and gives space back", re.search(r"(?m)^sda\s+0\s+[1-9]", said), re.findall(r"(?m)^sd.*", said))
    check(f"{name}: one disk only", len(re.findall(r"(?m)^sd", said)) == 1)
    check(f"{name}: sudo asks for the password", "NOPASSWD" not in said)
    check(f"{name}: Proxmox's time zone", "America/New_York" in said)
    print(guest(vmid, "systemctl list-unit-files --state=masked,masked-runtime --no-legend | grep -E 'ssh|apt|unattended'; systemctl is-enabled apt-daily.timer; systemd-analyze; systemd-analyze blame | head -8; systemd-analyze critical-chain | head -12"), flush=True)
    return {"machine": rows[1], "card": rows[2]}


def console(name: str, vmid: str, hostname: str) -> None:
    """The text console, as Proxmox's xterm.js opens it, and a sign-in there."""
    shell = pexpect.spawn("ssh", ["-tt", *pve.SSH, "-p", str(pve.PORT), "root@127.0.0.1", f"qm terminal {vmid} -iface serial0"], encoding="utf-8", codec_errors="replace", timeout=30)
    try:
        shell.expect("starting serial terminal")
        time.sleep(1)
        shell.send("\r")
        shell.expect(f"{hostname} login: ")
        shell.send("maria\r")
        shell.expect("Password: ")
        shell.send(PASSWORD + "\r")
        shell.expect(r"maria@" + hostname + r":~\$ ")
        shell.send("sudo id -u\r")
        shell.expect("password for maria: ")
        shell.send(PASSWORD + "\r")
        shell.expect(r"[\r\n]0[\r\n]")
        shell.send("ls\r")
        shell.expect("persistence-harness-linux")
        shell.send("exit\r")
        shell.expect("login: ")
        check(f"{name}: the text console takes your name and password, and sudo works", True)
    except (pexpect.TIMEOUT, pexpect.EOF):
        check(f"{name}: the text console takes your name and password, and sudo works", False, shell.before)
    shell.close(force=True)


def sign_in(vmid: str) -> None:
    """The one line that is left: with the real Tailscale, up to the address where its account is asked for."""
    shell = pexpect.spawn("ssh", ["-tt", *pve.SSH, "-p", str(pve.PORT), "root@127.0.0.1", f"qm terminal {vmid} -iface serial0"], encoding="utf-8", codec_errors="replace", timeout=60)
    try:
        shell.expect("starting serial terminal")
        time.sleep(1)
        shell.send("\r")
        if shell.expect([" login: ", r":~\$ "]) == 0:
            shell.send("maria\r")
            shell.expect("Password: ")
            shell.send(PASSWORD + "\r")
            shell.expect(r":~\$ ")
        shell.send("sudo -k; sudo persistence-harness connect\r")
        shell.expect("password for maria: ")
        shell.send(PASSWORD + "\r")
        shell.expect("with an account of its own")
        good = shell.expect([r"https://login\.tailscale\.com/a/\w+", pexpect.TIMEOUT], timeout=90) == 0
        shell.send("\x03")
        shell.expect(r":~\$ ")
        shell.send("exit\r")
        time.sleep(1)
    except (pexpect.TIMEOUT, pexpect.EOF):
        good = False
    check("the one line that is left shows where the VM signs in to Tailscale", good, (shell.before or "")[-500:])
    shell.close(force=True)


def shot(vmid: str, name: str) -> str:
    out(f"pvesh create /nodes/{pve.NODE}/qemu/{vmid}/monitor --command 'screendump /run/shot.ppm'")
    pve.copy("root@127.0.0.1:/run/shot.ppm", str(OUT / f"{name}.ppm"))
    return (OUT / f"{name}.ppm").read_bytes()[:20].decode("latin-1").split("\n")[1]


def make(person: Person, seconds: float) -> str:
    person.choose("Is this right", "make the VM now")
    return person.see(r"is ready and on\.|Not finished|not installed yet", seconds)


def whole() -> None:
    before = host_now()
    person = answer("full", lines=30)
    picture(person, "all-settings")
    seen = person.look()
    check("the next free ID and the guide's values are filled in", all(word in seen for word in ("100", "vmbr0", "none", "local-lvm", "maria", "8192", "40 GB")), "")
    out("(while :; do ps -eo args; sleep 0.2; done > /dev/shm/seen 2>&1) >/dev/null 2>&1 & echo $! > /run/watch")
    said = make(person, 12000)  # (a VM in a VM is slow on some of the test machines)
    code = person.end()
    print(person.words()[-3500:] if "ready and on" not in said else said, flush=True)
    if not check("one line, some answers, and the VM is ready", code == 0 and "ready and on" in said, f"exit {code}, {time.monotonic() - person.began:.0f} s"):
        print(guest("100", "tail -80 /var/log/harness-vm.log; journalctl -b --no-pager | tail -60"))
        return
    out("kill $(cat /run/watch); pkill -f 'ps -eo args'")
    check("no command line ever had the password or its scrambled form", out("grep -cF -e 'Made-up: 4' -e '$6$' /dev/shm/seen; rm /dev/shm/seen /run/watch") == "0")
    settings("whole", "100", name="persistence-harness")
    inside("whole", "100", "persistence-harness")
    secrets("whole", "100")
    console("whole", "100", "persistence-harness")
    said = guest("100", "persistence-harness account; tailscale version | head -1")
    check("whole: Tailscale is in the VM, and the devices' account is let in", "owner@example.com may ask" in said and re.search(r"(?m)^1\.\d+", said), said)
    sign_in("100")
    same_host("whole", before, but=("VMs", "volumes", "network"))
    check("whole: only the one VM was added", out("qm list | awk 'NR>1{print $1}'") == "100" and out("pvesm list local-lvm | awk 'NR>1{print $1}'") == "local-lvm:vm-100-disk-0", out("qm list; pvesm list local-lvm"))
    print("real space:", out("lvs -o lv_name,lv_size,data_percent pve"))
    print(guest("100", "persistence-harness status; free -m; df -h /; systemd-analyze"))
    out("qm start 100")
    # The harness itself, in this VM: a run with a made-up model on another machine.
    model = "http://10.0.2.2:8099"
    guest("100", f"systemd-run --collect --unit=trying --setenv=MODEL={model} --setenv=HOME=/root --setenv=PATIENCE=4 bash -c 'cd /root && python3 -B /home/maria/persistence-harness-linux/tests/linux_vm/stage2.py run > /root/run.txt 2>&1; echo ended $? >> /root/run.txt'")
    size = ""
    until = time.monotonic() + 5400
    while time.monotonic() < until and "\nended" not in (said := guest("100", "tail -c 60000 /root/run.txt")):
        if not size and "picture of its screen" in said:
            size = shot("100", "desktop")
        time.sleep(10)
    print(said[-30000:])
    check("the harness works in it: a whole run through the page", said.rstrip().endswith("ended 0"), said[-300:])
    check("the VM's SPICE screen shows the AI's desktop, 1280 x 800", size == "1280 800", size)
    ticket = out(f"pvesh create /nodes/{pve.NODE}/qemu/100/spiceproxy --output-format json")
    check("Proxmox gives a SPICE sign-in for it", '"tls-port"' in ticket, ticket[:80])
    guest("100", "rm -f /root/run.txt")
    began = time.monotonic()
    out("qm shutdown 100 --timeout 300")
    check("a shutdown from Proxmox", "stopped" in out("qm status 100"), f"{time.monotonic() - began:.0f} s")
    out("qm disk resize 100 scsi0 44G; qm start 100")
    until = time.monotonic() + 600
    while time.monotonic() < until and "4" not in (grown := guest("100", "df -BG --output=size / | tail -1")):
        time.sleep(5)
    check("a disk that was made bigger in Proxmox is used after a restart, by itself", "43G" in grown or "44G" in grown, grown)


def second_disk() -> None:
    """More kinds of storage, and a bridge with a VLAN in which a small server gives addresses. For the tests only."""
    print(out(r"""set -e
      export DEBIAN_FRONTEND=noninteractive
      rm -f /etc/apt/sources.list.d/pve-enterprise.sources /etc/apt/sources.list.d/ceph.sources
      systemctl stop pve-daily-update.timer pve-daily-update.service 2>/dev/null || true
      until apt-get -qq update; do sleep 5; done; apt-get -qq -o DPkg::Lock::Timeout=300 install -y dnsmasq-base >/dev/null
      disk=$(ls /dev/disk/by-id/scsi-*second | head -1)  # (by its name: which one is sda changes from start to start)
      sfdisk -q $disk <<< $'label: gpt\n,45G\n,45G\n,45G\n,45G\n'; udevadm settle; sleep 2
      zpool create -f tank ${disk}-part1; pvesm add zfspool zfs-thick --pool tank --content images; pvesm add zfspool zfs-thin --pool tank --content images --sparse 1
      vgcreate -y -q thick ${disk}-part2; pvesm add lvm lvm-thick --vgname thick --content images
      mkfs.btrfs -q -f ${disk}-part3; mkdir -p /mnt/btr /mnt/dir; mount ${disk}-part3 /mnt/btr; pvesm add btrfs btr --path /mnt/btr --content images
      mkfs.ext4 -q -F ${disk}-part4; mount ${disk}-part4 /mnt/dir; pvesm add dir folder --path /mnt/dir --content images
      ip link add vmbr1 type bridge vlan_filtering 1; ip link set vmbr1 up; bridge vlan add dev vmbr1 vid 2-4094 self
      ip link add link vmbr1 name vmbr1.30 type vlan id 30; ip addr add 10.30.0.1/24 dev vmbr1.30; ip link set vmbr1.30 up
      printf '\nauto vmbr1\niface vmbr1 inet manual\n\tbridge-ports none\n\tbridge-stp off\n\tbridge-fd 0\n\tbridge-vlan-aware yes\n\tbridge-vids 2-4094\n#made up for the tests\n' >> /etc/network/interfaces
      sysctl -q net.ipv4.ip_forward=1; iptables -t nat -A POSTROUTING -s 10.30.0.0/24 -o vmbr0 -j MASQUERADE
      dnsmasq --interface=vmbr1.30 --bind-interfaces --dhcp-range=10.30.0.50,10.30.0.99,1h --server=1.1.1.1 --pid-file=/run/made-up-dns
      pvesm status; pvesh get /nodes/$(uname -n)/network --type any_bridge --output-format json"""))


def plain() -> None:
    second_disk()
    print(out("pct create 101 --help >/dev/null 2>&1; qm create 101 --name somebody-elses --memory 64; qm set 101 --scsi0 local-lvm:1; qm config 101"))
    theirs = out("qm config 101")
    known, told = {}, {}
    rounds = [
        {"vmid": None, "storage": "zfs-thin", "bridge": "vmbr1", "vlan": "30", "hostname": "harness-one"},
        {"vmid": "4711", "storage": "folder", "hostname": "harness-two"},
        {"vmid": None, "storage": "btr", "name": "Third-VM", "hostname": "third-vm"},
        {"vmid": None, "storage": "lvm-thick", "name": "fourth-vm", "hostname": "fourth-vm"},
        {"vmid": None, "storage": "zfs-thick", "name": "fifth-vm", "hostname": "fifth-vm"},
    ]
    if os.environ.get("ROUNDS"):
        rounds = [rounds[int(number)] for number in os.environ["ROUNDS"].split(",")]
    for number, about in enumerate(rounds):
        name = f"{about['storage']}"
        before = host_now()
        person = answer("plain", name=about.get("name"), vmid=about["vmid"], bridge=about.get("bridge"), vlan=about.get("vlan"), storage=about["storage"])
        seen = person.look()
        if number == 0:
            picture(person, "plain-settings")
        vmid = re.search(r"Proxmox ID:\s+(\d+)", seen)[1]
        check(f"{name}: the ID", vmid == (about["vmid"] or vmid) and vmid != "101", vmid)
        person.choose("Is this right", "Disk:")
        person.fill("How big the VM's disk", "33")
        person.choose("Is this right", "Processor cores")
        person.fill("How many cores", "3")
        said = make(person, 1800)
        code = person.end()
        took = f"exit {code}, {time.monotonic() - person.began:.0f} s"
        if not check(f"{name}: an empty Debian is ready", code == 0 and "ready and on" in said, took):
            print(person.words()[-4000:])
            continue
        if number == 0:
            print(said)
        settings(name, vmid, name=about["hostname"], storage=about["storage"], bridge=about.get("bridge", "vmbr0"), vlan=about.get("vlan"), disk="33", cores="3")
        known[name] = inside(name, vmid, about["hostname"])
        if about.get("vlan"):
            address = guest(vmid, "hostname -I")
            check(f"{name}: its address is one of VLAN 30", address.startswith("10.30.0."), address)
        told[name] = out(f"qm listsnapshot {vmid}")
        if about["storage"] == "lvm-thick":
            check(f"{name}: it says that this storage has no snapshots", "cannot take snapshots" in person.words() and "clean" not in told[name], told[name])
        else:
            check(f"{name}: the snapshot \"clean\"", "clean" in told[name], told[name])
            out(f"qm stop {vmid}; qm rollback {vmid} clean; qm start {vmid}")
            until = time.monotonic() + 600
            while time.monotonic() < until and "no answer" in (back := guest(vmid, "hostname; test ! -e /opt/persistence-harness && echo empty")):
                time.sleep(4)
            check(f"{name}: and back to it", back.split() == [about["hostname"], "empty"], f"{back} (after {time.monotonic() - until + 600:.0f} s)")
        secrets(name, vmid)
        if number < 2:
            console(name, vmid, about["hostname"])
        same_host(name, before, but=("VMs", "volumes", "network"))
        print("real space:", out("zfs list -o name,used,refreservation; du -sh /mnt/dir /mnt/btr; lvs"))
        out(f"qm shutdown {vmid} --timeout 120 || qm stop {vmid}")
    for what in ("machine", "card"):
        have = [one[what] for one in known.values()]
        check(f"each VM has its own {what}", len(set(have)) == len(have) == len(rounds) and all(have), have)
    check("the VM of somebody else is as it was", out("qm config 101") == theirs)
    if len(rounds) > 1:
        words = [out(f"qm config {vmid} | sed -n 's/^smbios1: uuid=//p'") for vmid in out("qm list | awk 'NR>1{print $1}'").split()]
        check("each VM has its own number of its hardware", len(set(words)) == len(words), words)


def home() -> None:
    """A Proxmox that has grown at home: a cluster whose other node is off, a range for IDs, storages that are gone or belong to
    the other node, a VNet of SDN, an older bridge without VLAN awareness, and an older VM with the same name."""
    second_disk()
    print(out(r"""
      mkdir -p /etc/pve/nodes/OtherNode/qemu-server /mnt/big
      printf 'name: old-harness\nmemory: 64\nscsihw: virtio-scsi-single\n' > /etc/pve/nodes/OtherNode/qemu-server/205.conf
      qm create 210 --name old-harness --memory 64
      mount --bind /mnt/dir /mnt/big; pvesm add dir Big-Folder --path /mnt/big --content images
      printf '\nnfs: gone\n\texport /x\n\tpath /mnt/pve/gone\n\tserver 10.0.2.99\n\tcontent images\n\ndir: elsewhere\n\tpath /mnt/elsewhere\n\tcontent images\n\tnodes OtherNode\n\npbs: backups\n\tdatastore x\n\tserver 10.0.2.98\n\tcontent backup\n\tusername root@pam\n' >> /etc/pve/storage.cfg
      pvesh set /cluster/options --next-id lower=300,upper=400
      # the older kind of bridge: no VLAN awareness, one port (a bond), and behind it a network that knows VLAN 40
      ip link add far type veth peer name near; ip link add bond9 type bond mode active-backup; ip link set near master bond9
      printf '\nauto vmbr2\niface vmbr2 inet manual\n\tbridge-ports bond9\n\tbridge-stp off\n\tbridge-fd 0\n#- Küche & Büro, "alt"\n' >> /etc/network/interfaces
      ip link add vmbr2 type bridge; ip link set bond9 master vmbr2; for one in far near bond9 vmbr2; do ip link set $one up; done
      ip link add link far name far.40 type vlan id 40; ip addr add 10.40.0.1/24 dev far.40; ip link set far.40 up
      iptables -t nat -A POSTROUTING -s 10.40.0.0/24 -o vmbr0 -j MASQUERADE
      dnsmasq --interface=far.40 --bind-interfaces --except-interface=lo --dhcp-range=10.40.0.50,10.40.0.99,1h --server=1.1.1.1 --pid-file=/run/made-up-dns-2
      # a VNet
      pvesh create /cluster/sdn/zones --type simple --zone homezone; pvesh create /cluster/sdn/vnets --vnet lab --zone homezone --alias 'For - tests'
      pvesh set /cluster/sdn; sleep 10; grep source /etc/network/interfaces; cat /etc/network/interfaces.d/sdn; ifreload -a; sleep 5; ip link show lab; ip addr add 10.50.0.1/24 dev lab; ip link set lab up
      iptables -t nat -A POSTROUTING -s 10.50.0.0/24 -o vmbr0 -j MASQUERADE
      dnsmasq --interface=lab --bind-interfaces --except-interface=lo --dhcp-range=10.50.0.50,10.50.0.99,1h --server=1.1.1.1 --pid-file=/run/made-up-dns-3
      pvecm create made-up-home 2>&1 | tail -3; sleep 8; pvecm addnode OtherNode --link0 10.0.2.77 2>&1 | tail -3; sleep 8; pvecm status | tail -20
      pveversion; pvesm status; pvesh get /nodes/$(uname -n)/network --type any_bridge --output-format json; cat /etc/pve/.members"""))
    person = Person(line())
    check("without the cluster's quorum it says so at once", "has lost its cluster" in person.see("Not finished|What should be in it", 90), person.words()[-400:])
    person.end()
    out("pvecm expected 1; sleep 5")
    known = {}
    before = host_now()
    person = Person(line())
    person.choose("What should be in it", "Only Debian")
    person.fill("The VM's hostname", "first-vm")
    person.fill("The number of the VM", "205")
    check("the ID of a VM on the node that is off is refused", person.see("is taken"))
    person.type(ENTER)
    person.fill("The number of the VM", "299")
    check("an ID outside of the datacenter's own range: Proxmox decides, in its words", person.see("Proxmox does not give out|Which bridge"), person.look()[-700:])
    for _ in range(3):
        person.type(ESCAPE)
        time.sleep(1.5)
    person.end()
    for name, about in {"first-vm": {"bridge": "lab", "vlan": False, "storage": "Big-Folder"},
                        "old-harness": {"bridge": "vmbr2", "vlan": "40", "storage": "local-lvm"}}.items():  # fmt: skip
        person = answer("plain", name=name, upto="id" if name == "old-harness" else "", **about)
        if name == "old-harness":
            check("the name of an older VM is asked about, with what would happen", "-1" in person.see("There is a VM or container called"), person.look())
            person.type("\x1b[D" + ENTER)  # (from No to Yes: the new one sits beside the old one until that is deleted)
            person.see("The number of the VM")
            person.fill("The number of the VM", None)
            person.choose("Which bridge", about["bridge"])
            person.fill("The VLAN tag", about["vlan"])
            check("storages that are gone or belong to another node are not offered", not re.search("gone|elsewhere|backups", person.see("Which storage")), person.look())
            person.choose("Which storage", about["storage"])
            person.fill("A name for your own account", "maria")
            person.fill("A password for", PASSWORD)
            person.fill("The same password once more", PASSWORD)
        seen = person.see("Is this right")
        vmid = re.search(r"Proxmox ID:\s+(\d+)", seen)[1]
        check(f"{name}: the proposed ID is from the datacenter's own range", 300 <= int(vmid) < 400, vmid)
        picture(person, name)
        said = make(person, 2400)
        code = person.end()
        if not check(f"{name}: an empty Debian is ready", code == 0 and "ready and on" in said, f"exit {code}"):
            print(person.words()[-4000:])
            continue
        settings(name, vmid, name=name, storage=about["storage"], bridge=about["bridge"], vlan=about["vlan"] or None, disk="40", cores=out("nproc") if int(out("nproc")) < 4 else "4")
        known[name] = {**inside(name, vmid, name), "address": guest(vmid, "hostname -I").split()[0]}
        console(name, vmid, name)
        secrets(name, vmid)
        out(f"qm shutdown {vmid} --timeout 120 || qm stop {vmid}")  # (this Proxmox has no memory for two at a time)
    check("the addresses are those of their networks", [known[name]["address"][:6] for name in ("first-vm", "old-harness")] == ["10.50.", "10.40."], known)
    check("the older VMs are as they were", out("qm config 210 | grep -c old-harness; grep -c old-harness /etc/pve/nodes/OtherNode/qemu-server/205.conf").split() == ["1", "1"])
    same_host("a Proxmox that has grown", before, but=("VMs", "volumes", "network"))


def stops() -> None:
    second_disk()
    out("qm create 101 --name taken-one --memory 64; qm set 101 --scsi0 local-lvm:1; pvesm alloc local-lvm 103 vm-103-disk-7 1G")
    before = host_now()
    for upto, words in (("kind", "What should be in it"), ("name", "The VM's hostname"), ("id", "The number of the VM"), ("bridge", "Which bridge"), ("vlan", "The VLAN tag"), ("storage", "Which storage"),
                        ("account", "A name for your own"), ("password", "A password for"), ("again", "once more"), ("", "Is this right")):  # fmt: skip
        person = answer("full", upto=upto)
        person.see(words)
        person.type(ESCAPE if upto in ("name", "again", "") else TAB + (TAB if upto in ("id", "vlan", "account", "password", "kind", "bridge", "storage") else "") + ENTER)
        code = person.end(20)
        check(f"cancelled at \"{words}\"", code == 0 and "Nothing was made" in person.words(), f"exit {code} {person.words()[-200:] if code else ''}")
    same_host("cancelled everywhere", before)

    # wrong answers
    person = answer("plain", upto="name")
    for wrong in ("-bad", "a b_c", "12345", "x" * 64):
        person.fill("The VM's hostname", wrong)
        check(f"the hostname {wrong[:12]} is refused", "cannot be a hostname" in person.see("cannot be a hostname"))
        person.type(ENTER)
    person.fill("The VM's hostname", "taken-one")
    check("a hostname that another VM has is asked about", person.see("There is a VM or container called"))
    person.type(ENTER)
    person.fill("The VM's hostname", "Fine-Name")
    for wrong, why in (("101", 'taken by "taken-one"'), ("99", "from 100"), ("abc", "from 100"), ("103", "still a disk of an older VM")):
        person.fill("The number of the VM", wrong)
        check(f"the ID {wrong} is refused, with the reason", person.see(why))
        person.type(ENTER)
    was = person.fill("The number of the VM", None)
    check("the next free ID is filled in again", re.search(r"\b10[024]_", was), "")
    person.choose("Which bridge", "vmbr1")
    for wrong in ("0", "4095", "ten"):
        person.fill("The VLAN tag", wrong)
        check(f"the VLAN {wrong} is refused", person.see("is not a VLAN tag"))
        person.type(ENTER)
    person.fill("The VLAN tag", "30")
    picture(person, "storages")
    person.choose("Which storage", "folder")
    for wrong in ("user", "root", "9lives", "persistence"):
        person.fill("A name for your own account", wrong)
        check(f"the account {wrong} is refused", person.see("does not work as a name|is taken"))
        person.type(ENTER)
    person.fill("A name for your own account", "maria")
    person.fill("A password for", "short")
    check("a short password is refused", person.see("shorter than 8"))
    person.type(ENTER)
    person.fill("A password for", "pässwörter")
    check("a password that a plain console cannot take is refused", person.see("without accents"))
    person.type(ENTER)
    person.fill("A password for", PASSWORD)
    person.fill("once more", "another-one")
    check("two different passwords are asked for again", person.see("not the same"))
    person.type(ENTER)
    person.fill("A password for", PASSWORD)
    person.fill("once more", PASSWORD)
    seen = person.see("Is this right")
    check("the page has every answer", all(word in seen for word in ("fine-name", "vmbr1", "30", "folder", "maria", "only Debian")) and PASSWORD not in person.words(), seen)
    person.choose("Is this right", "VLAN")
    person.fill("The VLAN tag", "")
    check("an answer can be changed there, also to nothing", re.search(r"VLAN:\s+none", person.see("Is this right")))
    person.type(ESCAPE)
    person.end(20)
    same_host("after wrong answers", before)

    def stopped(name: str, at: str, how, seconds: float = 900, said: str = "is gone|Nothing of it is on Proxmox", **more) -> None:
        person = answer("plain", vmid="200", **more)
        person.choose("Is this right", "make the VM now")
        try:
            person.see(at, seconds)
            how(person)
            code = person.end(200)
        except AssertionError as error:
            check(name, False, error)
            return
        until = time.monotonic() + 150  # (nobody watches any more when the window is closed)
        while time.monotonic() < until and "200" in out("qm list | awk '{print $1}'").split():
            time.sleep(5)
        time.sleep(4)
        check(f"{name}: it says what happened", not said or re.search(said, person.words()), f"exit {code}: {person.words()[-600:]}")
        same_host(name, before)

    control_c = lambda person: person.type("\x03")  # noqa: E731
    stopped("Ctrl+C while Debian loads", r"\d+[.]\d%", control_c)
    stopped("Ctrl+C while the VM is made", "Making VM|Copying Debian", control_c, storage="folder")
    stopped("Ctrl+C while the disk is copied to LVM", "Copying Debian", control_c)
    stopped("Ctrl+C while Debian starts", "Debian's first start", control_c, storage="zfs-thin")
    stopped("Ctrl+C while Debian is brought up to date", "Bringing Debian up to date:", control_c, storage="btr")

    def gone(person) -> None:
        person.shell.close(force=True)

    stopped("the Shell's window is closed while Debian starts", "Debian's first start", gone, said="")
    stopped("no address in this VLAN", "Debian's first start", lambda person: person.see("Not finished", 800), bridge="vmbr1", vlan="31", said="got no address. Is there DHCP on vmbr1 with VLAN 31")
    out("iptables -t nat -F POSTROUTING")
    stopped("an address, but no internet", "Debian's first start", lambda person: person.see("Not finished", 900), bridge="vmbr1", vlan="30", said="got the address 10.30.0.[0-9]+, but")
    out("iptables -t nat -A POSTROUTING -s 10.30.0.0/24 -o vmbr0 -j MASQUERADE")
    # the VM is taken away under its hands
    stopped("the VM goes off by itself", "Debian's first start", lambda person: (time.sleep(4), out("qm stop 200"), person.see("Not finished", 120)), said="went off by itself")
    # Debian's image is not what the checksum says: a server that gives something else, in the place of Debian's
    out(r"""mkdir -p /usr/local/wrong && printf '#!/bin/sh\n/usr/bin/curl "$@"; code=$?; for one; do case $one in */debian.qcow2) echo x >> "$one";; esac; done; exit $code\n' > /usr/local/wrong/curl; chmod +x /usr/local/wrong/curl""")
    stopped("a wrong image", "checksum is not right", lambda person: person.see("Not finished", 300), before="PATH=/usr/local/wrong:$PATH", said="is not what Debian's checksum says")
    out(r"""printf '#!/bin/sh\necho "disk full" >&2; exit 1\n' > /usr/local/wrong/genisoimage; rm /usr/local/wrong/curl; chmod +x /usr/local/wrong/genisoimage""")
    stopped("the first settings cannot be packed", "Not finished", lambda person: None, before="PATH=/usr/local/wrong:$PATH", said="disk full")
    out(r"""rm /usr/local/wrong/*; printf '#!/bin/sh\ncase "$*" in *resize*) echo "no space" >&2; exit 5;; esac; exec /usr/sbin/qm "$@"\n' > /usr/local/wrong/qm; chmod +x /usr/local/wrong/qm""")
    stopped("Proxmox refuses in the middle", "Not finished", lambda person: None, before="PATH=/usr/local/wrong:$PATH", said="(?s)no space.*is gone")
    # two at the same time that chose the same ID: the second one must not take the first one's VM away
    first, second = answer("plain", vmid="300", name="first-one"), answer("plain", vmid="300", name="second-one")
    first.choose("Is this right", "make the VM now")
    second.choose("Is this right", "make the VM now")
    ends = [one.see("ready and on|Not finished|The ID 300 is taken", 1500) for one in (first, second)]
    names = out("qm list | awk '$1==300{print $2}'")
    check("two at once with one ID: one VM is made, and the other says that the ID is taken", names in ("first-one", "second-one") and sum("ready and on" in one for one in ends) == 1, [names, *(one[-500:] for one in ends)])
    second.type(ESCAPE)
    first.end(20)
    second.end(20)
    out("qm stop 300; qm destroy 300 --purge")
    same_host("after two at once", before)


def later() -> None:
    """Stopped while the harness installs: the VM may stay or go, and an installation that failed goes on."""
    before = host_now()
    person = answer("full")
    person.choose("Is this right", "make the VM now")
    person.see("Installing: ", 4500)
    time.sleep(20)
    person.type("\x03")
    person.see("Should the VM be taken away again")
    person.type("\x1b[D" + ENTER)  # (from No to Yes)
    code = person.end(200)
    check("Ctrl+C while the harness installs, and Yes", "is gone" in person.words(), f"exit {code}")
    same_host("taken away while the harness installed", before)

    person = answer("full", account="peter")
    person.choose("Is this right", "make the VM now")
    person.see("Installing: ", 4500)
    out("ip link set $(ls /sys/class/net | grep -m1 -E '^(fwpr|tap)100') down")
    person.see("not installed yet", 1500)
    picture(person, "not-installed")
    out("ip link set $(ls /sys/class/net | grep -m1 -E '^(fwpr|tap)100') up")
    person.choose("not installed yet", "Try it again")
    time.sleep(15)
    person.shell.close(force=True)
    check("the window is closed while it installs: the VM stays", "100" in out("sleep 20; qm list"))
    until = time.monotonic() + 9000
    while time.monotonic() < until and "active" not in (now := guest("100", "systemctl is-active ph-app; cat /run/harness-vm/code")).split():
        if now.split()[-1:] and now.split()[-1].isdigit() and now.split()[-1] != "0":
            break  # (it ended, and not well)
        time.sleep(15)
    said = guest("100", "persistence-harness status; tail -12 /var/log/harness-vm.log")
    check("and the harness is installed without the window", "The page and the runs: active" in said, said)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    {"whole": whole, "plain": plain, "stops": stops, "later": later, "home": home}[sys.argv[1]]()
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
