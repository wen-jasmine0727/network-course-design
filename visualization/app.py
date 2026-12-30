"""成员 A 独立演示桌面应用。

布局：
    顶部工具栏（场景 / 倍速 / 自动演示 / 单步 / 重置）
    左侧：H1 发送端五层协议栈 + 消息输入
    中间：独立演示路径 + 当前步骤 + 聊天记录 + 仿真日志
    右侧：H2 接收端五层协议栈 + 接收状态
    底部：五层报文详情 / 逐跳转发对比（字段表 + HEX/BIN 原始数据）
    状态栏：当前仿真状态与校验链提示

说明：顶部控制与路径条仅用于成员 A 独立演示；接入成员 B 后，由 B 的
runSimulation() / 拓扑与播放控制组件驱动，本界面中的协议栈视图、聊天视图
与报文详情视图均可作为独立组件复用。
"""

from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk
from typing import Optional

from ..simulation.demo_routing import ALL_PATH, DemoRoutingService
from ..simulation.demo_runner import (
    SCENARIO_CRC,
    SCENARIO_LABELS,
    SCENARIO_NORMAL,
    SCENARIO_TTL,
    DemoRun,
    DemoStep,
    run_demo,
)
from .chat_view import ChatView
from .packet_detail_view import PacketDetailView
from .protocol_stack_view import ProtocolStackView
from .theme import (
    ACCENT,
    ACCENT_DEEP,
    AMBER,
    BG,
    BORDER,
    BORDER_SOFT,
    GREEN,
    MUTED,
    PANEL,
    PANEL_2,
    PANEL_3,
    PANEL_INPUT,
    RED,
    RED_BG,
    TEXT,
    TEXT_DIM,
    apply_ttk_style,
    make_button,
    ui_font,
)

PATH_NODES = [
    ("H1", "发送主机"),
    ("A", "路由器"),
    ("B", "路由器"),
    ("E", "路由器"),
    ("H2", "接收主机"),
]


