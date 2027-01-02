"""The system gives its disks other numbers after a restart, and the runs open all the same: also those that a version
from before made, which wrote the number down. The disks are moved from outside (vm.py: VM_EXTRA, VM_BUS, restored).

    python3 restart.py disk <ext4|btrfs>  the second disk: for the backups, or (btrfs) for the harness's whole folder
    python3 restart.py old        a run made by the version that is there, with a checkpoint and a planned message
    python3 restart.py number <other|same>  whether the disk with the runs has the number that it had then (0: yes)
    python3 restart.py refused    the numbers are others, and the version from before opens no run
    python3 restart.py by-button  an update from the page, while it opens no run
    python3 restart.py really <version>  the same with the release that the real GitHub has (real-update.yml)
    python3 restart.py opens <word>     the run opens, goes on, and has everything
    python3 restart.py load       back to the checkpoint from before
    python3 restart.py elsewhere  a run whose folder is another one now is refused
    python3 restart.py undone <by-hand|by-button>  a new version that opened the runs is taken back, and the old one opens them

As root on the test machine."""

import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["/opt/persistence-harness", str(HERE)]
import stage2  # noqa: E402
import update  # noqa: E402
from linux import cli, paths  # noqa: E402
from stage2 import OUT, answers, asked, bad, check, host, model, off, page, press_start, progress, until  # noqa: E402

BACKUPS = "/mnt/backups"
REFUSED = "journalctl -b --no-pager -u ph-app | grep -c 'registered storage roots have changed'"
KEPT = Path("/root/restart-test.json")
NAME = "Made-up run"


def kept(**more) -> dict:
    said = json.loads(KEPT.read_text()) if KEPT.exists() else {}
    if more:
        KEPT.write_text(json.dumps(said | more))
    return said | more


def number() -> int:
    return (paths.DATA if paths.DATA.exists() else Path("/")).stat().st_dev


def numbers() -> str:
    return f"{number()} of {host(f'findmnt -no SOURCE,FSTYPE -T {paths.HOME}')}, before {kept().get('was')}"


def disk(kind: str) -> int:
    """It is found by its size, and mounted by its lasting name, as the guide has it."""
    host("command -v mkfs.btrfs || (apt-get update -q; apt-get install -y -q btrfs-progs)")
    name = host("lsblk -dbnro NAME,SIZE | awk '$2 == 64424509440 {print $1}'")
    to = BACKUPS if kind == "ext4" else str(paths.HOME)
    print(host(f"mkfs.{kind} -q /dev/{name} && mkdir -p {to} && echo UUID=$(blkid -s UUID -o value /dev/{name}) {to} {kind} defaults{',nofail' if kind == 'ext4' else ''} 0 2 >> /etc/fstab && "
               f"systemctl daemon-reload && mount {to}; findmnt {to}; lsblk"))  # fmt: skip
    if kind == "btrfs":  # (its number is the next free one: with others mounted before it, it is another one)
        with Path("/etc/fstab").open("a") as table:
            table.writelines(f"none /mnt/more{n} tmpfs size=1M,noauto,nofail,x-systemd.before=var-lib-persistence\\x2dharness.mount 0 0\n" for n in range(40))
        host("mkdir -p $(seq -f /mnt/more%g 0 39)")
    return 0 if check(f"the second disk is there, with {kind}", host(f"findmnt -no FSTYPE {to}") == kind) else 1


def moved() -> None:
    """On the disk with Btrfs the next start gives another number, by what is mounted before it."""
    if host(f"findmnt -no FSTYPE {paths.HOME}") == "btrfs":
        host("sed -i '/tmpfs size=1M,noauto/ s/,noauto//' /etc/fstab; systemctl daemon-reload")


def state() -> str:
    """What the program says of the page of the run."""
    try:
        return json.dumps(cli.page("GET", "/host/state"))[:300]
    except Exception as error:
        return f"{type(error).__name__}: {error}"


def up() -> bool:
    return check("(the page's program is there)", until(lambda: page.get("/api/app")[0] == 200, 200))


