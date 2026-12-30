"""集成界面的单步播放、断链、计时器和回看测试。"""
import unittest
import tkinter as tk

from member_B.app import Lab


class LabTests(unittest.TestCase):
    def setUp(self):
        try:
            self.app = Lab()
        except tk.TclError as exc:
            if "display" in str(exc):
                self.skipTest(str(exc))
            raise
        self.addCleanup(self.app.close)
        self.app.withdraw()
        self.app.pause()
        self.app.network.converge()
        self.app.refresh_table()

    def finish(self):
        for _ in range(64):
            self.app.step()
            if not self.app.active and self.app.run and self.app.event.terminal:
                return
        self.fail("仿真未按预期终止")

    def test_animated_path_and_replay(self):
        app = self.app
        self.finish()
        self.assertEqual(len(app.present), 11)
        self.assertEqual(app.run.path, ["H1", "A", "B", "E", "H2"])
        app.stages["send", "network"].invoke()
        self.assertEqual(app.detail._snapshots["network"].raw[8], 64)
        app.stages["receive", "network"].invoke()
        self.assertEqual(app.detail._snapshots["network"].raw[8], 61)
        app.stages["forward", "router"].invoke()
        self.assertEqual(len(app.detail._hops), 3)
        self.assertEqual(len(app.chat._messages), 2)

    def test_link_switch_while_paused(self):
        app = self.app
        for _ in range(7):
            app.step()
        self.assertEqual((app.event.node, app.event.kind), ("A", "arrive"))
        app.toggle("B-E")
        self.assertFalse(app.network.stable)
        self.finish()
        self.assertTrue(app.run.ok)
        self.assertEqual(app.run.path, ["H1", "A", "C", "E", "H2"])
        self.assertGreater(len(app.history.get_children()), 0)
        app.restart()
        self.assertEqual(app.network.round, 0)
        self.assertIn("B-E", app.network.down)
        app.one_round()
        self.assertEqual(app.network.round, 1)
        app.reset()
        self.assertEqual(app.network.down, set())
        self.assertEqual(app.chat._messages, [])
        self.assertEqual(app.present, {})

    def test_timer_pause_resume(self):
        app = self.app
        app.play()
        self.assertIsNotNone(app.timer)
        app.play()
        self.assertIsNone(app.timer)
        event = app.event
        app.play()
        self.assertIs(app.event, event)
        app.pause()
        self.assertFalse(app.running)
        self.finish()
        self.assertTrue(app.run.ok)

    def test_reverse_and_corrupt(self):
        app = self.app
        app.direction.current(1)
        app.scenario.current(2)
        self.finish()
        self.assertFalse(app.run.ok)
        self.assertEqual(app.run.path, ["H2", "E", "B", "A", "H1"])
        self.assertIn("FCS", app.run.error)
        self.assertNotIn(("receive", "application"), app.present)

    def test_unreachable(self):
        app = self.app
        app.toggle("E-H2")
        app.pause()
        app.network.converge()
        self.finish()
        self.assertIn("无法到达", app.run.error)
        self.assertEqual(app.run.path, ["H1", "A"])
        self.assertTrue(app.map.fault)
