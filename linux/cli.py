"""The owner's command in the VM's console: sudo persistence-harness <what>.

Everything that a page can do is done on the page. This is for what has no page yet (letting the
first device in), and for when the page is not reachable. It runs as root for the services, and as
the harness's own account for all else. Standard library only, so that it also works when the
harness does not."""

import argparse
import http.client
import json
import os
import pwd
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths, releases  # noqa: E402
from linux.words import of_the_log  # noqa: E402

PYTHON = paths.VENV / "bin" / "python"
HOST = paths.DATA / "host" / "host.json"
SETTINGS = paths.DATA / "settings.json"
SETUP = "https://tailscale.com/docs/install/debian"
MACHINES = "https://login.tailscale.com/admin/machines"
NAMES = "https://login.tailscale.com/admin/dns"
PROGRAM = Path("/usr/bin/tailscale")
TAILSCALE = {
    "not_installed": f"Tailscale is not installed in this VM yet. Tailscale's own steps for Debian: {SETUP}",
    "signed_out": "This VM is not signed in to Tailscale yet. Type in its text console:  sudo persistence-harness connect",
    "off": "Tailscale is switched off. Type in the VM's text console:  sudo persistence-harness connect",
    "starting": "Tailscale is still starting. Try again in a moment.",
    "needs_approval": "Tailscale waits until this VM is approved on its website, on the page Machines.",
    "too_old": "This Tailscale is too old. Type:  sudo apt update && sudo apt install tailscale",
    "no_name": "The VM has no name in Tailscale. Switch on MagicDNS on Tailscale's website, on its page DNS.",
}
REFUSED = "Tailscale did not let the harness set up its address. Type this once, then try again:"
CONSENT = "Tailscale needs your agreement once. Open this page on any computer and agree there:"


class Trouble(Exception):
    """The words are for the owner."""


def say(words: str = "") -> None:
    print(words, flush=True)


def who():
    return pwd.getpwnam(paths.HARNESS)