def old() -> int:
    update.old()
    until(lambda: page.plain("/api/checkpoints")[1].get("save_available"), 90)
    before = page.plain("/api/checkpoints")[1]
    page.post("/api/checkpoints", {"run_id": before.get("run_id"), "name": "made-up"})
    saved = until(lambda: (now := page.plain("/api/checkpoints")[1])["checkpoints"] and not now.get("work") and now, 240)
    check("a checkpoint of it is saved", saved, page.plain("/api/checkpoints"))
    due = datetime.now(UTC) + timedelta(days=2)
    status, said = page.post("/api/automation/create", {"message_id": "5" * 32, "text": "A made-up message for later.", "local": f"{due:%Y-%m-%dT%H:%M}", "zone": "UTC"})
    check("a message is planned for it", status == 200 and said["messages"][0]["own"], json.dumps([status, said])[:300])
    status, said = page.post("/api/automation/checks", {"every_days": 7, "revision": 0})
    check("and a check of its backups", status == 200 and said["every_days"] == 7, json.dumps([status, said])[:300])
    if host(f"findmnt -no TARGET {BACKUPS}"):
        host(f"install -d -m 700 -o persistence -g persistence {BACKUPS}")
        page.post("/api/app/backups", {"folder": BACKUPS})
        status, said = page.post("/api/app/backups/run", {"run_id": stage2.rows()[0]["id"]})
        check("its backups go to the second disk", status == 200, json.dumps(said)[:300])
    kept(was=number())
    moved()
    return 0


def renumbered() -> bool:
    return check("the disk with the runs has another number now", number() != kept()["was"], numbers())


def is_number(wanted: str) -> int:
    """With two disks it is partly chance which one the system finds first. The workflow starts the VM until it fits."""
    print("      the number of its disk:", numbers())
    sys.exit((number() != kept()["was"]) != (wanted == "other"))


def refused() -> int:
    renumbered()
    up()
    seen = until(lambda: int(host(REFUSED) or 0), 90)
    print("      what the page says:", state(), json.dumps(page.get("/api/poll"))[:300])
    check("the version from before opens no run", seen and page.get("/api/poll")[0] != 200, seen)
    check("(nothing of the run is lost)", host(f"ls {paths.DATA}/storage/prepared/run-*/data/life.db"))
    return 0


def by_button() -> int:
    update.github("next")
    now = update.look()
    check("the page offers the new version, whether it opens the run or not", now.get("update") and now["update"]["state"] == "offer", json.dumps(now)[:400])
    began = time.monotonic()
    status, said = update.click((now.get("update") or {}).get("run", ""))  # (as the page does: a version that opens the run names it)
    now = update.how_it_ends()
    check("one click puts it in", status == 200 and now.get("state") == "done", f"{time.monotonic() - began:.0f} s {json.dumps([said, now])[:500]}")
    return 0


def really(wanted: str) -> int:
    """The release that the real GitHub has, as the owner gets it: no made-up GitHub, and nothing set up for the test."""
    up()
    check("(this VM has no made-up GitHub)", not host("grep github.com /etc/hosts"))
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo at-work-$((40+1))"}}])
    press_start()
    check("(the run is at work, as on an owner's VM)", until(lambda: answers("at-work-41"), 240), progress())
    time.sleep(10)  # (the page's program looks every few seconds which run is at work)
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo by-itself-$((40+2)); cat /home/user/mine.txt"}}])
    now = update.look()
    check("the page says which run is stopped for it", (now.get("update") or {}).get("run") == NAME, json.dumps(now)[:300])
    check(f"the page offers {wanted}, from the real GitHub", (now.get("update") or {}).get("state") == "offer" and now["update"]["version"] == wanted, json.dumps(now)[:1500])
    began = time.monotonic()
    status, said = update.click((now.get("update") or {}).get("run", ""))  # (the button sends the run that it shows: ui/static/update.js)
    now = update.how_it_ends()
    check("one click puts it in", status == 200 and now.get("state") == "done", f"{time.monotonic() - began:.0f} s {json.dumps([said, now])[:500]}")
    on = until(lambda: answers("by-itself-42"), 300)
    check("the run goes on by itself afterwards, with its files", on and "written-by-the-old-one" in on["last"], on["last"] if on else progress())
    page.post("/api/power/stop", {"machine": True})
    check("(stopped)", off())
    check("the program is that version now", update.own()["version"] == wanted, host("cat /opt/persistence-harness/BUILD.txt"))
    return 0


