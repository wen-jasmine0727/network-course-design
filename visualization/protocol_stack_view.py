"""五层协议栈可视化组件（H1 封装 / H2 解封装）。"""

from __future__ import annotations

import tkinter as tk

from .theme import (
    ACCENT,
    BORDER,
    BORDER_SOFT,
    GREEN,
    LAYER_ACTIVE_BG,
    LAYER_COLORS,
    LAYER_ORDER,
    LAYER_NAMES,
    LAYER_PROTOCOLS,
    LAYER_SUBTITLES,
    MUTED,
    PANEL,
    PANEL_2,
    RED,
    RED_BG,
    TEXT,
    TEXT_DIM,
    ui_font,
)


class ProtocolStackView(tk.Frame):
    """竖向五层协议栈卡片，支持 idle / active / done / error 四种状态。"""

    def __init__(self, parent: tk.Misc, title: str, subtitle: str) -> None:
        super().__init__(
            parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1
        )
        self._states = {key: "idle" for key in LAYER_ORDER}
        self._cards: dict[str, dict[str, tk.Widget]] = {}

        header = tk.Frame(self, bg=PANEL)
        header.pack(fill="x", padx=14, pady=(7, 4))
        title_box = tk.Frame(header, bg=PANEL)
        title_box.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_box, text=title, bg=PANEL, fg=TEXT, font=ui_font(10, True)
        ).pack(anchor="w")
        tk.Label(
            title_box, text=subtitle, bg=PANEL, fg=MUTED, font=ui_font(8)
        ).pack(anchor="w", pady=(2, 0))
        self._progress_label = tk.Label(
            header, text="0 / 5", bg=PANEL, fg=ACCENT, font=ui_font(10, True)
        )
        self._progress_label.pack(side="right", anchor="n", pady=(2, 0))

        for index, key in enumerate(LAYER_ORDER):
            self._build_card(key, index)

    def _build_card(self, key: str, index: int) -> None:
        color = LAYER_COLORS[key]
        card = tk.Frame(
            self, bg=PANEL, height=50, highlightbackground=BORDER_SOFT,
            highlightthickness=1,
        )
        card.pack(fill="x", padx=12, pady=(0, 4 if index < len(LAYER_ORDER) - 1 else 7))
        card.pack_propagate(False)

        bar = tk.Frame(card, bg=color, width=4)
        bar.pack(side="left", fill="y")
        bar.pack_propagate(False)

        text_box = tk.Frame(card, bg=PANEL)
        text_box.pack(side="left", fill="both", expand=True, padx=(10, 4), pady=3)

        top_row = tk.Frame(text_box, bg=PANEL)
        top_row.pack(fill="x")
        num = tk.Label(
            top_row, text=f"L{5 - index}", bg=PANEL, fg=color,
            font=ui_font(8, True),
        )
        num.pack(side="left")
        name = tk.Label(
            top_row, text=LAYER_NAMES[key], bg=PANEL, fg=TEXT,
            font=ui_font(10, True),
        )
        name.pack(side="left", padx=(6, 0))
        proto = tk.Label(
            top_row, text=LAYER_PROTOCOLS[key], bg=PANEL, fg=MUTED,
            font=ui_font(8),
        )
        proto.pack(side="left", padx=(6, 0))
        subtitle = tk.Label(
            text_box, text=LAYER_SUBTITLES[key], bg=PANEL, fg=MUTED,
            font=ui_font(8), anchor="w",
        )
        subtitle.pack(fill="x", padx=(22, 0))

        badge = tk.Label(
            card, text="等待", bg=PANEL_2, fg=MUTED, font=ui_font(8, True),
            padx=7, pady=3,
        )
        badge.pack(side="right", padx=(0, 10))

        self._cards[key] = {
            "card": card, "bar": bar, "text_box": text_box, "top_row": top_row,
            "num": num, "name": name, "proto": proto, "subtitle": subtitle,
            "badge": badge,
        }
        self._apply_style(key)

    def _apply_style(self, key: str) -> None:
        widgets = self._cards[key]
        state = self._states[key]
        color = LAYER_COLORS[key]
        if state == "active":
            bg, border, badge_text, badge_fg, badge_bg = (
                LAYER_ACTIVE_BG[key], color, "处理中", color, "#0A1322"
            )
            bar_color = color
        elif state == "done":
            bg, border, badge_text, badge_fg, badge_bg = (
                PANEL_2, BORDER, "完成", GREEN, "#0F2A24"
            )
            bar_color = color
        elif state == "error":
            bg, border, badge_text, badge_fg, badge_bg = (
                RED_BG, RED, "失败", RED, "#3A1D28"
            )
            bar_color = RED
        else:
            bg, border, badge_text, badge_fg, badge_bg = (
                PANEL, BORDER_SOFT, "等待", MUTED, PANEL_2
            )
            bar_color = BORDER

        widgets["card"].configure(bg=bg, highlightbackground=border)
        widgets["bar"].configure(bg=bar_color)
        for name in ("text_box", "top_row", "num", "name", "proto", "subtitle"):
            widgets[name].configure(bg=bg)
        widgets["num"].configure(fg=color if state in ("idle", "active", "done") else RED)
        widgets["name"].configure(fg=TEXT if state != "idle" else TEXT_DIM)
        widgets["subtitle"].configure(fg=MUTED)
        widgets["badge"].configure(text=badge_text, fg=badge_fg, bg=badge_bg)

        done_count = sum(1 for value in self._states.values() if value == "done")
        self._progress_label.configure(text=f"{done_count} / 5")

    def set_state(self, key: str, state: str) -> None:
        if key not in self._states:
            return
        if state not in ("idle", "active", "done", "error"):
            raise ValueError(f"未知协议栈状态：{state}")
        self._states[key] = state
        self._apply_style(key)

    def reset(self) -> None:
        for key in LAYER_ORDER:
            self._states[key] = "idle"
            self._apply_style(key)

    def set_all_done(self) -> None:
        for key in LAYER_ORDER:
            self.set_state(key, "done")