def _as_the_harness() -> None:
    account = who()
    os.setgroups([account.pw_gid])
    os.setresgid(account.pw_gid, account.pw_gid, account.pw_gid)
    os.setresuid(account.pw_uid, account.pw_uid, account.pw_uid)
    os.environ.update(HOME=account.pw_dir, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    os.umask(0o077)


def harness(*words: str) -> int:
    """One of the harness's own programs, as its account."""
    with subprocess.Popen([str(PYTHON), "-B", "-m", *words], cwd=paths.CODE, preexec_fn=_as_the_harness,
                          stdout=subprocess.PIPE, text=True, errors="replace") as program:  # fmt: skip
        for line in program.stdout:
            print(of_the_log(line), end="", flush=True)
    return program.returncode


def systemctl(*words: str) -> str:
    done = subprocess.run(["systemctl", *words], capture_output=True, text=True, check=False)
    return done.stdout.strip() or done.stderr.strip()


# ---- the page's program --------------------------------------------------------------------------


def _facts() -> dict:
    try:
        return json.loads(HOST.read_text("utf-8"))
    except (OSError, ValueError):
        raise Trouble("The page's program is not running. Type:  sudo persistence-harness restart") from None


def page(method: str, path: str, body: dict | None = None, seconds: float = 90):
    """A request with the owner's key. The program answers only its own account, so it is asked by a
    process of that account."""
    facts = _facts()
    reader, writer = os.pipe()
    child = os.fork()
    if child == 0:
        code = 1
        try:
            os.close(reader)
            _as_the_harness()
            line = http.client.HTTPConnection("127.0.0.1", int(facts["address"].rpartition(":")[2]), timeout=seconds)
            data = None if body is None else json.dumps(body)
            line.request(method, path, body=data, headers={"X-Host-Key": facts["key"], "Content-Type": "application/json"})
            with os.fdopen(writer, "wb") as out:
                out.write(line.getresponse().read())
            code = 0
        finally:
            os._exit(code)
    os.close(writer)
    with os.fdopen(reader, "rb") as given:
        text = given.read()
    if os.waitstatus_to_exitcode(os.waitpid(child, 0)[1]):
        raise Trouble("The page's program does not answer. Type:  sudo persistence-harness restart")
    return json.loads(text)


def owner(path: str, method: str = "GET", body: dict | None = None) -> dict:
    said = page("POST", "/host/owner", {"path": path, "method": method, "body": body or {}})
    if "said" not in said or said["status"] >= 400:
        raise Trouble(str(said.get("said", said).get("error", "That did not work.")))
    return said["said"]


# ---- what can be asked ---------------------------------------------------------------------------


def _version() -> str:
    try:
        windows = json.loads((paths.CODE / "app" / "product.json").read_text("utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        windows = "not known"
    return releases.shown(windows)


def status(_given) -> int:
    say(f"Version: {_version()}")
    if paths.UPDATE_JOURNAL.exists():
        say("An update is at work at this moment.")
    units = ((paths.ROOT_UNIT, "The helper with root rights"), (paths.APP_UNIT, "The page and the runs"))
    for unit, name in units:
        say(f"{name}: {systemctl('is-active', unit)}")
    say(f"The AI's computer: {'on' if systemctl('is-active', paths.BOX_UNIT) == 'active' else 'off'}")
    if systemctl("is-active", paths.SECOND.box_unit) == "active":
        say("The second AI's computer: on")
    now = page("GET", "/host/state")
    say(f"The run: {now.get('run') or 'none is open'} ({now.get('line') or 'idle'})")
    remote = owner("/api/remote")
    say(f"The address for your other computers: {remote['address'] if remote['state'] == 'on' else 'not switched on'}")
    return 0


def _switched_on() -> str:
    """The address, once it is switched on in Tailscale. Trouble says what is in the way."""
    now, shown = owner("/api/remote"), ""
    if now["state"] == "ready":
        if not now["address"]:
            raise Trouble("Tailscale gives no free address on this VM.")
        say(f"Switching on {now['address']} ...")
        now = owner("/api/remote/on", "POST", {"address": now["address"]})
    until = time.monotonic() + 660
    while now["state"] == "busy" and time.monotonic() < until:
        if now["link"] and now["link"] != shown:
            shown = now["link"]
            say(f"{CONSENT}\n    {shown}\nThis goes on by itself afterwards.")
        time.sleep(1.5)
        now = owner("/api/remote")
    problem = now.get("problem") or {}
    if problem.get("kind") == "refused":
        raise Trouble(f"{REFUSED}\n    sudo tailscale set --operator={paths.HARNESS}")
    if problem.get("kind") == "consent":
        raise Trouble(f"{CONSENT}\n    {problem.get('link', '')}\nThen type the same command again.")
    if now["state"] != "on":
        raise Trouble(TAILSCALE.get(now["state"], f"Tailscale: {now['state']} {problem.get('kind', '')}".strip()))
    if problem:
        raise Trouble(f"Remote access is on, but not in order: {problem.get('kind')}.")
    return now["address"]


def _own_login() -> str:
    """The Tailscale account of this VM, or "" when it cannot be told."""
    try:
        done = subprocess.run([str(PROGRAM), "status", "--json"], capture_output=True, text=True, timeout=20, check=False)
        said = json.loads(done.stdout)
        return str(said["User"][str(said["Self"]["UserID"])]["LoginName"]).lower()
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return ""


def _who_may_ask() -> None:
    """Said before a code is shown: a device of any other account is turned away and never sees where to type it."""
    also = owner("/api/remote").get("also")
    say()
    say("A device can only use the code if it is signed in to Tailscale with one of these accounts:")
    say(f"    {_own_login() or 'the account of this VM'}   (this VM's own)")
    if also:
        say(f"    {also}   (let in by you; this VM must be shared with it)")
        return
    say("Is your device signed in with another account? Then do this first:")
    say(f"    1. Share this VM with that account: {MACHINES}, the three dots beside the VM, Share.")
    say("    2. Type here:  sudo persistence-harness account name@example.com")
    say("    3. Type here once more:  sudo persistence-harness connect")


def _sign_in() -> None:
    """The VM's own way into Tailscale, and what is clicked on its website once. Only with somebody at this console."""
    if not PROGRAM.exists() or not sys.stdin.isatty() or owner("/api/remote")["state"] not in ("signed_out", "off"):
        return
    say("This VM signs in to Tailscale now, with an account of its own.")
    say("Open the address below on your computer, best in a private window, and sign in with the VM's account.")
    if subprocess.run([str(PROGRAM), "up", f"--operator={paths.HARNESS}"], check=False).returncode:
        raise Trouble("Tailscale did not sign in. Its words are above. To try it again, type the same command.")
    until = time.monotonic() + 30
    while owner("/api/remote")["state"] in ("signed_out", "off", "starting") and time.monotonic() < until:
        time.sleep(1.5)
    also = owner("/api/remote").get("also")
    say()
    say("Once, on Tailscale's website, in that same window:")
    say(f"    1. {NAMES} : MagicDNS and HTTPS Certificates are on.")
    say(f"    2. {MACHINES} : the three dots beside this VM, Disable key expiry.")
    if also:
        say("    3. The same three dots, Share, and copy the link. Open it in your usual window, where you are signed in")
        say(f"       as {also}, and accept it.")
    try:
        input("Press Enter when that is done. ")
    except EOFError:
        pass
    say()


def connect(given) -> int:
    """The address for the other computers, and a code that lets the next one in."""
    _sign_in()
    if PROGRAM.exists():  # (it may change its own address there, and nothing else of the VM)
        subprocess.run([str(PROGRAM), "set", f"--operator={paths.HARNESS}"], capture_output=True, check=False)
    address = _switched_on()
    _who_may_ask()
    offer = owner("/api/devices/add", "POST")["offer"]
    code = offer["code"]
    say()
    say(f"On your other computer, open:   {address}")
    say(f"Type this code there:           {code[:4]}-{code[4:]}")
    say(f"It works once, for {offer['seconds'] // 60} minutes. Whoever gives it has full control of the harness.")
    if given.wait:
        until = time.monotonic() + offer["seconds"]
        while time.monotonic() < until:
            time.sleep(2)
            if name := owner("/api/devices")["added"]:
                say(f'"{name}" was let in.')
                return 0
        say("Nobody gave the code. It has ended.")
        return 1
    return 0


def account(given) -> int:
    """One more Tailscale account whose devices may ask to connect: changed only here."""
    if given.none or given.name:
        owner("/api/remote/account", "POST", {"login": given.name or ""})
    also = owner("/api/remote").get("also")
    if not also:
        say("Only devices of this VM's own Tailscale account may ask to connect.")
        return 0
    say(f"Devices of {also} may ask to connect, too.")
    if given.name:
        say(f"They reach this VM once it is shared with that account: {MACHINES}, the three dots beside the VM, Share.")
        say("Then type this, for a code:  sudo persistence-harness connect")
    return 0


def _chosen() -> Path:
    """The run whose page is open."""
    done = subprocess.run([str(PYTHON), "-B", "-m", "linux.chosen"], cwd=paths.CODE, capture_output=True,
                          text=True, preexec_fn=_as_the_harness, check=False)  # fmt: skip
    if done.returncode or not done.stdout.strip():
        raise Trouble(done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "No run is open. Make one on the page.")
    return Path(done.stdout.strip())


def start(_given) -> int:
    life = _chosen()
    # (apart from this console, and under the same service as one that the page starts)
    log = paths.DATA / "host" / "console-start.log"
    subprocess.check_call([
        "systemd-run", "--quiet", "--collect", "--slice=persistence.slice", f"--uid={paths.HARNESS}",
        f"--gid={paths.HARNESS}", f"--working-directory={paths.CODE}", "--property=UMask=0077",
        "--property=KillMode=process", f"--property=StandardOutput=truncate:{log}", "--property=StandardError=inherit",
        "--setenv=PYTHONUTF8=1", "--setenv=PERSISTENCE_HARNESS_IN_VM=1", "--setenv=PYTHONDONTWRITEBYTECODE=1", str(PYTHON), "-B", "-m", "linux.start",
        "--life", str(life),
    ])  # fmt: skip
    say("The run is starting. The page shows how it goes on.")
    return 0


def stop(_given) -> int:
    say("Asking the run to stop, and its computer to shut down ...")
    if not page("POST", "/host/stop-run", {}).get("accepted"):
        raise Trouble("Not every run could be asked. Type:  sudo persistence-harness emergency-stop")
    until = time.monotonic() + 260
    while time.monotonic() < until:
        if not page("GET", "/host/state").get("working"):
            say("Nothing works any more.")
            return 0
        time.sleep(3)
    raise Trouble("It has not ended yet. Look at the page, or type:  sudo persistence-harness emergency-stop")


def emergency(_given) -> int:
    code = harness("harness.power", "emergency") if PYTHON.exists() else 1
    if code == 0:
        return 0
    say("The first way did not prove that everything is stopped. Now the second way:")
    # (as the harness's account: that is enough for all of it, and root writes nothing into its folders)
    return subprocess.call(["/usr/bin/python3", "-I", str(paths.CODE / "linux" / "emergency.py")], preexec_fn=_as_the_harness)


def go_on(given) -> int:
    """Whether a run goes on by itself after the VM was started again."""
    try:
        said = json.loads(SETTINGS.read_text("utf-8"))
    except (OSError, ValueError):
        said = {}
    said["continue_after_restart"] = given.to == "on"
    text = json.dumps(said, indent=1)
    subprocess.run([sys.executable, "-I", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text(sys.stdin.read())",
                    str(SETTINGS)], input=text, text=True, preexec_fn=_as_the_harness, check=True)  # fmt: skip
    say("A run that was working goes on by itself after the VM was started again." if given.to == "on"
        else "After a new start of the VM, a run waits for you to start it.")  # fmt: skip
    return 0


def autostart(given) -> int:
    systemctl("enable" if given.to == "on" else "disable", paths.APP_UNIT)
    say(f"The page starts with the VM: {systemctl('is-enabled', paths.APP_UNIT)}")
    return 0


def restart(_given) -> int:
    say(systemctl("restart", paths.ROOT_UNIT) if systemctl("is-active", paths.ROOT_UNIT) != "active" else "")
    if why := systemctl("restart", paths.APP_UNIT):
        raise Trouble(why)
    say("The page's program was started anew. A run that works was not touched.")
    return 0


def _computers() -> list[str]:
    return [unit for one in paths.COMPUTERS for unit in (one.machine_unit, one.box_unit, one.screen_unit)]


def logs(_given) -> int:
    units = [word for unit in (paths.APP_UNIT, paths.ROOT_UNIT, *_computers(), paths.UPDATE_UNIT, paths.RECOVER_UNIT)
             for word in ("-u", unit)]  # fmt: skip
    return subprocess.call(["journalctl", "--no-pager", "-n", "80", *units])


def uninstall(given) -> int:
    """Everything that the installer put into the VM. Your runs stay, unless you say otherwise."""
    if not given.yes:
        what = "Everything of the harness in this VM is deleted, ALSO YOUR RUNS." if given.with_my_runs else (
            f"The program is deleted. Your runs, keys and settings stay in {paths.HOME}.")
        say(f"{what} To do it, type the same line again with --yes at its end.")
        return 1
    emergency(given)
    for unit in (paths.UPDATE_SOCKET_UNIT, paths.UPDATE_UNIT, paths.RECOVER_UNIT, paths.APP_UNIT, *_computers(), paths.ROOT_UNIT):  # fmt: skip
        systemctl("disable", "--now", unit)
        (Path("/etc/systemd/system") / unit).unlink(missing_ok=True)
    systemctl("daemon-reload")
    grub = Path("/etc/default/grub.d/persistence-harness.cfg")
    for file in (grub, Path("/etc/modules-load.d/persistence-harness.conf"),
                 Path("/etc/modprobe.d/persistence-harness.conf"), Path("/etc/sysctl.d/60-persistence-harness.conf")):  # fmt: skip
        file.unlink(missing_ok=True)
    subprocess.run(["update-grub"], capture_output=True, check=False)
    for folder in (paths.SETTINGS, paths.VENV, paths.UPDATE, *((paths.HOME,) if given.with_my_runs else ())):
        shutil.rmtree(folder, ignore_errors=True)
    say("Done. Debian's own packages stay." + ("" if given.with_my_runs else f" Your runs are in {paths.HOME}."))
    Path("/usr/local/bin/persistence-harness").unlink(missing_ok=True)
    shutil.rmtree(paths.CODE, ignore_errors=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="persistence-harness", description="Persistence Harness in this VM.")
    asks = parser.add_subparsers(dest="ask", required=True, metavar="what")
    told = (
        ("status", status, "how everything stands"),
        ("connect", connect, "the page's address, and a code for one more device"),
        ("account", account, "one more Tailscale account whose devices may ask to connect"),
        ("start", start, "start the run that is open"),
        ("stop", stop, "stop the run gently, and shut its computer down"),
        ("emergency-stop", emergency, "stop everything at once"),
        ("continue", go_on, "on or off: go on by itself after the VM was started again"),
        ("autostart", autostart, "on or off: the page's program starts with the VM"),
        ("restart", restart, "start the page's program anew; a run goes on"),
        ("logs", logs, "the last lines that the services wrote"),
        ("uninstall", uninstall, "take the program out of this VM"),
    )
    for name, act, about in told:
        one = asks.add_parser(name, help=about, description=about)
        one.set_defaults(act=act)
        if name in ("continue", "autostart"):
            one.add_argument("to", choices=("on", "off"))
        if name == "uninstall":
            one.add_argument("--with-my-runs", action="store_true", help="also delete every run")
            one.add_argument("--yes", action="store_true")
        if name == "account":
            one.add_argument("name", nargs="?", help="as Tailscale shows it, such as name@example.com")
            one.add_argument("--none", action="store_true", help="take it away again")
        if name == "connect":
            one.add_argument("--wait", action="store_true", help="wait until the device is in")
    given = parser.parse_args(argv)
    if os.geteuid() != 0:
        print(f"Type it with sudo:  sudo persistence-harness {given.ask}", file=sys.stderr)
        return 1
    try:
        return given.act(given)
    except Trouble as trouble:
        print(trouble, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
