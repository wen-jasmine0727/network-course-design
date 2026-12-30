"""成员 A 可视化界面主题与基础绘图工具。"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

# 配色：深色网络实验室风格
BG = "#0A1120"
PANEL = "#101A2C"
PANEL_2 = "#142138"
PANEL_3 = "#1A2B45"
PANEL_INPUT = "#0B1526"
BORDER = "#253A58"
BORDER_SOFT = "#1C2D47"

TEXT = "#E8F0FA"
TEXT_DIM = "#A9BAD0"
MUTED = "#7C90AA"

ACCENT = "#38BDF8"
ACCENT_DEEP = "#0EA5E9"
ACCENT_2 = "#818CF8"
GREEN = "#34D399"
AMBER = "#FBBF24"
RED = "#F87171"
RED_BG = "#2A1620"
GREEN_BG = "#102E29"

UI_FAMILY = "Microsoft YaHei UI"
MONO_FAMILY = "Consolas"

LAYER_ORDER = ["application", "transport", "network", "data_link", "physical"]
LAYER_NAMES = {
    "application": "应用层",
    "transport": "运输层",
    "network": "网络层",
    "data_link": "数据链路层",
    "physical": "物理层",
}
LAYER_PROTOCOLS = {
    "application": "Application",
    "transport": "TCP",
    "network": "IPv4",
    "data_link": "Ethernet II",
    "physical": "Bitstream",
}
LAYER_SUBTITLES = {
    "application": "聊天消息 · UTF-8 字节流",
    "transport": "TCP 报文段 · 首部 + 数据",
    "network": "IPv4 数据报 · 首部 + 校验和",
    "data_link": "以太网帧 · MAC + FCS",
    "physical": "二进制比特流 · 0 / 1",
}
LAYER_COLORS = {
    "application": "#60A5FA",
    "transport": "#34D399",
    "network": "#FBBF24",
    "data_link": "#FB923C",
    "physical": "#A78BFA",
}
LAYER_ACTIVE_BG = {
    "application": "#16294A",
    "transport": "#12332E",
    "network": "#332A14",
    "data_link": "#35241A",
    "physical": "#241F3E",
}


def ui_font(size: int = 10, bold: bool = False):
    return (UI_FAMILY, size, "bold") if bold else (UI_FAMILY, size)


def mono_font(size: int = 9, bold: bool = False):
    return (MONO_FAMILY, size, "bold") if bold else (MONO_FAMILY, size)


def rounded_rect_points(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    """返回 Canvas smooth polygon 近似圆角矩形的顶点列表。"""
    r = min(r, (x2 - x1) / 2, (y2 - y1) / 2)
    return [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]


def create_rounded_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kwargs):
    return canvas.create_polygon(rounded_rect_points(x1, y1, x2, y2, r), smooth=True, **kwargs)


def apply_ttk_style(widget: tk.Misc) -> None:
    """统一配置 ttk 控件（Treeview / Combobox / Scrollbar）的深色样式。"""
    from tkinter import ttk

    style = ttk.Style(widget)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(
        "Detail.Treeview",
        background=PANEL_2,
        fieldbackground=PANEL_2,
        foreground=TEXT,
        bordercolor=BORDER,
        lightcolor=PANEL_2,
        darkcolor=PANEL_2,
        rowheight=25,
        font=ui_font(9),
        relief="flat",
    )
    style.configure(
        "Detail.Treeview.Heading",
        background=PANEL_3,
        foreground=TEXT_DIM,
        bordercolor=BORDER,
        lightcolor=PANEL_3,
        darkcolor=PANEL_3,
        relief="flat",
        font=ui_font(9, True),
        padding=(4, 5),
    )
    style.map(
        "Detail.Treeview",
        background=[("selected", "#1E3A5F")],
        foreground=[("selected", "#FFFFFF")],
    )
    style.map(
        "Detail.Treeview.Heading",
        background=[("active", PANEL_3)],
        foreground=[("active", TEXT)],
    )
    style.configure(
        "Dark.TCombobox",
        fieldbackground=PANEL_2,
        background=PANEL_2,
        foreground=TEXT,
        arrowcolor=TEXT_DIM,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        padding=(8, 5),
        relief="flat",
    )
    style.map(
        "Dark.TCombobox",
        fieldbackground=[("readonly", PANEL_2), ("disabled", PANEL_2)],
        foreground=[("readonly", TEXT)],
        selectbackground=[("readonly", PANEL_2)],
        selectforeground=[("readonly", TEXT)],
        bordercolor=[("focus", ACCENT), ("hover", "#36506F")],
    )
    style.configure(
        "Dark.Vertical.TScrollbar",
        background=PANEL_3,
        troughcolor=PANEL_2,
        bordercolor=PANEL_2,
        arrowcolor=TEXT_DIM,
        lightcolor=PANEL_3,
        darkcolor=PANEL_3,
        relief="flat",
        width=10,
    )
    style.map("Dark.Vertical.TScrollbar", background=[("active", "#2A4266")])
    style.configure(
        "Dark.Horizontal.TScrollbar",
        background=PANEL_3,
        troughcolor=PANEL_2,
        bordercolor=PANEL_2,
        arrowcolor=TEXT_DIM,
        lightcolor=PANEL_3,
        darkcolor=PANEL_3,
        relief="flat",
        width=9,
    )


def make_button(
    parent: tk.Misc,
    text: str,
    command,
    *,
    kind: str = "secondary",
    font_size: int = 9,
    bold: bool = True,
    padx: int = 14,
    pady: int = 7,
    width: int | None = None,
) -> tk.Button:
    """创建扁平化按钮，并附带悬停高亮效果。"""
    if kind == "primary":
        bg, fg, hover, active_bg = ACCENT_DEEP, "#04101F", ACCENT, "#7DD3FC"
    elif kind == "ghost":
        bg, fg, hover, active_bg = PANEL_2, TEXT_DIM, PANEL_3, PANEL_3
    else:
        bg, fg, hover, active_bg = PANEL_2, TEXT, "#22395C", "#22395C"
    btn = tk.Button(
        parent, text=text, command=command, bg=bg, fg=fg,
        activebackground=active_bg, activeforeground=fg,
        relief="flat", bd=0, highlightthickness=0,
        font=ui_font(font_size, bold), padx=padx, pady=pady,
        cursor="hand2", takefocus=0,
    )
    if width is not None:
        btn.configure(width=width)
    btn.bind("<Enter>", lambda _e: btn.configure(bg=hover))
    btn.bind("<Leave>", lambda _e: btn.configure(bg=bg))
    return btn
