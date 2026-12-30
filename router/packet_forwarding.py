"""路由器逐跳数据转发：拆帧、TTL 减 1、重算校验和、按路由决策重封装。"""

from __future__ import annotations

from typing import Any

from ..datalink.ethernet import ETHER_TYPE_IPV4, EthernetFrame
from ..errors import ProtocolError
from ..interfaces.routing import CallableRoutingAdapter, as_routing_service
from ..models import ForwardResult, RouteDecision
from ..network.ipv4 import IPv4Packet


def _coerce_decision(raw: Any, router_id: str, dst_ip: str) -> RouteDecision:
    if isinstance(raw, RouteDecision):
        if not raw.router_id:
            raw.router_id = router_id
        if not raw.destination_ip:
            raw.destination_ip = dst_ip
        return raw
    return CallableRoutingAdapter(lambda *_: raw).get_next_hop(router_id, dst_ip)


def _drop(result: ForwardResult, reason: str) -> ForwardResult:
    result.accepted = False
    result.drop_reason = reason
    result.logs.append(f"[丢弃] {reason}")
    return result


def forward_frame(frame_bytes: bytes, router_id: str, routing: Any) -> ForwardResult:
    """模拟路由器对到达帧的完整三层处理（不负责链路传输与路径推进）。

    参数：
        frame_bytes: 路由器从入接口收到的完整以太网帧（含 FCS）。
        router_id: 当前路由器编号（如 "A"）。
        routing: 成员 B 提供的路由查询对象 / 函数，返回 RouteDecision。

    处理规则：
        - 校验 FCS，错误帧直接丢弃；
        - 拆除以太网首部并校验 IPv4 首部校验和；
        - TTL 减 1，若为 0 则丢弃（TTL 耗尽）；
        - 通过 B 的 get_next_hop() 获取下一跳与出接口 MAC；
        - 重新计算 IP 首部校验和与以太网 FCS；
        - 不修改源/目的 IP、TCP 首部及数据，因此不重算 TCP 校验和。
    """
    service = as_routing_service(routing)
    result = ForwardResult(
        accepted=False, router_id=router_id, input_frame=bytes(frame_bytes)
    )
    result.logs.append(f"路由器 {router_id} 收到以太网帧（{len(frame_bytes)} 字节）")

    # 第一步：校验并解析以太网帧
    try:
        frame_in = EthernetFrame.from_bytes(frame_bytes, verify_fcs_flag=True)
    except (ProtocolError, ValueError) as exc:
        return _drop(result, f"以太网帧无效，丢弃：{exc}")

    result.frame_before = frame_in
    result.dst_mac_before = frame_in.dst_mac
    result.src_mac_before = frame_in.src_mac
    result.logs.append(
        f"FCS 校验通过（0x{frame_in.fcs:08X}）：源 MAC {frame_in.src_mac} → "
        f"目的 MAC {frame_in.dst_mac}"
    )

    if frame_in.ethertype != ETHER_TYPE_IPV4:
        return _drop(
            result,
            f"EtherType=0x{frame_in.ethertype:04X} 不是 IPv4（0x0800），路由器丢弃该帧",
        )

    # 第二步：拆除以太网首部，解析 IPv4 数据报并校验首部校验和
    ip_bytes = frame_in.payload
    try:
        packet_in = IPv4Packet.from_bytes(ip_bytes, verify_checksum=True)
    except (ProtocolError, ValueError) as exc:
        return _drop(result, f"IPv4 数据报无效，丢弃：{exc}")

    result.ip_before = packet_in
    result.ttl_before = packet_in.ttl
    result.checksum_before = packet_in.checksum
    result.logs.append(
        f"拆除以太网首部：提取 IPv4 数据报，源 IP {packet_in.src_ip} → 目的 IP "
        f"{packet_in.dst_ip}，TTL={packet_in.ttl}，首部校验和 0x{packet_in.checksum:04X} 通过"
    )

    # 第三步：TTL 检查。TTL=1 时减 1 变为 0，不再转发
    if packet_in.ttl <= 1:
        result.ttl_after = 0
        return _drop(
            result,
            f"TTL 耗尽：路由器 {router_id} 收到 TTL={packet_in.ttl}，减 1 后为 0，数据报被丢弃",
        )

    # 第四步：向成员 B 的路由模块查询下一跳（A 不实现路由算法）
    try:
        raw_decision = service.get_next_hop(router_id, packet_in.dst_ip)
        decision = _coerce_decision(raw_decision, router_id, packet_in.dst_ip)
    except Exception as exc:  # 路由不可达/无路由：丢弃并记录原因
        return _drop(result, f"路由查询失败（{router_id} → {packet_in.dst_ip}）：{exc}")

    result.decision = decision
    result.logs.append(
        f"路由查询：目的 IP {packet_in.dst_ip} → 下一跳 {decision.next_hop_ip}，"
        f"出接口 {decision.out_interface}（链路 {decision.link_id}）"
    )

    # 第五步：TTL 减 1 并重新计算 IPv4 首部校验和
    packet_out = packet_in.decrement_ttl()
    ip_out_bytes = packet_out.to_bytes()
    result.ip_after = packet_out
    result.ttl_after = packet_out.ttl
    result.checksum_after = packet_out.checksum
    result.logs.append(
        f"TTL {packet_in.ttl} → {packet_out.ttl}，IPv4 首部校验和 "
        f"0x{packet_in.checksum:04X} → 0x{packet_out.checksum:04X}"
    )

    # 第六步：使用出接口 MAC 与下一跳 MAC 重新封装以太网帧并计算新 FCS
    try:
        frame_out = EthernetFrame(
            dst_mac=decision.next_hop_mac,
            src_mac=decision.source_mac,
            payload=ip_out_bytes,
            ethertype=ETHER_TYPE_IPV4,
        )
        frame_out_bytes = frame_out.to_bytes()
    except (ProtocolError, ValueError) as exc:
        return _drop(result, f"重封装以太网帧失败：{exc}")

    result.frame_after = frame_out
    result.output_frame = frame_out_bytes
    result.dst_mac_after = frame_out.dst_mac
    result.src_mac_after = frame_out.src_mac
    result.accepted = True
    result.logs.append(
        f"重封装以太网帧：源 MAC {frame_out.src_mac} → 目的 MAC {frame_out.dst_mac}，"
        f"新 FCS=0x{frame_out.fcs:08X}（{len(frame_out_bytes)} 字节）"
    )
    result.logs.append(
        "源/目的 IP 与 TCP 报文段保持不变，因此 TCP 校验和无需重算"
    )
    return result
