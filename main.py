"""成员 A 独立演示入口。

用法（在“课设”目录下执行）：
    python -m member_A.main
    python -m member_A.main --no-autostart
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _bootstrap() -> None:
    """支持直接运行 `python member_A/main.py`。"""
    if __package__ is None or __package__ == "":
        root = Path(__file__).resolve().parent.parent
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))


def main() -> int:
    _bootstrap()
    parser = argparse.ArgumentParser(description="成员 A：协议栈与数据转发子系统演示")
    parser.add_argument(
        "--no-autostart", action="store_true",
        help="启动后不自动播放示例消息，等待手动操作",
    )
    args = parser.parse_args()
    try:
        from member_A.visualization.app import run_app
    except ImportError as exc:
        if "tkinter" in str(exc).lower() or "_tkinter" in str(exc).lower():
            print(
                "当前 Python 解释器不包含 tkinter，无法启动图形界面。\n"
                "请使用带 tkinter 的 Python（例如本机 D:\\python\\python.exe）运行：\n"
                "    D:\\python\\python.exe -m member_A.main\n"
                "核心协议与测试不依赖 tkinter，可执行：\n"
                "    D:\\python\\python.exe -m unittest discover -s member_A/tests -t .",
                file=sys.stderr,
            )
            return 2
        raise
    run_app(auto_start=not args.no_autostart)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
