"""The connection between this VM's AI and an AI in another harness (harness/peer_link.py), through the real page, the real
relay and a run with the AI's box. The relay and the other side are outside the VM (other_side.py, the runner's containers).

    link.py old            before: the version from before the connection existed makes a run with a file and a checkpoint
    link.py updated        after the installer of this version ran over it: nothing of the run is lost
    link.py home           a relay on the home network: keys, both ways, walls, pause, stop, restart, checkpoint, emergency
    link.py after-start    after the VM was shut down and started: still connected, and what came meanwhile is there once
    link.py before-back | after-back     around a snapshot of the whole VM that is put back
    link.py https          a relay with a name and https, and that the AI's box is kept away from one on the internet
    link.py meet           only the shortest way through: used with the Windows version on the other side

HOME_RELAY, NAME_RELAY, KEY, NAME_KEY and OTHER say where they are. Every line is something that was tried here."""

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path[:0] = ["/opt/persistence-harness", str(Path(__file__).resolve().parent)]
import stage2  # noqa: E402
from linux import cli, paths  # noqa: E402
from other_side import ask  # noqa: E402
from stage2 import answers, check, host, log, model, off, page, press_start, progress, until  # noqa: E402

HOME_RELAY, NAME_RELAY = os.environ.get("HOME_RELAY", ""), os.environ.get("NAME_RELAY", "")
KEY, NAME_KEY = os.environ.get("KEY", ""), os.environ.get("NAME_KEY", "")
OTHER = os.environ.get("OTHER", "http://10.0.2.2:8098")
stage2.MODEL = os.environ.get("MODEL", stage2.MODEL)
KEPT = Path("/root/link.json")
PEER = paths.DATA / "storage" / "peer"
LONG = {"tool": "pause", "input": {"minutes": 30}}
GAP = 31  # the least time between two texts is half a minute


def other(what: str, **body):
    return ask(OTHER, what, body)


def texts(way: str) -> list[tuple[str, str]]:
    """As the page of this VM shows them: the text and how it stands."""
    now = peer()
    status, said = page.get(f"/api/peer/talk?id={now['id']}")
    return [(m["text"], m["state"]) for m in said["messages"] if m["out"] == (way == "out")]


def peer() -> dict:
    said = page.get("/api/peer")[1]
    return said["connection"] or (said["past"] or [{}])[0]


def do(what: str, **body) -> tuple:
    if what in ("approve", "pause", "end", "set"):
        body["id"] = peer()["id"]
    return page.post(f"/api/peer/{what}", body)


def decide(*steps, wake: bool = True) -> None:
    model("/test/steps", [*steps, LONG])
    if wake:
        page.post("/api/send", {"text": "Go on, please."})  # (ends its pause)


def shell(command: str, word: str, seconds: float = 240) -> str:
    decide({"tool": "shell", "input": {"command": command}})
    got = until(lambda: answers(word), seconds)
    return got["last"] if got else ""


def say(text: str) -> str:
    """The AI in this VM writes to the other one. What its tool told it."""
    decide({"tool": "link_send", "input": {"text": text}})
    got = until(lambda: answers("[sent;") or answers("[not sent"), 90)
    return got["last"] if got else ""


def arrives(text: str, there: bool = True, seconds: float = 90) -> bool:
    """Exactly once on the other side, and this side knows it. Or the reverse way."""
    def look():
        rows = [m for m in other("state")["talk"] if m["text"] == text] if there else [t for t, _ in texts("in") if t == text]
        known = dict(texts("out")).get(text) == "got" if there else any(m["text"] == text and m["state"] == "got" for m in other("state")["talk"])
        return len(rows) == 1 and known

    return bool(until(look, seconds, 1))


def came(seconds: float = 120, after: int = 0):
    """The model is told that a text of the other AI is there. `after`: not in so many requests before."""
    return until(lambda: next((row for row in log()[after:] if re.search(r"other AI: \d+ texts? not read", row["last"])), None), seconds)


