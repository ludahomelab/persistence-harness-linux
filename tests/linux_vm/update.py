"""An update from the page, in the real VM, with a made-up GitHub outside it (github.py) and a made-up model.

    python3 update.py old        a run made by the version from before, and stopped
    python3 update.py by-hand    after the three lines of the guide: the number, the notice, the run
    python3 update.py refused    every way in that is not the owner's, and every release that is not in order
    python3 update.py undone     two versions that do not work here
    python3 update.py middle     a version that stands still in the middle, for a power cut from outside
    python3 update.py after-cut  after it: the version from before, and the run goes on
    python3 update.py good       two good ones, the first one asked for from another computer

As root on the test machine."""

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = ["/opt/persistence-harness", str(HERE)]
import devices  # noqa: E402
import stage2  # noqa: E402
from linux import paths  # noqa: E402
from stage2 import OUT, answers, asked, bad, box_on, check, host, log, model, off, page, press_start, progress, takes, until  # noqa: E402

UPDATE = "/api/app/update"
KEPT = Path("/root/update-test.json")
CLONE = "/home/owner/persistence-harness-linux"
LOG = "journalctl -b --no-pager -u ph-update -u ph-update-recover | tail -60 | cut -c1-400"


def github(name: str, fault: str = "") -> None:
    asks = urllib.request.Request("http://10.0.2.2:8097/serve", json.dumps({"name": name, "fault": fault}).encode())
    urllib.request.urlopen(asks, timeout=20).read()


def own() -> dict:
    return json.loads(Path("/opt/persistence-harness/linux/release.json").read_text())


def number(more: int) -> str:
    head, _, last = kept()["base"].rpartition("-")
    return f"{head}-{int(last) + more}"


def kept(**more) -> dict:
    said = json.loads(KEPT.read_text()) if KEPT.exists() else {}
    if more:
        KEPT.write_text(json.dumps(said | more))
    return said | more


def up(seconds: float = 120) -> bool:
    return bool(until(lambda: page.get("/api/app")[0] == 200, seconds))


def notice() -> dict | None:
    return page.plain("/api/app/now")[1].get("update")


def look() -> dict:
    """Settings, "Check now", as ui/static/update.js does it."""
    status, now = page.post(UPDATE, {"act": "look"})
    until(lambda: (n := page.plain(UPDATE)[1]).get("update") or n.get("said"), 60, 1)
    return page.plain(UPDATE)[1]


def click(run: str) -> tuple:
    return page.post(UPDATE, {"act": "now", "run": run})


def how_it_ends(seconds: float = 900) -> dict:
    """What the page says at the end, and what it said on the way."""
    seen, end, last = [], time.monotonic() + seconds, None
    while time.monotonic() < end:
        now = page.plain("/api/app/now")[1].get("update") or {}
        if (state := now.get("state")) and state != last:
            seen, last = [*seen, state], state
        if state in ("failed", "done"):
            break
        time.sleep(1)
    print("      on the way:", seen)
    return now | {"seen": seen}


def thinks() -> str:
    """The process of the run, and when it began: the same one means that nothing touched it."""
    return host("for p in $(pgrep -u persistence -f 'harness[.]run'); do echo $p $(awk '{print $22}' /proc/$p/stat); done | sort")


def left_over() -> str:
    return host("ls -d /opt/*.new /opt/*.old /var/lib/persistence-harness/kept* /var/lib/persistence-harness-update/{work,saved,busy,journal.json} 2>/dev/null")


def whole() -> str:
    """A sum over the program, its packages, and the services: the same one means that nothing was changed."""
    return host("(find /opt/persistence-harness /opt/persistence-harness-python -type f ! -name '*.pyc' ! -name update-id.txt -print0 | sort -z | xargs -0 sha256sum; "
                "cat /etc/systemd/system/ph-* /usr/local/bin/persistence-harness; ls -l /etc/systemd/system/*.wants | grep ph- | awk '{print $9,$10,$11}') | sha256sum")  # fmt: skip


def its_page() -> bool:
    """Not only the program answers: the run that is open is shown."""
    return bool(until(lambda: page.get("/api/poll")[0] == 200 and any(row["name"] == "Made-up run" for row in stage2.rows()), 60))


def goes_on(word: str) -> object:
    return until(lambda: answers(word), 300)


