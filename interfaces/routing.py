"""成员 A 与成员 B 之间的接口约定。

成员 A 需要 Member B 提供的唯一核心能力是：
    get_next_hop(router_id, destination_ip) -> RouteDecision

为了便于集成，本模块提供 RoutingService 协议以及适配器，可接受：
1. 实现 get_next_hop() 的对象；
2. 实现 getNextHop() 的对象；
3. 返回 RouteDecision 或 dict 的普通函数。
"""

from __future__ import annotations

from typing import Any, Callable, Protocol, runtime_checkable

from ..errors import RouteNotFoundError
from ..models import RouteDecision


@runtime_checkable
class RoutingService(Protocol):
    """成员 B 的路由查询接口（成员 A 只依赖这一个方法）。"""

    def get_next_hop(self, router_id: str, destination_ip: str) -> RouteDecision:
        ...


class CallableRoutingAdapter:
    """把函数或 dict 返回值适配为 RouteDecision。"""

    def __init__(self, func: Callable[[str, str], Any]) -> None:
        self._func = func

    def get_next_hop(self, router_id: str, destination_ip: str) -> RouteDecision:
        raw = self._func(router_id, destination_ip)
        if isinstance(raw, RouteDecision):
            if not raw.router_id:
                raw.router_id = router_id
            if not raw.destination_ip:
                raw.destination_ip = destination_ip
            return raw
        if isinstance(raw, dict):
            data = dict(raw)
            # 兼容 B 可能使用的 camelCase 字段名
            aliases = {
                "out_interface": ("out_interface", "outInterface", "interface"),
                "next_hop_ip": ("next_hop_ip", "nextHopIp", "nextHop", "next_hop"),
                "source_mac": ("source_mac", "sourceMac", "src_mac"),
                "next_hop_mac": ("next_hop_mac", "nextHopMac", "dst_mac", "dest_mac"),
                "link_id": ("link_id", "linkId"),
            }
            resolved: dict[str, Any] = {
                "router_id": data.get("router_id", router_id),
                "destination_ip": data.get("destination_ip", destination_ip),
            }
            for canonical, keys in aliases.items():
                for key in keys:
                    if key in data and data[key] not in (None, ""):
                        resolved[canonical] = data[key]
                        break
            resolved["next_hop_device"] = data.get("next_hop_device", data.get("nextHopDevice", ""))
            missing = [
                field_name for field_name in (
                    "out_interface", "next_hop_ip", "source_mac", "next_hop_mac", "link_id"
                ) if not resolved.get(field_name)
            ]
            if missing:
                raise RouteNotFoundError(
                    f"路由查询结果缺少字段：{', '.join(missing)}（router={router_id}, dst={destination_ip}）"
                )
            return RouteDecision(**resolved)
        raise TypeError(
            f"get_next_hop 必须返回 RouteDecision 或 dict，实际为 {type(raw).__name__}"
        )


def as_routing_service(provider: Any) -> RoutingService:
    """将 B 提供的对象/函数适配为统一的 get_next_hop 接口。"""
    if provider is None:
        raise TypeError("必须提供路由查询接口（实现 get_next_hop / getNextHop 或可调用函数）")
    if hasattr(provider, "get_next_hop") and callable(provider.get_next_hop):
        return provider
    if hasattr(provider, "getNextHop") and callable(provider.getNextHop):
        return CallableRoutingAdapter(provider.getNextHop)
    if callable(provider):
        return CallableRoutingAdapter(provider)
    raise TypeError("无法识别的路由查询接口：请实现 get_next_hop(router_id, destination_ip)")
