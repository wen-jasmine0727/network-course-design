"""GUI 冒烟测试：验证界面层能驱动单步仿真、异常场景与重置。

若当前 Python 没有 tkinter 或没有图形环境，则自动跳过（核心协议测试不受影响）。
"""

from __future__ import annotations

import unittest

try:
    import tkinter as tk
    from member_A.visualization.app import MemberAApp
    from member_A.simulation.demo_runner import SCENARIO_CRC, SCENARIO_LABELS, SCENARIO_TTL
    _GUI_IMPORT_ERROR = None
except Exception as exc:  # pragma: no cover - 取决于运行环境
    _GUI_IMPORT_ERROR = exc


@unittest.skipIf(_GUI_IMPORT_ERROR is not None, f"GUI 环境不可用：{_GUI_IMPORT_ERROR}")
class GuiSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.app = MemberAApp(auto_start=False)
            self.app.update()
        except tk.TclError as exc:  # pragma: no cover
            self.skipTest(f"无法创建窗口：{exc}")

    def tearDown(self) -> None:
        app = getattr(self, "app", None)
        if app is not None:
            try:
                app._cancel_autostart()
                app._stop_timer()
                app.destroy()
            except tk.TclError:
                pass

    def _run_all_steps(self) -> None:
        run = self.app.current_run
        self.assertIsNotNone(run)
        for _ in range(len(run.steps)):
            self.app._execute_next_step()
            self.app.update()
        self.app.update()

    def test_step_by_step_success(self) -> None:
        app = self.app
        app._start_new_run("您好，CQUer", autoplay=False)
        self.assertEqual(app.step_index, 0)
        self._run_all_steps()
        run = app.current_run
        self.assertTrue(run.ok)
        self.assertTrue(app.completed)
        self.assertEqual(app.step_index, len(run.steps))
        self.assertTrue(all(v == "done" for v in app.h1_stack._states.values()))
        self.assertTrue(all(v == "done" for v in app.h2_stack._states.values()))
        self.assertEqual(app.received_count, 1)
        messages = app.chat_view._messages
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["status"], "已送达")
        self.assertEqual(messages[1]["text"], "您好，CQUer")
        self.assertEqual(messages[1]["direction"], "in")
        self.assertIn("传输完成", app.status_label.cget("text"))

    def test_ttl_failure_scenario(self) -> None:
        app = self.app
        app.scenario_var.set(SCENARIO_LABELS[SCENARIO_TTL])
        app._on_reset()
        app._start_new_run("您好，CQUer", autoplay=False)
        self._run_all_steps()
        self.assertFalse(app.completed is False)
        self.assertFalse(app.current_run.ok)
        self.assertEqual(app.current_run.path, ["H1", "A"])
        self.assertTrue(all(v == "done" for v in app.h1_stack._states.values()))
        self.assertTrue(all(v == "idle" for v in app.h2_stack._states.values()))
        self.assertEqual(app.chat_view._messages[0]["status"], "传输失败")
        self.assertEqual(app.chat_view._messages[-1]["kind"], "notice")
        self.assertIn("TTL 耗尽", app.current_run.error)
        self.assertEqual(app.path_failed, "A")

    def test_crc_failure_scenario(self) -> None:
        app = self.app
        app.scenario_var.set(SCENARIO_LABELS[SCENARIO_CRC])
        app._on_reset()
        app._start_new_run("您好，CQUer", autoplay=False)
        self._run_all_steps()
        run = app.current_run
        self.assertFalse(run.ok)
        self.assertEqual(run.decap.failed_layer, "data_link")
        states = app.h2_stack._states
        self.assertEqual(states["physical"], "done")
        self.assertEqual(states["data_link"], "error")
        self.assertEqual(states["network"], "idle")
        self.assertEqual(states["transport"], "idle")
        self.assertEqual(states["application"], "idle")
        self.assertIn("✕", app.rx_check_labels["fcs"].cget("text"))
        self.assertEqual(app.chat_view._messages[-1]["kind"], "notice")
        self.assertEqual(app.path_failed, "H2")

    def test_reset_clears_state(self) -> None:
        app = self.app
        app._start_new_run("Hello Network!", autoplay=False)
        self._run_all_steps()
        app._on_reset()
        self.assertIsNone(app.current_run)
        self.assertTrue(app.completed)
        self.assertEqual(app.chat_view._messages, [])
        self.assertEqual(app.received_count, 0)
        self.assertEqual(app.rx_count_label.cget("text"), "0 条")
        self.assertTrue(all(v == "idle" for v in app.h1_stack._states.values()))
        self.assertTrue(all(v == "idle" for v in app.h2_stack._states.values()))
        self.assertEqual(app.msg_entry.get(), "您好，CQUer")
        self.assertEqual(app.log_text.get("1.0", "end").strip(), "")


if __name__ == "__main__":
    unittest.main()