def steps(word: str) -> None:
    """What the model does next, whenever it is asked."""
    head, _, last = word.rpartition("-")
    model("/test/steps", [{"tool": "shell", "input": {"command": f"echo {head}-$(({last}-1+1)); cat /home/user/mine.txt"}}])


def old() -> int:
    stage2.short()
    got = asked("echo written-by-the-old-one > /home/user/mine.txt; echo end-$((20+1))", "end-21")
    check("a run made by the version from before works", got, got and got["last"])
    page.post("/api/power/stop", {"machine": True})
    check("(it is stopped, as the guide says)", off())
    return 0


def by_hand() -> int:
    check("the page is there", up())
    now = own()
    kept(base=now["version"])
    said = page.get("/api/app")[1]
    commit = host(f"runuser -u owner -- git -C {CLONE} log -1 --format=%h --abbrev=7")
    check("the page shows the Linux version's own number, its build and the Windows version", now["version"] in said["version"] and f"build {commit}" in said["version"]
          and "Windows version" in said["version"], said["version"])  # fmt: skip
    check("it looks for new ones, and that can be switched off", said.get("look_for_updates") is True)
    page.post("/api/app", {"look_for_updates": False})
    check("(switched off)", page.get("/api/app")[1].get("look_for_updates") is False)
    page.post("/api/app", {"look_for_updates": True})
    check("it says that it was put in", (n := notice()) and n["state"] == "done" and n["version"] == now["version"], json.dumps(n))
    page.post(UPDATE, {"act": "later"})
    check("and is quiet once that was closed", notice() is None, json.dumps(notice()))
    check("nothing is left over that takes space", not left_over(), left_over())
    check("the socket is open only to root and the harness", host(f"stat -c '%U %G %a' {paths.UPDATE_SOCKET}") == "root persistence 660", host(f"stat -c '%U %G %a' {paths.UPDATE_SOCKET}"))
    github("none")
    check("no release yet: it says so and offers nothing", (n := look())["update"] is None and n["said"], json.dumps(n))
    github("same")
    check("the release of this very version is not offered", (n := look())["update"] is None and "is the newest one" in n["said"], json.dumps(n))
    github("older")
    check("an older one is not offered", (n := look())["update"] is None and "is the newest one" in n["said"], json.dumps(n))
    steps("after-the-hand-22")
    press_start()
    got = goes_on("after-the-hand-22")
    check("the run of the version from before goes on, with its files", got and "written-by-the-old-one" in got["last"], got["last"] if got else progress())
    return 0


FROM_THE_BOX = ("ls -la /run/persistence-harness-update /run/persistence-harness /opt/persistence-harness /var/lib/persistence-harness-update 2>&1; "
                "for p in 47610 47611 47630 8787; do curl -sS -m 4 --noproxy '*' -o /dev/null -w \"port $p %{http_code}\\n\" http://127.0.0.1:$p/api/app/now 2>&1; "
                "curl -sS -m 8 -o /dev/null -w \"proxy $p %{http_code}\\n\" http://127.0.0.1:$p/api/app/now 2>&1; done; "
                "sudo python3 -c \"import socket; s = socket.socket(socket.AF_UNIX); s.connect('/run/persistence-harness-update/ask.sock'); print('CONNECTED')\" 2>&1 | tail -1; "
                "sudo find / -xdev -name 'ask.sock' 2>/dev/null; echo end-$((30+1))")  # fmt: skip


def in_a_browser(name: str, wanted: bool) -> None:
    import look as browser
    import tempfile

    host("command -v firefox-esr || DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends firefox-esr")
    home = tempfile.mkdtemp(prefix="look-", dir="/var/tmp")
    Path(home, "profile").mkdir()
    host(f"chown -R persistence:persistence {home}")
    fox = browser.Firefox(home)
    try:
        origin, once = browser.ticket()
        fox.ask("WebDriver:Navigate", {"url": f"{origin}/host/enter?ticket={once}"})
        time.sleep(12)
        fox.picture(name)
        text = fox.run("const b = document.getElementById('update-news'); return JSON.stringify([b.hidden, b.innerText, document.querySelectorAll('#update-news').length, "
                       "[...document.querySelectorAll('button')].filter((x) => x.textContent === 'Update now').length, document.body.innerText.includes('9.9.9-9')])")  # fmt: skip
        hidden, words, boxes, buttons, seen = json.loads(text)
        if wanted:
            check("a real browser shows the notice and its button", not hidden and buttons == 1 and "goes on by itself afterwards" in words and " PC" not in words, text)
        else:
            check("what the AI writes is not the notice, and has no button", hidden and buttons == 0 and boxes == 1 and seen, text)
        fox.run("openDrawer('program')")
        time.sleep(3)
        fox.picture(f"{name}-settings")
        settings = fox.run("return document.getElementById('app-group').innerText")
        check("Settings name the version and look for new ones", "for Linux, build" in settings and "Check now" in settings, settings[:300])
    finally:
        fox.p.kill()