def read_until(text: str, most: int = 8) -> list[str]:
    """The AI reads one text after the other until this one was shown, or none is left. All that it was shown."""
    shown = []
    for _ in range(most):
        decide({"tool": "link_read", "input": {}})
        got = until(lambda: answers("[text from the other AI") or answers("[no text from the other AI waits"), 90)
        shown.append(got["last"] if got else "")
        if not got or f"> {text}" in got["last"] or "[no text" in got["last"]:
            break
    return shown


def start_with(*steps) -> bool:
    model("/test/steps", [*steps, LONG])
    status, _ = press_start()
    if not until(log, 15, 1):  # (it goes on with the long pause that it was in)
        page.post("/api/send", {"text": "Go on, please."})
    return status == 200 and bool(until(log, 240))


def stop() -> None:
    page.post("/api/power/stop", {"machine": True})
    check("(stopped)", off())


def checkpoint(name: str):
    before = page.plain("/api/checkpoints")[1]
    page.post("/api/checkpoints", {"run_id": before.get("run_id"), "name": name})
    time.sleep(1)
    now = until(lambda: n if not (n := page.plain("/api/checkpoints")[1]).get("work") else None, 240) or {}
    return next((row for row in now.get("checkpoints", []) if row["name"] == name), None), now


def load(name: str) -> bool:
    now = until(lambda: n if (n := page.plain("/api/checkpoints")[1]).get("load_available") else None, 60) or {}
    row = next((row for row in now.get("checkpoints", []) if row["name"] == name), None)
    if row is None:
        return check(f"the checkpoint {name} is there", False, json.dumps(now)[:900])
    said = page.post("/api/checkpoints/load", {"run_id": now["run_id"], "checkpoint_id": row["checkpoint_id"], "name": name, "confirm": True})
    time.sleep(1)
    done = until(lambda: n if not (n := page.plain("/api/checkpoints")[1]).get("work") else None, 300) or {}
    return check(f"the checkpoint “{name}” is loaded", (done.get("result") or {}).get("ok"), json.dumps([said, done.get("result")])[:700])


def items() -> int:
    """How much the run's archive holds."""
    files = list(paths.DATA.glob("storage/prepared/*/data/life.db"))
    return sum(int(host(f"runuser -u persistence -- /usr/bin/python3 -c \"import sqlite3; print(sqlite3.connect('file:{f}?mode=ro', uri=True).execute('SELECT COUNT(*) FROM items').fetchone()[0])\"") or 0) for f in files)


# ---- an update of a VM that was set up before -------------------------------------------------------


def old() -> None:
    until(lambda: page.get("/api/app")[0] == 200, 60)
    check("(this is the version from before the connection existed)", not (paths.CODE / "harness" / "peer.py").exists())
    model("/test/steps", [{"tool": "shell", "input": {"command": "echo kept-from-before > /home/user/kept.txt; echo old-$((40+2))"}},
                          {"tool": "notes_add", "input": {"text": "A note from before the update."}}, LONG])
    page.post("/api/models/server", {"url": f"{stage2.MODEL}/v1", "key": "", "model": "", "context": None})
    until(lambda: page.get("/api/models/list")[1]["server"]["state"] in ("done", "failed"), 150)
    _, said = page.post("/api/runs/save", {"settings": {"name": "Made-up run", "own_computer": True}})
    stage2.begin({**said["run"], "revision": said["revision"]})
    check("the older version makes a run and works in it", until(lambda: answers("old-42"), 240) and until(lambda: len(log()) > 2, 60), "" if log() else progress())
    row, now = checkpoint("before the update")
    check("it saves a checkpoint", row, json.dumps(now.get("result")))
    code = subprocess.run("cd /root/source && ./install.sh </dev/null", shell=True, capture_output=True, text=True)
    check("the newer installer refuses while a run is at work, and changes nothing",
          code.returncode and "Stop it on its page first" in code.stderr and page.get("/api/app")[0] == 200, code.stderr[-300:])  # fmt: skip
    stop()
    KEPT.write_text(json.dumps({"runs": [run["id"] for run in page.plain("/api/runs")[1]["runs"]], "items": items(),
                                "checkpoints": [row["checkpoint_id"] for row in now["checkpoints"]]}))  # fmt: skip


