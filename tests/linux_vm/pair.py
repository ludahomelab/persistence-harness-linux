"""Two models in one run, in the real VM, each with a computer of its own. Used through the page, with a made-up model
server that both of them ask (model_server.py, "Two models").

    python3 pair.py run        made and started on the page; both at work, each in its own computer; what they write to each other
    python3 pair.py walls      what neither of them reaches of the other, or of the harness
    python3 pair.py stops      one side stopped, both, an emergency stop, and a start after each
    python3 pair.py again      after the VM was shut down and started: both have gone on
    python3 pair.py cut        after the power was cut: the same
    python3 pair.py checkpoint one side goes back to a checkpoint, and the other one stays as it is
    python3 pair.py update     a new version is put in from the page while both are at work
    python3 pair.py away       the pair is deleted for good, and nothing of it is left

As root on the test machine."""

import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["/opt/persistence-harness", str(HERE)]
import stage2  # noqa: E402
import update  # noqa: E402
from linux import cli, paths  # noqa: E402
from page import Page  # noqa: E402
from stage2 import MODEL, OUT, bad, check, host, log, model, page, until  # noqa: E402

NAME = "Made-up pair"
NUMBERS = ("1", "2")
LOOK = "echo look-$((%d+1)); hostname; id -un; cat ~/mine.txt 2>&1; echo from-%s > ~/mine.txt; free -m | sed -n 2p; echo looked-$((%d+2))"


class Side:
    """The page's answers for one of the two: each request names its run."""

    def __init__(self, run: str):
        self.run = run

    def _as_owner(self, name, *given):
        reader, writer = os.pipe()
        if (child := os.fork()) == 0:
            code = 1
            try:
                cli._as_the_harness()
                one = Page()
                one.enter()
                one.of(self.run)
                said = getattr(one, name)(*given)
                with os.fdopen(writer, "wb") as out:
                    out.write(json.dumps(said, default=lambda b: b.decode("utf-8", "replace")).encode())
                code = 0
            finally:
                os._exit(code)
        os.close(writer)
        with os.fdopen(reader, "rb") as back:
            text = back.read()
        os.waitpid(child, 0)
        return json.loads(text) if text else (0, {"error": "no answer"})

    def get(self, path):
        return self._as_owner("get", path)

    def post(self, path, body=None):
        return self._as_owner("post", path, body)

    def start(self) -> tuple:
        began = time.monotonic()
        while True:
            status, said = self.post("/api/power/start")
            if status == 200 or time.monotonic() - began > 60:
                return status, said
            time.sleep(3)


def sides() -> list[Side]:
    row = next(row for row in stage2.rows() if row["name"] == NAME)
    return [Side(one["run"]) for one in row["pair"]["members"]]


def ready() -> None:
    until(lambda: page.get("/api/app")[0] == 200, 120)


def steps(**more) -> None:
    """What each of the two does next: steps(one=[...], two=[...])."""
    model("/test/steps", {"1": more.get("one", []), "2": more.get("two", [])})


def shell(command: str) -> dict:
    return {"tool": "shell", "input": {"command": command}}


def told(word: str, who: str, seconds: float = 240):
    """What that one of the two was told, with this word in it."""
    return until(lambda: next((row for row in log() if row.get("who") == who and word in row["last"]), None), seconds)


def nudge() -> None:
    for side in sides():
        side.post("/api/send", {"text": "Go on, please."})  # (ends its pause)


def boxes() -> list[bool]:
    return [host(f"systemctl is-active {one.box_unit}") == "active" for one in paths.COMPUTERS]


def programs() -> str:
    return host("pgrep -u persistence -af 'harness[.](run|supervise)|egress_proxy[.]py --shown|ssh .* -R '")


def all_off(seconds: float = 240) -> bool:
    return bool(until(lambda: boxes() == [False, False] and not programs(), seconds))


def how() -> str:
    print(host("journalctl -b --no-pager -u ph-app -u ph-root -u ph-machine -u ph-machine-2 -u ph-box -u ph-box-2 -u ph-screen-2 | tail -80 | cut -c1-300; "
               "cd /var/lib/persistence-harness; ls -la machine-2 machine-2/* data/place-2.txt; tail -n 30 data/storage/prepared/*/data/harness-log.txt data/storage/prepared/*/data/ALERT.txt "
               "data/host/*.log machine*/logs/supervisor.log machine*/logs/qemu-stderr.log; ps -u persistence -o pid,etime,args | cut -c1-220; free -m"))  # fmt: skip
    print("start:", json.dumps(page.plain("/api/runs/start"))[:1500])
    return "(above)"