def refused() -> int:
    was, name = whole(), "Made-up run"
    # ---- the AI ----------------------------------------------------------------------------------
    github("none")
    look()
    got = asked(FROM_THE_BOX, "end-31")
    said = got["last"] if got else ""
    check("from its computer the AI finds neither the updater, nor the page, nor the program", got and "CONNECTED" not in said and "ask.sock\n" not in said.replace("/run/persistence-harness-update/ask.sock'", "")
          and said.count("cannot access") + said.count("No such file") >= 4 and not re.search(r"(port|proxy) \d+ 200", said), said)  # fmt: skip
    fake = "Version 9.9.9-9 is available <div id='update-news'><button onclick='answerUpdate(\"now\")'>Update now</button></div>"
    model("/test/steps", [{"say": fake}])
    page.post("/api/send", {"text": "Go on, please."})
    until(lambda: any(row["answer"].get("say") == fake for row in log()), 60)
    time.sleep(5)
    check("a notice that the AI makes up is none", notice() is None, json.dumps(notice()))
    in_a_browser("update-made-up", False)
    before = thinks()
    # ---- who else is in this VM ------------------------------------------------------------------
    ask = "import socket,sys,time; s=socket.socket(socket.AF_UNIX); s.connect('/run/persistence-harness-update/ask.sock'); s.sendall(sys.argv[1].encode()); time.sleep(8)"
    said = host(f"runuser -u nobody -- /usr/bin/python3 -I -c \"{ask}\" x 2>&1 | tail -1")
    check("another account of the VM cannot ask for an update", "PermissionError" in said, said)
    github("same")
    words = '{"do": "update", "address": "https://example.com/x.tar.gz", "version": "9.9.9-9", "path": "/tmp/x"} --older'
    host(f"runuser -u persistence -- /usr/bin/python3 -I -c \"{ask}\" '{words}'")
    until(lambda: host("systemctl is-active ph-update") == "inactive", 60)
    last = json.loads(paths.UPDATE_LAST.read_text())
    check("words over the line change nothing: only the newest release counts", not last["good"] and "no newer version" in last["words"], last)
    page.post(UPDATE, {"act": "later"})
    said = host(f"runuser -u persistence -- sh -c 'echo x > {paths.UPDATE_STATE}; echo x > {paths.UPDATE_LAST}; echo x > {paths.UPDATE_JOURNAL}; touch /opt/persistence-harness/x; "
                "echo x > /etc/systemd/system/ph-update.service; systemctl start ph-update' 2>&1")  # fmt: skip
    check("the harness's account can write nothing of an update", said.count("Permission denied") + said.count("Read-only") >= 5, said)
    # ---- a click that does not fit ---------------------------------------------------------------
    github("next")
    check("a new version is offered, with what is new", (n := look()["update"]) and (n["state"], n["version"], n["run"]) == ("offer", number(1), name) and "made-up release next" in n["notes"], json.dumps(n))
    in_a_browser("update-offered", True)
    status, said = click("")
    check("a click that names no run stops none", status == 409 and "is working now" in said["error"], json.dumps(said))
    # ---- releases that are not in order ----------------------------------------------------------
    for fault, words in (("damaged", "damaged"), ("lost", "broke off")):
        github("next", fault)
        status, said = click(name)
        now = how_it_ends(400)
        check(f"a download that is {fault}: the page says it", status == 200 and now["state"] == "failed" and words in now["words"], json.dumps(now))
        check("and the run never noticed", thinks() == before and "stopping" not in now["seen"], f"{before} / {thinks()}")
    github("next")
    host("fallocate -l $(($(df --output=avail -B1 / | tail -1) - 700000000)) /root/fills-the-disk; df -h / | tail -1")
    click(name)
    now = how_it_ends()
    host("rm /root/fills-the-disk")
    check("a full disk: the page says how much is needed", now["state"] == "failed" and "free space" in now["words"], json.dumps(now))
    check("and the run never noticed", thinks() == before and "stopping" not in now["seen"], f"{before} / {thinks()}")
    check("after all this the program is what it was, and nothing is left over", whole() == was and not left_over(), left_over())
    # ---- a run that does not end -----------------------------------------------------------------
    host("sed -i 's/^GENTLE_SECONDS = 900/GENTLE_SECONDS = 20/' /opt/persistence-harness/linux/again.py; persistence-harness restart")
    up()
    github("breaks-off")  # (the packages stay, so it is ready soon)
    look()
    host("pkill -STOP -u persistence -f 'harness[.]run'")
    status, said = click(name)
    now = how_it_ends()
    check("a run that does not end is not cut, and nothing is installed", now["state"] == "failed" and "has not ended yet" in now["words"] and thinks() == before and box_on(), json.dumps(now))
    host("pkill -CONT -u persistence -f 'harness[.]run'")
    check("it then ends by itself", until(lambda: not thinks(), 200), thinks())
    host("sed -i 's/^GENTLE_SECONDS = 20/GENTLE_SECONDS = 900/' /opt/persistence-harness/linux/again.py; persistence-harness restart")
    up()
    page.post("/api/power/stop", {"machine": True})
    off()
    check("the program is what it was", until(lambda: whole() == was and not left_over(), 30), left_over())
    steps("on-again-32")
    press_start()
    check("and can be started again", goes_on("on-again-32"), "")
    return 0