def updated() -> None:
    was = json.loads(KEPT.read_text())
    until(lambda: page.get("/api/app")[0] == 200, 60)
    check("the runs are all there after the update", [run["id"] for run in page.plain("/api/runs")[1]["runs"]] == was["runs"], was["runs"])
    check("nothing of the archive is gone", items() >= was["items"] > 0, f"{was['items']} before, {items()} now")
    check("the checkpoints are there", {row["checkpoint_id"] for row in page.plain("/api/checkpoints")[1]["checkpoints"]} >= set(was["checkpoints"]))
    status, said = page.get("/api/peer")
    check("the page “Other AI” is there, with its encryption library, and nothing is connected", status == 200 and said["missing"] == "" and said["connection"] is None, json.dumps(said)[:300])
    check("no store of connections was made by looking", not (PEER / "peer.db").exists())
    start_with({"tool": "shell", "input": {"command": "cat /home/user/kept.txt; echo new-$((40+3))"}})
    got = until(lambda: answers("new-43"), 240)
    check("the run goes on in its same computer, with its file", got and "kept-from-before" in got["last"], got["last"] if got else progress())
    check("a run that is not connected has none of the tools", log() and not {"link_send", "link_read"} & set(log()[-1]["tools"]))
    stop()
    if load("before the update"):
        start_with({"tool": "shell", "input": {"command": "cat /home/user/kept.txt; echo loaded-$((40+4))"}})
        got = until(lambda: answers("loaded-44"), 240)
        check("and a checkpoint made by the older version can be loaded", got and "kept-from-before" in got["last"], got["last"] if got else progress())


# ---- a relay on the home network --------------------------------------------------------------------


def connect(relay: str, key: str, invites: bool) -> str:
    """Both owners' yes. `invites`: this VM's owner is the one who invites. The invitation, when the other one did."""
    invitation = ""
    if invites:
        status, said = do("invite", relay=relay, key="wrong-key-wrong-key", name="Two")
        check("a wrong access key is refused in words", status == 409 and "access key" in said["error"], said)
        if relay.startswith("http://"):  # (the name is looked at first, so it was taken when the words are about the port)
            no_port = relay.rpartition(":")[0]
            status, said = do("invite", relay=no_port, key=key, name="Linux harness 2")
            check("a forgotten port is named, and a name with harness in it is taken",
                  status == 409 and "has no port" in said["error"] and f"{no_port}:8787" in said["error"], said)
        status, said = do("invite", relay=relay, key=key, name="Two")
        if not check("an invitation is made through the relay", status == 200, json.dumps(said)[:300]):
            return ""
        other("accept", invitation=said["connection"]["invitation"])
        now = until(lambda: n if (n := peer())["state"] == "asked" else None, 60) or {}
        check("both sides show the same code", now.get("code") and now["code"] == other("state")["code"], now.get("code"))
        check("nothing is open before this owner's yes", other("state")["state"] == "joining", other("state")["state"])
        do("approve", code=now.get("code", ""))
    else:
        invitation = other("invite", relay=relay, key=key)["invitation"]
        status, said = do("accept", invitation=invitation, name="Two")
        check("an invitation of the other owner is taken", status == 200 and said["connection"]["state"] == "joining", json.dumps(said)[:300])
        until(lambda: other("state")["state"] == "asked", 60)
        check("both sides show the same code", peer()["code"] and peer()["code"] == other("state")["code"], peer()["code"])
        status, said = do("accept", invitation=invitation, name="Three")
        check("a run that is on its way to a connection takes no second one", status == 409, said.get("error"))
        other("approve")
    both = until(lambda: peer()["state"] == "open" == other("state")["state"], 60)
    check("the connection is open on both sides", both, f"{peer().get('state')}, {other('state')['state']}")
    do("set", per_hour=60, per_day=500, gap_minutes=0.5, name="Two")
    return invitation


