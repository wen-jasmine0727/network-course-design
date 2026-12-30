"""成员 A 子系统公共数据模型。

本文件只定义跨模块共享的数据结构，不依赖任何协议实现模块，避免循环导入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


@dataclass
class FieldInfo:
    """用于报文详情展示的单个协议字段。"""

    name: str          # 字段名称，如 "源端口"
    bits: str          # 长度描述，如 "16 bit"
    value: str         # 当前字段值，如 "50000 (0xC350)"
    meaning: str       # 字段含义 / 取值说明


@dataclass
class LayerSnapshot:
    """某一层协议处理完成后的快照，供可视化与测试使用。"""

    key: str                               # application/transport/network/data_link/physical
    name: str                              # 中文层名
    protocol: str                          # 协议名，如 "TCP"
    summary: str                           # 一句话摘要
    header: bytes = b""                    # 本层首部字节
    payload: bytes = b""                   # 本层载荷字节
    raw: bytes = b""                       # 本层完整 PDU 字节（物理层为帧字节）
    bits: str = ""                         # 物理层比特流（MSB-first 展示顺序）
    fields: list[FieldInfo] = field(default_factory=list)
    checks: list[str] = field(default_factory=list)
    ok: bool = True
    error: str = ""


@dataclass
class ChatMessage:
    """应用层聊天消息对象。"""

    message_id: int
    source: str
    destination: str
    content: str
    encoding: str = "utf-8"
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    status: str = "待发送"


@dataclass
class RouteDecision:
    """成员 B 的路由查询接口返回给成员 A 的下一跳决策。"""

    router_id: str
    destination_ip: str
    out_interface: str
    next_hop_ip: str
    source_mac: str
    next_hop_mac: str
    link_id: str
    # 可选扩展：独立演示时用于推进到下一台路由器/目的主机；
    # 正式集成时路径推进由成员 B 的 transmit() / runSimulation() 控制。
    next_hop_device: str = ""


@dataclass
class EncapsulationConfig:
    """H1 发送消息时，各层构建报文所需的网络配置。

    前四层字段由成员 A 填充；源/目的 MAC、IP、端口等参数由成员 B 的地址规划
    模块在系统初始化时提供，并注入到本配置中。
    """

    src_host: str = "H1"
    dst_host: str = "H2"

    # 网络层 / 运输层参数
    src_ip: str = "10.0.0.2"
    dst_ip: str = "10.0.5.2"
    src_port: int = 50000
    dst_port: int = 8080

    # TCP 字段
    seq: int = 1
    ack: int = 0
    tcp_flags: int = 0x018          # PSH | ACK（RFC 标准 9 位标志）
    window: int = 65535
    urgent_pointer: int = 0
    tcp_options: bytes = b""

    # IPv4 字段
    ttl: int = 64
    identification: int = 1
    ip_flags: int = 0               # 3 bit：保留位 / DF / MF
    dscp: int = 0

    # 以太网字段：第一跳为 H1 到默认网关（路由器 A）的 MAC
    src_mac: str = "00:1a:2b:00:00:01"
    dst_mac: str = "00:1a:2b:00:01:01"
    ethertype: int = 0x0800


@dataclass
class EncapsulationResult:
    """五层封装结果。"""

    message: ChatMessage
    config: EncapsulationConfig
    app_data: bytes
    tcp: Any
    ipv4: Any
    ethernet: Any
    frame_bytes: bytes
    bitstream: str                  # MSB-first 比特流，可用于 decapsulate 还原
    wire_bitstream: str             # 每字节 LSB-first 的线路发送顺序
    layer_snapshots: list[LayerSnapshot] = field(default_factory=list)


@dataclass
class DecapsulationResult:
    """五层解封装结果（成功或失败均返回结构化信息）。"""

    success: bool
    error: str = ""
    failed_layer: str = ""
    message: Optional[ChatMessage] = None
    app_data: bytes = b""
    ethernet: Any = None
    ipv4: Any = None
    tcp: Any = None
    frame_bytes: bytes = b""
    bitstream: str = ""
    layer_snapshots: list[LayerSnapshot] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)


@dataclass
class ForwardResult:
    """路由器对一帧数据的逐跳处理结果。"""

    accepted: bool
    router_id: str
    input_frame: bytes
    output_frame: bytes = b""
    frame_before: Any = None
    frame_after: Any = None
    ip_before: Any = None
    ip_after: Any = None
    decision: Optional[RouteDecision] = None
    ttl_before: int = 0
    ttl_after: int = 0
    checksum_before: int = 0
    checksum_after: int = 0
    dst_mac_before: str = ""
    src_mac_before: str = ""
    dst_mac_after: str = ""
    src_mac_after: str = ""
    drop_reason: str = ""
    logs: list[str] = field(default_factory=list)
