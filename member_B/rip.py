"""按轮交换距离向量。每轮只读取上轮快照，查表与动画相互独立。"""
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network

from member_A.errors import RouteNotFoundError
from member_A.models import RouteDecision
from .topology import LINKS, PORTS, ROUTERS, Interface

INFINITY = 16


@dataclass(frozen=True)
class Route:
    metric: int
    port: Interface

    @property
    def direct(self) -> bool:
        return self.metric == 1


@dataclass(frozen=True)
class Change:
    router: str
    network: IPv4Network
    before: Route | None
    after: Route | None


class RipNetwork:
    """直连计 1，16 不可达。失效项撤销，等价时按邻居编号选路。"""

    def __init__(self):
        self.down: set[str] = set()
        self.versions = dict.fromkeys(LINKS, 0)
        self.restart()

    def _direct(self):
        tables = {r: {} for r in ROUTERS}
        for port in PORTS.values():
            if port.device in tables and port.link not in self.down:
                tables[port.device][port.network] = Route(1, port)
        return tables

    def restart(self):
        self.tables = self._direct()
        self.round = 0
        self.stable = False
        self.changes: list[Change] = []

    def _replace(self, tables):
        self.changes = []
        for r, table in tables.items():
            old = self.tables[r]
            for net in sorted(old.keys() | table.keys()):
                if old.get(net) != table.get(net):
                    self.changes.append(Change(r, net, old.get(net), table.get(net)))
        self.tables = tables

    def set_link(self, link: str, up: bool):
        if link not in LINKS:
            raise ValueError(f"未知链路 {link}")
        if (link not in self.down) == up:
            return
        self.versions[link] += 1
        if up:
            self.down.remove(link)
        else:
            self.down.add(link)
        # 仅两端立即撤销失效接口的路由。其他路由器通过后续交换获知变化。
        tables = self._direct()
        for r, table in self.tables.items():
            for net, route in table.items():
                if route.port.link not in self.down:
                    tables[r].setdefault(net, route)
        self._replace(tables)
        self.round = 0
        self.stable = False

    def advance(self) -> list[Change]:
        """完整交换一轮，使用毒性逆转，邻居未再通告的项不保留。"""
        new = self._direct()
        for port in PORTS.values():
            r, neighbor = port.device, port.peer
            if port.link in self.down or r not in new or neighbor not in new:
                continue
            for net, route in self.tables[neighbor].items():
                poisoned = not route.direct and route.port.peer == r
                metric = INFINITY if poisoned else route.metric + 1
                if metric >= INFINITY:
                    continue
                old = new[r].get(net)
                if old is None or (metric, neighbor) < (old.metric, old.port.peer):
                    new[r][net] = Route(metric, port)
        self._replace(new)
        self.round += 1
        self.stable = not self.changes
        return self.changes

    def converge(self):
        while not self.stable:
            if self.round >= 32:
                raise RuntimeError("RIP 未在限定轮次内收敛")
            self.advance()

    def get_next_hop(self, router_id: str, destination_ip: str) -> RouteDecision:
        ip = IPv4Address(destination_ip)
        match = max(((net, route) for net, route in self.tables[router_id].items() if ip in net),
                    key=lambda pair: pair[0].prefixlen, default=None)
        if match is None:
            raise RouteNotFoundError(f"{router_id} 无法到达 {ip}")
        _, route = match
        out = route.port
        peer = PORTS[out.peer, router_id]
        if out.link in self.down or (route.direct and peer.ip != destination_ip):
            raise RouteNotFoundError(f"{router_id} 没有可用的下一跳到 {ip}")
        return RouteDecision(router_id=router_id, destination_ip=destination_ip,
                             out_interface=out.name, next_hop_ip=peer.ip,
                             source_mac=out.mac, next_hop_mac=peer.mac,
                             link_id=out.link, next_hop_device=out.peer)
