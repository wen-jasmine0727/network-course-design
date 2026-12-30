"""浏览器与课设引擎之间的会话层。所有路由和协议处理均由原有模块完成。"""
from dataclasses import asdict

from member_A.errors import RouteNotFoundError
from .engine import Event, Transmission
from .rip import INFINITY, RipNetwork
from .topology import GATEWAYS, LINKS, NETWORKS, PORTS, ROUTERS

DEFAULT = {"source": "H1", "message": "您好，CQUer", "fault": "normal"}
LAYERS = ("application", "transport", "network", "data_link", "physical")


def routing_snapshot(net):
    changed = {(item.router, item.network) for item in net.changes}
    tables = {}
    for router, routes in net.tables.items():
        rows = []
        for subnet in sorted(NETWORKS.values()):
            route = routes.get(subnet)
            via, name, cost = "—", "—", INFINITY
            if route:
                port = route.port
                via = "直连" if route.direct else PORTS[port.peer, router].ip
                name, cost = port.name, route.metric
            rows.append([str(subnet), via, name, cost, (router, subnet) in changed])
        tables[router] = rows
    return tables


def hop_data(hop):
    return {
        "id": hop.router_id, "accepted": hop.accepted,
        "port": hop.decision.out_interface if hop.decision else "—",
        "to": hop.decision.next_hop_ip if hop.decision else "—",
        "pre": hop.ttl_before, "post": hop.ttl_after if hop.accepted or hop.ttl_before == 1 else None,
        "crc": f"{hop.frame_after.fcs:08X}" if hop.accepted else "—",
        "before": hop.checksum_before, "after": hop.checksum_after if hop.accepted else None,
        "logs": hop.logs,
    }


class LiveLab:
    """一个页面拥有独立的网络、事件迭代器及已执行的历史。"""

    def __init__(self, demo=True):
        self.network = RipNetwork()
        self.rounds = [routing_snapshot(self.network)]
        self.history = []
        self.events = []
        self.logs = []
        self._settle()
        self.send(DEFAULT)
        if not demo:
            return
        # 首屏停在真实的第二台路由器出帧时刻。余下各跳仍需实际查表。
        while not self.events[-1]["terminal"]:
            e = self.events[-1]
            if e["kind"] == "link" and len(self.run.hops) == 2:
                break
            self.advance()

    def _log(self, node, kind, text):
        self.logs.append([node, kind, text])
        del self.logs[:-300]

    def _round(self):
        if self.network.stable:
            return
        self.network.advance()
        self.rounds.append(routing_snapshot(self.network))
        state = "已收敛" if self.network.stable else f"更新 {len(self.network.changes)} 条"
        self._log("RIP", "交换路由", f"第 {self.network.round} 轮，{state}")

    def _settle(self):
        while not self.network.stable:
            self._round()

    def _links(self, disabled):
        for link in LINKS:
            if (link in self.network.down) == (link in disabled):
                continue
            up = link not in disabled
            self.network.set_link(link, up)
            self._log(link, "链路", "已恢复" if up else "已断开")
            self.rounds = [routing_snapshot(self.network)]

    def send(self, data):
        source = data.get("source")
        text = data.get("message")
        fault = data.get("fault", "normal")
        if source not in ("H1", "H2") or fault not in ("normal", "ttl", "crc"):
            raise ValueError("请选择主机和传输场景")
        if not isinstance(text, str) or not text.strip() or len(text.encode()) > 1460:
            raise ValueError("请输入非空消息，UTF-8 编码后最多 1460 字节")
        transfer = Transmission(self.network, text, source=source, ttl=1 if fault == "ttl" else 64,
                                corrupt=fault == "crc")
        if "down" in data:
            down = data["down"]
            if not isinstance(down, list) or not all(link in LINKS for link in down):
                raise ValueError("链路不存在")
            self._links(set(down))
        self._settle()
        if self.events and not self.events[-1]["terminal"]:
            self.history[-1]["state"] = "已停止"
        self.options = {"message": text, "source": source, "fault": fault}
        self.history.append(dict(self.options, target=transfer.target, size=len(text.encode()),
                                 state="传输中", received=""))
        del self.history[:-50]
        self.run = transfer
        self.iterator = transfer.events()
        self.events = []
        self.advance()

    def _event(self, e: Event):
        t = self.run
        frame = t.enc.frame_bytes
        if t.hops:
            hop = t.hops[-1]
            frame = hop.output_frame if hop.accepted else hop.input_frame
        if t.dec is not None:
            frame = t.dec.frame_bytes
        snap = e.layer
        stage = 5
        if snap:
            index = LAYERS.index(snap.key)
            stage = index if e.kind == "send" else 10 - index
        return {
            "kind": e.kind, "node": e.node, "text": e.text, "peer": e.peer, "stage": stage,
            "path": t.path.copy(), "terminal": e.terminal, "hops": len(t.hops),
            "frame": frame.hex(), "ttl": frame[22], "layer": snap.key if snap else None,
            "fields": [asdict(field) for field in snap.fields] if snap else [],
            "checks": snap.checks if snap else [],
        }

    def advance(self):
        if not self.network.stable:
            self._round()
        elif not self.events or not self.events[-1]["terminal"]:
            event = next(self.iterator)
            self.events.append(self._event(event))
            self._log(event.node, event.kind, event.text)
            if event.terminal:
                if self.run.ok:
                    self.history[-1].update(state="已送达", received=self.run.dec.message.content)
                else:
                    self.history[-1].update(state="未送达", error=self.run.error)

    def _route_hint(self):
        """只供界面指示预计方向。实际转发在 Transmission 中逐跳执行。"""
        t = self.run
        path = t.path.copy()
        if self.events[-1]["terminal"] or not self.network.stable:
            return path
        if len(path) == 1:
            gateway = GATEWAYS[t.source]
            if PORTS[t.source, gateway].link in self.network.down:
                return path
            path.append(gateway)
        while path[-1] in ROUTERS:
            try:
                nxt = self.network.get_next_hop(path[-1], t.config.dst_ip).next_hop_device
            except RouteNotFoundError:
                break
            if nxt in path:
                break
            path.append(nxt)
        return path

    def command(self, data):
        action = data.get("action")
        if action == "start":
            self.send(data)
        elif action == "reset":
            self.__init__(demo=False)
        elif action == "link":
            link = data.get("link")
            if link not in LINKS:
                raise ValueError("链路不存在")
            self._links(self.network.down ^ {link})
        elif action == "learn":
            self.network.restart()
            self.rounds = [routing_snapshot(self.network)]
            self._log("RIP", "重新学习", "仅保留直连路由")
        elif action == "round":
            self._round()
        elif action == "next":
            self.advance()
        elif action == "stage":
            stage = data.get("stage")
            if type(stage) is not int or not 0 <= stage <= 10:
                raise ValueError("协议层不存在")
            self._settle()
            while not self.events[-1]["terminal"] and self.events[-1]["stage"] < stage:
                self.advance()
        else:
            raise ValueError("操作不存在")

    def state(self):
        t = self.run
        return dict(rounds=self.rounds, stable=self.network.stable, down=sorted(self.network.down),
                    path=self._route_hint(), target=t.target, options=self.options, events=self.events,
                    hops=[hop_data(h) for h in t.hops], history=self.history, logs=self.logs,
                    ip=t.config.dst_ip, sizes=[len(t.enc.layer_snapshots[2].header),
                                              t.enc.tcp.header_length, len(t.enc.app_data)])