def talk() -> None:
    """A text each way through a run."""
    if not peer()["offered"]:
        if stage2.box_on():
            stop()
        start_with()
    until(lambda: peer()["offered"], 60)
    check("the AI has the two tools now", log() and {"link_send", "link_read"} <= set(log()[-1]["tools"]), log() and log()[-1]["tools"])
    mark = f"hello from the VM {time.time():.0f}"
    told = say(mark)
    check("the AI writes to the other one", "[sent;" in told, told)
    check("its text arrives there once, and the page says “Delivered”", arrives(mark), json.dumps([texts("out"), other("state")])[:600])
    decide()  # (it pauses for half an hour, until something comes)
    time.sleep(GAP)
    mark = f"hello to the VM {time.time():.0f}"
    before = len(log())
    said = other("say", text=mark)
    told = came(after=before)
    check("a text that arrives ends the AI's pause, and only its number is said", told and mark not in told["last"], (told or {}).get("last") or json.dumps([said, progress()])[:900])
    shown = read_until(mark)
    check("the AI reads it, marked as somebody else's words", f"> {mark}" in shown[-1], shown[-1])
    check("the other side knows that it arrived", arrives(mark, there=False), json.dumps(other("state"))[:500])
    none = "other AI: no text waiting for link_read"
    if host(f"grep -c '{none}' /opt/persistence-harness/harness/wake.py") not in ("", "0"):  # (from 1.3.0 on)
        decide()  # (the server's log begins again with it)
        told = until(lambda: next((row for row in log() if "[now]" in row["last"]), None), 120)
        check("while no text waits, the time line says so", told and none in told["last"], told and told["last"])


def walls(relay: str) -> None:
    bare = relay.split("//")[1]
    name, port = bare.rsplit(":", 1) if ":" in bare else (bare, "443")
    check("(the relay answers this VM itself)", host(f"curl -sS -k -m 10 -o /dev/null -w '%{{http_code}}' {relay}/health") == "200", host(f"curl -sS -k -m 10 {relay}/health 2>&1"))
    got = shell(f"for w in '' '--noproxy {name}' '--socks5-hostname 127.0.0.1:3128'; do curl -sSk -m 8 $w -o /dev/null -w \"relay %{{http_code}}\\n\" {relay}/health 2>&1; done; "
                f"curl -sSk -m 8 -p -x http://127.0.0.1:3128 -o /dev/null -w \"relay %{{http_code}}\\n\" {relay}/health 2>&1; "
                f"timeout 8 bash -c 'exec 3<>/dev/tcp/{name}/{port}' 2>&1 | tail -1; echo walls-$((50+1))", "walls-51")
    check("the AI's computer does not reach the relay in any of five ways", got and " 200" not in got and got.count("relay ") >= 4, got)