def has_everything() -> None:
    check("the page of the run opens", update.its_page(), state() + host("journalctl -b --no-pager -u ph-app | grep viewer | tail -3"))
    planned = page.get("/api/automation")[1].get("planned") or {}
    mine = [one for one in planned.get("messages", []) if one["message_id"] == "5" * 32]
    check("the planned message is this run's own, and waits", mine and mine[0]["own"] and mine[0]["state"] == "waiting", json.dumps(planned)[:400])
    check("so is the check of its backups", page.get("/api/automation/checks")[1].get("every_days") == 7, json.dumps(page.get("/api/automation/checks"))[:300])
    names = [row["name"] for row in page.plain("/api/checkpoints")[1].get("checkpoints", [])]
    check("its checkpoint is there", "made-up" in names, names)
    if host(f"findmnt -no TARGET {BACKUPS}"):
        said = page.plain("/api/app/backups")[1]
        check("the folder for its backups on the second disk is in order", said.get("runs") and not any(row.get("problem") for row in said["runs"]), json.dumps(said)[:500])
    said = host(f"grep -rh 'unverified ownership' {paths.DATA}/storage/prepared/*/data/harness-log.txt | tail -2")
    check("no record of its commands is another's", not said, said)


def goes_on(word: str) -> None:
    update.steps(word)
    press_start()
    got = update.goes_on(word)
    check("the run goes on, with its files", got and "written-by-the-old-one" in got["last"], got["last"] if got else progress())
    page.post("/api/power/stop", {"machine": True})
    check("(stopped)", off())


def opens(word: str) -> int:
    print("      the number of its disk:", numbers())
    up()
    has_everything()
    goes_on(word)
    return 0


def load() -> int:
    up()
    until(lambda: page.plain("/api/checkpoints")[1].get("load_available"), 90)
    now = page.plain("/api/checkpoints")[1]
    one = next(row for row in now["checkpoints"] if row["name"] == "made-up")
    status, said = page.post("/api/checkpoints/load", {"run_id": now["run_id"], "checkpoint_id": one["checkpoint_id"], "name": "made-up", "confirm": True})
    done = until(lambda: not (n := page.plain("/api/checkpoints")[1]).get("work") and n, 300) or {}
    check("the checkpoint from before can be loaded", status in (200, 202) and (done.get("result") or {}).get("ok"), json.dumps([status, said, done.get("result")])[:500])
    has_everything()
    goes_on("after-the-load-44")
    return 0


def elsewhere() -> int:
    """The same words in the same place, and yet another folder: a copy, as from another disk."""
    run = Path(host(f"ls -d {paths.DATA}/storage/prepared/run-* | grep -v 0000000000 | head -1"))
    for what, put, back in (
        ("its folder", f"mv {run} {run}.was; cp -a {run}.was {run}", f"rm -r {run}; mv {run}.was {run}"),
        ("its archive", f"cd {run}/data; mv life.db /root/was.db; cp -a /root/was.db life.db", f"cd {run}/data; rm life.db; mv /root/was.db life.db"),
    ):
        aside = f"{paths.HOME}/aside"  # (in the same file system, so that the way back is the same file)
        put, back = (words.replace("/root/was.db", f"{aside}/was.db").replace(f"{run}.was", f"{aside}/was") for words in (put, back))
        host(f"mkdir -p {aside}; systemctl stop ph-app; {put}; systemctl start ph-app")
        up()
        time.sleep(15)
        check(f"a run is refused when {what} is a copy", page.get("/api/poll")[0] != 200, state())
        host(f"systemctl stop ph-app; {back}; rm -r {aside}; systemctl start ph-app")
        up()
        check("and opens again when its own is back", update.its_page(), host("journalctl -b --no-pager -u ph-app | grep viewer | tail -3"))
    return 0


def undone(way: str) -> int:
    up()
    check("(the number is the one from before, and the version from before opens the run)", number() == kept()["was"] and update.its_page(), numbers())
    was = host("cat /opt/persistence-harness/BUILD.txt")
    if way == "by-hand":
        said = host(f"cd {update.CLONE} && runuser -u owner -- git fetch -q origin broken && runuser -u owner -- git reset -q --hard FETCH_HEAD && ./install.sh 2>&1 | tail -5")
    else:
        update.github("at-the-end")
        update.look()
        update.click("")
        said = json.dumps(update.how_it_ends())
    check("a new version that opened the runs is found to be no good, and is taken back", "at the very end" in said and host("cat /opt/persistence-harness/BUILD.txt") == was, said)
    up()
    has_everything()
    goes_on("the-old-one-45")
    return 0


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    does = {"disk": disk, "old": old, "number": is_number, "refused": refused, "by-button": by_button, "really": really, "opens": opens, "load": load, "elsewhere": elsewhere, "undone": undone}
    does[sys.argv[1]](*sys.argv[2:])
    if bad:
        print(host("journalctl -b --no-pager -u ph-app -u ph-update | tail -40 | cut -c1-300"))
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
