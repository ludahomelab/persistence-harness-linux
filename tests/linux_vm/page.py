"""The page, used as a browser uses it: for the tests, on the machine that is tested, as root."""

import http.client
import json
import os
import re
import sys

sys.path.insert(0, "/opt/persistence-harness")


class Page:
    """As the harness's own account: nobody else is answered. So the whole test runs in a child.
    `facts`: address and key of another version's program, as that keeps them (other_side.py)."""

    def __init__(self, facts=None):
        if facts is None:
            from linux import cli

            facts = cli._facts()
        self.port, self.key = int(facts["address"].rpartition(":")[2]), facts["key"]
        self.origin = facts["address"]
        self.cookie = self.token = self.run = self.begun = self.side = ""

    def ask(self, method, path, body=None, headers=None, seconds=120):
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=seconds)
        try:
            line.request(method, path, body, headers or {})
            answer = line.getresponse()
            return answer.status, dict(answer.getheaders()), answer.read()
        finally:
            line.close()

    def enter(self):
        _, _, said = self.ask("POST", "/host/ticket", b"{}", {"X-Host-Key": self.key})
        ticket = json.loads(said)["ticket"]
        _, headers, _ = self.ask("GET", f"/host/enter?ticket={ticket}")
        self.cookie = headers["Set-Cookie"].split(";")[0]
        return self.load()

    def load(self):
        status, _, text = self.ask("GET", "/", None, {"Cookie": self.cookie, "Sec-Fetch-Site": "same-origin"})
        found = dict(re.findall(rb'<meta name="window-([a-z]+)" content="([^"]*)">', text))
        self.token, self.run, self.begun = (found.get(name, b"").decode() for name in (b"token", b"run", b"start"))
        return status, text

    def of(self, side):
        """From now on for this one of a pair, by its number in the list of runs: as each half of the page does it."""
        _, headers, _ = self.ask("GET", f"/api/life?run={side}", None, {"Cookie": self.cookie, "Sec-Fetch-Site": "same-origin"})
        self.side, self.run = side, headers.get("X-Window-Run", "")

    def _named(self, path):
        return path + ("&" if "?" in path else "?") + (f"run={self.side}&for_run={self.run}" if self.side else f"run={self.run}")

    def get(self, path):
        # (from 1.3.0 on a read says which run it is for only where that is asked, as the page itself does it)
        if path.partition("?")[0] in ("/api/diagnostics", "/api/health", "/api/life"):
            return self.plain(path + (f"{'&' if '?' in path else '?'}run={self.side}" if self.side else ""))
        status, _, said = self.ask("GET", self._named(path), None, {"Cookie": self.cookie, "Sec-Fetch-Site": "same-origin"})
        return status, json.loads(said or b"null")

    def plain(self, path):
        """For what the application answers, whichever run is shown."""
        status, _, said = self.ask("GET", path, None, {"Cookie": self.cookie, "Sec-Fetch-Site": "same-origin"})
        return status, json.loads(said or b"null")

    def save(self, path, file):
        """What the page would download, into a file."""
        path += ("&" if "?" in path else "?") + f"run={self.run}"
        status, _, said = self.ask("GET", path, None, {"Cookie": self.cookie, "Sec-Fetch-Site": "same-origin"})
        with open(file, "wb") as out:
            out.write(said)
        return status, len(said)

    def post(self, path, body=None, seconds=300):
        headers = {"Cookie": self.cookie, "Origin": self.origin, "Sec-Fetch-Site": "same-origin", "X-Window-Token": self.token,
                   "Content-Type": "application/json"}  # fmt: skip
        status, _, said = self.ask("POST", path, json.dumps({**(body or {}), "for_run": self.run, **({"run": self.side} if self.side else {})}), headers, seconds)
        return status, json.loads(said or b"null")


def main():
    from linux import cli

    cli._as_the_harness()
    page = Page()
    print("page", page.enter()[0])
    words = sys.argv[1:]
    if words:
        method, path, *more = words
        print(*(page.get(path) if method == "GET" else page.post(path, json.loads(more[0]) if more else {})))


if __name__ == "__main__" and os.geteuid() == 0:
    main()