def home() -> None:
    connect(HOME_RELAY, KEY, invites=True)
    raw = b"".join(file.read_bytes() for file in PEER.glob("peer.db*"))
    check("the keys are kept so that only the harness's account can read them", host(f"stat -c '%U %a' {PEER} | sort -u") == "persistence 700", host(f"ls -la {PEER}"))
    check("the relay's access key does not stand there as it is", raw and KEY.encode() not in raw, len(raw))
    shown = json.dumps(page.get("/api/peer")[1])
    check("no answer of the page holds a key", KEY not in shown and '"keys"' not in shown and "token" not in shown)
    talk()
    walls(HOME_RELAY)
    check("nothing had to be told to the owner", not host("cat /var/lib/persistence-harness/data/storage/prepared/*/data/ALERT.txt 2>/dev/null"))

    # ---- pause and limits
    do("pause", on=True)
    check("a pause is known on the other side", until(lambda: other("state")["paused_there"], 60))
    told = say("while it is paused")
    check("the AI is told that it is paused", "is paused" in told, told)
    do("pause", on=False)
    until(lambda: not other("state")["paused_there"], 60)
    do("set", per_hour=1, per_day=500, gap_minutes=0.5, name="Two")
    told = say("one too many")
    check("the limit holds, and the AI is told from when it can send again", "the next can be sent at" in told, told)
    do("set", per_hour=60, per_day=500, gap_minutes=0.5, name="Two")

    # ---- the run is stopped, and the program behind the page starts again
    stop()
    other("say", text="while the run is stopped")
    check("while the run is stopped the page fetches a text", arrives("while the run is stopped", there=False), json.dumps(other("state"))[:400])
    print(host("persistence-harness restart"))
    until(lambda: page.get("/api/app")[0] == 200, 60)
    check("still connected after a restart of the program, with its keys", until(lambda: peer()["state"] == "open" and not peer()["problem"], 30), json.dumps(peer())[:300])
    start_with()
    came()
    shown = read_until("while the run is stopped")
    check("the AI gets it when the run starts", "> while the run is stopped" in shown[-1], shown[-1])

    # ---- a checkpoint
    row, now = checkpoint("connected")
    check("a checkpoint is saved while connected", row, json.dumps(now.get("result")))
    time.sleep(GAP)
    before = len(log())
    other("say", text="after the checkpoint")
    came(after=before)
    shown = read_until("after the checkpoint")
    check("a text after it is read", "> after the checkpoint" in shown[-1], shown)
    stop()
    if load("connected"):
        check("after loading it the connection still stands, with the whole conversation", peer()["state"] == "open" and "after the checkpoint" in dict(texts("in")), json.dumps(texts("in")))
        time.sleep(GAP)
        start_with()
        mark = "from the loaded checkpoint"
        told = say(mark)
        check("the AI writes on from the checkpoint, and it arrives once", "[sent;" in told and arrives(mark), told)
        before = len(log())
        other("say", text="to the loaded checkpoint")
        came(after=before)
        shown = read_until("(all of them)")
        check("a new text comes, and the one from after the checkpoint does not come twice",
              any("> to the loaded checkpoint" in s for s in shown) and "[no text" in shown[-1] and not any("> after the checkpoint" in s for s in shown), shown)  # fmt: skip

    # ---- the emergency stop
    page.post("/api/power/emergency")
    until(lambda: page.post("/api/power/emergency-progress")[1].get("done"), 60)
    other("say", text="during the emergency stop")
    time.sleep(45)
    there = {m["text"]: m["state"] for m in other("state")["talk"]}
    check("during an emergency stop nothing is fetched or sent", there["during the emergency stop"] == "sent" and "during the emergency stop" not in dict(texts("in")), there)
    start_with()
    check("after the next start it comes, once", arrives("during the emergency stop", there=False), json.dumps(texts("in")))

    training()


def training(theirs_was: str = "to the loaded checkpoint", own_was: str = "from the loaded checkpoint") -> None:
    for peers in (False, True):
        page.post("/api/training/make", {"first": None, "last": None, "every_model": True, "messages": False, "peer": peers})
        made = until(lambda: n if (n := page.get("/api/training")[1]["made"])["state"] in ("ready", "failed") else None, 90) or {}
        file = Path(f"/var/lib/persistence-harness/training-{peers}.zip")
        status = page.save(f"/api/training/download?number={made.get('number')}", str(file))
        if not check("training data is made and downloaded", zipfile.is_zipfile(file), f"{json.dumps(made)} {status} {file.read_bytes()[:300]}"):
            continue
        with zipfile.ZipFile(file) as held:
            whole = {name: held.read(name).decode() for name in held.namelist()}
        file.unlink()
        words = "".join(text for name, text in whole.items() if name.endswith(".jsonl"))
        theirs = theirs_was in words
        own = own_was in words
        check(f"training data {'with' if peers else 'without'} the other AI's texts", theirs == peers and own and ("Texts from another AI: left out" in whole["README.txt"]) == (not peers),
              f"theirs {theirs}, own {own}: " + " ".join(line.strip() for line in whole["README.txt"].splitlines() if "another AI" in line or "other AI" in line))  # fmt: skip


