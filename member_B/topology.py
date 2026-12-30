"""课程拓扑。链路两端共享 /24 子网，接口名保持与 A 的演示配置一致。"""
from dataclasses import dataclass
from ipaddress import IPv4Network

from member_A.simulation.demo_routing import HOSTS, ROUTER_INTERFACES

ROUTERS = ("A", "B", "C", "D", "E")
GATEWAYS = {"H1": "A", "H2": "E"}
LINKS = ("H1-A", "A-B", "A-C", "B-D", "B-E", "E-H2", "C-E", "D-E", "B-C")


@dataclass(frozen=True)
class Interface:
    device: str
    peer: str
    ip: str
    mac: str
    link: str
    network: IPv4Network

    @property
    def name(self) -> str:
        return f"{self.device}-{self.peer}"


def build_interfaces() -> dict[tuple[str, str], Interface]:
    addresses = {(r, peer): (ip, mac) for (r, _), (ip, mac, peer) in ROUTER_INTERFACES.items()}
    for host, gateway in GATEWAYS.items():
        addresses[host, gateway] = HOSTS[host]["ip"], HOSTS[host]["mac"]
    addresses["B", "C"] = "10.0.8.1", "00:1a:2b:00:02:04"
    addresses["C", "B"] = "10.0.8.2", "00:1a:2b:00:03:03"
    result = {}
    for link in LINKS:
        a, b = link.split("-")
        for node, peer in ((a, b), (b, a)):
            ip, mac = addresses[node, peer]
            result[node, peer] = Interface(node, peer, ip, mac, link,
                                           IPv4Network(ip + "/24", strict=False))
        if result[a, b].network != result[b, a].network:
            raise ValueError(f"{link} 两端地址不在同一子网")
    return result


PORTS = build_interfaces()
NETWORKS = {port.link: port.network for port in PORTS.values()}
