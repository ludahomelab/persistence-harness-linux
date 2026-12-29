"""A made-up GitHub for the tests of an update: https on the machine that runs the VM, with a certificate that the test VM
is told to trust, and with releases made from this very commit. The VM believes that it is github.com.

    python3 github.py make <folder>     the certificate and the releases (no root needed)
    python3 github.py serve <folder>    https on 8443 (the workflow leads port 443 there), and http on 8097 for the test itself: POST /serve {"name", "fault"}

The releases have numbers after this commit's own. `next` and `after` are good ones. The others go wrong, each in its way."""

import hashlib
import http.server
import io
import json
import ssl
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from linux import releases  # noqa: E402

PORT = 8443
NOW = {"name": "none", "fault": ""}
BASE = "/ludahomelab/persistence-harness-linux/releases/"


def number(more: int) -> str:
    own = releases.here(ROOT).version
    head, _, last = own.rpartition("-")
    return f"{head}-{int(last) + more}"


def put(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"{old!r} is there {text.count(old)} times")
    return text.replace(old, new)


def breaks_off(files):
    """Its installer fails after the versions changed places."""
    files["linux/install.py"] = put(files["linux/install.py"], '        as_harness("linux.first")\n        begin_services(',
                                    '        raise InstallError("A made-up fault in the middle")\n        begin_services(')  # fmt: skip


def no_page(files):
    """It changes the form of a database, writes into the settings of the harness, and then its page never comes."""
    files["app/host.py"] = put(files["app/host.py"], "    try:\n        host = Host(private_folder(data), **options)\n", '''    import sqlite3
    db = sqlite3.connect(data / "storage" / REGISTRY)
    db.execute("PRAGMA user_version=99")
    db.execute("DROP TABLE choices")
    db.commit()
    db.close()
    (data / "settings.json").write_text("spoiled")
    return 9
    try:
        host = Host(private_folder(data), **options)
''')  # fmt: skip
    files["linux/transaction.py"] = put(files["linux/transaction.py"], "SHOWS_ITSELF_SECONDS = 240", "SHOWS_ITSELF_SECONDS = 40")


def at_the_end(files):
    """It opens the runs, writes into every database what it writes there, and only then is found to be no good."""
    files["linux/transaction.py"] = put(files["linux/transaction.py"], '            if said.get("healthy") is True:\n                return ""\n',
                                        '            if said.get("healthy") is True:\n                return "a made-up fault at the very end" if paths.UPDATE_JOURNAL.exists() else ""\n')  # fmt: skip


def waits(files):
    """It stands still in the middle, for a power cut."""
    files["linux/install.py"] = put(files["linux/install.py"], '        as_harness("linux.first")\n        begin_services(',
                                    '        Path("/root/in-the-middle").touch()\n        os.sync()\n        time.sleep(900)\n        begin_services(')  # fmt: skip


def good(files):
    """With one more Python package, so that all of them are loaded anew."""
    files["requirements.txt"] += "six==1.17.0\n"


RELEASES = {"next": (1, good), "after": (2, good), "breaks-off": (1, breaks_off), "no-page": (1, no_page), "at-the-end": (1, at_the_end), "waits": (1, waits), "same": (0, None), "older": (-1, None)}


def make(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    whole = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", "HEAD"], capture_output=True, check=True).stdout
    built = int(subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%ct"], capture_output=True, text=True, check=True).stdout)
    for name, (more, change) in RELEASES.items():
        commit, at = hashlib.sha1(name.encode()).hexdigest(), built + more * 60
        said = json.loads((ROOT / "linux" / "release.json").read_text()) | {"version": number(more), "notes": f"The made-up release {name}."}
        out_tar = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(whole)) as old, tarfile.open(fileobj=out_tar, mode="w:gz") as new:
            names = ("linux/install.py", "linux/transaction.py", "app/host.py", "requirements.txt")
            files = {path: old.extractfile(path).read().decode() for path in names}
            if change:
                change(files)
            files |= {"linux/release.json": json.dumps(said), "BUILD.txt": f"commit {commit}\ntime {at} (made up)\n"}
            for one in old:
                data = files[one.name].encode() if one.name in files else old.extractfile(one).read() if one.isfile() else b""
                one.size = len(data)
                new.addfile(one, io.BytesIO(data))
        data = out_tar.getvalue()
        (out / f"{name}.tar.gz").write_bytes(data)
        (out / f"{name}.json").write_text(json.dumps({"form": 1, "version": said["version"], "commit": commit, "built": at, "size": len(data),
                                                      "sha256": hashlib.sha256(data).hexdigest(), "notes": said["notes"]}))  # fmt: skip
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=github.com", "-addext", "subjectAltName=DNS:github.com",
                    "-keyout", out / "key.pem", "-out", out / "github.crt"], check=True, capture_output=True)  # fmt: skip


class GitHub(http.server.BaseHTTPRequestHandler):
    folder = Path()

    def do_GET(self):
        name, fault = NOW["name"], NOW["fault"]
        print(time.strftime("%H:%M:%S"), self.path, NOW, flush=True)
        if name == "none" or not self.path.startswith(BASE):
            return self.send_error(404)
        said = json.loads((self.folder / f"{name}.json").read_text())
        rest = self.path.removeprefix(BASE)
        if rest == "latest/download/update.json":  # (as GitHub does it: by way of another address)
            self.send_response(302)
            self.send_header("Location", f"https://github.com{BASE}download/linux-{said['version']}/update.json")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if rest == f"download/linux-{said['version']}/update.json":
            data = json.dumps(said).encode()
        elif rest == f"download/linux-{said['version']}/{releases.PROGRAM}":
            data = (self.folder / f"{name}.tar.gz").read_bytes()
            if fault == "damaged":
                data = data[:5000] + bytes(1) + data[5001:]
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if fault == "lost" and len(data) > 100000:
            self.wfile.write(data[: len(data) // 2])
            self.wfile.flush()
            self.connection.close()
            return None
        return self.wfile.write(data)


class Asked(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        NOW.update({"name": "none", "fault": ""} | json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(NOW).encode())


def serve(folder: Path) -> None:
    GitHub.folder = folder
    secure = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    secure.load_cert_chain(folder / "github.crt", folder / "key.pem")
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), GitHub)
    server.socket = secure.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    http.server.ThreadingHTTPServer(("0.0.0.0", 8097), Asked).serve_forever()


if __name__ == "__main__":
    {"make": make, "serve": serve}[sys.argv[1]](Path(sys.argv[2]))
