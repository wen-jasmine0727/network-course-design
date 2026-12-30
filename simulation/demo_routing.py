"""成员 A 独立演示用静态网络配置与路由桩。

注意：
    本模块仅用于成员 A 在未接入成员 B 的动态路由模块时，独立完成端到端演示
    与测试。它不实现 RIP/OSPF，也不属于成员 B 的正式交付物。
    正式集成时，由成员 B 提供 get_next_hop(router_id, destination_ip)，
    返回相同的 RouteDecision 结构即可直接替换本模块。
"""

from __future__ import annotations

import ipaddress

from ..errors import RouteNotFoundError
from ..models import RouteDecision
from ..utils.formatting import normalize_mac


HOSTS = {
    "H1": {"ip": "10.0.0.2", "mac": "00:1a:2b:00:00:01", "gateway": "A"},
    "H2": {"ip": "10.0.5.2", "mac": "00:1a:2b:00:00:02", "gateway": ""},
}

# (router_id, interface_name) -> (ip, mac, peer_device)
ROUTER_INTERFACES = {
    ("A", "A-H1"): ("10.0.0.1", "00:1a:2b:00:01:01", "H1"),
    ("A", "A-B"): ("10.0.1.1", "00:1a:2b:00:01:02", "B"),
    ("A", "A-C"): ("10.0.2.1", "00:1a:2b:00:01:03", "C"),
    ("B", "B-A"): ("10.0.1.2", "00:1a:2b:00:02:01", "A"),
    ("B", "B-D"): ("10.0.3.1", "00:1a:2b:00:02:02", "D"),
    ("B", "B-E"): ("10.0.4.1", "00:1a:2b:00:02:03", "E"),
    ("C", "C-A"): ("10.0.2.2", "00:1a:2b:00:03:01", "A"),
    ("C", "C-E"): ("10.0.6.1", "00:1a:2b:00:03:02", "E"),
    ("D", "D-B"): ("10.0.3.2", "00:1a:2b:00:04:01", "B"),
    ("D", "D-E"): ("10.0.7.1", "00:1a:2b:00:04:02", "E"),
    ("E", "E-B"): ("10.0.4.2", "00:1a:2b:00:05:01", "B"),
    ("E", "E-C"): ("10.0.6.2", "00:1a:2b:00:05:02", "C"),
    ("E", "E-D"): ("10.0.7.2", "00:1a:2b:00:05:03", "D"),
    ("E", "E-H2"): ("10.0.5.1", "00:1a:2b:00:05:04", "H2"),
}

# 演示路径 H1 → A → B → E → H2 的静态路由表
# (router_id, network, prefix_len, next_hop_ip, out_interface, next_hop_device, next_hop_mac)
_STATIC_ROUTES = [
    ("A", "10.0.5.0", 24, "10.0.1.2", "A-B", "B", "00:1a:2b:00:02:01"),
    ("B", "10.0.5.0", 24, "10.0.4.2", "B-E", "E", "00:1a:2b:00:05:01"),
    ("E", "10.0.5.0", 24, "10.0.5.2", "E-H2", "H2", "00:1a:2b:00:00:02"),
]

ALL_PATH = ["H1", "A", "B", "E", "H2"]


class DemoRoutingService:
    """静态路由桩：按预置路由表回答“下一跳是谁”，模拟成员 B 的接口。"""

    def __init__(self) -> None:
        self._mac_to_device: dict[str, str] = {}
        for name, info in HOSTS.items():
            self._mac_to_device[normalize_mac(info["mac"])] = name
        for (router_id, _iface), (_ip, mac, _peer) in ROUTER_INTERFACES.items():
            self._mac_to_device[normalize_mac(mac)] = router_id

    def first_router_for_host(self, host: str) -> str:
        gateway = HOSTS.get(host, {}).get("gateway", "")
        if not gateway:
            raise RouteNotFoundError(f"主机 {host} 没有默认网关")
        return gateway

    def device_by_mac(self, mac: str) -> str:
        return self._mac_to_device.get(normalize_mac(mac), "")

    def get_next_hop(self, router_id: str, destination_ip: str) -> RouteDecision:
        destination = ipaddress.IPv4Address(destination_ip)
        for rid, network, prefix, next_ip, out_if, next_dev, next_mac in _STATIC_ROUTES:
            if rid != router_id:
                continue
            net = ipaddress.IPv4Network(f"{network}/{prefix}", strict=False)
            if destination in net:
                iface_key = (router_id, out_if)
                if iface_key not in ROUTER_INTERFACES:
                    raise RouteNotFoundError(f"路由器 {router_id} 缺少出接口 {out_if}")
                _, source_mac, _ = ROUTER_INTERFACES[iface_key]
                return RouteDecision(
                    router_id=router_id,
                    destination_ip=destination_ip,
                    out_interface=out_if,
                    next_hop_ip=next_ip,
                    source_mac=source_mac,
                    next_hop_mac=next_mac,
                    link_id=out_if,
                    next_hop_device=next_dev,
                )
        raise RouteNotFoundError(
            f"路由器 {router_id} 的路由表中没有到达 {destination_ip} 的路由"
        )

    def describe_demo_routes(self) -> list[dict[str, str]]:
        """返回演示路由表摘要（仅用于文档/日志展示）。"""
        rows = []
        for rid, network, prefix, next_ip, out_if, next_dev, _ in _STATIC_ROUTES:
            rows.append({
                "router": rid,
                "destination": f"{network}/{prefix}",
                "next_hop_ip": next_ip,
                "out_interface": out_if,
                "next_hop_device": next_dev,
            })
        return rows
