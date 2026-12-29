"""The web filter with a website that has several addresses, of which one does not answer. All data here is made up."""

import asyncio
import sys
import tempfile
import unittest
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

LINUX = sys.platform == "linux"
if LINUX:
    sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "vm"))
    import egress_proxy

DEAD, GOOD, OTHER = "93.184.216.34", "93.184.216.35", "93.184.216.36"


@unittest.skipUnless(LINUX, "for Linux")
class SeveralAddresses(unittest.TestCase):
    def setUp(self):
        self.log, self.told, self.dialled, self.taken, self.full = [], [], [], [], ()
        self.dead, self.cached = {DEAD}, [DEAD, GOOD, OTHER]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        uplink = SimpleNamespace(own=set(), public=set(), local=None, check_way_out=lambda: None, check_known=lambda: None)
        keeps = SimpleNamespace(folder=Path(folder.name), mark={}, write_carried=None, full=lambda: "",
                                note=lambda entry: self.log.append(dict(entry)), write=lambda entry: self.log.append(dict(entry)))
        limiter = SimpleNamespace(clock=lambda: 0.0, check=self.check, take=lambda ip, port: self.taken.append(ip))
        self.proxy = egress_proxy.Proxy(egress_proxy.Rule([], uplink), uplink, keeps, limiter,
                                        switch=SimpleNamespace(on=True, sending=None, check=lambda: None))
        self.proxy.refusals = SimpleNamespace(refused=lambda _entry, _category: None)
        self.proxy.ids = count(8)
        self.proxy.resolver = SimpleNamespace(addresses=self.addresses)
        self.proxy.dial = self.dial
        here = mock.patch.object(egress_proxy, "source_for", lambda _ip: None)
        here.start()
        self.addCleanup(here.stop)

    def check(self, ip, _port):
        if ip in self.full:
            raise RuntimeError("full")

    async def addresses(self, _host, _count):
        return self.cached

    async def dial(self, ip, _port):
        self.dialled.append(ip)
        if ip in self.dead:
            raise TimeoutError
        return "reader", "writer"

    def ask(self):
        record = {"event": "open", "id": 7, "kind": "http", "method": "CONNECT", "host": "www.example.org", "port": 443}
        writer = SimpleNamespace(write=self.told.append, drain=lambda: asyncio.sleep(0))
        return asyncio.run(self.proxy.open(record, writer)), record

    def test_the_next_one_is_tried_and_stands_in_the_log_as_its_own(self):
        got, record = self.ask()
        self.assertEqual((got, self.dialled, self.taken, self.told), (("reader", "writer"), [DEAD, GOOD], [DEAD, GOOD], []))
        self.assertEqual([(row["event"], row["id"], row.get("ip")) for row in self.log],
                         [("open", 7, DEAD), ("failed", 7, DEAD), ("open", 8, GOOD), ("connected", 8, None)])
        self.assertIn("TimeoutError", self.log[1]["reason"])
        self.assertEqual((record["id"], record["ip"]), (8, GOOD))
        self.ask()
        self.assertEqual(self.dialled[2:], [GOOD])  # (the one that answered comes first from now on)

    def test_when_none_answers_it_ends_after_a_few(self):
        self.cached.append("93.184.216.37")
        self.dead = set(self.cached)
        got, _ = self.ask()
        self.assertIsNone(got)
        self.assertEqual(self.dialled, [DEAD, GOOD, OTHER])
        self.assertEqual([b" 502 " in answer for answer in self.told], [True])
        self.assertEqual([row["event"] for row in self.log], ["open", "failed"] * 3)

    def test_the_next_one_is_not_tried_where_it_may_not_be(self):
        self.full = (GOOD,)
        got, _ = self.ask()
        self.assertEqual((got, self.dialled), (None, [DEAD]))
        self.assertEqual([row["event"] for row in self.log], ["open", "failed"])

    def test_one_address_that_may_not_be_reached_shuts_the_name_as_before(self):
        self.cached[2] = "192.168.1.20"
        got, _ = self.ask()
        self.assertEqual((got, self.dialled), (None, []))
        self.assertIn(b" 403 ", self.told[0])


if __name__ == "__main__":
    unittest.main()
