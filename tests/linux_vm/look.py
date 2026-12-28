"""The page as a real browser shows it: Firefox without a window, driven through Marionette, as the harness's own account.

    python3 look.py [connected]      as root on the test machine (installs firefox-esr there), while a run is open"""

import base64
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path[:0] = ["/opt/persistence-harness", str(Path(__file__).resolve().parent)]
from linux import cli  # noqa: E402
from page import Page  # noqa: E402

OUT = Path("/root/stage1")
bad = []


def check(name: str, good, said: object = "") -> None:
    words = str(said).strip().replace("\n", " | ")[:600]
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + words if words else ''}", flush=True)
    if not good:
        bad.append(name)


class Firefox:
    def __init__(self, home: str):
        env = {"HOME": home, "PATH": "/usr/bin:/bin", "MOZ_HEADLESS_WIDTH": "1280", "MOZ_HEADLESS_HEIGHT": "900"}
        self.p = subprocess.Popen(["firefox-esr", "--headless", "--marionette", "--no-remote", "--profile", f"{home}/profile"],
                                  env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=cli._as_the_harness)  # fmt: skip
        for _ in range(120):
            try:
                self.s = socket.create_connection(("127.0.0.1", 2828), 60)
                break
            except OSError:
                time.sleep(0.5)
        self.n = 0
        self._read()
        self.ask("WebDriver:NewSession", {"capabilities": {"alwaysMatch": {"acceptInsecureCerts": True}}})

    def _read(self):
        size = b""
        while not size.endswith(b":"):
            size += self.s.recv(1)
        left, data = int(size[:-1]), b""
        while len(data) < left:
            data += self.s.recv(left - len(data))
        return json.loads(data)

    def ask(self, name, given=None):
        self.n += 1
        text = json.dumps([0, self.n, name, given or {}]).encode()
        self.s.sendall(str(len(text)).encode() + b":" + text)
        _, _, error, said = self._read()
        if error:
            raise RuntimeError(f"{error.get('error')}: {error.get('message')}")
        return said

    def run(self, script):
        return self.ask("WebDriver:ExecuteScript", {"script": script, "args": []})["value"]

    def picture(self, name):
        (OUT / f"{name}.png").write_bytes(base64.b64decode(self.ask("WebDriver:TakeScreenshot", {"full": False})["value"]))


def ticket() -> tuple[str, str]:
    reader, writer = os.pipe()
    if (child := os.fork()) == 0:
        cli._as_the_harness()
        page = Page()
        _, _, said = page.ask("POST", "/host/ticket", b"{}", {"X-Host-Key": page.key})
        os.write(writer, json.dumps([page.origin, json.loads(said)["ticket"]]).encode())
        os._exit(0)
    os.waitpid(child, 0)
    return json.loads(os.read(reader, 65536))


def main() -> None:
    OUT.mkdir(exist_ok=True)
    subprocess.run("DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends firefox-esr >/dev/null", shell=True, check=True)
    home = tempfile.mkdtemp(prefix="look-", dir="/var/tmp")
    Path(home, "profile").mkdir()
    subprocess.run(["chown", "-R", "persistence:persistence", home], check=True)
    fox = Firefox(home)
    try:
        origin, once = ticket()
        fox.ask("WebDriver:Navigate", {"url": f"{origin}/host/enter?ticket={once}"})
        time.sleep(8)
        text = fox.run("return document.body.innerText")
        fox.picture("page-live")
        check("the page opens whole in a real browser", "did not load completely" not in text and len(text) > 200, text[:300])
        fox.run("window.faults = []; window.addEventListener('error', (e) => window.faults.push(e.message)); window.addEventListener('unhandledrejection', (e) => window.faults.push(String(e.reason)))")
        for name, script, wanted in PLACES if len(sys.argv) < 2 else CONNECTED:
            fox.run(script)
            time.sleep(4)
            text = fox.run("return document.body.innerText + (document.getElementById('sidebar-help').getAttribute('aria-current') ? document.body.textContent : '')")
            fox.picture(f"page-{name}")
            wrong = [word for word in ("PowerShell", "Start with Windows", "beside the clock", "this PC", "the PC") if word in text]
            check(f"the page's {name}", wanted.lower() in text.lower() and not wrong, f"{wrong} {'' if wanted.lower() in text.lower() else text[-500:]}")
        check("no fault in the page's own program", not fox.run("return window.faults"), fox.run("return window.faults"))
    finally:
        fox.p.kill()


PLACES = (
    ("models", "openDrawer('models')", "Add by address"),
    ("server", "openDrawer('models'); showServerAdd()", "Test and add"),
    ("cloud", "openDrawer('models'); showCloudAdd()", "Provider"),
    ("settings", "openDrawer('program')", "Go on after a restart"),
    ("devices", "openDrawer('devices')", "Remote Access"),
    ("training", "openDrawer('training')", "Count"),
    ("other-ai", "openDrawer('peer')", "Make invitation"),
    ("help", "document.getElementById('sidebar-help').click()", "How do I start?"),
)

# look.py connected: while the run is connected to another AI
CONNECTED = (
    ("other-ai-connected", "openDrawer('peer')", "Conversation"),
    ("training-with-other-ai", "openDrawer('training')", "Include the other AI's texts"),
)

if __name__ == "__main__":
    main()
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