def after_start() -> None:
    until(lambda: page.get("/api/app")[0] == 200, 60)
    check("still connected after a new start of the VM", until(lambda: peer()["state"] == "open" and not peer()["problem"], 60), json.dumps(peer())[:300])
    check("what was sent while the VM was off comes once", arrives("while the VM was off", there=False, seconds=120), json.dumps([texts("in"), other("state")])[:600])
    check("the run, which was at work, has gone on by itself", until(stage2.box_on, 240))
    until(lambda: peer()["offered"], 60)
    time.sleep(20)
    stop()  # (so that it stays stopped in the snapshot that is made now)


def before_back() -> None:
    """After the snapshot: more is said, and then the snapshot is put back."""
    until(lambda: peer()["state"] == "open" and not peer()["problem"], 60)
    if not stage2.box_on():
        start_with()
    for k in range(2):
        told = say(f"gone from here {k}")
        check(f"(text {k} after the snapshot arrives)", arrives(f"gone from here {k}"), told)
        time.sleep(GAP)
    stop()


def after_back() -> None:
    until(lambda: page.get("/api/app")[0] == 200, 60)
    until(lambda: peer()["state"] == "open" and not peer()["problem"], 60)
    check("(this VM is the earlier one again)", "gone from here 0" not in dict(texts("out")), json.dumps(texts("out"))[-300:])
    if not stage2.box_on():
        start_with()
    for k in range(3):
        told = say(f"after the snapshot was put back {k}")
        check(f"text {k} after a snapshot of the whole VM was put back really arrives", arrives(f"after the snapshot was put back {k}"), told or json.dumps(other("state"))[-500:])
        time.sleep(GAP)
    other("say", text="to the VM that was put back")
    check("and one comes back", arrives("to the VM that was put back", there=False), json.dumps(texts("in"))[-300:])
    do("end")
    gone = until(lambda: other("state")["state"] == "ended" and other("state")["ended_how"] == "there", 90)
    check("Disconnect ends it on both sides", gone and peer()["state"] == "ended", other("state")["state"])
    keys = host(f"runuser -u persistence -- /usr/bin/python3 -c \"import sqlite3; print([r[0] for r in sqlite3.connect('{PEER}/peer.db').execute('SELECT keys IS NULL FROM connections')])\"")
    check("the keys of the connection are gone", until(lambda: "0" not in keys, 5), keys)


# ---- a relay with a name, over https ------------------------------------------------------------------


def https() -> None:
    until(lambda: page.get("/api/app")[0] == 200, 60)
    status, said = do("invite", relay=NAME_RELAY, key=NAME_KEY, name="Two")
    check("a certificate that nobody vouches for is not accepted, and nothing is sent", status == 409 and "certificate" in said["error"], said)
    bundle = host(f"{paths.VENV}/bin/python -c 'import certifi; print(certifi.where())'")
    host(f"cat /root/made-up-ca.crt >> {bundle}; systemctl restart ph-app")  # (as a real one is known already)
    until(lambda: page.get("/api/app")[0] == 200, 60)
    if stage2.box_on():
        stop()
    connect(NAME_RELAY, NAME_KEY, invites=False)
    talk()
    walls(NAME_RELAY)
    name, address = one_address()
    seen = f"for u in https://{name}/ https://deb.debian.org/; do curl -sS -m 20 --retry 3 --retry-all-errors -o /dev/null -w \"$u %{{http_code}}\\n\" $u 2>&1; done; echo seen-$((60+$N))"
    before = shell(seen.replace("$N", "1"), "seen-61")
    check(f"(the AI reaches two public websites; {name} is {address} for everybody)", f"{name}/ 200" in before and "deb.debian.org/ 200" in before, before)
    a_public_relay(f"https://{name}")
    during = shell(seen.replace("$N", "2"), "seen-62")
    check("once one of them is a relay of the harness, the AI's computer is kept away from it, and only from it",
          f"{name}/ 200" not in during and "deb.debian.org/ 200" in during, during)  # fmt: skip
    by_number = shell(f"curl -sSk -m 10 --resolve elsewhere.example:443:{address} --noproxy elsewhere.example https://elsewhere.example/ -o /dev/null -w 'got %{{http_code}}\\n' 2>&1; "
                      f"curl -sSk -m 10 https://{address}/ -o /dev/null -w 'got %{{http_code}}\\n' 2>&1; echo seen-$((60+3))", "seen-63")
    check("also not by its number", by_number and not any(f"got {n}" in by_number for n in "12345"), by_number)
    print(host(f"cat {paths.MACHINE}/logs/egress/refused-*.jsonl | grep -m2 relay"))
    a_public_relay(None)
    after = shell(seen.replace("$N", "4"), "seen-64")
    check("and it is open again when it is a relay no more", f"{name}/ 200" in after, after)


