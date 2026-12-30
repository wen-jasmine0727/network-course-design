"""成员 B 集成界面。RIP 与数据帧共用一个可暂停的 Tk 定时器。"""
from ipaddress import IPv4Address
import time
import tkinter as tk
from tkinter import ttk

from member_A.errors import ProtocolError
from member_A.visualization.chat_view import ChatView
from member_A.visualization.packet_detail_view import PacketDetailView
from member_A.visualization.theme import (
    ACCENT, AMBER, BG, BORDER, GREEN, MUTED, PANEL, PANEL_2, PANEL_3, RED,
    LAYER_ORDER, LAYER_NAMES, LAYER_COLORS,
    TEXT, TEXT_DIM, apply_ttk_style, make_button, ui_font,
)
from .canvas import TopologyCanvas
from .engine import Transmission
from .rip import RipNetwork
from .topology import NETWORKS, PORTS, ROUTERS


def label(parent, text, color=TEXT, size=9, bold=False):
    return tk.Label(parent, text=text, fg=color, bg=parent["bg"], font=ui_font(size, bold),
                    bd=0, padx=0, pady=0, anchor="w")


def combo(parent, values, width, default=0):
    box = ttk.Combobox(parent, state="readonly", values=values, width=width,
                       style="Dark.TCombobox", font=ui_font(9))
    box.current(default)
    return box


def table(parent, columns):
    frame = tk.Frame(parent, bg=PANEL)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=[name for name, _ in columns], show="headings",
                        style="Rip.Treeview", height=1, selectmode="browse")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview,
                           style="Dark.Vertical.TScrollbar")
    scroll.pack(side="right", fill="y")
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(fill="both", expand=True)
    for name, width in columns:
        tree.heading(name, text=name, anchor="center")
        tree.column(name, width=width, minwidth=36, anchor="center", stretch=True)
    for tag, color in (("down", RED), ("changed", AMBER), ("up", GREEN), ("current", ACCENT)):
        tree.tag_configure(tag, foreground=color)
    return tree