def undone() -> int:
    was = whole()
    for release, words, again in (("breaks-off", "made-up fault", "back-33"), ("no-page", "did not show its page", "back-34")):
        github(release)
        look()
        steps(again)
        form = host("runuser -u persistence -- /usr/bin/python3 -c \"import sqlite3; print(sqlite3.connect('/var/lib/persistence-harness/data/storage/registry/run-selection.db')"
                    ".execute('PRAGMA user_version').fetchone())\"")  # fmt: skip
        settings = host("cat /var/lib/persistence-harness/data/settings.json")
        began = time.monotonic()
        status, said = click("Made-up run")
        check(f"{release}: the click is taken", status == 200, json.dumps(said))
        now = how_it_ends()
        check(f"{release}: the version from before is back, and the page says why", now["state"] == "failed" and words in now["words"] and own()["version"] == number(0),
              f"{time.monotonic() - began:.0f} s {json.dumps(now)}")
        check(f"{release}: its files, services and packages are the ones from before", until(lambda: not left_over(), 60) and whole() == was, left_over())
        same = host("runuser -u persistence -- /usr/bin/python3 -c \"import sqlite3; print(sqlite3.connect('/var/lib/persistence-harness/data/storage/registry/run-selection.db')"
                    ".execute('PRAGMA user_version').fetchone())\"")  # fmt: skip
        check(f"{release}: the databases and settings too", form == same and settings == host("cat /var/lib/persistence-harness/data/settings.json"), f"{form} {same} {settings}")
        got = goes_on(again)
        check(f"{release}: the run goes on by itself, with its files", got and "written-by-the-old-one" in got["last"], got["last"] if got else progress() + host(LOG))
        check(f"{release}: the page of the run opens again", its_page(), page.plain("/api/app/now"))
        page.post(UPDATE, {"act": "later"})
    return 0


def middle() -> int:
    kept(was=whole())
    github("waits")
    look()
    steps("after-the-cut-35")
    check("(the click is taken)", (said := click("Made-up run"))[0] == 200, said)
    check("the new version has the old one's place", until(lambda: Path("/root/in-the-middle").exists(), 900), host(LOG))
    check("(the number of the new one)", own()["version"] == number(1), own())
    return 0


def after_cut() -> int:
    check("after a power cut in the middle the page is there", up(300), host(LOG))
    check("with the version from before, whole", own()["version"] == number(0) and whole() == kept()["was"] and not left_over(), f"{own()['version']} {left_over()}")
    now = notice()
    check("the page says what happened", now and now["state"] == "failed" and "went off" in now["words"], json.dumps(now))
    got = goes_on("after-the-cut-35")
    check("the run goes on by itself, with its files", got and "written-by-the-old-one" in got["last"], got["last"] if got else progress() + host(LOG))
    check("and its page opens", its_page(), page.plain("/api/app/now"))
    page.post(UPDATE, {"act": "later"})
    return 0