def one_address() -> tuple[str, str]:
    """A public website with one address, the same one for everybody who asks. (www.debian.org has several,
    and a name server gives now these and now those. So the address that the test asked for was at times not
    one that the filter had been told, and on Dec 29 a release was stopped by that.)"""
    names = ("lists.debian.org", "bugs.debian.org", "www.gnu.org", "www.sqlite.org", "sourceware.org", "www.samba.org", "lwn.net", "www.kernel.org", "www.python.org")
    for turn in range(4):  # (the name servers do not always answer a machine of GitHub's: on Jan 2 two of these had no address for them, and did answer)
        time.sleep(20 * turn)
        for name in names:
            found = host(f"cd {paths.CODE}/vm && python3 -c 'import egress_proxy as e; print(*sorted({{a for s in e.PUBLIC_DNS * 3 for a in e.dns_a(\"{name}\", s, None)[0]}}))' 2>/dev/null").split()
            answer = host(f"curl -sS -m 15 -o /dev/null -w '%{{http_code}}' https://{name}/ 2>&1")
            print(f"      {name}: {found} {answer}")
            if len(found) == 1 and answer.endswith("200"):
                return name, found[0]
    raise SystemExit("none of the public websites has one address and answers now")


def a_public_relay(url) -> None:
    """The store says that the harness has a relay there. (There is no made-up relay on the internet to try it with.)"""
    if (child := os.fork()) == 0:
        cli._as_the_harness()
        with sqlite3.connect(PEER / "peer.db") as db:
            db.execute("INSERT INTO relays VALUES(?, x'00')", (url,)) if url else db.execute("DELETE FROM relays WHERE key=x'00'")
        db.close()
        os._exit(0)
    os.waitpid(child, 0)


def meet() -> None:
    """With the real Windows version as the other side."""
    stage2.short()
    connect(HOME_RELAY, KEY, invites=True)
    talk()
    got = other("take")
    check("the AI on the other side is told of the VM's text and reads it", "> hello from the VM" in (got["text"] or ""), got)
    stop()
    time.sleep(GAP)
    other("say", text="while the VM's run is stopped")
    check("a text comes while the run is stopped", arrives("while the VM's run is stopped", there=False), json.dumps(other("state"))[:400])
    do("end")
    check("Disconnect here ends it there", until(lambda: other("state")["state"] == "ended", 90), other("state")["state"])
    invitation = connect(HOME_RELAY, KEY, invites=False)
    talk()
    other("pause", on=True)
    check("a pause of the other owner is known here", until(lambda: peer()["paused_there"], 60))
    other("pause", on=False)
    other("end")
    ended = until(lambda: peer()["state"] == "ended" and peer()["ended_how"] == "there", 90)
    check("Disconnect there ends it here", ended, json.dumps([peer(), other("state")]) + host("grep -h -i 'other ai\\|relay' /var/lib/persistence-harness/data/storage/prepared/*/data/harness-log.txt | tail -8"))
    status, said = do("accept", invitation=invitation, name="Two")
    check("the relay does not take a used invitation again", status == 409 and "not valid" in said["error"], said.get("error"))


if __name__ == "__main__":
    {"old": old, "updated": updated, "home": home, "after-start": after_start, "before-back": before_back, "after-back": after_back,
     "https": https, "meet": meet}[sys.argv[1]]()  # fmt: skip
    stage2.takes()
    print(f"\n{len(stage2.bad)} failed" + "".join(f"\n  {name}" for name in stage2.bad))
    sys.exit(bool(stage2.bad))
