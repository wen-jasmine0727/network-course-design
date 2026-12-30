"""端到端演示运行器：封装 -> 多路由器逐跳转发 -> 解封装。

该模块把成员 A 的各个协议模块串起来，并给出可在 GUI 中逐步播放的步骤列表。
正式系统中，链路传输与播放调度由成员 B 负责；本模块使用 DemoRoutingService
作为成员 A 独立演示时的最小替身。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Optional

from ..errors import ProtocolError
from ..interfaces.routing import RoutingService, as_routing_service
from ..models import (
    ChatMessage,
    DecapsulationResult,
    EncapsulationConfig,
    EncapsulationResult,
    ForwardResult,
)
from ..physical.bitstream import bytes_to_bits
from ..router.packet_forwarding import forward_frame
from ..stack.decapsulation import decapsulate
from ..stack.encapsulation import encapsulate
from .demo_routing import ALL_PATH, DemoRoutingService

SCENARIO_NORMAL = "normal"
SCENARIO_TTL = "ttl_exhausted"
SCENARIO_CRC = "crc_error"

SCENARIO_LABELS = {
    SCENARIO_NORMAL: "正常通信（TTL=64）",
    SCENARIO_TTL: "TTL 耗尽演示（TTL=1）",
    SCENARIO_CRC: "CRC 差错演示（注入 1 bit 错误）",
}

_MAX_HOPS = 16


@dataclass
class DemoStep:
    """GUI 逐步播放使用的一个仿真步骤。"""

    kind: str                    # encap / router / decap
    title: str
    detail: str
    node: str = ""               # 当前处理节点：H1 / A / B / E / H2
    layer_key: str = ""          # encap/decap 时对应的协议层
    hop_index: int = -1          # router 步骤对应的跳序号
    layer_index: int = -1        # encap/decap 步骤对应的层序号
    ok: bool = True
    is_failure: bool = False


@dataclass
class DemoRun:
    """一次完整演示运行的全部数据。"""

    scenario: str
    ok: bool
    message: ChatMessage
    config: EncapsulationConfig
    encap: EncapsulationResult
    hops: list[ForwardResult] = field(default_factory=list)
    final_frame: bytes = b""
    decap: Optional[DecapsulationResult] = None
    path: list[str] = field(default_factory=list)
    steps: list[DemoStep] = field(default_factory=list)
    error: str = ""


def _encap_steps(encap: EncapsulationResult) -> list[DemoStep]:
    steps: list[DemoStep] = []
    data_len = len(encap.app_data)
    for idx, snap in enumerate(encap.layer_snapshots):
        if snap.key == "application":
            title = "应用层封装：生成聊天消息"
            detail = f"将「{encap.message.content}」按 UTF-8 编码为 {data_len} 字节应用数据"
        elif snap.key == "transport":
            title = "运输层封装：添加 TCP 首部"
            detail = (
                f"TCP 首部 {encap.tcp.header_length} 字节 + 数据 {len(encap.tcp.payload)} 字节，"
                f"校验和 0x{encap.tcp.checksum:04X}（覆盖伪首部）"
            )
        elif snap.key == "network":
            title = "网络层封装：添加 IPv4 首部"
            detail = (
                f"IPv4 首部 20 字节 + TCP 报文段 {len(encap.ipv4.payload)} 字节，"
                f"总长度 {encap.ipv4.total_length} 字节，TTL={encap.ipv4.ttl}，"
                f"首部校验和 0x{encap.ipv4.checksum:04X}"
            )
        elif snap.key == "data_link":
            title = "数据链路层封装：添加以太网首部与 FCS"
            detail = (
                f"源 MAC {encap.ethernet.src_mac} → 目的 MAC {encap.ethernet.dst_mac}，"
                f"帧长 {len(encap.frame_bytes)} 字节，FCS 0x{encap.ethernet.fcs:08X}"
            )
        else:
            title = "物理层转换：以太网帧 → 二进制比特流"
            detail = f"{len(encap.frame_bytes)} 字节帧转换为 {len(encap.bitstream)} bit 比特流"
        steps.append(DemoStep(
            kind="encap", title=title, detail=detail, node="H1",
            layer_key=snap.key, layer_index=idx,
        ))
    return steps


def _router_step(hop: ForwardResult, idx: int) -> DemoStep:
    if hop.accepted:
        title = f"路由器 {hop.router_id} 转发：TTL {hop.ttl_before} → {hop.ttl_after}"
        decision = hop.decision
        next_hop = decision.next_hop_ip if decision else "-"
        out_if = decision.out_interface if decision else "-"
        detail = (
            f"拆除旧帧并重封装以太网帧；TTL {hop.ttl_before}→{hop.ttl_after}，"
            f"IPv4 校验和 0x{hop.checksum_before:04X}→0x{hop.checksum_after:04X}；"
            f"下一跳 {next_hop}（{out_if}）"
        )
    else:
        title = f"路由器 {hop.router_id} 丢弃数据报"
        detail = hop.drop_reason
    return DemoStep(
        kind="router", title=title, detail=detail, node=hop.router_id,
        hop_index=idx, ok=hop.accepted, is_failure=not hop.accepted,
    )


def _router_steps(hops: list[ForwardResult]) -> list[DemoStep]:
    return [_router_step(hop, idx) for idx, hop in enumerate(hops)]


def _decap_steps(decap: DecapsulationResult) -> list[DemoStep]:
    steps: list[DemoStep] = []
    for idx, snap in enumerate(decap.layer_snapshots):
        if not snap.ok:
            title = f"{snap.name}解析失败"
            detail = snap.error or snap.summary
        elif snap.key == "physical":
            title = "物理层接收：比特流还原为字节"
            detail = f"接收 {len(decap.bitstream)} bit 比特流，按 8 bit/字节还原为 {len(decap.frame_bytes)} 字节"
        elif snap.key == "data_link":
            title = "数据链路层解析：FCS 校验并拆帧"
            detail = f"FCS 0x{decap.ethernet.fcs:08X} 校验通过，去除以太网首部，提取 IPv4 数据报 {len(decap.ipv4.payload)} 字节"
        elif snap.key == "network":
            title = "网络层解析：校验 IPv4 首部"
            detail = (
                f"IPv4 首部校验和 0x{decap.ipv4.checksum:04X} 通过，"
                f"目的 IP {decap.ipv4.dst_ip} 匹配接收主机，提取 TCP 报文段 {len(decap.ipv4.payload)} 字节"
            )
        elif snap.key == "transport":
            title = "运输层解析：校验 TCP 并提取数据"
            detail = (
                f"TCP 校验和 0x{decap.tcp.checksum:04X} 通过（伪首部 + 首部 + 数据），"
                f"提取应用层数据 {len(decap.tcp.payload)} 字节"
            )
        else:
            content = decap.message.content if decap.message else ""
            title = "应用层还原：UTF-8 解码并显示消息"
            detail = f"将 {len(decap.app_data)} 字节按 UTF-8 解码为「{content}」"
        steps.append(DemoStep(
            kind="decap", title=title, detail=detail, node="H2",
            layer_key=snap.key, layer_index=idx, ok=snap.ok, is_failure=not snap.ok,
        ))
    return steps


def run_demo(
    message_text: str,
    routing: RoutingService | None = None,
    config: EncapsulationConfig | None = None,
    scenario: str = SCENARIO_NORMAL,
) -> DemoRun:
    """执行一次端到端演示（默认正常场景，也可用于 TTL / CRC 异常演示）。"""
    service = as_routing_service(routing if routing is not None else DemoRoutingService())
    cfg = replace(config) if config is not None else EncapsulationConfig()
    if scenario == SCENARIO_TTL:
        cfg.ttl = 1

    message = ChatMessage(
        message_id=1, source=cfg.src_host, destination=cfg.dst_host,
        content=message_text, status="发送中",
    )
    encap = encapsulate(message, cfg)
    steps = _encap_steps(encap)

    frame = encap.frame_bytes
    hops: list[ForwardResult] = []
    path = ["H1"]

    # H1 的默认网关（演示拓扑中为路由器 A）
    if isinstance(service, DemoRoutingService):
        current_router = service.first_router_for_host(cfg.src_host)
    else:
        current_router = "A"

    reached_host = False
    for _ in range(_MAX_HOPS):
        hop = forward_frame(frame, current_router, service)
        hops.append(hop)
        path.append(current_router)
        steps.append(_router_step(hop, len(hops) - 1))
        if not hop.accepted:
            return DemoRun(
                scenario=scenario, ok=False, message=message, config=cfg,
                encap=encap, hops=hops, final_frame=frame,
                decap=None, path=path, steps=steps, error=hop.drop_reason,
            )
        frame = hop.output_frame
        decision = hop.decision
        next_device = ""
        if decision is not None:
            next_device = decision.next_hop_device
            if not next_device and isinstance(service, DemoRoutingService):
                next_device = service.device_by_mac(decision.next_hop_mac)
        if not next_device:
            error = "路由决策未提供下一跳设备信息，独立演示无法继续推进（集成时由成员 B 的 transmit 控制）"
            return DemoRun(
                scenario=scenario, ok=False, message=message, config=cfg,
                encap=encap, hops=hops, final_frame=frame,
                decap=None, path=path, steps=steps, error=error,
            )
        if next_device == cfg.dst_host:
            path.append(next_device)
            reached_host = True
            break
        if next_device in path:
            error = f"检测到转发环路：{next_device} 已访问过"
            return DemoRun(
                scenario=scenario, ok=False, message=message, config=cfg,
                encap=encap, hops=hops, final_frame=frame,
                decap=None, path=path, steps=steps, error=error,
            )
        current_router = next_device

    if not reached_host:
        error = f"超过最大跳数 {_MAX_HOPS}，数据报未到达目的主机"
        return DemoRun(
            scenario=scenario, ok=False, message=message, config=cfg,
            encap=encap, hops=hops, final_frame=frame,
            decap=None, path=path, steps=steps, error=error,
        )

    final_frame = frame
    if scenario == SCENARIO_CRC:
        # 在最后一个链路上注入 1 bit 差错：翻转数据区某一位，FCS 不再匹配
        corrupted = bytearray(final_frame)
        target = min(max(14 + len(corrupted) // 3, 14), len(corrupted) - 5)
        corrupted[target] ^= 0x01
        final_frame = bytes(corrupted)

    decap = decapsulate(
        bytes_to_bits(final_frame),
        expected_dst_ip=cfg.dst_ip,
        source_host=cfg.src_host,
        destination_host=cfg.dst_host,
    )
    steps.extend(_decap_steps(decap))
    error = "" if decap.success else decap.error
    return DemoRun(
        scenario=scenario,
        ok=decap.success,
        message=message,
        config=cfg,
        encap=encap,
        hops=hops,
        final_frame=final_frame,
        decap=decap,
        path=path,
        steps=steps,
        error=error,
    )
