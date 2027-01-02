"""The way in for the owner's other computers, tried with a made-up Tailscale: a program at /usr/bin/tailscale that answers as
Tailscale's does, and this test in the place of its service (root, on this machine, with the headers that Serve sets). The real
Tailscale needs an account, so it was never tried here.

    python3 devices.py      as root on the test machine, while a run is open"""

import http.client
import json
import re
import subprocess
import sys
import time
from pathlib import Path

STATE = Path("/var/lib/made-up-tailscale")
PROGRAM = Path("/usr/bin/tailscale")
HOST, LOGIN, PORT = "harness-test.made-up.ts.net", "owner@example.com", 47630
FAKE = '''#!/usr/bin/python3 -I
import json, re, sys
from pathlib import Path
kept, asked = Path("%s/serve.json"), sys.argv[1:]
me = {"DNSName": "%s.", "UserID": 1, "TailscaleIPs": ["100.64.0.1"]}
if asked[:1] == ["set"]:
    Path("%s/operator").write_text(asked[1])
elif asked[:1] == ["up"]:
    print("To authenticate, visit:\\n\\n\\thttps://login.tailscale.com/a/made-up", file=sys.stderr)
    Path("%s/signed-out").unlink()
elif asked[:1] == ["status"]:
    out = Path("%s/signed-out").exists()
    said = {"Version": "1.99.0", "BackendState": "NeedsLogin" if out else "Running", "Self": {"DNSName": ""} if out else me}
    if "--peers=false" not in asked:
        said |= {"User": {"1": {"LoginName": "%s"}}, "Peer": {"k": {"DNSName": "laptop.made-up.ts.net.", "UserID": 1, "TailscaleIPs": ["100.64.0.2"]}}}
    print(json.dumps(said))
elif asked == ["serve", "status", "--json"]:
    print(kept.read_text() if kept.exists() else "{}")
elif asked[:2] == ["serve", "--bg"]:
    port = re.fullmatch("--https=([0-9]+)", asked[2])[1]
    kept.write_text(json.dumps({"TCP": {port: {"HTTPS": True}}, "Web": {"%s:" + port: {"Handlers": {"/": {"Proxy": asked[3]}}}}}))
elif asked[:1] == ["serve"] and asked[-1] == "off":
    kept.write_text("{}")
else:
    sys.exit("not known here")
''' % (STATE, HOST, STATE, STATE, STATE, LOGIN, HOST)  # fmt: skip
bad = []


def check(name: str, good, said: object = "") -> None:
    words = str(said).strip().replace("\n", " | ")[:500]
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + words if words else ''}", flush=True)
    if not good:
        bad.append(name)


def host(command: str) -> str:
    done = subprocess.run(command, shell=True, capture_output=True, text=True)
    return (done.stdout + done.stderr).strip()