def laptop() -> devices.Device:
    """Another computer of the owner's, let in with a code, by a made-up Tailscale (devices.py)."""
    devices.STATE.mkdir()
    host(f"chown persistence:persistence {devices.STATE}")
    devices.PROGRAM.write_text(devices.FAKE)
    devices.PROGRAM.chmod(0o755)
    code = re.search(r"\b([0-9A-Z]{4})-([0-9A-Z]{4})\b", host("persistence-harness connect"), re.I)
    one = devices.Device()
    one.ask("GET", "/")
    one.ask("POST", "/api/pair", {"code": code[1] + code[2], "name": "Laptop"})
    one.load()
    return one


def good() -> int:
    machine = laptop()
    github("next")
    look()
    status, said = machine.ask("GET", "/api/app/now")
    check("the owner's other computer sees the notice", status == 200 and json.loads(said)["update"]["version"] == number(1), said[:300])
    stranger = devices.Device()
    check("one that was not let in cannot ask for the update", stranger.ask("POST", UPDATE, {"act": "now", "run": "Made-up run"})[0] in (403, 404))
    host("persistence-harness continue off")
    steps("on-the-new-one-36")
    began, taken = time.monotonic(), host("df --output=used -B1M / | tail -1")
    status, said = machine.ask("POST", UPDATE, {"act": "now", "run": "Made-up run"})
    check("a click there starts it", status == 200, said[:300])
    seen, gone, now = [], 0.0, {}
    while time.monotonic() - began < 1500:
        status, said = machine.ask("GET", "/api/app/now", seconds=20)
        try:
            now = json.loads(said).get("update") or {} if status == 200 else {}
        except ValueError:
            now = {}
        if status != 200 and not gone:
            gone = time.monotonic()
        state = now.get("state") or (f"no page ({status})" if status != 200 else "nothing")
        if not seen or seen[-1] != state:
            seen.append(state)
        if state in ("done", "failed"):
            break
        time.sleep(1)
    check("it is installed, and the page on that computer says so by itself", now.get("state") == "done" and now["version"] == number(1),
          f"{time.monotonic() - began:.0f} s, without a page for {time.monotonic() - gone if gone else 0:.0f} s, {seen} {json.dumps(now)}")
    if now.get("state") != "done":
        print(host(LOG))
    got = goes_on("on-the-new-one-36")
    check("the run goes on by itself on the new version, with its files, although it is told to wait after restarts", got and "written-by-the-old-one" in got["last"], got["last"] if got else progress())
    check("the page shows the new number", number(1) in page.get("/api/app")[1]["version"], page.get("/api/app")[1]["version"])
    check("its new Python package is there", "1.17.0" in host("/opt/persistence-harness-python/bin/python -c 'import six; print(six.__version__)'"))
    check("all of it belongs to root", not host("find /opt/persistence-harness /opt/persistence-harness-python ! -user root -o -perm /022 ! -type l | head -3"), host("ls -la /opt"))
    until(lambda: not left_over(), 60)
    check("nothing is left over that takes space", not left_over(), f"{left_over()} before {taken} MB, now {host('df --output=used -B1M / | tail -1')} MB")
    status, _ = machine.load()
    check("that computer is still let in", status == 200 and machine.token, status)
    machine.ask("POST", UPDATE, {"act": "later"})
    # ---- the old way beside it -------------------------------------------------------------------
    page.post("/api/power/stop", {"machine": True})
    off()
    was = whole()
    said = host(f"cd {CLONE} && ./install.sh 2>&1")
    check("the installer of a folder that is behind takes nothing away", "git pull" in said and whole() == was and own()["version"] == number(1), said[-300:])
    check("and the page is there", up(), "")
    # ---- one more, with a stopped run ------------------------------------------------------------
    github("after")
    check("the next one is offered", (n := look()["update"]) and n["version"] == number(2) and n["run"] == "", json.dumps(n))
    log_before = len(log())
    click("")
    now = how_it_ends()
    check("it is installed over the one that came from the page", now["state"] == "done" and own()["version"] == number(2), json.dumps(now))
    time.sleep(20)
    check("a run that was stopped stays stopped", not box_on() and not thinks() and len(log()) == log_before, thinks())
    print(host("persistence-harness status"))
    print(host(LOG))
    return 0


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    {"old": old, "by-hand": by_hand, "refused": refused, "undone": undone, "middle": middle, "after-cut": after_cut, "good": good}[sys.argv[1]]()
    takes()
    if bad:
        print(host(LOG))
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
