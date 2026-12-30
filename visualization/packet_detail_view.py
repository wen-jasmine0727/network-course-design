"""报文详情面板：按层展示协议字段，右侧同步显示 HEX / BIN 原始数据。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..models import ForwardResult, LayerSnapshot
from ..utils.formatting import format_binary, format_bitstream_lines, format_hexdump
from .theme import (
    ACCENT,
    BORDER,
    BORDER_SOFT,
    MUTED,
    PANEL,
    PANEL_2,
    PANEL_3,
    RED,
    TEXT,
    TEXT_DIM,
    apply_ttk_style,
    mono_font,
    ui_font,
)

TABS = [
    ("application", "应用层"),
    ("transport", "运输层"),
    ("network", "网络层"),
    ("data_link", "数据链路层"),
    ("physical", "物理层"),
    ("router", "逐跳转发"),
]


class PacketDetailView(tk.Frame):
    """底部报文详情区：左侧字段表，右侧十六进制 / 二进制原始数据。"""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(
            parent, bg=PANEL, highlightbackground=BORDER, highlightthickness=1
        )
        apply_ttk_style(self)
        self._snapshots: dict[str, LayerSnapshot] = {}
        self._hops: list[ForwardResult] = []
        self._current_tab = "application"
        self._raw_mode = "hex"
        self._raw_bytes = b""
        self._raw_bits = ""
        self._context_text = "等待仿真数据"
        self._tab_buttons: dict[str, tk.Button] = {}

        # 顶部页签栏
        top = tk.Frame(self, bg=PANEL)
        top.pack(fill="x", padx=10, pady=(8, 6))
        tabs_box = tk.Frame(top, bg=PANEL)
        tabs_box.pack(side="left")
        for key, label in TABS:
            btn = tk.Button(
                tabs_box, text=label, command=lambda k=key: self._select_tab(k),
                bg=PANEL, fg=TEXT_DIM, activebackground=PANEL_2,
                activeforeground=ACCENT, relief="flat", bd=0, highlightthickness=0,
                font=ui_font(9, True), padx=11, pady=5, cursor="hand2", takefocus=0,
            )
            btn.pack(side="left", padx=(0, 3))
            self._tab_buttons[key] = btn
        self.context_label = tk.Label(
            top, text=self._context_text, bg=PANEL, fg=MUTED, font=ui_font(8)
        )
        self.context_label.pack(side="right", padx=(8, 2))

        # 内容区：左表右原始数据
        content = tk.Frame(self, bg=PANEL)
        content.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        content.grid_rowconfigure(0, weight=1)
        content.grid_columnconfigure(0, weight=3, uniform="detail_cols")
        content.grid_columnconfigure(1, weight=2, uniform="detail_cols")

        left = tk.Frame(content, bg=PANEL)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        left.grid_rowconfigure(0, weight=1)
        left.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            left, show="headings", style="Detail.Treeview", height=6
        )
        tree_y = ttk.Scrollbar(
            left, orient="vertical", command=self.tree.yview,
            style="Dark.Vertical.TScrollbar",
        )
        tree_x = ttk.Scrollbar(
            left, orient="horizontal", command=self.tree.xview,
            style="Dark.Horizontal.TScrollbar",
        )
        self.tree.configure(yscrollcommand=tree_y.set, xscrollcommand=tree_x.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        tree_y.grid(row=0, column=1, sticky="ns")
        tree_x.grid(row=1, column=0, sticky="ew")
        self.tree.tag_configure("error", foreground="#FECACA", background="#3A1B25")
        self.tree.tag_configure("normal", foreground=TEXT)

        right = tk.Frame(content, bg=PANEL)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        raw_bar = tk.Frame(right, bg=PANEL)
        raw_bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        self.raw_title = tk.Label(
            raw_bar, text="原始字节", bg=PANEL, fg=TEXT_DIM, font=ui_font(8, True)
        )
        self.raw_title.pack(side="left")
        self._mode_buttons: dict[str, tk.Button] = {}
        for mode, label in (("bin", "BIN"), ("hex", "HEX")):
            btn = tk.Button(
                raw_bar, text=label, command=lambda m=mode: self._set_raw_mode(m),
                relief="flat", bd=0, highlightthickness=0, font=mono_font(8, True),
                padx=8, pady=2, cursor="hand2", takefocus=0,
            )
            btn.pack(side="right", padx=(4, 0))
            self._mode_buttons[mode] = btn

        self.raw_text = tk.Text(
            right, bg="#0B1424", fg="#C7D9F0", insertbackground=ACCENT,
            selectbackground="#1E3A5F", relief="flat", bd=0, wrap="none",
            font=mono_font(9), padx=10, pady=8, height=6,
            highlightthickness=1, highlightbackground=BORDER_SOFT,
        )
        raw_y = ttk.Scrollbar(
            right, orient="vertical", command=self.raw_text.yview,
            style="Dark.Vertical.TScrollbar",
        )
        raw_x = ttk.Scrollbar(
            right, orient="horizontal", command=self.raw_text.xview,
            style="Dark.Horizontal.TScrollbar",
        )
        self.raw_text.configure(yscrollcommand=raw_y.set, xscrollcommand=raw_x.set)
        self.raw_text.grid(row=1, column=0, sticky="nsew")
        raw_y.grid(row=1, column=1, sticky="ns")
        raw_x.grid(row=2, column=0, sticky="ew")

        self.clear()

    # ------------------------------------------------------------------ API
    def clear(self) -> None:
        self._snapshots = {}
        self._hops = []
        self._context_text = "等待仿真数据"
        self.context_label.configure(text=self._context_text)
        self._select_tab("application")

    def show_layers(
        self,
        layers: list[LayerSnapshot],
        focus_key: str | None = None,
        context_label: str = "",
    ) -> None:
        self._snapshots = {snap.key: snap for snap in layers}
        if context_label:
            self._context_text = context_label
            self.context_label.configure(text=self._context_text)
        target = focus_key if focus_key in self._snapshots else self._current_tab
        if target == "router" or target not in self._snapshots:
            target = "application"
        self._select_tab(target)

    def show_router_hops(
        self, hops: list[ForwardResult], context_label: str = ""
    ) -> None:
        self._hops = list(hops)
        if context_label:
            self._context_text = context_label
            self.context_label.configure(text=self._context_text)
        self._select_tab("router")

    # -------------------------------------------------------------- tab logic
    def _select_tab(self, key: str) -> None:
        self._current_tab = key
        for tab_key, btn in self._tab_buttons.items():
            if tab_key == key:
                btn.configure(bg=PANEL_2, fg=ACCENT)
            else:
                btn.configure(bg=PANEL, fg=TEXT_DIM)
        if key == "router":
            self._render_router()
        else:
            self._render_layer(key)

    def _set_raw_mode(self, mode: str) -> None:
        self._raw_mode = mode
        self._render_raw()

    def _update_mode_buttons(self) -> None:
        for mode, btn in self._mode_buttons.items():
            if mode == self._raw_mode:
                btn.configure(bg=ACCENT, fg="#04101F")
            else:
                btn.configure(bg=PANEL_2, fg=TEXT_DIM)

    # ------------------------------------------------------------ table layout
    def _configure_columns(self, columns: list[tuple]) -> None:
        self.tree.delete(*self.tree.get_children())
        self.tree.configure(columns=[col[0] for col in columns])
        for col_id, heading, width, stretch, anchor in columns:
            self.tree.heading(col_id, text=heading, anchor="w")
            self.tree.column(
                col_id, width=width, minwidth=48, stretch=stretch, anchor=anchor
            )

    def _render_layer(self, key: str) -> None:
        snapshot = self._snapshots.get(key)
        columns = [
            ("field", "字段", 112, False, "w"),
            ("bits", "长度", 68, False, "center"),
            ("value", "数值", 218, False, "w"),
            ("meaning", "含义 / 说明", 320, True, "w"),
        ]
        self._configure_columns(columns)
        if snapshot is None:
            self.tree.insert(
                "", "end",
                values=("—", "—", "等待该层数据处理", "发送消息后，此处显示真实协议字段"),
                tags=("normal",),
            )
            self._set_raw(b"", "", "原始数据 · 等待仿真")
            self._raw_mode = "hex"
            self._update_mode_buttons()
            self._render_raw(placeholder=True)
            return

        error_row = not snapshot.ok
        for field in snapshot.fields:
            tag = "error" if error_row or field.name in ("错误", "校验结果") else "normal"
            self.tree.insert(
                "", "end", values=(field.name, field.bits, field.value, field.meaning),
                tags=(tag,),
            )
        if snapshot.checks:
            self.tree.insert(
                "", "end", values=("校验 / 检查", "—", "  ·  ".join(snapshot.checks), "本层处理结果与校验状态"),
                tags=("normal",),
            )

        if key == "physical" and snapshot.bits:
            self._raw_mode = "bin"
        else:
            self._raw_mode = "hex"
        self._update_mode_buttons()
        bits = snapshot.bits
        title_bits = f" · {len(bits)} bit" if bits else ""
        self._set_raw(
            snapshot.raw, bits,
            f"{snapshot.name} · 原始数据{title_bits}（{len(snapshot.raw)} 字节）",
        )
        self._render_raw()

    def _render_router(self) -> None:
        hops = self._hops
        if not hops:
            self._configure_columns([
                ("item", "对比项", 150, False, "w"),
                ("value", "处理结果", 420, True, "w"),
            ])
            self.tree.insert(
                "", "end", values=("—", "暂无路由器处理记录"), tags=("normal",)
            )
            self._raw_mode = "hex"
            self._update_mode_buttons()
            self._set_raw(b"", "", "路由器处理前后报文对比 · 等待转发")
            self._render_raw(placeholder=True)
            return

        columns = [("item", "对比项", 142, False, "w")]
        for idx, hop in enumerate(hops):
            columns.append((f"hop{idx}", f"路由器 {hop.router_id}", 188, True, "w"))
        self._configure_columns(columns)

        rows: list[tuple[str, list[str]]] = []
        rows.append((
            "处理结果",
            ["转发成功" if hop.accepted else f"丢弃：{hop.drop_reason}" for hop in hops],
        ))
        rows.append((
            "入帧 MAC（源 → 目的）",
            [f"{hop.src_mac_before} → {hop.dst_mac_before}" for hop in hops],
        ))
        rows.append((
            "出帧 MAC（源 → 目的）",
            [
                f"{hop.src_mac_after} → {hop.dst_mac_after}" if hop.accepted else "—"
                for hop in hops
            ],
        ))
        rows.append((
            "TTL 变化",
            [
                f"{hop.ttl_before} → {hop.ttl_after}" if hop.accepted
                else f"{hop.ttl_before} → 0（丢弃）"
                for hop in hops
            ],
        ))
        rows.append((
            "IPv4 首部校验和",
            [
                f"0x{hop.checksum_before:04X} → 0x{hop.checksum_after:04X}" if hop.accepted
                else f"0x{hop.checksum_before:04X}（未重算）"
                for hop in hops
            ],
        ))
        rows.append((
            "IP 地址（保持不变）",
            [
                f"{hop.ip_before.src_ip} → {hop.ip_before.dst_ip}" if hop.ip_before else "—"
                for hop in hops
            ],
        ))
        rows.append((
            "下一跳 / 出接口",
            [
                f"{hop.decision.next_hop_ip} / {hop.decision.out_interface}"
                if hop.accepted and hop.decision else "—"
                for hop in hops
            ],
        ))
        rows.append((
            "新帧 FCS",
            [
                f"0x{hop.frame_after.fcs:08X}" if hop.accepted and hop.frame_after else "—"
                for hop in hops
            ],
        ))
        for label, values in rows:
            tag = "error" if label == "处理结果" and any(not hop.accepted for hop in hops) else "normal"
            self.tree.insert("", "end", values=[label, *values], tags=(tag,))

        latest = hops[-1]
        if latest.accepted and latest.output_frame:
            raw = latest.output_frame
            title = f"最新出帧 · 路由器 {latest.router_id} 重封装后的以太网帧（{len(raw)} 字节）"
        else:
            raw = latest.input_frame
            title = f"入帧 · 路由器 {latest.router_id} 收到但未转发的以太网帧（{len(raw)} 字节）"
        self._raw_mode = "hex"
        self._update_mode_buttons()
        self._set_raw(raw, "", title)
        self._render_raw()

    # ------------------------------------------------------------- raw viewer
    def _set_raw(self, data: bytes, bits: str, title: str) -> None:
        self._raw_bytes = data or b""
        self._raw_bits = bits or ""
        self.raw_title.configure(text=title)

    def _render_raw(self, placeholder: bool = False) -> None:
        if placeholder:
            text = "(等待仿真数据)"
        elif self._raw_mode == "bin":
            if self._raw_bits:
                text = format_bitstream_lines(self._raw_bits, bytes_per_line=6)
            elif self._raw_bytes:
                text = format_binary(self._raw_bytes, per_line=6)
            else:
                text = "(无二进制数据)"
        else:
            text = format_hexdump(self._raw_bytes, width=12) if self._raw_bytes else "(无原始字节)"
        self.raw_text.configure(state="normal")
        self.raw_text.delete("1.0", "end")
        self.raw_text.insert("1.0", text)
        self.raw_text.configure(state="disabled")
        self.raw_text.yview_moveto(0.0)
        self.raw_text.xview_moveto(0.0)
