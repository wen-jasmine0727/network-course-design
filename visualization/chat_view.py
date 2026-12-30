"""聊天记录气泡组件（基于 Canvas 绘制，支持中文自动换行与滚动）。"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from .theme import (
    ACCENT,
    AMBER,
    BG,
    BORDER,
    MUTED,
    PANEL,
    RED,
    TEXT,
    TEXT_DIM,
    create_rounded_rect,
    ui_font,
)

OUT_BG = "#143A63"
OUT_BORDER = "#2F6FA8"
OUT_META = "#B9DAF7"
IN_BG = "#123B33"
IN_BORDER = "#2A7A6A"
IN_META = "#A5DFD2"


class ChatView(tk.Frame):
    """显示 H1 → H2 聊天记录：发送气泡靠右，接收气泡靠左。"""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, bg=PANEL)
        self.canvas = tk.Canvas(self, bg=PANEL, highlightthickness=0, bd=0)
        self.scrollbar = ttk.Scrollbar(
            self, orient="vertical", command=self.canvas.yview,
            style="Dark.Vertical.TScrollbar",
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(0, 3), pady=4)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._body_font = tkfont.Font(family="Microsoft YaHei UI", size=10)
        self._meta_font = tkfont.Font(family="Microsoft YaHei UI", size=8)
        self._notice_font = tkfont.Font(family="Microsoft YaHei UI", size=9)
        self._messages: list[dict] = []

        self.canvas.bind("<Configure>", self._on_configure)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)

    # ------------------------------------------------------------------ API
    def add_message(
        self,
        direction: str,
        sender: str,
        receiver: str,
        text: str,
        status: str = "",
        timestamp: str = "",
    ) -> int:
        """direction: 'out'（H1 发送）或 'in'（H2 接收）。返回消息索引。"""
        index = len(self._messages)
        self._messages.append({
            "kind": "msg", "direction": direction, "sender": sender,
            "receiver": receiver, "text": text, "status": status,
            "timestamp": timestamp,
        })
        self._redraw(scroll_to_bottom=True)
        return index

    def add_notice(self, text: str, level: str = "warn") -> None:
        self._messages.append({"kind": "notice", "text": text, "level": level})
        self._redraw(scroll_to_bottom=True)

    def update_status(self, index: int, status: str) -> None:
        if 0 <= index < len(self._messages) and self._messages[index]["kind"] == "msg":
            self._messages[index]["status"] = status
            self._redraw(scroll_to_bottom=False)

    def update_text(self, index: int, text: str, status: str | None = None) -> None:
        if 0 <= index < len(self._messages) and self._messages[index]["kind"] == "msg":
            self._messages[index]["text"] = text
            if status is not None:
                self._messages[index]["status"] = status
            self._redraw(scroll_to_bottom=False)

    def clear(self) -> None:
        self._messages.clear()
        self._redraw(scroll_to_bottom=False)

    # ------------------------------------------------------------- internals
    def _on_configure(self, _event=None) -> None:
        self._redraw(scroll_to_bottom=False)

    def _on_mousewheel(self, event) -> str:
        if event.delta:
            self.canvas.yview_scroll(int(-event.delta / 120) * 2, "units")
        return "break"

    def _wrap(self, text: str, font: tkfont.Font, max_width: int) -> list[str]:
        lines: list[str] = []
        paragraphs = text.splitlines() or [""]
        for paragraph in paragraphs:
            if not paragraph:
                lines.append("")
                continue
            current = ""
            for ch in paragraph:
                if font.measure(current + ch) <= max_width or not current:
                    current += ch
                else:
                    lines.append(current)
                    current = ch
            if current:
                lines.append(current)
        return lines or [""]

    def _redraw(self, scroll_to_bottom: bool = True) -> None:
        canvas = self.canvas
        canvas.delete("all")
        width = canvas.winfo_width()
        if width <= 1:
            width = 520
        height = canvas.winfo_height()
        if height <= 1:
            height = 200

        if not self._messages:
            canvas.create_text(
                width / 2, height / 2,
                text="输入聊天消息并发送，气泡会随着封装、转发与解封装过程出现在这里",
                fill=MUTED, font=self._notice_font, width=max(width - 60, 160),
                justify="center",
            )
            canvas.configure(scrollregion=(0, 0, width, height))
            return

        pad_x = 14
        gap = 9
        y = 10.0
        max_bubble_total = min(max(width * 0.72, 220), 540)
        content_max = max(max_bubble_total - 24, 120)
        meta_h = self._meta_font.metrics("linespace")
        line_h = self._body_font.metrics("linespace")

        for message in self._messages:
            if message["kind"] == "notice":
                fill = RED if message.get("level") == "error" else AMBER
                wrapped = self._wrap(message["text"], self._notice_font, max(width - 70, 160))
                text = "\n".join(wrapped)
                line_count = len(wrapped)
                box_h = line_count * self._notice_font.metrics("linespace") + 12
                box_w = width - 60
                create_rounded_rect(
                    canvas, 30, y, width - 30, y + box_h, 9,
                    fill="#171F2E", outline="#2A3C58",
                )
                canvas.create_text(
                    width / 2, y + box_h / 2, text=text, fill=fill,
                    font=self._notice_font, justify="center", anchor="center",
                )
                y += box_h + gap
                continue

            outgoing = message["direction"] == "out"
            lines = self._wrap(message["text"], self._body_font, content_max)
            text_w = max((self._body_font.measure(line) for line in lines), default=1)
            parts = [f"{message['sender']} → {message['receiver']}"]
            if message.get("timestamp"):
                parts.append(message["timestamp"])
            if message.get("status"):
                parts.append(message["status"])
            meta = "  ·  ".join(parts)
            meta_w = self._meta_font.measure(meta)
            inner_w = min(max(text_w, meta_w, 72), max_bubble_total - 24)
            bubble_w = inner_w + 24
            bubble_h = 8 + meta_h + 4 + len(lines) * line_h + 8

            if outgoing:
                x2 = width - pad_x
                x1 = x2 - bubble_w
                fill, outline, meta_color = OUT_BG, OUT_BORDER, OUT_META
            else:
                x1 = pad_x
                x2 = x1 + bubble_w
                fill, outline, meta_color = IN_BG, IN_BORDER, IN_META
            if message.get("status") and (
                "失败" in message["status"] or "中断" in message["status"]
            ):
                meta_color = "#FCA5A5"

            create_rounded_rect(
                canvas, x1, y, x2, y + bubble_h, 13,
                fill=fill, outline=outline, width=1,
            )
            meta_x = x2 - 12 if outgoing else x1 + 12
            meta_anchor = "ne" if outgoing else "nw"
            canvas.create_text(
                meta_x, y + 8, text=meta, fill=meta_color,
                font=self._meta_font, anchor=meta_anchor,
            )
            canvas.create_text(
                x1 + 12, y + 8 + meta_h + 4, text="\n".join(lines),
                fill="#F2F7FD", font=self._body_font, anchor="nw",
                justify="left",
            )
            y += bubble_h + gap

        total_height = y + 8
        canvas.configure(scrollregion=(0, 0, width, max(total_height, height)))
        if scroll_to_bottom:
            self.after_idle(lambda: self.canvas.yview_moveto(1.0))
        else:
            # 内容变化后仍尽量保持底部可见
            self.after_idle(self._keep_bottom)

    def _keep_bottom(self) -> None:
        try:
            first, last = self.canvas.yview()
            if last >= 0.995:
                self.canvas.yview_moveto(1.0)
        except tk.TclError:
            pass