def both_answer(number: int, text: str) -> bool:
    """Each of them runs a command of its own and is told what came of it."""
    steps(one=[shell(f"echo {text}-$(({number}+1)); cat ~/mine.txt")], two=[shell(f"echo {text}-$(({number}+2)); cat ~/mine.txt")])
    nudge()
    one, two = told(f"{text}-{number + 1}", "1"), told(f"{text}-{number + 2}", "2")
    return check(f"both go on, each with its own files ({text})", one and two and "from-1" in one["last"] and "from-2" in two["last"],
                 [row and row["last"][-120:] for row in (one, two)] if one and two else how())  # fmt: skip


# ---- what is tried ---------------------------------------------------------------------------------


def run() -> int:
    ready()
    until(lambda: page.plain("/api/runs/second")[1].get("state") == "ready", 30)
    check("the second computer is ready without any setup", page.plain("/api/runs/second")[1] == {"state": "ready"}, page.plain("/api/runs/second"))
    check("it takes next to no space before a run has one", int(host(f"du -sm {paths.SECOND.machine} | cut -f1") or 999) < 40, host(f"du -sm {paths.SECOND.machine}"))
    steps()
    page.post("/api/models/server", {"url": f"{MODEL}/v1", "key": "", "model": "", "context": None})
    done = until(lambda: (now := page.get("/api/models/list")[1]["server"])["state"] in ("done", "failed") and now, 150)
    check("(the model is in the list)", done and done["state"] == "done", done)
    status, said = page.post("/api/runs/save", {"settings": {"name": NAME, "own_computer": True, "models": 2, "first_name": "Ada", "second_name": "Bo"}})
    if not check("a run with two models, each with a computer, can be made", status == 200 and not said.get("problems"), json.dumps(said)[:900]):
        return 1
    whole, each = int(host("free -m | awk '/Mem/ {print $2}'")), said["settings"]["memory_mb"]["value"]
    check("the memory that is proposed for each leaves room for the harness", 2 * each <= whole - 3000, f"{each} MB each, of {whole} MB")
    began = time.monotonic()
    steps(one=[shell(LOOK % (10, 1, 10)), {"tool": "send_message", "input": {"text": "Hello from one, 4711."}}],
          two=[shell(LOOK % (20, 2, 20))])  # fmt: skip
    status, said = stage2.begin({**said["run"], "revision": said["revision"]})
    check("it is started from the page", status in (200, 202), json.dumps(said)[:400])
    one, two = told("looked-12", "1", 300), told("looked-22", "2", 120)
    if not check("both are at work", one and two, f"{time.monotonic() - began:.0f} s" if one and two else how()):
        return 1
    check("each has a computer of its own, with nothing of the other's in it", boxes() == [True, True]
          and all("No such file" in row["last"] and "debian" in row["last"] for row in (one, two)), [row["last"][-300:] for row in (one, two)])  # fmt: skip
    limit = [int(host(f"cat /sys/fs/cgroup/persistence.slice/{one.box_unit}/memory.max") or 0) // 2**20 for one in paths.COMPUTERS]
    check("each is held to its memory by the kernel", limit == [each, each], limit)
    came = told("Hello from one, 4711.", "2")
    check("what one writes reaches the other, and no name or place is said", came and "message on the channel" in came["last"], came and came["last"][-400:])
    steps(two=[{"tool": "send_message", "input": {"text": "Hello back from two, 4712."}}])
    sides()[1].post("/api/send", {"text": "Go on, please."})
    back = told("Hello back from two, 4712.", "1")
    check("and the other way round, where it ends a pause", back and "message on the channel" in back["last"], back and back["last"][-400:])
    screens()
    print(host("free -m; systemd-cgtop -b -n 1 --order=memory -m 2>/dev/null | head -14; df -h / | tail -1; du -sh /var/lib/persistence-harness/machine*/* 2>/dev/null"))
    for side, name in zip(sides(), ("one", "two"), strict=True):
        state = side.get("/api/poll")
        check(f"the page shows {name} apart", state[0] == 200, json.dumps(state)[:200])
    return 0


def screens() -> None:
    """Keys that are pressed for one of them arrive in its own computer, and each gets a picture of its own screen."""
    terminal = "(DISPLAY=:0 setsid xfce4-terminal --maximize >/dev/null 2>&1 &); sleep 6; echo open-$((30+%s))"
    steps(one=[shell(terminal % 1), {"tool": "desktop", "input": {"action": "screenshot"}}],
          two=[shell(terminal % 2), {"tool": "desktop", "input": {"action": "type", "text": "echo typed-by-two > ~/typed.txt\n"}},
               shell("sleep 2; cat ~/typed.txt; echo typed-$((40+2))")])  # fmt: skip
    nudge()
    two = told("typed-42", "2")
    check("what two types arrives on its own screen", two and "typed-by-two" in two["last"].split("typed-42")[0], two and two["last"][-300:])
    steps(one=[shell("ls ~/typed.txt 2>&1; echo typed-$((40+1))")])
    nudge()
    one = told("typed-41", "1")
    check("and nothing of it on the other's", one and "No such file" in one["last"], one and one["last"][-300:])
    sizes = []
    for one in paths.COMPUTERS:
        code = (f"import sys; sys.path.insert(0, '{paths.CODE}'); from linux import paths, x11; one = paths.COMPUTERS[{one.number - 1}]; "
                f"data = x11.Display(str(one.x_socket), one.cookie.read_bytes()).picture(); open('/root/stage1/pair-{one.number}.png', 'wb').write(data); print(len(data))")  # fmt: skip
        sizes.append(host(f'/usr/bin/python3 -I -c "{code}"'))
    check("each screen gives a picture", all(size.isdigit() and int(size) > 2000 for size in sizes), sizes)


WALLS = (
    "echo root-$(sudo -n id -u); ls /run/harness/door /run/harness/x11 | tr '\\n' ' '; "
    "for p in 2222 2223 2224 47610 6000 6001; do timeout 3 bash -c \"</dev/tcp/127.0.0.1/$p\" 2>/dev/null && echo open-port-$p; done; "
    "for a in 127.0.0.1:2222 127.0.0.1:2223 localhost:2223 10.0.2.15:2223; do curl -sk -m 5 -o /dev/null -w \"$a %{http_code}\\n\" http://$a/; done; "
    "for d in 0 1; do DISPLAY=:$d timeout 5 xrandr -q >/dev/null 2>&1 && echo shows-screen-$d; done; "
    "sudo -n bash -c 'ls /var/lib/persistence-harness* /proc/1/root/var/lib/persistence-harness* /run/persistence-harness* 2>/dev/null' | head -3; "
    "sudo -n grep -rslE 'from-(1|2)$' /home /root /tmp 2>/dev/null | tr '\\n' ' '; sudo -n pgrep -fa '[n]spawn|[h]arness[.]run|[g]uest[.]py'; "
    "sudo -n ls /dev | grep -E 'nbd|sd|vd'; sudo -n ip link 2>/dev/null | grep -c mtu; echo walled-$((50+NUMBER))"
)


def walls() -> int:
    ready()
    steps(one=[shell(WALLS.replace("NUMBER", "1"))], two=[shell(WALLS.replace("NUMBER", "2"))])
    nudge()
    for who in NUMBERS:
        row = told(f"walled-5{who}", who, 300)
        said = row["last"] if row else ""
        check(f"{who}, as administrator in its computer, finds its own door and screen only", "root-0" in said and "ssh.sock" in said and "X0" in said and "X1" not in said and "shows-screen-0" in said, said[-1500:])
        check(f"{who} reaches no door, no screen, no file and no program of the other, or of the harness",
              row and "open-port" not in said and "shows-screen-1" not in said and "persistence-harness" not in said and not re.search(r"nspawn|harness\.run|guest\.py", said)
              and not re.search(r"(?m)^\W*(nbd|sd|vd)", said) and all(code in ("000", "403") for code in re.findall(r":222\d (\d{3})", said)))  # fmt: skip
    ids = [host(f"stat -c %u {one.root}/home/user/mine.txt; ps -o uid= -p $(pgrep -f 'nspawn.*{one.root}' | tail -1)") for one in paths.COMPUTERS]
    print("      accounts out here:", ids)
    owners = [host(f"for p in $(cat /sys/fs/cgroup/persistence.slice/{one.box_unit}/payload/init.scope/cgroup.procs 2>/dev/null | head -1); do stat -c %u /proc/$p; done") for one in paths.COMPUTERS]
    check("the two boxes' accounts are different numbers out here", len(set(owners)) == 2 and all(owners), owners)
    kills = host(f"setpriv --reuid={paths.FIRST.first_id} --regid={paths.FIRST.first_id} --clear-groups sh -c 'for p in $(cat /sys/fs/cgroup/persistence.slice/{paths.SECOND.box_unit}/payload/init.scope/cgroup.procs); do kill -0 $p 2>&1; done; "
                 f"cat {paths.SECOND.door}/xauthority 2>&1; cat {paths.SECOND.cookie} 2>&1'")  # fmt: skip
    check("even an account of the first box out here could do nothing to the second", kills.count("not permitted") >= 1 and kills.count("ermission denied") == 2, kills)
    got = {}
    for one in paths.COMPUTERS:
        got[one.number] = host(f"grep -hc . {one.machine}/logs/egress/*.jsonl | tail -1")
    check("each has a web filter with a log of its own", all(got.values()), got)
    return 0


def stops() -> int:
    ready()
    one, two = sides()
    status, said = two.post("/api/power/stop", {"machine": True})
    check("one side is stopped alone, with its computer", status == 200 and until(lambda: boxes() == [True, False], 200), json.dumps([said, boxes()])[:300])
    steps(one=[shell("echo alone-$((60+1)); cat ~/mine.txt"), {"tool": "send_message", "input": {"text": "Are you there, 4713?"}}])
    one.post("/api/send", {"text": "Go on, please."})
    check("the other one works on meanwhile", told("alone-61", "1"), "")
    steps(two=[shell("echo woken-$((60+2)); cat ~/mine.txt")])
    time.sleep(15)
    status, said = two.start()
    came = told("Are you there, 4713?", "2", 300)
    check("the stopped one is started again, and finds what was written to it meanwhile", status == 200 and came, json.dumps(said)[:300] if came else how())
    both_answer(100, "after-one-stop")
    for side in (one, two):
        side.post("/api/power/stop", {"machine": True})
    check("both are stopped", all_off(), programs())
    for side in (one, two):
        status, said = side.start()
        check("(started)", status == 200, json.dumps(said)[:300])
    both_answer(110, "after-both-stops")
    began = time.monotonic()
    one.post("/api/power/emergency")
    gone = until(lambda: not programs(), 40, 0.3)
    took = time.monotonic() - began
    frozen = [host(f"grep frozen /sys/fs/cgroup/persistence.slice/{each.box_unit}/cgroup.events") for each in paths.COMPUTERS]
    check("the emergency stop on one side ends both, cuts both off and freezes both computers", gone and frozen == ["frozen 1"] * 2, f"{took:.1f} s; {frozen}; {programs()}")
    ended = until(lambda: (n := one.post("/api/power/emergency-progress")[1]).get("done") and n, 120) or {}
    if not check("and says that it worked", ended.get("ok")):
        print("\n".join(f"      {line[:900]}" for line in ended.get("lines", [])))
    for side in (one, two):
        status, said = side.start()
        check("(started again after it)", status == 200, json.dumps(said)[:300])
    both_answer(120, "after-the-emergency")
    said = host(f"cd /tmp && /usr/bin/python3 -I {paths.CODE}/linux/emergency.py; echo ended-$?")
    check("the second way of the emergency stop ends both, too", "ended-0" in said and not programs(), said[-700:])
    for side in (one, two):
        side.start()
    both_answer(130, "after-the-second-way")
    return 0


def again(how_it_was: str = "the VM was shut down and started again") -> int:
    ready()
    on = until(lambda: boxes() == [True, True], 300)
    check(f"after {how_it_was} both go on by themselves", on, boxes() if on else how())
    both_answer(140, "after-the-restart")
    return 0


def after_cut() -> int:
    return again("a power cut")


def checkpoint() -> int:
    ready()
    one, two = sides()
    steps(two=[shell("echo before > ~/state.txt; echo saved-$((70+1))")])
    nudge()
    told("saved-71", "2")
    where = "/api/checkpoints"

    def ended():
        now = two.get(where)[1]
        return now if not now.get("work") else None

    run_id = (two.get(where)[1] or {}).get("run_id", two.run)
    status, said = two.post(where, {"run_id": run_id, "name": "made-up"})
    saved = until(ended, 300) or {}
    row = next((row for row in saved.get("checkpoints", []) if row["name"] == "made-up"), None)
    check("a checkpoint of one side is saved while both work", row, json.dumps([status, said, saved.get("result")])[:700])
    steps(one=[shell("echo later-one > ~/state.txt; echo moved-$((70+2))")], two=[shell("echo later > ~/state.txt; echo moved-$((70+3))")])
    nudge()
    told("moved-72", "1")
    told("moved-73", "2")
    two.post("/api/power/stop", {"machine": True})
    until(lambda: boxes() == [True, False], 200)
    until(lambda: two.get(where)[1].get("load_available"), 90)
    if row:
        status, said = two.post(where + "/load", {"run_id": run_id, "checkpoint_id": row["checkpoint_id"], "name": "made-up", "confirm": True})
        done = until(ended, 300) or {}
        check("it is loaded while the other one works", status in (200, 202) and (done.get("result") or {}).get("ok"), json.dumps([status, said, done.get("result")])[:900])
    steps(one=[shell("cat ~/state.txt; echo looked-$((70+4))")], two=[shell("cat ~/state.txt; echo looked-$((70+5))")])
    two.start()
    one.post("/api/send", {"text": "Go on, please."})
    first, second = told("looked-74", "1"), told("looked-75", "2", 300)
    check("that side is as it was then, and the other one as it is now", first and second and "later-one" in first["last"] and "before" in second["last"],
          [row and row["last"][-200:] for row in (first, second)] if first and second else how())  # fmt: skip
    return 0


def update_() -> int:
    ready()
    update.github("at-the-end")
    now = update.look()
    offer = now.get("update") or {}
    check("the page offers a new version while both work", offer.get("state") == "offer" and offer.get("run"), json.dumps(offer)[:400])
    update.click(offer.get("run", ""))
    now = update.how_it_ends()
    check("a version that is no good is taken back", now.get("state") == "failed", json.dumps(now)[:500])
    on = until(lambda: boxes() == [True, True], 200)
    check("and both go on by themselves", on, boxes() if on else how())
    both_answer(160, "after-the-undone-update")
    update.github("next")
    offer = update.look().get("update") or {}
    began = time.monotonic()
    status, said = update.click(offer.get("run", ""))
    now = update.how_it_ends()
    check("one click puts it in", status == 200 and now.get("state") == "done", f"{time.monotonic() - began:.0f} s {json.dumps([said, now])[:500]}")
    on = until(lambda: boxes() == [True, True], 200)
    check("both go on by themselves after it", on, boxes() if on else how())
    both_answer(150, "after-the-update")
    return 0


def away() -> int:
    ready()
    for side in sides():
        side.post("/api/power/stop", {"machine": True})
    check("(both are stopped)", all_off(), programs())
    row = next(row for row in stage2.rows() if row["name"] == NAME)
    made = page.post("/api/runs/save", {"settings": {"name": "Alone", "own_computer": True}})
    check("a run with one model can be made beside it, as ever", made[0] == 200 and not made[1].get("problems"), json.dumps(made)[:300])
    alone = made[1]
    steps(one=[shell("echo single-$((80+1)); ls ~/mine.txt 2>&1")])
    stage2.begin({**alone["run"], "revision": alone["revision"]})
    got = told("single-81", "1", 300)
    check("it has the first computer, with a disk of its own", got and "No such file" in got["last"] and boxes() == [True, False], got["last"][-200:] if got else how())
    page.post("/api/power/stop", {"machine": True})
    all_off()
    row = next(row for row in stage2.rows() if row["name"] == NAME)
    status, said = page.post("/api/runs/trash", {"id": row["id"], "revision": row["revision"]})
    check("the pair goes to the trash as one", status == 200, json.dumps(said)[:300])
    found = json.dumps(said)
    row = next((one for one in page.plain("/api/runs")[1].get("trash", []) if one.get("name") == NAME), None)
    if check("(it is there)", row, found[:300]):
        status, said = page.post("/api/runs/delete", {"id": row["id"], "revision": row["revision"], "name": row["name"]})
        left = until(lambda: not host(f"ls {paths.SECOND.machine}/disk/machine.qcow2 {paths.SECOND.machine}/disks/*.qcow2 2>/dev/null"), 60)
        check("deleted for good, its disk in the second computer is gone, too", status == 200 and left, json.dumps(said)[:300] + host(f"ls -la {paths.SECOND.machine}/disk*"))
    print(host("df -h / | tail -1; du -sh /var/lib/persistence-harness/machine*"))
    return 0


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    does = {"run": run, "walls": walls, "stops": stops, "again": again, "cut": after_cut, "checkpoint": checkpoint, "update": update_, "away": away}
    does[sys.argv[1]]()
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