class MemberAApp(tk.Tk):
    def __init__(self, auto_start: bool = True) -> None:
        super().__init__()
        self.title("协议封装与解封装仿真系统 · 成员 A：协议栈与数据转发子系统")
        width, height = 1440, 900
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = max((sw - width) // 2, 0)
        y = max((sh - height) // 2 - 12, 0)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.minsize(1280, 820)
        self.configure(bg=BG)
        self._auto_start = auto_start
        self._configure_style()

        # 仿真状态
        self.routing = DemoRoutingService()
        self.current_run: Optional[DemoRun] = None
        self.completed = True
        self.step_index = 0
        self.auto_playing = False
        self._after_id: Optional[str] = None
        self._autostart_id: Optional[str] = None
        self.current_out_idx: Optional[int] = None
        self.delivered = False
        self.received_count = 0
        self.path_reached: list[str] = []
        self.path_active = ""
        self.path_failed = ""
        self._progress_value = 0.0
        self._progress_color = ACCENT

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)

        self._build_header()
        self._build_main()
        self._build_detail()
        self._build_status()
        self._on_reset()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        if self._auto_start:
            self._autostart_id = self.after(550, self._autostart)

    # ------------------------------------------------------------------ setup
    def _configure_style(self) -> None:
        apply_ttk_style(self)
        self.option_add("*TCombobox*Listbox.background", PANEL_2)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", "#1E3A5F")
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
        self.option_add("*TCombobox*Listbox.font", ui_font(9))

    def _build_header(self) -> None:
        header = tk.Frame(self, bg=BG, height=58)
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(8, 4))
        header.grid_propagate(False)

        logo = tk.Frame(header, bg=ACCENT_DEEP, width=42, height=42)
        logo.pack(side="left", pady=4)
        logo.pack_propagate(False)
        tk.Label(
            logo, text="A", bg=ACCENT_DEEP, fg="#04101F", font=ui_font(17, True)
        ).place(relx=0.5, rely=0.5, anchor="center")

        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", padx=(12, 0))
        tk.Label(
            title_box, text="协议封装与解封装仿真系统", bg=BG, fg=TEXT,
            font=ui_font(16, True),
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="成员 A · 协议栈与数据转发子系统    |    H1 五层封装 → 路由器逐跳转发 → H2 五层解封装",
            bg=BG, fg=MUTED, font=ui_font(8),
        ).pack(anchor="w", pady=(2, 0))

        controls = tk.Frame(header, bg=BG)
        controls.pack(side="right", pady=4)
        tk.Label(
            controls, text="演示场景", bg=BG, fg=MUTED, font=ui_font(8)
        ).pack(side="left", padx=(0, 5))
        self.scenario_var = tk.StringVar(value=SCENARIO_LABELS[SCENARIO_NORMAL])
        self.cb_scenario = ttk.Combobox(
            controls, textvariable=self.scenario_var,
            values=list(SCENARIO_LABELS.values()), state="readonly",
            width=26, style="Dark.TCombobox", font=ui_font(9),
        )
        self.cb_scenario.pack(side="left", padx=(0, 10))
        self.cb_scenario.bind("<<ComboboxSelected>>", self._on_scenario_changed)

        tk.Label(
            controls, text="倍速", bg=BG, fg=MUTED, font=ui_font(8)
        ).pack(side="left", padx=(0, 5))
        self.speed_var = tk.StringVar(value="1×")
        self.cb_speed = ttk.Combobox(
            controls, textvariable=self.speed_var,
            values=["2×", "1×", "0.5×"], state="readonly",
            width=4, style="Dark.TCombobox", font=ui_font(9),
        )
        self.cb_speed.pack(side="left", padx=(0, 12))

        self.btn_auto = make_button(
            controls, "自动演示", self._on_auto_button, kind="primary", padx=14
        )
        self.btn_auto.pack(side="left", padx=(0, 6))
        self.btn_step = make_button(
            controls, "单步执行", self._on_step, kind="secondary", padx=13
        )
        self.btn_step.pack(side="left", padx=(0, 6))
        self.btn_reset = make_button(
            controls, "重置", self._on_reset, kind="secondary", padx=12
        )
        self.btn_reset.pack(side="left")

    def _build_main(self) -> None:
        main = tk.Frame(self, bg=BG)
        main.grid(row=1, column=0, sticky="nsew", padx=18)
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, minsize=282)
        main.grid_columnconfigure(1, weight=1, minsize=480)
        main.grid_columnconfigure(2, minsize=282)
        self.main = main

        # 左列：H1 协议栈 + 发送区
        left = tk.Frame(main, bg=BG)
        left.grid(row=0, column=0, sticky="nsew")
        self.h1_stack = ProtocolStackView(left, "H1 · 发送端协议栈", "自上而下逐层封装")
        self.h1_stack.pack(fill="x")
        self._build_composer(left)

        # 中列：路径 / 步骤 / 聊天 / 日志
        center = tk.Frame(main, bg=BG)
        center.grid(row=0, column=1, sticky="nsew", padx=12)
        center.grid_columnconfigure(0, weight=1)
        center.grid_rowconfigure(2, weight=1)
        self._build_path_strip(center)
        self._build_step_card(center)
        self._build_chat_card(center)
        self._build_log_card(center)

        # 右列：H2 协议栈 + 接收状态
        right = tk.Frame(main, bg=BG)
        right.grid(row=0, column=2, sticky="nsew")
        self.h2_stack = ProtocolStackView(right, "H2 · 接收端协议栈", "自下而上逐层解封装")
        self.h2_stack.pack(fill="x")
        self._build_receiver(right)

    def _build_composer(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(8, 0))
        head = tk.Frame(card, bg=PANEL)
        head.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(head, text="发送消息", bg=PANEL, fg=TEXT, font=ui_font(10, True)).pack(side="left")
        tk.Label(head, text="H1 应用层", bg=PANEL, fg=MUTED, font=ui_font(8)).pack(side="right")

        self.msg_entry = tk.Entry(
            card, bg=PANEL_INPUT, fg=TEXT, insertbackground=ACCENT,
            relief="flat", highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=ACCENT, font=ui_font(10), width=24,
        )
        self.msg_entry.pack(fill="x", padx=12, ipady=5)
        self.msg_entry.bind("<Return>", lambda _e: self._on_send())

        self.btn_send = make_button(
            card, "发送并演示  →", self._on_send, kind="primary", font_size=10, pady=8
        )
        self.btn_send.pack(fill="x", padx=12, pady=(6, 4))

        presets = tk.Frame(card, bg=PANEL)
        presets.pack(fill="x", padx=12, pady=(0, 8))
        tk.Label(presets, text="示例", bg=PANEL, fg=MUTED, font=ui_font(8)).pack(side="left")
        for text in ("您好，CQUer", "Hello Network!"):
            btn = tk.Button(
                presets, text=text, command=lambda t=text: self._fill_entry(t),
                bg=PANEL_2, fg=TEXT_DIM, activebackground=PANEL_3, activeforeground=TEXT,
                relief="flat", bd=0, highlightthickness=0, font=ui_font(8),
                padx=8, pady=3, cursor="hand2", takefocus=0,
            )
            btn.pack(side="left", padx=(6, 0))

    def _build_receiver(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=(8, 0))
        head = tk.Frame(card, bg=PANEL)
        head.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(head, text="接收状态", bg=PANEL, fg=TEXT, font=ui_font(10, True)).pack(side="left")
        tk.Label(head, text="H2 应用层", bg=PANEL, fg=MUTED, font=ui_font(8)).pack(side="right")

        count_row = tk.Frame(card, bg=PANEL)
        count_row.pack(fill="x", padx=12)
        tk.Label(count_row, text="已接收消息", bg=PANEL, fg=MUTED, font=ui_font(8)).pack(side="left")
        self.rx_count_label = tk.Label(
            count_row, text="0 条", bg=PANEL, fg=GREEN, font=ui_font(10, True)
        )
        self.rx_count_label.pack(side="right")

        checks = tk.Frame(card, bg=PANEL)
        checks.pack(fill="x", padx=12, pady=(6, 0))
        self.rx_check_labels: dict[str, tk.Label] = {}
        for key, label in (("fcs", "FCS"), ("ip", "IP"), ("tcp", "TCP")):
            lbl = tk.Label(
                checks, text=f"{label} —", bg=PANEL_2, fg=MUTED,
                font=ui_font(8, True), padx=8, pady=4,
            )
            lbl.pack(side="left", padx=(0, 6))
            self.rx_check_labels[key] = lbl

        self.rx_preview = tk.Label(
            card, text="等待接收消息…", bg=PANEL, fg=MUTED, font=ui_font(9),
            wraplength=246, justify="left", anchor="w",
        )
        self.rx_preview.pack(fill="x", padx=12, pady=(7, 8))

    def _build_path_strip(self, parent: tk.Misc) -> None:
        card = tk.Frame(
            parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, height=86
        )
        card.grid(row=0, column=0, sticky="ew")
        card.grid_propagate(False)
        self.path_canvas = tk.Canvas(card, bg=PANEL, highlightthickness=0, height=84)
        self.path_canvas.pack(fill="both", expand=True)
        self.path_canvas.bind("<Configure>", lambda _e: self._draw_path())

    def _build_step_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(
            parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, height=66
        )
        card.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        card.grid_propagate(False)
        card.grid_columnconfigure(1, weight=1)
        self.step_counter = tk.Label(
            card, text="步骤 0 / 0", bg=PANEL, fg=ACCENT, font=ui_font(9, True)
        )
        self.step_counter.grid(row=0, column=0, sticky="w", padx=(14, 10), pady=(7, 0))
        self.step_title = tk.Label(
            card, text="等待发送消息", bg=PANEL, fg=TEXT, font=ui_font(10, True), anchor="w"
        )
        self.step_title.grid(row=0, column=1, sticky="w", pady=(7, 0))
        self.step_detail = tk.Label(
            card, text="", bg=PANEL, fg=MUTED, font=ui_font(8), anchor="w"
        )
        self.step_detail.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=(2, 0))
        self.progress_canvas = tk.Canvas(card, height=4, bg=PANEL, highlightthickness=0)
        self.progress_canvas.grid(
            row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(7, 8)
        )
        self.progress_canvas.bind("<Configure>", lambda _e: self._draw_progress())

    def _build_chat_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        card.grid(row=2, column=0, sticky="nsew", pady=(8, 0))
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)
        head = tk.Frame(card, bg=PANEL)
        head.grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 2))
        tk.Label(head, text="聊天记录", bg=PANEL, fg=TEXT, font=ui_font(10, True)).pack(side="left")
        tk.Label(
            head, text="应用层载荷 · UTF-8", bg=PANEL, fg=MUTED, font=ui_font(8)
        ).pack(side="right")
        self.chat_view = ChatView(card)
        self.chat_view.grid(row=1, column=0, sticky="nsew", padx=(4, 2), pady=(0, 2))

    def _build_log_card(self, parent: tk.Misc) -> None:
        card = tk.Frame(
            parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, height=94
        )
        card.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        card.grid_propagate(False)
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)
        head = tk.Frame(card, bg=PANEL)
        head.grid(row=0, column=0, sticky="ew", padx=12, pady=(7, 0))
        tk.Label(head, text="仿真日志", bg=PANEL, fg=TEXT, font=ui_font(9, True)).pack(side="left")
        tk.Label(head, text="事件记录", bg=PANEL, fg=MUTED, font=ui_font(8)).pack(side="right")
        self.log_text = tk.Text(
            card, bg=PANEL, fg=TEXT_DIM, relief="flat", bd=0, highlightthickness=0,
            font=ui_font(8), wrap="word", height=3, padx=12, pady=2,
            insertbackground=ACCENT, cursor="arrow",
        )
        self.log_text.grid(row=1, column=0, sticky="nsew", padx=(0, 4), pady=(2, 6))
        self.log_text.tag_configure("time", foreground=MUTED)
        self.log_text.tag_configure("info", foreground=TEXT_DIM)
        self.log_text.tag_configure("layer", foreground=ACCENT)
        self.log_text.tag_configure("ok", foreground=GREEN)
        self.log_text.tag_configure("warn", foreground=AMBER)
        self.log_text.tag_configure("err", foreground=RED)
        self.log_text.configure(state="disabled")

    def _build_detail(self) -> None:
        wrap = tk.Frame(self, bg=BG, height=280)
        wrap.grid(row=2, column=0, sticky="ew", padx=18, pady=(8, 0))
        wrap.grid_propagate(False)
        wrap.grid_rowconfigure(0, weight=1)
        wrap.grid_columnconfigure(0, weight=1)
        self.detail_view = PacketDetailView(wrap)
        self.detail_view.grid(row=0, column=0, sticky="nsew")

    def _build_status(self) -> None:
        bar = tk.Frame(self, bg=BG, height=24)
        bar.grid(row=3, column=0, sticky="ew", padx=18, pady=(4, 6))
        bar.grid_propagate(False)
        self.status_dot = tk.Label(bar, text="●", bg=BG, fg=MUTED, font=ui_font(9))
        self.status_dot.pack(side="left")
        self.status_label = tk.Label(
            bar, text="就绪", bg=BG, fg=TEXT_DIM, font=ui_font(8), anchor="w"
        )
        self.status_label.pack(side="left", padx=(6, 0))
        tk.Label(
            bar,
            text="校验链：Ethernet FCS (CRC-32)  →  IPv4 首部校验和  →  TCP 伪首部校验和",
            bg=BG, fg=MUTED, font=ui_font(8),
        ).pack(side="right")

    # ------------------------------------------------------------- basic helpers
    def _clip(self, text: str, limit: int = 72) -> str:
        return text if len(text) <= limit else text[:limit - 1] + "…"

    def _scenario_key(self) -> str:
        label = self.scenario_var.get()
        for key, value in SCENARIO_LABELS.items():
            if value == label:
                return key
        return SCENARIO_NORMAL

    def _speed_ms(self) -> int:
        return {"0.5×": 1150, "1×": 720, "2×": 360}.get(self.speed_var.get(), 720)

    def _fill_entry(self, text: str) -> None:
        self.msg_entry.delete(0, "end")
        self.msg_entry.insert(0, text)
        self.msg_entry.focus_set()

    def _set_status(self, text: str, level: str = "idle") -> None:
        colors = {
            "idle": (MUTED, TEXT_DIM),
            "run": (ACCENT, TEXT),
            "ok": (GREEN, GREEN),
            "warn": (AMBER, AMBER),
            "error": (RED, RED),
        }
        dot_color, text_color = colors.get(level, colors["idle"])
        self.status_dot.configure(fg=dot_color)
        self.status_label.configure(text=text, fg=text_color)

    def _log(self, text: str, level: str = "info") -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", datetime.now().strftime("%H:%M:%S") + "  ", "time")
        self.log_text.insert("end", text + "\n", level)
        # 控制日志长度，避免长时间运行占用过多内存
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 260:
            self.log_text.delete("1.0", f"{line_count - 220}.0")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_rx_checks(
        self,
        fcs: Optional[bool],
        ip: Optional[bool],
        tcp: Optional[bool],
    ) -> None:
        states = {None: ("—", MUTED), True: ("✓", GREEN), False: ("✕", RED)}
        for key, label, value in (("fcs", "FCS", fcs), ("ip", "IP", ip), ("tcp", "TCP", tcp)):
            mark, color = states[value]
            self.rx_check_labels[key].configure(text=f"{label} {mark}", fg=color)

    def _set_step(
        self,
        counter: str,
        title: str,
        detail: str,
        *,
        ok: bool = True,
        progress: float = 0.0,
        color: str = ACCENT,
    ) -> None:
        self.step_counter.configure(text=counter)
        self.step_title.configure(text=title, fg=TEXT if ok else "#FECACA")
        self.step_detail.configure(
            text=self._clip(detail, 76), fg=MUTED if ok else RED
        )
        self._progress_value = max(0.0, min(1.0, progress))
        self._progress_color = color
        self._draw_progress()

    # --------------------------------------------------------------- drawings
    def _draw_progress(self) -> None:
        canvas = self.progress_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 10)
        height = 4
        canvas.create_rectangle(0, 0, width, height, fill=PANEL_2, outline="")
        if self._progress_value > 0:
            fill_width = max(4, int(width * self._progress_value))
            canvas.create_rectangle(
                0, 0, fill_width, height, fill=self._progress_color, outline=""
            )

    def _draw_path(self) -> None:
        canvas = self.path_canvas
        canvas.delete("all")
        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width <= 1:
            width = 760
        if height <= 1:
            height = 84
        count = len(PATH_NODES)
        left, right = 52, width - 52
        y = 34
        xs = [left + i * (right - left) / (count - 1) for i in range(count)]

        # 链路与箭头
        for i in range(count - 1):
            x1, x2 = xs[i] + 23, xs[i + 1] - 23
            next_id = PATH_NODES[i + 1][0]
            visited = i + 1 < len(self.path_reached)
            failed = next_id == self.path_failed
            color = RED if failed else (ACCENT if visited else BORDER)
            canvas.create_line(x1, y, x2 - 5, y, fill=color, width=2 if visited or failed else 1)
            canvas.create_polygon(
                x2, y, x2 - 8, y - 4, x2 - 8, y + 4, fill=color, outline=color
            )

        # 节点
        for i, (node_id, role) in enumerate(PATH_NODES):
            x = xs[i]
            r = 19
            failed = node_id == self.path_failed
            active = node_id == self.path_active and not failed
            visited = i < len(self.path_reached)
            if failed:
                fill, outline, fg, role_fg = RED_BG, RED, "#FECACA", RED
            elif active:
                fill, outline, fg, role_fg = ACCENT_DEEP, "#BAE6FD", "#04101F", ACCENT
            elif visited:
                fill, outline, fg, role_fg = "#0F2F47", ACCENT, TEXT, TEXT_DIM
            else:
                fill, outline, fg, role_fg = PANEL_2, BORDER, MUTED, MUTED
            if active or failed:
                canvas.create_oval(
                    x - r - 5, y - r - 5, x + r + 5, y + r + 5,
                    outline=outline, width=1,
                )
            canvas.create_oval(
                x - r, y - r, x + r, y + r, fill=fill, outline=outline, width=2
            )
            canvas.create_text(
                x, y + 1, text=node_id, fill=fg, font=ui_font(11, True)
            )
            canvas.create_text(
                x, y + r + 14, text=role, fill=role_fg, font=ui_font(8)
            )

    # ------------------------------------------------------------ run controls
    def _on_scenario_changed(self, _event=None) -> None:
        key = self._scenario_key()
        label = SCENARIO_LABELS.get(key, key)
        if self.current_run is None or self.completed:
            self._set_status(f"演示场景已切换为：{label}，发送消息后生效", "idle")
        else:
            self._log(f"演示场景已切换为：{label}（下次发送生效）", "warn")

    def _stop_timer(self) -> None:
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None

    def _schedule_next(self, delay: Optional[int] = None) -> None:
        self._stop_timer()
        ms = self._speed_ms() if delay is None else delay
        self._after_id = self.after(ms, self._auto_tick)

    def _refresh_auto_button(self) -> None:
        if self.auto_playing:
            text = "暂停播放"
        elif self.current_run is not None and not self.completed:
            text = "继续播放"
        else:
            text = "自动演示"
        self.btn_auto.configure(text=text)

    def _pause_auto(self) -> None:
        self._stop_timer()
        self.auto_playing = False
        self._refresh_auto_button()

    def _on_auto_button(self) -> None:
        if self.current_run is not None and not self.completed:
            if self.auto_playing:
                self._pause_auto()
                self._set_status("已暂停自动播放，可点击「继续播放」或「单步执行」", "idle")
            else:
                self.auto_playing = True
                self._refresh_auto_button()
                self._set_status("自动播放中…", "run")
                self._schedule_next(160)
            return
        text = self.msg_entry.get().strip()
        if not text:
            self.bell()
            self._set_status("请输入聊天消息", "warn")
            return
        self._start_new_run(text, autoplay=True)

    def _on_send(self) -> None:
        text = self.msg_entry.get().strip()
        if not text:
            self.bell()
            self._set_status("请输入聊天消息", "warn")
            return
        self._start_new_run(text, autoplay=True)

    def _on_step(self) -> None:
        if self.auto_playing:
            self._pause_auto()
        if self.current_run is None or self.completed:
            text = self.msg_entry.get().strip()
            if not text:
                self.bell()
                self._set_status("请输入聊天消息", "warn")
                return
            self._start_new_run(text, autoplay=False)
        if self.current_run is not None and self.step_index < len(self.current_run.steps):
            self._execute_next_step()

    def _auto_tick(self) -> None:
        self._after_id = None
        if not self.auto_playing or self.current_run is None or self.completed:
            self.auto_playing = False
            self._refresh_auto_button()
            return
        self._execute_next_step()
        if self.auto_playing and self.current_run is not None and not self.completed:
            self._schedule_next()

    def _cancel_autostart(self) -> None:
        if self._autostart_id is not None:
            try:
                self.after_cancel(self._autostart_id)
            except tk.TclError:
                pass
            self._autostart_id = None

    def _autostart(self) -> None:
        self._autostart_id = None
        if self.current_run is not None:
            return
        text = self.msg_entry.get().strip() or "您好，CQUer"
        self._start_new_run(text, autoplay=True)

    def _on_reset(self) -> None:
        self._cancel_autostart()
        self._stop_timer()
        self._reset_visual_state(clear_chat=True)
        self._fill_entry("您好，CQUer")
        self._set_status("就绪 · 输入消息后点击「发送并演示」，或使用「单步执行」逐层观察", "idle")

    def _reset_visual_state(self, clear_chat: bool) -> None:
        self._stop_timer()
        self.auto_playing = False
        self.current_run = None
        self.completed = True
        self.step_index = 0
        self.current_out_idx = None
        self.delivered = False
        self.path_reached = []
        self.path_active = ""
        self.path_failed = ""
        self.h1_stack.reset()
        self.h2_stack.reset()
        self.detail_view.clear()
        self._clear_log()
        self._set_rx_checks(None, None, None)
        if clear_chat:
            self.chat_view.clear()
            self.received_count = 0
            self.rx_count_label.configure(text="0 条")
            self.rx_preview.configure(text="等待接收消息…", fg=MUTED)
        self._set_step(
            "步骤 0 / 0", "等待发送消息",
            "在左侧输入聊天内容并点击「发送并演示」，系统将逐步展示五层封装、逐跳转发与五层解封装。",
            ok=True, progress=0.0, color=ACCENT,
        )
        self._draw_path()
        self._refresh_auto_button()

    def _start_new_run(self, text: str, autoplay: bool) -> None:
        self._cancel_autostart()
        self._stop_timer()
        self.auto_playing = False
        if self.current_run is not None and not self.completed and self.current_out_idx is not None:
            self.chat_view.update_status(self.current_out_idx, "已中断")
        self._reset_visual_state(clear_chat=False)

        scenario = self._scenario_key()
        try:
            run = run_demo(text, routing=self.routing, scenario=scenario)
        except Exception as exc:  # 保证界面不因异常退出
            self.chat_view.add_notice(f"仿真失败：{exc}", level="error")
            self._log(f"仿真运行异常：{exc}", "err")
            self._set_status(f"仿真失败：{exc}", "error")
            self.completed = True
            return

        self.current_run = run
        self.completed = False
        self.step_index = 0
        self.path_reached = ["H1"]
        self.path_active = "H1"
        self.path_failed = ""
        self._draw_path()
        self._set_rx_checks(None, None, None)

        now = datetime.now().strftime("%H:%M:%S")
        self.current_out_idx = self.chat_view.add_message(
            "out", "H1", "H2", text, status="发送中", timestamp=now
        )
        self._log(f"发送消息：「{text}」", "info")
        self._log(f"演示场景：{SCENARIO_LABELS.get(scenario, scenario)}", "info")
        self._set_step(
            f"步骤 0 / {len(run.steps)}", "开始仿真",
            "H1 应用层生成消息并进入五层封装；目标路径：H1 → A → B → E → H2",
            ok=True, progress=0.0, color=ACCENT,
        )
        self._set_status("正在仿真：H1 应用层生成消息…", "run")

        if autoplay:
            self.auto_playing = True
            self._refresh_auto_button()
            self._schedule_next(360)
        else:
            self.auto_playing = False
            self._refresh_auto_button()

    # ----------------------------------------------------------- step execution
    def _execute_next_step(self) -> None:
        run = self.current_run
        if run is None or self.step_index >= len(run.steps):
            return
        step = run.steps[self.step_index]
        self.step_index += 1
        total = len(run.steps)
        done = self.step_index
        progress = done / total if total else 1.0

        if step.kind == "encap":
            self._execute_encap_step(run, step, done, total, progress)
        elif step.kind == "router":
            self._execute_router_step(run, step, done, total, progress)
        else:
            self._execute_decap_step(run, step, done, total, progress)

        if self.step_index >= len(run.steps):
            self._finish_run(run)

    def _execute_encap_step(
        self, run: DemoRun, step: DemoStep, done: int, total: int, progress: float
    ) -> None:
        encap = run.encap
        if step.layer_index > 0:
            prev_key = encap.layer_snapshots[step.layer_index - 1].key
            self.h1_stack.set_state(prev_key, "done")
        self.h1_stack.set_state(step.layer_key, "active")
        self.path_active = "H1"
        self.path_reached = ["H1"]
        self._draw_path()
        self.detail_view.show_layers(
            encap.layer_snapshots, focus_key=step.layer_key,
            context_label="H1 发送端 · 五层封装",
        )
        key = step.layer_key
        if key == "application":
            self._log(
                f"[H1] 应用层：生成消息 #{encap.message.message_id}「{encap.message.content}」，"
                f"UTF-8 编码为 {len(encap.app_data)} 字节", "layer",
            )
        elif key == "transport":
            self._log(
                f"[H1] 运输层：TCP 首部 {encap.tcp.header_length} 字节 + 数据 "
                f"{len(encap.tcp.payload)} 字节 = {len(encap.tcp.to_bytes(run.config.src_ip, run.config.dst_ip))} 字节，"
                f"校验和 0x{encap.tcp.checksum:04X}", "layer",
            )
        elif key == "network":
            self._log(
                f"[H1] 网络层：IPv4 首部 20 字节 + TCP 报文段 {len(encap.ipv4.payload)} 字节，"
                f"总长度 {encap.ipv4.total_length}，TTL={encap.ipv4.ttl}，"
                f"首部校验和 0x{encap.ipv4.checksum:04X}", "layer",
            )
        elif key == "data_link":
            self._log(
                f"[H1] 数据链路层：源 MAC {encap.ethernet.src_mac} → 目的 MAC "
                f"{encap.ethernet.dst_mac}，帧长 {len(encap.frame_bytes)} 字节，"
                f"FCS 0x{encap.ethernet.fcs:08X}", "layer",
            )
        else:
            self._log(
                f"[H1] 物理层：{len(encap.frame_bytes)} 字节 → {len(encap.bitstream)} bit 比特流",
                "layer",
            )
        self._set_step(
            f"步骤 {done} / {total}", step.title, step.detail,
            ok=True, progress=progress, color=ACCENT,
        )
        self._set_status(step.title, "run")

    def _execute_router_step(
        self, run: DemoRun, step: DemoStep, done: int, total: int, progress: float
    ) -> None:
        hop = run.hops[step.hop_index]
        self.h1_stack.set_all_done()
        if step.node not in self.path_reached:
            self.path_reached.append(step.node)
        if step.ok:
            self.path_active = step.node
            self.path_failed = ""
            self.detail_view.show_router_hops(
                run.hops[:step.hop_index + 1],
                context_label=f"逐跳转发 · 第 {step.hop_index + 1} 跳 / 共 {len(run.hops)} 跳",
            )
            decision = hop.decision
            self._log(
                f"[路由器 {hop.router_id}] FCS 0x{hop.frame_before.fcs:08X} 与 IPv4 首部校验和 "
                f"0x{hop.checksum_before:04X} 通过；TTL {hop.ttl_before} → {hop.ttl_after}，"
                f"首部校验和 0x{hop.checksum_before:04X} → 0x{hop.checksum_after:04X}", "layer",
            )
            self._log(
                f"[路由器 {hop.router_id}] 下一跳 {decision.next_hop_ip}（{decision.out_interface}）；"
                f"源 MAC {hop.src_mac_after} → 目的 MAC {hop.dst_mac_after}，"
                f"新 FCS 0x{hop.frame_after.fcs:08X}", "info",
            )
            self._set_step(
                f"步骤 {done} / {total}", step.title, step.detail,
                ok=True, progress=progress, color=ACCENT,
            )
            self._set_status(step.title, "run")
        else:
            self.path_active = ""
            self.path_failed = step.node
            self.detail_view.show_router_hops(
                run.hops[:step.hop_index + 1],
                context_label=f"逐跳转发 · 第 {step.hop_index + 1} 跳 / 共 {len(run.hops)} 跳",
            )
            self._log(f"[路由器 {hop.router_id}] 丢弃数据报：{hop.drop_reason}", "err")
            self._set_step(
                f"步骤 {done} / {total}", step.title, step.detail,
                ok=False, progress=progress, color=RED,
            )
            self._set_status(f"路由器 {hop.router_id} 丢弃数据报：{hop.drop_reason}", "error")
        self._draw_path()

    def _execute_decap_step(
        self, run: DemoRun, step: DemoStep, done: int, total: int, progress: float
    ) -> None:
        dec = run.decap
        if dec is None:
            return
        self.h1_stack.set_all_done()
        snap = dec.layer_snapshots[step.layer_index]
        if step.layer_index > 0:
            prev = dec.layer_snapshots[step.layer_index - 1]
            if prev.ok:
                self.h2_stack.set_state(prev.key, "done")
        self.h2_stack.set_state(step.layer_key, "active" if step.ok else "error")
        if "H2" not in self.path_reached:
            self.path_reached.append("H2")
        self.path_active = "" if not step.ok else "H2"
        self.path_failed = "H2" if not step.ok else ""
        self._draw_path()
        self.detail_view.show_layers(
            dec.layer_snapshots, focus_key=step.layer_key,
            context_label="H2 接收端 · 五层解封装",
        )

        key = step.layer_key
        if step.ok:
            if key == "physical":
                self._log(
                    f"[H2] 物理层：接收 {len(dec.bitstream)} bit 比特流 → 还原 "
                    f"{len(dec.frame_bytes)} 字节以太网帧", "layer",
                )
            elif key == "data_link":
                self._set_rx_checks(True, None, None)
                self._log(
                    f"[H2] 数据链路层：FCS 0x{dec.ethernet.fcs:08X} 校验通过，剥离以太网首部，"
                    f"提取 IPv4 数据报 {len(dec.ethernet.payload)} 字节", "layer",
                )
            elif key == "network":
                self._set_rx_checks(True, True, None)
                self._log(
                    f"[H2] 网络层：IPv4 首部校验和 0x{dec.ipv4.checksum:04X} 通过，"
                    f"目的 IP {dec.ipv4.dst_ip} 匹配接收主机，提取 TCP 报文段 "
                    f"{len(dec.ipv4.payload)} 字节", "layer",
                )
            elif key == "transport":
                self._set_rx_checks(True, True, True)
                self._log(
                    f"[H2] 运输层：TCP 校验和 0x{dec.tcp.checksum:04X} 通过（伪首部 + 首部 + 数据），"
                    f"提取应用数据 {len(dec.tcp.payload)} 字节", "layer",
                )
            elif key == "application":
                self._set_rx_checks(True, True, True)
                msg = dec.message
                now = datetime.now().strftime("%H:%M:%S")
                self.chat_view.add_message("in", "H1", "H2", msg.content, status="已送达", timestamp=now)
                if self.current_out_idx is not None:
                    self.chat_view.update_status(self.current_out_idx, "已送达")
                self.received_count += 1
                self.rx_count_label.configure(text=f"{self.received_count} 条")
                self.rx_preview.configure(text=f"最新消息：「{msg.content}」", fg=TEXT)
                self.delivered = True
                self._log(f"[H2] 应用层：UTF-8 解码成功，还原并显示消息「{msg.content}」", "ok")
            self._set_step(
                f"步骤 {done} / {total}", step.title, step.detail,
                ok=True, progress=progress, color=ACCENT,
            )
            self._set_status(step.title, "run")
        else:
            if key == "data_link":
                self._set_rx_checks(False, None, None)
            elif key == "network":
                self._set_rx_checks(True, False, None)
            elif key == "transport":
                self._set_rx_checks(True, True, False)
            self._log(f"[H2] {snap.name}处理失败：{snap.error or snap.summary}", "err")
            self._set_step(
                f"步骤 {done} / {total}", step.title, step.detail,
                ok=False, progress=progress, color=RED,
            )
            self._set_status(f"H2 {snap.name}处理失败：{snap.error or snap.summary}", "error")

    def _finish_run(self, run: DemoRun) -> None:
        self._stop_timer()
        self.auto_playing = False
        self.completed = True
        self._refresh_auto_button()
        total = len(run.steps)

        if run.ok:
            self.h1_stack.set_all_done()
            self.h2_stack.set_all_done()
            self.path_reached = list(ALL_PATH)
            self.path_active = ""
            self.path_failed = ""
            self._draw_path()
            self._set_rx_checks(True, True, True)
            if self.current_out_idx is not None:
                self.chat_view.update_status(self.current_out_idx, "已送达")
            final_ttl = run.hops[-1].ttl_after if run.hops else run.config.ttl
            self._set_step(
                f"步骤 {total} / {total}", "端到端通信完成",
                f"消息经 {len(run.hops)} 台路由器转发（TTL {run.config.ttl} → {final_ttl}），H2 已还原并显示聊天消息",
                ok=True, progress=1.0, color=GREEN,
            )
            self._set_status(
                f"传输完成 · 消息已送达 H2 · 经过 {len(run.hops)} 台路由器 · 最终 TTL={final_ttl}",
                "ok",
            )
            self._log(
                f"端到端通信成功：消息已送达 H2，最终 TTL = {final_ttl}（共 {total} 个仿真步骤）",
                "ok",
            )
        else:
            self.h1_stack.set_all_done()
            if self.current_out_idx is not None:
                self.chat_view.update_status(self.current_out_idx, "传输失败")
            self.chat_view.add_notice(f"传输失败：{run.error}", level="error")
            # 失败节点在路径条上保持高亮；H2 失败层已由步骤处理函数标红
            if run.decap is not None and not run.decap.success:
                self.path_failed = "H2"
                self.path_active = ""
                self._draw_path()
            self._set_step(
                f"步骤 {total} / {total}", "仿真结束：传输失败", run.error,
                ok=False, progress=1.0, color=RED,
            )
            self._set_status(f"传输失败：{run.error}", "error")
            self._log(f"端到端通信失败：{run.error}", "err")

    def _on_close(self) -> None:
        self._cancel_autostart()
        self._stop_timer()
        self.destroy()


def run_app(auto_start: bool = True) -> None:
    app = MemberAApp(auto_start=auto_start)
    app.mainloop()
