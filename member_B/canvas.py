"""按任务书的相对位置绘制网络；标记真实经过的每条链路。"""
import tkinter as tk

from member_A.visualization.theme import (
    ACCENT, GREEN, PANEL, PANEL_2, RED, TEXT, TEXT_DIM, create_rounded_rect, mono_font,
)
from .topology import LINKS, ROUTERS

LAYOUT = {
    "H1": (.065, .64), "A": (.265, .64), "B": (.435, .25),
    "C": (.505, .83), "D": (.690, .14), "E": (.760, .58), "H2": (.935, .58),
}


class TopologyCanvas(tk.Canvas):
    def __init__(self, parent, select, toggle):
        super().__init__(parent, bg=PANEL, highlightthickness=0, width=1, height=1)
        self.select, self.toggle = select, toggle
        self.selected = "A"
        self.active = ""
        self.path = []
        self.down = set()
        self.flight = None
        self.progress = 0
        self.fault = False
        self.bind("<Configure>", lambda _: self.draw())
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._hover)

    def _target(self, event):
        for item in reversed(self.find_overlapping(event.x-3, event.y-3, event.x+3, event.y+3)):
            for tag in self.gettags(item):
                if tag in ROUTERS or tag in LINKS:
                    return tag
        return ""

    def _hover(self, event):
        self.configure(cursor="hand2" if self._target(event) else "")

    def _click(self, event):
        tag = self._target(event)
        if tag in ROUTERS:
            self.select(tag)
        elif tag in LINKS:
            self.toggle(tag)

    def draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 10 or h < 10:
            return
        for x in range(14, w, 22):
            for y in range(12, h, 22):
                self.create_line(x, y, x+2, y, fill="#22344C")
        self.xy = {k: (round(x*w), round(y*h)) for k, (x, y) in LAYOUT.items()}
        used = {frozenset(pair) for pair in zip(self.path, self.path[1:])}
        for link in LINKS:
            a, b = link.split("-")
            x, y = self.xy[a]
            u, v = self.xy[b]
            failed = link in self.down
            passed = frozenset((a, b)) in used
            moving = self.flight and set(self.flight) == {a, b}
            color = RED if failed else ACCENT if moving else GREEN if passed else "#415D80"
            self.create_line(x, y, u, v, fill=color, width=3 if moving or passed else 2,
                             dash=(6, 5) if failed else (), tags=link)
            cx, cy = (x+u)/2, (y+v)/2
            label = "× " + link if failed else link
            half = 24 if failed else 18
            create_rounded_rect(self, cx-half, cy-9, cx+half, cy+9, 6, fill=PANEL_2,
                                outline=color, tags=link)
            self.create_text(cx, cy, text=label, fill=color if (failed or moving or passed)
                             else TEXT_DIM, font=mono_font(9, True), tags=link)
        for name, (x, y) in self.xy.items():
            color = RED if self.fault and name == self.active else (
                ACCENT if name == self.active else GREEN if name in self.path else TEXT_DIM)
            if name in ROUTERS:
                if name == self.selected:
                    self.create_oval(x-24, y-24, x+24, y+24, outline=ACCENT, width=2, tags=name)
                self.create_oval(x-18, y-18, x+18, y+18, fill="#1A3D60" if name == self.selected
                                 else PANEL_2, outline=color, width=2, tags=name)
            else:
                create_rounded_rect(self, x-22, y-16, x+22, y+14, 6,
                                    fill=PANEL_2, outline=color, width=2)
                self.create_line(x, y+14, x, y+20, fill=color, width=2)
                self.create_line(x-10, y+20, x+10, y+20, fill=color, width=2)
            self.create_text(x, y-1, text=name, fill=TEXT, font=mono_font(13, True), tags=name)
        self.animate(self.progress)

    def animate(self, fraction):
        self.progress = fraction
        self.delete("packet")
        if not self.flight or not hasattr(self, "xy"):
            return
        a, b = self.flight
        x, y = self.xy[a]
        u, v = self.xy[b]
        t = .14 + .72 * fraction
        x, y = x+(u-x)*t, y+(v-y)*t
        self.create_oval(x-10, y-10, x+10, y+10, fill="#18517C", outline=ACCENT, tags="packet")
        self.create_rectangle(x-6, y-4, x+6, y+4, fill="#E0F8FF", outline="", tags="packet")
        self.create_line(x-6, y-4, x, y, x+6, y-4, fill="#125587", tags="packet")
