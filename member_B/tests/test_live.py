import gc
import http.client
import json
from threading import Thread
import unittest

from member_B.live import LiveLab
from member_B.server import LocalServer


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.lab = LiveLab()

    def run_to_end(self):
        self.lab.command({"action": "stage", "stage": 10})
        self.assertTrue(self.lab.events[-1]["terminal"])
        return self.lab.state()

    def test_live_first_frame(self):
        state = self.lab.state()
        self.assertEqual(state["events"][-1]["peer"], "E")
        self.assertEqual(state["events"][-1]["ttl"], 62)
        self.assertEqual(len(state["hops"]), 2)
        self.assertIsNone(self.lab.run.dec)
        self.assertNotIn("E", state["events"][-1]["path"])
        self.lab.command({"action": "link", "link": "B-E"})
        final = self.run_to_end()
        self.assertIn("丢失", final["history"][-1]["error"])
        self.assertEqual(final["events"][-1]["path"], ["H1", "A", "B"])

    def test_change_before_lookup_and_round_by_round(self):
        self.lab.command({"action": "reset"})
        for _ in range(6):
            self.lab.command({"action": "next"})
        self.assertEqual(self.lab.events[-1]["kind"], "arrive")
        self.lab.command({"action": "link", "link": "B-E"})
        self.assertFalse(self.lab.network.stable)
        self.lab.command({"action": "round"})
        self.assertEqual(len(self.lab.rounds), 2)
        self.assertEqual(len(self.lab.run.hops), 0)
        state = self.run_to_end()
        self.assertEqual(state["path"], ["H1", "A", "C", "E", "H2"])
        self.assertEqual(state["hops"][0]["port"], "A-C")
        self.assertEqual(state["history"][-1]["state"], "已送达")

    def test_short_and_long_data_and_reverse(self):
        for text in ("x", "回复 <hello> 👋", "你"*486+"AB"):
            self.lab.command(dict(action="start", source="H2", message=text))
            state = self.run_to_end()
            self.assertEqual(state["history"][-1]["received"], text)
            self.assertEqual(state["sizes"], [20, 20, len(text.encode())])
            frame = bytes.fromhex(state["events"][-1]["frame"])
            self.assertEqual(len(frame), max(64, 58+len(text.encode())))
            self.assertEqual(state["path"], ["H2", "E", "B", "A", "H1"])
            self.assertEqual(state["events"][-1]["stage"], 10)
            self.assertTrue(state["events"][-1]["fields"])

    def test_faults(self):
        for mode, reason in (("ttl", "TTL"), ("crc", "FCS")):
            self.lab.command(dict(action="start", source="H1", message="课设", fault=mode))
            state = self.run_to_end()
            self.assertIn(reason, state["events"][-1]["text"])
            self.assertEqual(state["history"][-1]["received"], "")
            if mode == "crc":
                self.assertNotEqual(state["events"][-3]["frame"], state["events"][-1]["frame"])

    def test_invalid_input_does_not_replace_run(self):
        original = self.lab.run
        for action in (dict(action="start", source="H1", message=" "),
                       dict(action="start", source="H2", message="中"*487),
                       dict(action="link", link="H1-H2"),
                       dict(action="stage", stage=11)):
            with self.assertRaises(ValueError):
                self.lab.command(action)
            self.assertIs(self.lab.run, original)

    def test_relearn_and_reset(self):
        self.lab.command(dict(action="start", message="绕路", source="H1", down=["B-E", "C-E"]))
        state = self.run_to_end()
        self.assertEqual(state["path"], ["H1", "A", "B", "D", "E", "H2"])
        self.lab.command(dict(action="learn"))
        self.assertFalse(self.lab.network.stable)
        self.assertEqual(self.lab.network.down, {"B-E", "C-E"})
        self.lab.command(dict(action="reset"))
        self.assertEqual(len(self.lab.events), 1)
        self.assertEqual(len(self.lab.history), 1)
        self.assertTrue(self.lab.network.stable)
        self.assertFalse(self.lab.network.down)


class BrowserServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 先在主线程回收此前 Tk 用例遗留的控件循环引用，避免工作线程清理 Tcl 对象。
        gc.collect()
        cls.server = LocalServer()
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def http(self, path, payload=None, origin=None):
        c = http.client.HTTPConnection(self.server.host, timeout=5)
        try:
            if payload is not None:
                c.request("POST", path, json.dumps(payload),
                          {"Content-Type": "application/json",
                           "Origin": origin or "http://" + self.server.host})
            else:
                c.request("GET", path)
            res = c.getresponse()
            return res.status, res.read()
        finally:
            c.close()

    def test_assets_and_isolation(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        for path in ("/", "/theme.css", "/scene.js", "/ui.js"):
            status, asset = self.http(path)
            self.assertEqual(status, 200)
            self.assertTrue(asset)
        self.assertEqual(self.http("/README.md")[0], 404)
        self.assertEqual(self.http("/api", {"action": "open"}, "https://example.org")[0], 403)

    def test_distinct_pages(self):
        first, second = [json.loads(self.http("/api", {"action": "open"})[1])
                         for _ in range(2)]
        self.assertNotEqual(first["session"], second["session"])
        self.assertEqual(len(first["interfaces"]), 18)
        self.http("/api", {"action": "link", "link": "B-E", "session": first["session"]})
        state = json.loads(self.http("/api", {"action": "next", "session": second["session"]})[1])
        self.assertEqual(state["down"], [])
        self.assertEqual(self.http("/api", {"action": "next", "session": "absent"})[0], 400)
