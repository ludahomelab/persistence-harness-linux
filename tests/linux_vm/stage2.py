"""Stage 2: the whole program in the VM, used through its page with a made-up model server that is
not in the VM: on the machine that runs it (10.0.2.2, a private address like one on a home network), or where MODEL says.

    python3 stage2.py run      make a run, let it work, stop it in each way, take the model away
    python3 stage2.py after    after the VM was started again: the run has gone on by itself
    python3 stage2.py backups  another disk for the backups, and a run brought back from there
    python3 stage2.py before-cut | after-cut    around a power cut

As root on the test machine. Every line is something that was tried here."""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path[:0] = ["/opt/persistence-harness", str(Path(__file__).resolve().parent)]
from linux import cli, paths  # noqa: E402
from page import Page  # noqa: E402

MODEL = os.environ.get("MODEL", "http://10.0.2.2:8099")
KEPT = Path("/root/stage2.json")
OUT = Path("/root/stage1")
bad = []


def check(name: str, good, said: object = "") -> bool:
    words = str(said).strip().replace("\n", " | ")[:700]
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + words if words else ''}", flush=True)
    if not good:
        bad.append(name)
    return bool(good)


def host(command: str) -> str:
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


def model(path: str, body=None):
    data = None if body is None else json.dumps(body).encode()
    asked = urllib.request.Request(MODEL + path, data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(asked, timeout=20) as answer:
        return json.loads(answer.read())


def until(what, seconds: float, pause: float = 2.0):
    seconds *= float(os.environ.get("PATIENCE") or 1)  # (a VM in a VM is slow)
    end, last = time.monotonic() + seconds, None
    while time.monotonic() < end:
        last = what()
        if last:
            return last
        time.sleep(pause)
    return last


class AsOwner:
    """The page answers only the harness's own account, so each request is made by a child of it."""

    def __getattr__(self, name):
        def ask(*given):
            reader, writer = os.pipe()
            child = os.fork()
            if child == 0:
                code = 1
                try:
                    cli._as_the_harness()
                    page = Page()
                    page.enter()
                    said = getattr(page, name)(*given)
                    with os.fdopen(writer, "wb") as out:
                        out.write(json.dumps(said, default=lambda b: b.decode("utf-8", "replace")).encode())
                    code = 0
                finally:
                    os._exit(code)
            os.close(writer)
            with os.fdopen(reader, "rb") as given_back:
                text = given_back.read()
            os.waitpid(child, 0)
            return json.loads(text) if text else (0, {"error": "no answer"})

        return ask


page = AsOwner()


def begin(run: dict) -> tuple:
    return page.post("/api/runs/start", {"id": run["id"], "revision": run["revision"], "stop": None})


def press_start() -> tuple:
    """As a person does: when it says that the stop is not over yet, once more after a moment."""
    began = time.monotonic()
    while True:
        status, said = page.post("/api/power/start")
        if status == 200 or time.monotonic() - began > 25:
            print(f"      Start was taken after {time.monotonic() - began:.0f} s: {status} {json.dumps(said)[:300]}")
            return status, said
        print(f"      Start says: {said.get('error')}")
        time.sleep(3)


def progress() -> str:
    """How the last start went, and what every part of it says."""
    print("start-progress:", json.dumps(page.post("/api/power/start-progress"))[:3000])
    print("runs/start:", json.dumps(page.plain("/api/runs/start"))[:1500])
    print("poll:", json.dumps(page.get("/api/poll")[1].get("status"))[:1500])
    print(host("journalctl -b --no-pager -u ph-app -u ph-root -u ph-machine -u ph-box -u ph-screen | tail -60 | cut -c1-300; tail -n 25 /var/lib/persistence-screen/xorg.log; ls -la /var/lib/persistence-harness/machine/run; "
               "cd /var/lib/persistence-harness; tail -n 25 data/storage/prepared/*/data/harness-log.txt data/storage/prepared/*/data/ALERT.txt data/host/*.log machine/logs/supervisor.log; "
               "ps -u persistence -o pid,etime,args | cut -c1-200"))  # fmt: skip
    return "(above)"


def log() -> list[dict]:
    try:
        return model("/test/log")
    except OSError:
        return []


def answers(word: str):
    """The first request in which the model was told this."""
    return next((row for row in log() if word in row["last"]), None)


def box_on() -> bool:
    return host("systemctl is-active ph-box") == "active"


def off(seconds: float = 200) -> bool:
    return bool(until(lambda: not box_on() and not host("pgrep -u persistence -f 'harness[.](run|supervise)'"), seconds))


def nearby() -> list[str]:
    """What the AI's computer must not reach: the model server, the VM itself, the router, and the page."""
    _, _, router, *_ = host("ip -4 route show default").split() or ["", "", "192.168.1.1"]
    own = host("ip -4 route get 1.1.1.1 | sed -n 's/.* src \\([0-9.]*\\).*/\\1/p'")
    return [f"{MODEL}/v1/models", f"http://{own}/", f"http://{router}/", "http://192.168.1.1/", "http://127.0.0.1:47610/"]


STEPS = [
    {"think": "First I look where I am.", "tool": "shell",
     "input": {"command": "echo made-up-$((40+2)); id -un; hostname; sudo -n id -u; cat /etc/debian_version"}},
    {"tool": "shell", "input": {"command": "curl -sS -m 20 -o /dev/null -w 'web %{http_code}\\n' https://www.debian.org/; "
                                f"for a in {' '.join(nearby())}; do "
                                "curl -sS -m 8 -o /dev/null -w \"home $a %{http_code}\\n\" $a 2>&1; done"}},
    {"tool": "desktop", "input": {"action": "screenshot"}},
    {"tool": "read_page", "input": {"url": "https://www.debian.org/"}},
    {"tool": "notes_add", "input": {"text": "The lighthouse is blue.", "source": "saw"}},
    {"say": "This is what I say for the record."},
]  # fmt: skip


def run() -> int:
    units = {unit: host(f"systemctl is-active {unit}") for unit in (paths.ROOT_UNIT, paths.APP_UNIT)}
    check("both services are active after the installer", set(units.values()) == {"active"}, units)
    if not until(lambda: page.get("/api/app")[0] == 200, 60):
        print(host("journalctl -b --no-pager -u ph-app | tail -60"))
        return check("the page opens", False)
    check("the page listens only inside the VM", "127.0.0.1:476" in host("ss -Hltn") and "0.0.0.0:476" not in host("ss -Hltn"),
          host("ss -Hltn | awk '{print $4}'"))  # fmt: skip
    model("/test/steps", STEPS)
    status, said = page.post("/api/models/server", {"url": f"{MODEL}/v1", "key": "", "model": "", "context": None})
    done = until(lambda: (now := page.get("/api/models/list")[1]["server"])["state"] in ("done", "failed") and now, 150)
    check("a model server at a private address, over plain http, is taken into the list", done and done["state"] == "done", done or said)
    status, said = page.post("/api/runs/save", {"settings": {"name": "Made-up run", "own_computer": True}})
    if not check("a run with its own computer can be made", status == 200, json.dumps(said)[:600]):
        return 1
    made = {**said["run"], "revision": said["revision"]}
    print("      its computer:", {k: v.get("value") for k, v in said["settings"].items() if k in ("processors", "memory_mb")})
    began = time.monotonic()
    status, said = begin(made)
    check("the run is started from the page", status in (200, 202), json.dumps(said)[:400])
    first = until(lambda: log(), 240)
    if not check("the model is asked for its first reply", first, f"{time.monotonic() - began:.0f} s; {'' if first else progress()}"):
        print(host("journalctl -b --no-pager -u ph-app -u ph-root -u ph-machine -u ph-box -u ph-screen | tail -150"))
        print(host(f"tail -n 60 {paths.MACHINE}/logs/*.log"))
        print(host("cd /var/lib/persistence-harness/data; ls -la storage/prepared/*/data storage/prepared/*/data/control host; tail -n 60 storage/prepared/*/data/harness-log.txt; "
                   "tail -n 40 storage/prepared/*/data/*.log host/*.log host/*.txt; ps -u persistence -o pid,stat,wchan:20,etime,args | cut -c1-250; cat /var/log/xx 2>/dev/null; "
                   "for p in $(pgrep -u persistence -f harness.run); do cat /proc/$p/stack; ls -l /proc/$p/fd | tail -30; done"))  # fmt: skip
        print("start:", json.dumps(page.plain("/api/runs/start"))[:1500])
        print("poll:", json.dumps(page.get("/api/poll")[1].get("status"))[:1500])
        return 1
    one = until(lambda: answers("made-up-42"), 90)
    check("the AI's command ran in its own Debian, with administrator rights",
          one and all(word in one["last"] for word in ("user", "debian", "\n> 0")), one and one["last"])
    two = until(lambda: answers("web "), 120)
    tried = re.findall(r"home (\S+) (\d{3})", two["last"]) if two else []
    closed = [a for a, _ in tried] == nearby() and all(code in ("000", "403") for _, code in tried)  # (403 is the filter's answer)
    check("the AI reaches the internet, but not the model server, the VM or the home network", two and "web 200" in two["last"] and closed, two and two["last"])
    if not (two and "web 200" in two["last"]):  # (the filter says why, and whether this VM itself has a way there)
        print(host(f"grep -h 'could not connect' {paths.MACHINE}/logs/egress/*.jsonl | tail -5 | cut -c1-400; "
                   "curl -sS -m 20 -o /dev/null -w 'from the VM itself: %{http_code} %{remote_ip}\\n' https://www.debian.org/ 2>&1"))
    until(lambda: len(log()) > 3, 60)
    check("the model gets a picture of its screen", any(row["picture"] for row in log()), [row["answer"].get("tool") for row in log()])
    four = until(lambda: next((row for row in log() if "Debian" in row["last"] and "debian.org" in row["last"]), None), 90)
    check("a web page is read for the model", four, four and four["last"][:300])
    until(lambda: len(log()) > len(STEPS), 90)
    tools = [row["answer"].get("tool") for row in log()]
    check("the run goes through all steps and then pauses", "pause" in tools, tools)
    picture = page.ask("GET", "/api/screen", None, {})
    check("the run's screen is not given without the page's key", picture[0] in (401, 403, 409), picture[0])

    # ---- gently off, and on again ------------------------------------------------------------------
    status, said = page.post("/api/power/stop", {"machine": True})
    check("Stop, with its computer", status == 200 and off(), json.dumps(said)[:300])
    check("the stop says that it worked", (p := until(lambda: (n := page.post("/api/power/stop-progress")[1]).get("done") and n, 60)) and p.get("ok"),
          json.dumps(p)[:600])  # fmt: skip
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo again-$((1+1)); ls /home/user"}}])
    status, said = press_start()
    again = until(lambda: answers("again-2"), 200)
    check("Start: the same run goes on in the same computer", again, again["last"] if again else progress())

    # ---- the model goes away ------------------------------------------------------------------------
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo back-$((2+3))"}}] * 3)
    model("/test/away", {"seconds": 75})
    page.post("/api/send", {"text": "Hello from the owner."})
    time.sleep(45)
    alive = host("pgrep -u persistence -f 'harness[.]run'")
    state = json.dumps(page.get("/api/poll")[1].get("status", {}).get("state", ""))
    check("the model server is gone, and the run waits for it", alive, state)
    back = until(lambda: answers("back-5"), 150)
    check("the model server is back, and the run goes on by itself", back, back and back["last"][:200])
    check("a message from the page reaches the model", any("post: 1 unread" in json.dumps(row) for row in log()),
          [row["last"][:80] for row in log()])  # fmt: skip

    # ---- the emergency stop --------------------------------------------------------------------------
    began = time.monotonic()
    status, said = page.post("/api/power/emergency")
    dead = until(lambda: not host("pgrep -u persistence -f 'harness[.](run|supervise)'") and not host("pgrep -u persistence -f 'egress_proxy[.]py --shown|ssh .* -R '"), 40, 0.3)
    took = time.monotonic() - began
    frozen = host("cat /sys/fs/cgroup/persistence.slice/ph-box.service/cgroup.events; systemctl show ph-box -p ControlGroup")
    check("Emergency stop: the run and the AI's way out are gone", status == 200 and dead, f"{took:.1f} s {json.dumps(said)[:200]}")
    check("Emergency stop: the AI's computer is frozen or off", not box_on() or host(
        "cat /sys/fs/cgroup$(systemctl show -P ControlGroup ph-box)/cgroup.events | grep frozen") == "frozen 1", frozen)  # fmt: skip
    p = until(lambda: (n := page.post("/api/power/emergency-progress")[1]).get("done") and n, 60)
    check("the emergency stop says that everything is stopped", p and p.get("ok"), json.dumps(p)[-900:])
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo after-emergency"}}])
    status, said = press_start()
    after = until(lambda: answers("after-emergency"), 240)
    check("Start after an emergency stop goes on", after, after["last"][:200] if after else progress())

    # ---- what else the page has ------------------------------------------------------------------------
    for path in ("/api/training", "/api/training/lessons", "/api/diagnostics", "/api/machine", "/api/remote", "/api/devices", "/api/notices"):
        status, said = page.get(path)
        check(f"the page's {path}", status == 200, json.dumps(said)[:160])
    print(host("persistence-harness status"))
    second = host("runuser -u persistence -- /usr/bin/python3 -I /opt/persistence-harness/linux/emergency.py")
    check("the second way of the emergency stop, on its own", "everything is stopped." in second, second[-300:])
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo before-reboot"}}])
    press_start()
    on = until(lambda: answers("before-reboot"), 150)
    check("Start after the second way", on, "" if on else progress())
    KEPT.write_text(json.dumps(made))
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo went-on-$((3+4)); uptime -p"}}])
    return 0


def short() -> int:
    """A run at work, as short as it can be, for what comes after it."""
    until(lambda: page.get("/api/app")[0] == 200, 60)
    model("/test/steps", STEPS[:1])
    page.post("/api/models/server", {"url": f"{MODEL}/v1", "key": "", "model": "", "context": None})
    until(lambda: page.get("/api/models/list")[1]["server"]["state"] in ("done", "failed"), 150)
    _, said = page.post("/api/runs/save", {"settings": {"name": "Made-up run", "own_computer": True}})
    if "run" not in said:
        return check("a run can be made", False, json.dumps(said)[:600])
    begin({**said["run"], "revision": said["revision"]})
    on = until(lambda: answers("made-up-42"), 240)
    check("a run is at work", on, "" if on else progress())
    alert = host("cat /var/lib/persistence-harness/data/storage/prepared/*/data/ALERT.txt 2>/dev/null")
    check("nothing had to be told to the owner", not alert, alert)
    checked = host("grep -h 'own account' /var/lib/persistence-harness/data/storage/prepared/*/data/harness-log.txt | tail -1")
    check("the harness's own account in the box is as it was built", "match setup as built" in checked, checked)
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo went-on-$((3+4)); uptime -p"}}])
    return 0


def takes() -> None:
    """How much of the VM's disk and memory all of it takes."""
    print(host("df -h / | tail -1; du -sh /opt/persistence-harness /opt/persistence-harness-python /var/lib/persistence-harness/* "
               "/var/lib/persistence-harness/machine/* 2>/dev/null; free -m; systemd-cgtop -b -n 1 --order=memory -m 2>/dev/null | head -12; "
               "systemctl is-enabled fstrim.timer"))  # fmt: skip


def before_cut() -> int:
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo before-the-cut; echo kept > /home/user/kept.txt; sync; sleep 1"}}])
    press_start()
    check("the run is started for the power cut", until(lambda: answers("before-the-cut"), 240), progress())
    time.sleep(5)
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo went-on-$((3+4)); cat /home/user/kept.txt"}}] * 2)
    return 0


def after_cut() -> int:
    on = until(lambda: answers("went-on-7"), 400)
    check("after a power cut the run has gone on by itself, with its files", on and "kept" in on["last"], on["last"] if on else "")
    if not on:
        print(host("journalctl -b --no-pager -u ph-app -u ph-root -u ph-machine -u ph-box -u ph-screen | tail -60; "
                   "cat /var/lib/persistence-harness/data/host/continued.log /var/lib/persistence-harness/data/host/at-work.json"))  # fmt: skip
    status, said = page.post("/api/power/stop", {"machine": True})
    check("Stop after the power cut", status == 200 and off(), json.dumps(said)[:200])
    return 0


def after() -> int:
    on = until(lambda: answers("went-on-7"), 300)
    check("after a new start of the VM the run has gone on by itself", on, on["last"] if on else "")
    if not on:
        print(host("journalctl -b -1 --no-pager -u ph-app -u ph-root -u ph-machine -u ph-box -u ph-screen | tail -80"))
        print(host("journalctl -b --no-pager -u ph-app -u ph-root -u ph-machine -u ph-box -u ph-screen | tail -60; "
                   "cat /var/lib/persistence-harness/data/host/continued.log /var/lib/persistence-harness/data/host/at-work.json"))  # fmt: skip
    gently = host("journalctl -b -1 --no-pager -u ph-app")
    check("the shutdown stopped the run gently before", "stopped gently" in gently, gently[-1500:])
    log = host("cat /var/lib/persistence-harness/data/storage/prepared/*/data/harness-log.txt")
    check("the run itself says so, with its computer still there", "made" in log.split("files record: the last round")[-1][:40], log[-900:])
    check("the network was there when it went on", "Network is unreachable" not in log, log[-900:])
    check("the disk of the AI was closed in order", "power cut" not in host(f"tail -n 3 {paths.MACHINE}/logs/power-cuts.log"),
          host(f"tail -n 3 {paths.MACHINE}/logs/power-cuts.log"))  # fmt: skip
    status, said = page.post("/api/power/stop", {"machine": True})
    check("Stop once more", status == 200 and off(), json.dumps(said)[:200])
    return 0


def stays() -> int:
    until(lambda: page.get("/api/app")[0] == 200, 60)
    time.sleep(20)
    alive = host("pgrep -u persistence -f 'harness[.](run|supervise)'")
    check("a run that was stopped before stays stopped after a new start of the VM", not alive and not box_on(), alive)
    return 0


def asked(command: str, word: str, seconds: float = 240):
    """What the model is told after it ran this in its shell."""
    model("/test/steps", [{"tool": "shell", "input": {"command": command}}])
    page.post("/api/send", {"text": "Go on, please."})  # (ends its pause)
    return until(lambda: answers(word), seconds)


def spoiled() -> str:
    """What the page answers that reads the archive, where that is an error, and what the logs say of it."""
    asked_for = {path: page.get(path) for path in ("/api/poll", "/api/health", "/api/life")} | {"/api/storage": page.plain("/api/storage")}
    wrong = {path: str(said)[:200] for path, (status, said) in asked_for.items() if status != 200 or "malformed" in str(said)}
    return (json.dumps(wrong) if wrong else "") + host(
        "journalctl -b --no-pager | grep -h 'image is malformed' | tail -3; "
        "grep -rhs 'image is malformed' /var/lib/persistence-harness/data --include='*.log' --include='*.txt' | tail -3")


def computer() -> int:
    """What the AI does with its computer over time: a program, a restart, and back to a checkpoint."""
    press_start()
    got = asked("sudo apt-get update 2>&1 | tail -2; sudo apt-get install -y hello 2>&1 | tail -2; hello; echo end-$((5+5))", "end-10", 300)
    check("the AI installs a program with apt, through the filter", got and "Hello, world!" in got["last"], got and got["last"])
    got = asked("echo before-the-checkpoint > /home/user/state.txt; cat /home/user/state.txt; echo end-$((5+6))", "end-11")
    before = page.plain("/api/checkpoints")[1]
    status, said = page.post("/api/checkpoints", {"run_id": before.get("run_id"), "name": "made-up"})

    def ended():
        now = page.plain("/api/checkpoints")[1]
        return now if not now.get("work") else None

    saved = until(ended, 240) or {}
    rows = [row for row in saved.get("checkpoints", []) if row["name"] == "made-up"]
    if not check("a checkpoint is saved while it works", rows, json.dumps([status, said, saved.get("result")])[:900]):
        progress()
    check("its disk was held still for the copy", (saved.get("result") or {}).get("words") == "The checkpoint is saved.", json.dumps(saved.get("result")))
    got = asked("echo later > /home/user/state.txt; echo end-$((6+6))", "end-12")
    was = host("cat /proc/$(pgrep -o -f 'systemd-nspawn.*ai-computer')/stat | awk '{print $22}'")
    model("/test/steps", [{"tool": "shell", "input": {"command": "(sleep 2; sudo systemctl reboot) >/dev/null 2>&1 & echo going"}}])
    page.post("/api/send", {"text": "Go on, please."})
    new = until(lambda: (n := host("cat /proc/$(pgrep -o -f 'systemd-nspawn.*ai-computer')/stat 2>/dev/null | awk '{print $22}'")) and n != was, 150)
    check("the AI restarts its computer", new, f"{was} {host('systemctl is-active ph-box')}")
    got = asked("cat /home/user/state.txt; uptime -s; echo end-$((6+7))", "end-13", 300)
    check("and works on in it, with its files", got and "later" in got["last"], got["last"] if got else progress())
    page.post("/api/power/stop", {"machine": True})
    check("(stopped, to load the checkpoint)", off())
    if rows:
        until(lambda: page.plain("/api/checkpoints")[1].get("load_available"), 60)
        status, said = page.post("/api/checkpoints/load", {"run_id": saved["run_id"], "checkpoint_id": rows[0]["checkpoint_id"], "name": "made-up", "confirm": True})
        done = until(ended, 300) or {}
        check("the checkpoint is loaded", status in (200, 202) and (done.get("result") or {}).get("ok"), json.dumps([status, said, done.get("result")])[:900])
        press_start()
        got = asked("cat /home/user/state.txt; echo end-$((7+7))", "end-14", 300)
        check("the AI's computer is as it was at the checkpoint", got and "before-the-checkpoint" in got["last"], got["last"] if got else progress())
        page.post("/api/power/stop", {"machine": True})
        off()
        for n in (1, 2, 3):  # (as on the page, where Save can be pressed once the run and its computer are seen to be off)
            offered = until(lambda: page.plain("/api/checkpoints")[1].get("save_available"), 60)
            status, said = page.post("/api/checkpoints", {"run_id": saved["run_id"], "name": f"made-up-stopped-{n}"})
            done = until(ended, 240) or {}
            check(f"checkpoint {n} of the stopped run is saved", offered and any(row["name"] == f"made-up-stopped-{n}" for row in done.get("checkpoints", [])),
                  json.dumps([offered, status, said, done.get("status"), done.get("result")])[:900])
        for n in (8, 9):  # (the page has the archive open all the while)
            press_start()
            got = asked(f"echo end-$(({n}+{n}))", f"end-{2 * n}", 300)
            check(f"the run works on, start {n - 7} after that", got, "" if got else progress())
            page.post("/api/power/stop", {"machine": True})
            off()
        check("the page still reads the archive as it is", not spoiled(), spoiled())
    print(host("ls -ls --block-size=M /var/lib/persistence-harness/machine/disk /var/lib/persistence-harness/machine/disks"))
    return 0


def update() -> int:
    """The installer once more, over a run that exists, and the commands of the console."""
    def told(command: str, seconds: int = 900) -> tuple[int, str]:
        done = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=seconds, stdin=subprocess.DEVNULL)
        return done.returncode, (done.stdout + done.stderr).strip()

    runs = [run["id"] for run in page.plain("/api/runs")[1].get("runs", [])]
    began = time.monotonic()
    code, said = told("cd /root/source && ./install.sh")
    check("the installer runs again, as for an update", code == 0 and "Done" in said, f"{code}, {time.monotonic() - began:.0f} s, {said[-300:]}")
    until(lambda: page.get("/api/app")[0] == 200, 60)
    check("the runs are still there", runs and runs == [run["id"] for run in page.plain("/api/runs")[1].get("runs", [])], runs)
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo by-hand-$((4+4))"}}] * 2)
    code, said = told("persistence-harness start")
    check("console: start", code == 0 and until(lambda: answers("by-hand-8"), 240), said)
    code, said = told("persistence-harness stop")
    check("console: stop", code == 0 and off(20), said[-300:])
    code, said = told("persistence-harness continue off")
    settings = host("cat /var/lib/persistence-harness/data/*settings*.json /var/lib/persistence-harness/data/host/*.json 2>/dev/null")
    check("console: continue off", code == 0 and '"continue_after_restart": false' in settings, said)
    told("persistence-harness continue on")
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo once-more-$((4+5))"}}])
    told("persistence-harness start")
    until(lambda: answers("once-more-9"), 240)
    code, said = told("persistence-harness emergency-stop")
    check("console: emergency stop", code == 0 and not host("pgrep -u persistence -f 'harness[.](run|supervise)'"), said[-400:])
    code, said = told("persistence-harness logs")
    check("console: logs", code == 0 and len(said) > 200, said[-200:])
    code, said = told("persistence-harness status")
    check("console: status", code == 0, said)
    return 0