class Device:
    """A laptop's browser, as it comes out of Tailscale Serve."""

    def __init__(self, address="100.64.0.2", login=LOGIN):
        self.cookies, self.token, self.run = {}, "", ""
        self.about = {"Host": HOST, "Tailscale-User-Login": login, "X-Forwarded-For": address, "X-Forwarded-Proto": "https",
                      "User-Agent": "Mozilla/5.0 (Macintosh) Safari/605"}  # fmt: skip

    def ask(self, method, path, body=None, seconds=120, **more):
        headers = {**self.about, "Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items()), "Sec-Fetch-Site": "same-origin"}
        if method == "POST":
            headers |= {"Origin": f"https://{HOST}", "Content-Type": "application/json", "X-Window-Token": self.token}
            body = json.dumps({**(body or {}), **({"for_run": self.run} if self.run else {})})
        line = http.client.HTTPConnection("127.0.0.1", PORT, timeout=seconds)
        try:
            line.request(method, path, body, headers | more)
            answer = line.getresponse()
            for cookie in answer.headers.get_all("Set-Cookie", []):
                name, _, value = cookie.split(";")[0].partition("=")
                self.cookies[name] = value
            return answer.status, answer.read()
        except (http.client.HTTPException, ConnectionError) as error:
            return 0, type(error).__name__.encode()
        finally:
            line.close()

    def load(self):
        status, text = self.ask("GET", "/")
        found = dict(re.findall(rb'<meta name="window-([a-z]+)" content="([^"]*)">', text))
        self.token, self.run = (found.get(name, b"").decode() for name in (b"token", b"run"))
        return status, text


def main() -> int:
    if PROGRAM.exists():
        raise SystemExit("There is a real Tailscale here. This test is not for such a machine.")
    STATE.mkdir()
    subprocess.run(["chown", "persistence:persistence", STATE], check=True)
    PROGRAM.write_text(FAKE)
    PROGRAM.chmod(0o755)
    # as the installer for Proxmox leaves it: the devices' account is named, and nobody has signed the VM in yet
    (STATE / "signed-out").touch()
    said = host("persistence-harness account early@example.com && persistence-harness connect")
    check("without somebody at a console, 'connect' only says what to type", "harness connect" in said and "made-up" not in said and "early@example.com" in said, said)
    said = host("(sleep 12; echo) | script -qec 'persistence-harness connect' /dev/null")
    check("at the console, 'connect' signs the VM in, says what to click, and then shows the address and a code",
          0 < said.find("login.tailscale.com/a/made-up") < said.find("Disable key expiry") < said.find("as early@example.com") < said.find("Type this code there"), said[-1800:])
    host("persistence-harness account --none")
    said = host("persistence-harness connect")
    code = re.search(r"\b([0-9A-Z]{4})-([0-9A-Z]{4})\b", said, re.I)
    check("'connect' shows the address and a code", f"https://{HOST}" in said and code, said)
    check("'connect' says before the code which account may use it, and how another one is let in",
          LOGIN in said and "account name@example.com" in said and code and said.index("account name@example.com") < code.start(), said)
    check("'connect' let the harness set up its own address", "persistence" in (STATE / "operator").read_text())
    check("the way in listens only inside the VM", host("ss -Hltn | grep 47630").split()[3:4] == [f"127.0.0.1:{PORT}"], host("ss -Hltn | grep 47630"))

    laptop = Device()
    status, text = laptop.ask("GET", "/")
    check("a device that was not let in sees only the page for a code", status == 200 and b"window-token" not in text, status)
    check("it cannot ask for anything", laptop.ask("GET", "/api/poll")[0] == 403, laptop.ask("GET", "/api/poll"))
    check("a wrong code is refused", laptop.ask("POST", "/api/pair", {"code": "00000000", "name": "Laptop"})[0] == 400)
    status, text = laptop.ask("POST", "/api/pair", {"code": code[1] + code[2], "name": "Laptop"})
    check("the code lets it in", status == 200 and json.loads(text)["added"], text[:200])
    second = Device()
    check("the code works once", second.ask("POST", "/api/pair", {"code": code[1] + code[2], "name": "Two"})[0] == 400)
    status, text = laptop.load()
    check("it sees the whole page", status == 200 and laptop.token and laptop.run, status)
    run = f"?run={laptop.run}"
    for path in ("/api/poll", "/api/training", "/api/training/lessons", "/api/peer", "/api/runs", "/api/screen"):
        status, text = laptop.ask("GET", path + (run if path != "/api/runs" else ""))
        check(f"from the laptop: {path}", status == 200, f"{status} {text[:80]}")
    status, text = laptop.ask("POST", "/api/peer/invite", {"relay": "http://relay.example.com:8787", "key": "made-up", "name": ""})
    check("from the laptop: another AI can be invited (this address is refused in words)", status == 409 and b"https" in text, f"{status} {text[:200]}")
    given = {"first": None, "last": None, "every_model": False, "messages": False}
    status, text = laptop.ask("POST", "/api/training/make", given)
    check("from the laptop: training data is counted", status == 200, f"{status} {text[:200]}")
    until, now = time.monotonic() + 60, {}
    while time.monotonic() < until and (now.get("made") or {}).get("state") != "ready":
        now = json.loads(laptop.ask("GET", "/api/training" + run)[1])
        time.sleep(1)
    number = (now.get("made") or {}).get("number")
    status, text = laptop.ask("GET", f"/api/training/download{run}&number={number}")
    check("from the laptop: training data is downloaded", status == 200 and text[:2] == b"PK", f"{status} {len(text)} bytes {json.dumps(now)[:200]}")

    status, text = Device(login="stranger@example.com").ask("GET", "/", **{"Sec-Fetch-Site": "none", "Sec-Fetch-Mode": "navigate"})
    check("another Tailscale account is not let in, and is told what to type in the VM",
          status == 403 and b"sudo persistence-harness account" in text and b"name@example.com" in text and b"sudo persistence-harness connect" in text, text[-900:])
    check("what comes from the internet (Funnel) is not let in", laptop.ask("GET", "/", **{"Tailscale-Funnel-Request": "?1"})[0] == 403)
    check("another website is not let in", laptop.ask("POST", "/api/power/stop", {}, Origin="https://evil.example")[0] == 403)
    other = host(f"runuser -u nobody -- curl -sS -m 5 -H 'Host: {HOST}' -H 'Tailscale-User-Login: {LOGIN}' -H 'X-Forwarded-For: 100.64.0.2' "
                 f"-o /dev/null -w 'got %{{http_code}}' http://127.0.0.1:{PORT}/")  # fmt: skip
    check("no other account of this VM can pass itself off as Tailscale", "got 000" in other, other)
    print(host("persistence-harness status"))
    said = host("persistence-harness account other@example.com")
    check("'account' names one more account, and says what comes next", "other@example.com" in said and "Share" in said and "harness connect" in said, said)
    guest = Device("100.99.0.7", "other@example.com")
    check("a device of that account sees the page for a code", guest.ask("GET", "/")[0] == 200)
    check("it still sees nothing else without a code", guest.ask("GET", "/api/poll")[0] == 403)
    said = host("persistence-harness connect")
    code = re.search(r"\b([0-9A-Z]{4})-([0-9A-Z]{4})\b", said, re.I)
    check("'connect' names both accounts now", LOGIN in said and "other@example.com" in said and "name@example.com" not in said and code, said)
    status, text = guest.ask("POST", "/api/pair", {"code": code[1] + code[2], "name": "Other"})
    check("a code lets it in", status == 200 and json.loads(text)["added"] and guest.load()[0] == 200 and guest.token, text[:200])
    status, text = guest.ask("POST", "/api/remote/account", {"login": "third@example.com"})
    check("and only the VM's console can let one more account in, not such a device", status == 403, f"{status} {text[:200]}")
    host("persistence-harness account --none")
    check("and no more after it was taken away", Device(login="other@example.com").ask("GET", "/")[0] == 403)
    check("not even the one that was in", guest.ask("GET", "/api/poll")[0] == 403, guest.ask("GET", "/api/poll"))
    PROGRAM.unlink()
    return 0


if __name__ == "__main__":
    main()
    print(f"\n{len(bad)} failed" + "".join(f"\n  {name}" for name in bad))
    sys.exit(bool(bad))