class Lab(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("计算机网络课程设计   /   协议封装与解封装仿真系统")
        self.configure(bg=BG)
        self.tk.call("tk", "scaling", min(float(self.tk.call("tk", "scaling")), 1.42))
        w, h = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1480, w-38)}x{min(920, h-90)}+{max(4, (w-1480)//2)}+{max(4, (h-945)//2)}")
        self.minsize(1040, 635)
        self.option_add("*TCombobox*Listbox.font", ui_font(9))
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=3, minsize=270)
        self.rowconfigure(3, weight=2, minsize=185)
        apply_ttk_style(self)
        self._toolbar()
        self._network_panel()
        self._inspector()
        style = ttk.Style(self)
        style.configure("Rip.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        borderwidth=0, lightcolor=PANEL, darkcolor=PANEL, bordercolor=PANEL, rowheight=21, font=ui_font(9))
        style.configure("Rip.Treeview.Heading", background=PANEL_3, foreground=TEXT_DIM,
                        font=ui_font(9, True), padding=(1, 3), borderwidth=0)
        style.map("Rip.Treeview", background=[("selected", "#234669")])
        self.timer = None
        self.running = False
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.reset()

    def _toolbar(self):
        bar = tk.Frame(self, bg=BG)
        bar.grid(row=0, column=0, sticky="ew", padx=14, pady=11)
        label(bar, "网络仿真实验台", TEXT, 14, True).pack(side="left", padx=(0, 14))
        self.direction = combo(bar, ["H1 → H2", "H2 → H1"], 9)
        self.direction.pack(side="left")
        self.play_button = make_button(bar, "发送", self.play, kind="primary", width=5, padx=9)
        self.step_button = make_button(bar, "单步", self.step, padx=11)
        self.speed = combo(bar, ["0.5×", "1×", "2×", "4×"], 5, 1)
        self.scenario = combo(bar, ["正常通信", "TTL 耗尽", "CRC 差错"], 10)
        for child in (make_button(bar, "重置", self.reset, padx=11), self.speed, self.step_button,
                      self.play_button, self.scenario):
            child.pack(side="right", padx=(7, 0))
        self.message = tk.Entry(bar, bg=PANEL_2, fg=TEXT, insertbackground=ACCENT,
                                font=ui_font(10), relief="flat", highlightbackground=BORDER,
                                highlightthickness=1, highlightcolor=ACCENT, width=12)
        self.message.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=6)
        self.message.bind("<Return>", lambda _: self.play() if not self.active else None)

    def _network_panel(self):
        body = tk.Frame(self, bg=BG)
        body.grid(row=1, column=0, sticky="nsew", padx=14)
        body.columnconfigure(0, weight=3, minsize=530)
        body.columnconfigure(1, weight=2, minsize=460)
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=PANEL)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        top = tk.Frame(left, bg=PANEL)
        top.pack(fill="x", padx=13, pady=(9, 2))
        label(top, "网络拓扑", TEXT, 11, True).pack(side="left")
        label(top, "单击路由器查表   ·   单击链路断开或恢复", TEXT_DIM).pack(side="right")
        self.path_label = label(left, "", GREEN, 10, True)
        self.path_label.pack(side="bottom", fill="x", padx=14, pady=(4, 10))
        self.map = TopologyCanvas(left, self.select, self.toggle)
        self.map.pack(fill="both", expand=True)
        right = tk.Frame(body, bg=PANEL)
        right.grid(row=0, column=1, sticky="nsew")
        head = tk.Frame(right, bg=PANEL)
        head.pack(fill="x", padx=10, pady=(7, 6))
        self.router_title = label(head, "A 路由表", TEXT, 11, True)
        self.router_title.pack(side="left")
        self.rip_status = label(head, "", GREEN, 9, True)
        self.rip_status.pack(side="left", padx=10)
        for title, handler in [("重新学习", self.restart), ("下一轮", self.one_round),
                               ("收敛", self.settle)]:
            make_button(head, title, handler, padx=7, pady=4).pack(side="right", padx=(4, 0))
        self.routes = table(right, [("目的网络", 112), ("下一跳", 102), ("出口", 65),
                                    ("距离", 52), ("状态", 69)])

    def _timeline(self, parent):
        """已走过的阶段可以点回去复查，同时保留实时转发状态。"""
        lane = tk.Frame(parent, bg=BG)
        lane.pack(fill="x", pady=(0, 5))
        self.stages = {}
        order = [("send", k) for k in LAYER_ORDER] + [("forward", "router")]
        order += [("receive", k) for k in reversed(LAYER_ORDER)]
        for i, (side, key) in enumerate(order):
            lane.columnconfigure(i, weight=1, uniform="layer")
            btn = tk.Button(lane, text=LAYER_NAMES.get(key, "逐跳转发"),
                            font=ui_font(9, True), bd=0, relief="flat", pady=4,
                            activeforeground=TEXT, activebackground=PANEL_3,
                            command=lambda s=side, k=key: self.inspect_stage(s, k))
            btn.grid(row=0, column=i, sticky="ew", padx=(0, 2))
            self.stages[side, key] = btn

    def clear_stages(self):
        self.present = {}
        for (side, key), btn in self.stages.items():
            title = LAYER_NAMES.get(key, "逐跳转发")
            if key == "application":
                title = ("封装  ›  " if side == "send" else "还原  ·  ") + title
            btn.configure(text=title, state="disabled", bg=PANEL_2, disabledforeground=MUTED, cursor="")

    def inspect_stage(self, side, key):
        self.tab("报文详情")
        self.highlight((side, key))
        if side == "forward":
            self.show_hops()
        else:
            who = self.run.source+"   /   封装" if side == "send" else self.run.target+"   /   解封装"
            self.detail.show_layers([v for (s, _), v in self.present.items() if s == side],
                                    key, who+" · "+LAYER_NAMES[key])

    def show_hops(self):
        self.detail.show_router_hops(self.run.hops, "逐跳转发")
        # 原演示只有 TTL 耗尽会丢包；动态网络还会因无路由而丢包。
        last = self.run.hops[-1]
        if not last.accepted and last.ttl_before > 1:
            for row in self.detail.tree.get_children():
                values = self.detail.tree.item(row, "values")
                if values[0] == "TTL 变化":
                    self.detail.tree.item(row, values=(*values[:-1], f"{last.ttl_before}（未转发）"))

    def update_stages(self, e):
        if e.layer:
            slot = ("send" if e.kind == "send" else "receive", e.layer.key)
            self.present[slot] = e.layer
            snapshots = [v for (s, _), v in self.present.items() if s == slot[0]]
            title = ("封装" if slot[0] == "send" else "解封装")+" · "+e.layer.name
            self.detail.show_layers(snapshots, e.layer.key, f"{e.node}   /   {title}")
        elif e.kind in ("forward", "drop") and self.run.hops:
            slot = ("forward", "router")
            self.present[slot] = None
            self.show_hops()
        else:
            return
        self.highlight(slot)

    def highlight(self, slot):
        for stage in self.present:
            color = LAYER_COLORS.get(stage[1], ACCENT)
            if (self.present[stage] and not self.present[stage].ok) or (
                    stage[0] == "forward" and not self.run.hops[-1].accepted):
                color = RED
            self.stages[stage].configure(state="normal", cursor="hand2",
                                         bg=color if stage == slot else PANEL_3,
                                         fg=BG if stage == slot else color)

    def _inspector(self):
        strip = tk.Frame(self, bg=BG)
        strip.grid(row=2, column=0, sticky="ew", padx=14, pady=7)
        self.panels, self.tabs = {}, {}
        for key in ("报文详情", "聊天记录", "事件日志", "路由变化", "接口地址"):
            button = make_button(strip, key, lambda k=key: self.tab(k), padx=10, pady=5)
            button.pack(side="left", padx=(0, 5))
            self.tabs[key] = button
            frame = tk.Frame(self, bg=PANEL)
            frame.grid(row=3, column=0, sticky="nsew", padx=14, pady=(0, 11))
            self.panels[key] = frame
        self.status = label(strip, "", ACCENT, 9, True)
        self.status.pack(side="left", fill="x", expand=True, padx=8)
        self._timeline(self.panels["报文详情"])
        self.detail = PacketDetailView(self.panels["报文详情"])
        # A 的详情组件自带一组单端页签，集成界面使用上面的双端进度条切换。
        self.detail.context_label.master.pack_forget()
        self.detail.pack(fill="both", expand=True, pady=(3, 0))
        self.chat = ChatView(self.panels["聊天记录"])
        self.chat.pack(fill="both", expand=True)
        self.log = table(self.panels["事件日志"], [("序号", 45), ("设备", 70), ("事件", 810)])
        self.history = table(self.panels["路由变化"], [("轮次", 65), ("路由器", 85), ("目的网络", 150),
                                                   ("更新前", 180), ("更新后", 180), ("原因", 180)])
        self.addresses = table(self.panels["接口地址"], [("设备", 60), ("接口", 95), ("IP 地址", 130),
                                                     ("MAC 地址", 180), ("子网", 140), ("对端", 65), ("状态", 65)])
        self.tab("报文详情")

    def tab(self, key):
        self.panels[key].tkraise()
        for k, btn in self.tabs.items():
            btn.configure(fg=ACCENT if k == key else TEXT_DIM,
                          bg=PANEL_3 if k == key else PANEL_2)

    def select(self, router):
        self.map.selected = router
        self.map.draw()
        self.refresh_table()

    def refresh_table(self):
        net, r = self.network, self.map.selected
        self.router_title.configure(text=f"{r} 路由表")
        state = "已收敛" if net.stable else "学习中"
        self.rip_status.configure(text=f"RIP  ·  {net.round} 轮  ·  {state}",
                                  fg=GREEN if net.stable else AMBER)
        self.routes.delete(*self.routes.get_children())
        changed = {x.network for x in net.changes if x.router == r}
        for subnet in sorted(NETWORKS.values()):
            route = net.tables[r].get(subnet)
            if route:
                port = route.port
                via = "直连" if route.direct else PORTS[port.peer, r].ip
                status = "直连" if route.direct else f"经 {port.peer}"
                tag = "changed" if subnet in changed else "up" if route.direct else ""
                row = (subnet, via, port.name, route.metric, status)
            else:
                tag = "down" if net.stable else ""
                row = (subnet, "—", "—", 16, "不可达" if net.stable else "待学习")
            if self.run and self.active and self.map.active == r and IPv4Address(self.run.config.dst_ip) in subnet:
                tag = "current" if route else tag
            self.routes.insert("", "end", values=row, tags=(tag,))

    def refresh_links(self):
        self.addresses.delete(*self.addresses.get_children())
        for p in PORTS.values():
            up = p.link not in self.network.down
            self.addresses.insert("", "end", values=(p.device, p.name, p.ip, p.mac, p.network,
                                  p.peer, "正常" if up else "断开"), tags=("" if up else "down",))
        self.map.down = self.network.down
        self.map.draw()

    def record(self, device, text, tag=""):
        self.serial += 1
        item = self.log.insert("", "end", values=(self.serial, device, text), tags=(tag,))
        self.log.see(item)

    def changes(self, reason):
        def desc(route):
            return f"{route.port.name}   /   距离 {route.metric}" if route else "不可达   /   16"
        for change in self.network.changes:
            row = (self.network.round, change.router, change.network, desc(change.before),
                   desc(change.after), reason)
            item = self.history.insert("", "end", values=row,
                                       tags=("changed" if change.after else "down",))
            self.history.see(item)
        self.refresh_table()

    def exchange(self):
        n = self.network
        changes = n.advance()
        self.changes("距离向量交换")
        text = f"RIP 第 {n.round} 轮，" + ("路由表稳定" if n.stable else f"更新 {len(changes)} 条路由")
        self.record("RIP", text, "up" if n.stable else "changed")
        self.status.configure(text=text, fg=GREEN if n.stable else AMBER)

    def toggle(self, link):
        up = link in self.network.down
        self.network.set_link(link, up)
        reason = f"{link} 已" + ("恢复" if up else "断开")
        self.record("链路", reason, "up" if up else "down")
        self.changes(reason)
        self.refresh_links()
        self.status.configure(text=reason + "，等待重新收敛", fg=AMBER)
        if not self.running and not self.active:
            self.settle()

    def restart(self):
        self.pause()
        self.network.restart()
        self.record("RIP", "重建直连路由表，保留当前链路状态")
        self.refresh_table()
        self.status.configure(text="仅有直连路由，点击下一轮或收敛", fg=AMBER)

    def one_round(self):
        self.pause()
        self.exchange()

    def settle(self):
        if not self.network.stable and not self.running:
            self.resume(rip_only=True)

    def reset(self):
        self.pause()
        self.active = False
        self.network = RipNetwork()
        self.buttons()
        self.direction.current(0)
        self.scenario.current(0)
        self.speed.current(1)
        self.message.delete(0, "end")
        self.message.insert(0, "您好，CQUer")
        self.serial = 0
        self.run = self.event = self.steps = None
        self.remaining = 0
        self.map.active = ""
        self.map.path = []
        self.map.fault = False
        self.map.flight = None
        self.chat.clear()
        self.detail.clear()
        self.clear_stages()
        for tree in (self.log, self.history):
            tree.delete(*tree.get_children())
        self.refresh_links()
        self.tab("报文详情")
        self.select("A")
        self.path_label.configure(text="路径  ·  等待发送", fg=TEXT_DIM)
        self.status.configure(text="从直连路由开始，自动交换距离向量", fg=TEXT_DIM)
        self.record("RIP", "初始化 5 台路由器、9 条链路")
        self.buttons()
        self.settle()

    def buttons(self):
        self.play_button.configure(text="发送" if not self.active else "暂停" if self.running else "继续")
        for box in (self.direction, self.scenario):
            box.configure(state="disabled" if self.active else "readonly")
        self.message.configure(state="readonly" if self.active else "normal",
                               readonlybackground=PANEL_2)

    def start(self):
        text = self.message.get()
        if not text.strip() or len(text.encode("utf-8")) > 1460:
            self.status.configure(text="请输入非空消息，UTF-8 长度不超过 1460 字节", fg=RED)
            return False
        try:
            self.run = Transmission(self.network, text, source=self.direction.get()[:2],
                                    ttl=1 if self.scenario.current() == 1 else 64,
                                    corrupt=self.scenario.current() == 2)
        except (ProtocolError, ValueError) as exc:
            self.status.configure(text=str(exc), fg=RED)
            return False
        self.active = True
        self.steps = self.run.events()
        self.event = None
        self.remaining = 0
        self.map.path = self.run.path
        self.map.active = self.run.source
        self.map.fault = False
        self.map.flight = None
        self.detail.clear()
        self.clear_stages()
        self.sent_id = self.chat.add_message("out", self.run.source, self.run.target, text,
                                             "发送中", time.strftime("%H:%M:%S"))
        self.record(self.run.source, "发送消息  ·  " + text[:72])
        self.buttons()
        return True

    def show(self, e):
        run, canvas = self.run, self.map
        self.event = e
        canvas.active = e.node
        canvas.fault = e.kind == "drop"
        canvas.flight = (e.node, e.peer) if e.kind == "link" else None
        canvas.progress = 0
        if e.node in ROUTERS:
            canvas.selected = e.node
        self.refresh_table()
        canvas.draw()
        self.update_stages(e)
        if e.kind == "forward":
            for line in run.hops[-1].logs:
                self.record(e.node, line)
        self.record(e.node, e.text, "down" if canvas.fault else "up" if e.terminal else "")
        path = " → ".join(run.path)
        if e.peer:
            path += "  ⇢  " + e.peer
        if e.terminal:
            self.active = False
            self.chat.update_status(self.sent_id, "已送达" if run.ok else "传输失败")
            if run.ok:
                self.chat.add_message("in", run.source, run.target, run.dec.message.content,
                                      "已送达", time.strftime("%H:%M:%S"))
                path += f"     /     已送达   TTL {run.dec.ipv4.ttl}"
            else:
                self.chat.add_notice(run.error, level="error")
                path += "     /     已丢弃"
        self.path_label.configure(text=path, fg=RED if canvas.fault else GREEN)
        summary = (e.text[:58]+"…" if len(e.text) > 58 else e.text)
        self.status.configure(text=f"{e.node}   ·   {summary}",
                              fg=RED if canvas.fault else GREEN if e.terminal else ACCENT)

    def pause(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
        self.running = False
        if hasattr(self, "active"):
            self.buttons()

    def play(self):
        if self.running and self.active:
            self.pause()
            return
        if self.active or self.start():
            if self.running:
                self.rip_only = False
            else:
                self.resume()

    def resume(self, rip_only=False):
        self.running = True
        self.rip_only = rip_only
        self.last = time.monotonic()
        self.buttons()
        self.tick()

    def step(self):
        self.pause()
        if not self.network.stable:
            self.exchange()
            return
        if self.active or self.start():
            self.remaining = 0
            self.show(next(self.steps))
            if self.map.flight:
                self.map.animate(1)
            self.buttons()

    def tick(self):
        self.timer = None
        now = time.monotonic()
        elapsed = (now-self.last)*float(self.speed.get()[:-1])
        self.last = now
        if not self.network.stable:
            self.exchange()
            if self.network.stable and self.rip_only:
                self.pause()
                return
            delay = round(410 / float(self.speed.get()[:-1]))
            self.last = now + delay/1000
        elif self.rip_only or not self.active:
            self.pause()
            return
        else:
            self.remaining -= max(0, elapsed)
            if self.remaining <= 0:
                self.show(next(self.steps))
                if not self.active:
                    self.pause()
                    return
                self.duration = 1.05 if self.map.flight else .78
                self.remaining = self.duration
            if self.map.flight:
                self.map.animate(1-self.remaining/self.duration)
            delay = 24
        self.timer = self.after(delay, self.tick)

    def close(self):
        self.pause()
        # 先完成聊天组件待处理的 after_idle 滚动，再销毁 Tcl 命令。
        self.withdraw()
        self.update_idletasks()
        self.destroy()