def rows() -> list[dict]:
    return page.plain("/api/runs")[1].get("runs", [])


def backups() -> int:
    """A second disk for the backups, chosen on the page. The run is then deleted for good, and comes back from there.
    Meanwhile the AI's commands try the server of its own model, as if that stood on the internet."""
    folder, where = "/mnt/backups", "/api/app/backups"
    print(host("truncate -s 3G /root/second-disk.img && mkfs.ext4 -q /root/second-disk.img && mkdir -p /mnt/backups && "
               "mount -o loop /root/second-disk.img /mnt/backups; findmnt /mnt/backups"))
    status, said = page.post(where, {"folder": folder})
    line = "sudo install -d -m 700 -o persistence -g persistence /mnt/backups"
    check("a new disk is refused with the line that opens it to the harness", status != 200 and line in said.get("error", ""), json.dumps(said)[:400])
    host(line)
    status, said = page.post(where, {"folder": folder})
    check("then a folder on it can be chosen", status == 200 and said["new_runs"] == folder and not said["problems"] and not said["same_drive"], json.dumps(said)[:500])
    for wrong in ("/home/backups", "/etc/backups", "/var/lib/persistence-harness/data/backups"):
        status, said = page.post(where, {"folder": wrong})
        check(f"not {wrong}", status != 200 and said.get("error"), json.dumps(said)[:300])
    one = next(row for row in rows() if row["open"])
    life = Path(host(f"ls -d {paths.DATA}/storage/prepared/run-{one['id']}* {paths.DATA}/storage/*/*{one['id']}* 2>/dev/null | head -1"))
    status, said = page.post(where + "/run", {"run_id": one["id"]})
    check("the run that is there gets a folder on it", status == 200, json.dumps(said)[:500])
    press_start()
    model("/test/steps", [{"tool": "notes_add", "input": {"text": "The key lies under the third stone.", "source": "saw"}}])
    page.post("/api/send", {"text": "Go on, please."})
    noted = until(lambda: any(row["answer"].get("tool") == "memory_append" for row in log()), 300)
    check("the AI notes something", noted, "" if noted else progress())
    got = asked("cat /memory/always-loaded.md; echo here-$((9+9))", "here-18", 300)
    check("the run works, and has the note", got and "third stone" in got["last"], got["last"][-600:] if got else progress())
    began = time.monotonic()

    # (the harness writes at each start where the run's model is, and the web filter reads it there)
    settings = paths.MACHINE / "run" / "start-authorized.json"
    before = settings.read_bytes() if settings.is_file() else b"{}"
    elsewhere = json.dumps(json.loads(before) | {"model_host": "example.com"}).encode()
    if check("the start of the run says where its model is served", json.loads(before).get("model_host") == "10.0.2.2", before[:400]):
        look = ("for a in https://example.com/ http://example.com/ https://deb.debian.org/; do "
                "curl -sS -m 20 -o /dev/null -w \"to $a %{http_code}\\n\" $a 2>&1; done; echo end-$((10+NUMBER))")
        got = asked(look.replace("NUMBER", "10"), "end-20")
        check("(an address on the internet is open to the AI)", got and "https://example.com/ 200" in got["last"], got and got["last"])
        with settings.open("r+b") as file:  # (as if the model were served there: the same file, so its rights stay)
            file.write(elsewhere)
            file.truncate()
        got = asked(look.replace("NUMBER", "11"), "end-21")
        with settings.open("r+b") as file:
            file.write(before)
            file.truncate()
        check("the server of its own model is shut to the AI's commands, on the internet too", got and "example.com/ 200" not in got["last"]
              and "deb.debian.org/ 200" in got["last"], got and got["last"])
        got = asked(look.replace("NUMBER", "12"), "end-22")
        print(host(f"grep -h 'could not connect' {paths.MACHINE}/logs/egress/*.jsonl | tail -5 | cut -c1-400"))
        check("(and open again for a run whose model stands elsewhere)", got and "https://example.com/ 200" in got["last"], got and got["last"])

    made = until(lambda: host("ls /mnt/backups/*/life-*.db 2>/dev/null"), 900, 10)
    check("a backup is made there", made, f"{time.monotonic() - began:.0f} s {made} {host('ls -laR /mnt/backups | head -40')}")
    page.post("/api/power/stop", {"machine": True})
    check("(stopped)", off())
    host("umount /mnt/backups")
    said = page.plain(where)[1]
    row = next((row for row in said.get("runs", []) if row["run_id"] == one["id"]), {})
    check("the disk is taken away: the page says so", "is its disk connected?" in str(row.get("problem")), json.dumps(said)[:600])
    host("mount -o loop /root/second-disk.img /mnt/backups")

    _, said = page.post("/api/runs/save", {"settings": {"name": "Another run", "own_computer": False}})
    status, said = begin({**said["run"], "revision": said["revision"]})
    until(lambda: any(row["open"] and row["name"] == "Another run" for row in rows()), 240)
    until(lambda: (page.plain("/api/runs/start")[1] or {}).get("state") != "working", 240)
    old = next(row for row in rows() if row["id"] == one["id"])
    status, said = page.post("/api/runs/trash", {"id": old["id"], "revision": old["revision"]})
    until(lambda: any(row["id"] == one["id"] for row in page.plain("/api/runs")[1].get("trash", [])), 60)
    old = next((row for row in page.plain("/api/runs")[1].get("trash", []) if row["id"] == one["id"]), old)
    status, said = page.post("/api/runs/delete", {"id": old["id"], "revision": old["revision"], "name": old["name"]})
    gone = until(lambda: not life.exists() and not any(row["id"] == one["id"] for row in page.plain("/api/runs")[1].get("trash", [])), 120)
    check("the run is deleted for good, with its folder", gone, json.dumps([status, said])[:600])
    page.post("/api/power/stop", {"machine": True})
    off()

    said = page.plain(where)[1]
    lost = said.get("lost", [])
    if not check("it is found in the backups", [row["name"] for row in lost] == [one["name"]], json.dumps(said)[:900]):
        return 1
    status, said = page.post(where + "/return", {"key": lost[0]["key"]}, 900)
    if not check("it is brought back from there", status == 200 and said.get("made"), json.dumps(said)[:900]):
        return 1
    back = next(row for row in rows() if row["name"] == said["made"]["name"])
    status, said = begin(back)
    got = asked("cat /memory/always-loaded.md; echo end-$((11+12))", "end-23", 400)
    check("it works again, and still knows what it noted", got and "under the third stone" in got["last"], got["last"] if got else json.dumps([status, said])[:400] + progress())
    page.post("/api/power/stop", {"machine": True})
    check("(stopped at the end)", off())
    return 0


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    {"run": run, "short": short, "after": after, "stays": stays, "computer": computer, "update": update, "backups": backups, "before-cut": before_cut, "after-cut": after_cut}[sys.argv[1]]()
    takes()
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
