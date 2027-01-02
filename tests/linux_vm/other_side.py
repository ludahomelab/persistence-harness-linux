"""The other owner's side of a connection between two AIs, for the tests in the VM: it is not in the VM, and the test
there asks it over HTTP to do what the other owner or the other AI would do.

    python3 other_side.py code [--port 8098] [--tree <folder of a version>]     the connection's own program parts, without a run
    python3 other_side.py program --home <folder> --tree <folder of the program>     a whole program with a run and a
                                                                                     made-up model, as on Windows

POST /invite {relay, key} | /accept {invitation} | /approve | /pause {on} | /end | /say {text} | /take
GET  /state   how the connection stands and all that was written. Everything is made up."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
QUICK = {"per_hour": 60, "per_day": 500}


def until(what, seconds: float, pause: float = 1.0):
    end, last = time.monotonic() + seconds, None
    while time.monotonic() < end:
        last = what()
        if last:
            return last
        time.sleep(pause)
    return last


class Code:
    """harness/peer_link.py as the page and a run use it. The model is this test."""

    def __init__(self, tree: Path):
        sys.path.insert(0, str(tree))
        from harness import peer_link, peer_store

        self.link, self.store = peer_link, peer_store
        folder = Path(tempfile.mkdtemp(prefix="other-side-"))
        peer_store.protect = peer_store.unprotect = lambda raw: raw  # (its place for keys is not what is tested)
        self.links, self.run = peer_link.Links(folder / "peer"), folder / "run"
        self.said = 0
        threading.Thread(target=self.carry, daemon=True).start()

    def carry(self) -> None:
        while True:
            for row in self.links.of_run(self.run, None):
                courier = self.link.Courier(self.links, row["id"])
                try:
                    courier.work(3.0)
                except Exception:
                    time.sleep(2)
                finally:
                    courier.close()
            time.sleep(0.5)

    @property
    def row(self):
        rows = self.links.of_run(self.run, None)
        return rows[0] if rows else None

    def invite(self, said):
        return {"invitation": self.links.invite(self.run, None, said["relay"], said["key"], "Linux")}

    def accept(self, said):
        self.links.accept(self.run, None, said["invitation"], "Linux")
        return self.state()

    def approve(self, _said):
        self.links.approve(self.row["id"], self.row["code"])
        return self.state()

    def pause(self, said):
        self.links.pause(self.row["id"], said["on"])
        return self.state()

    def end(self, _said):
        self.links.end(self.row["id"])
        return self.state()

    def say(self, said):
        self.said += 1
        self.links.set(self.row["id"], QUICK | {"gap": 30.0, "name": "Linux"})
        self.links.send(self.row["id"], f"{time.time_ns():032x}", said["text"])
        return self.state()

    def take(self, _said):
        """As a run would give it to its model: the next text, when one may be given now."""
        row, at = self.links.next_in(self.row["id"])
        if row is not None:
            self.links.took(self.row["id"], [row["mid"]])
        return {"text": row and row["text"], "at": at}

    def state(self, _said=None):
        row = self.row
        if row is None:
            return {"state": "none", "talk": []}
        talk = [{"out": m["way"] == "out", "text": m["text"], "state": m["state"]} for m in self.links.conversation(row["id"], 0, 200)]
        return {name: row[name] for name in ("state", "code", "problem", "paused_here", "paused_there", "ended_how")} | {"talk": talk}


class Program:
    """A whole program of another version, from its own folder and with its own Python, used through its page. Its run has
    no computer of its own, and its model is made up. On Windows this is the Windows version as it is."""

    def __init__(self, home: Path, tree: Path):
        sys.path[:0] = [str(tree), str(HERE)]
        import model_server
        from page import Page

        self.Page, self.home, self.tree = Page, home, tree
        self.server = model_server.serve(8097)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.mind = self.server.mind
        self.host = subprocess.Popen([sys.executable, "-B", "-m", "app.host", "--data", str(home)], cwd=tree)
        self.page = until(self.enter, 90) or self.fail("the page did not open")
        page = self.page
        page.post("/api/models/server", {"url": "http://127.0.0.1:8097/v1", "key": "", "model": "", "context": None})
        done = until(lambda: (now := page.get("/api/models/list")[1]["server"])["state"] in ("done", "failed") and now, 150)
        print("model:", json.dumps(done)[:300], flush=True)
        status, said = page.post("/api/runs/save", {"settings": {"name": "The other run", "own_computer": False}})
        if status != 200:
            self.fail(f"no run: {said}")
        print("run:", status, page.post("/api/runs/start", {"id": said["run"]["id"], "revision": said["revision"], "stop": None})[0])
        until(lambda: self.mind.log, 240) or self.fail("the run did not begin")
        page.enter()
        print("The run is at work.", flush=True)

    def fail(self, why: str):
        for file in [*self.home.rglob("harness-log.txt"), *self.home.rglob("ALERT.txt"), *self.home.glob("host/*.log")]:
            print(f"---- {file}\n{file.read_text('utf-8', 'replace')[-3000:]}")
        raise SystemExit(why)

    def enter(self):
        try:
            page = self.Page(json.loads((self.home / "host" / "host.json").read_text("utf-8")))
            return page if page.enter()[0] == 200 else None
        except (OSError, ValueError, KeyError):
            return None

    def post(self, path, body):
        self.page.enter()
        status, said = self.page.post(path, body)
        if status != 200:
            raise ValueError(said.get("error") or status)
        return said

    @property
    def now(self):
        self.page.enter()
        return self.page.get("/api/peer")[1]["connection"]

    def decide(self, *steps):
        """The made-up model does these next. A message from the owner ends its pause."""
        with self.mind.lock:
            self.mind.steps, self.mind.at, self.mind.log = [*steps, {"tool": "pause", "input": {"minutes": 30}}], 0, []
        self.post("/api/send", {"text": "Go on, please."})

    def invite(self, said):
        return {"invitation": self.post("/api/peer/invite", {**said, "name": "Linux"})["connection"]["invitation"]}

    def accept(self, said):
        self.post("/api/peer/accept", {"invitation": said["invitation"], "name": "Linux"})
        return self.state()

    def approve(self, _said):
        self.post("/api/peer/approve", {"id": self.now["id"], "code": self.now["code"]})
        return self.state()

    def pause(self, said):
        self.post("/api/peer/pause", {"id": self.now["id"], "on": said["on"]})
        return self.state()

    def end(self, _said):
        self.post("/api/peer/end", {"id": self.now["id"]})
        return self.state()

    def say(self, said):
        now = self.now
        self.post("/api/peer/set", {"id": now["id"], "name": "Linux", **QUICK, "gap_minutes": 0.5})
        if not now["offered"]:  # (the model learns of a connection with its next start)
            self.again()
        self.decide({"tool": "link_send", "input": {"text": said["text"]}})
        told = until(lambda: next((row["last"] for row in list(self.mind.log) if "[sent;" in row["last"] or "[not sent" in row["last"]), None), 120)
        return self.state() | {"told": told}

    def again(self):
        """Stop and Start on its page."""
        self.post("/api/power/stop", {"machine": True})
        until(lambda: self.page.post("/api/power/stop-progress")[1].get("done"), 90)
        with self.mind.lock:
            self.mind.steps, self.mind.at, self.mind.log = [{"tool": "pause", "input": {"minutes": 30}}], 0, []
        until(lambda: self.page.enter() and self.page.post("/api/power/start")[0] == 200, 60, 3)
        until(lambda: self.now["offered"], 120) or self.fail("the run does not know of the connection")

    def take(self, _said):
        """Its model is told that a text has come, reads it, and this is what it is shown."""
        waits = any(not m["out"] and m["state"] == "held" for m in self.state()["talk"])
        self.decide({"tool": "link_read", "input": {}})
        told = until(lambda: next((row["last"] for row in list(self.mind.log) if "text from the other AI" in row["last"] or "[no text" in row["last"]), None), 120)
        return {"text": told, "waited": waits}

    def state(self, _said=None):
        self.page.enter()
        said = self.page.get("/api/peer")[1]
        now = said["connection"] or (said["past"][0] if said["past"] else None)
        if now is None:
            return {"state": "none", "talk": []}
        talk = self.page.get(f"/api/peer/talk?id={now['id']}")[1]["messages"]
        names = ("state", "code", "problem", "paused_here", "paused_there", "ended_how", "offered")
        return {name: now[name] for name in names} | {"talk": [{k: m[k] for k in ("out", "text", "state")} for m in talk]}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        """Quiet."""

    def answer(self, method: str) -> None:
        size = int(self.headers.get("Content-Length", 0) or 0)
        given = json.loads(self.rfile.read(size) or b"{}")
        try:
            with self.server.lock:
                status, said = 200, getattr(self.server.side, self.path.strip("/"))(given)
        except Exception as error:
            traceback.print_exc()
            status, said = 500, {"error": f"{type(error).__name__}: {error}"}
        data = json.dumps(said).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        self.answer("GET")

    def do_POST(self) -> None:
        self.answer("POST")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("code", "program"))
    parser.add_argument("--port", type=int, default=8098)
    parser.add_argument("--home", type=Path)
    parser.add_argument("--tree", type=Path)
    given = parser.parse_args()
    server = ThreadingHTTPServer(("0.0.0.0", given.port), Handler)
    server.side, server.lock = Code(given.tree or ROOT) if given.kind == "code" else Program(given.home, given.tree), threading.RLock()
    print(f"The other side listens on {given.port}, process {os.getpid()}.", flush=True)
    server.serve_forever()


def ask(base: str, what: str, body=None, seconds: float = 300) -> dict:
    data = None if what == "state" else json.dumps(body or {}).encode()
    with urllib.request.urlopen(urllib.request.Request(f"{base}/{what}", data), timeout=seconds) as answer:
        return json.loads(answer.read())


if __name__ == "__main__":
    main()
