"""成员 A / B 接口模块。"""

from .routing import CallableRoutingAdapter, RoutingService, as_routing_service

__all__ = ["RoutingService", "CallableRoutingAdapter", "as_routing_service"]
