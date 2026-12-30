"""成员 A 对外统一 API 门面。

方法名与《成员 A 与成员 B 接口规范》保持一致，便于成员 B 集成：

    encapsulate()            五层封装（含应用层编码）
    decapsulate()            五层解封装
    parseFrame()             解析以太网帧（校验 FCS）
    forwardPacket()          路由器报文处理：更新 TTL/校验和并重新封装
    verifyFCS()              验证以太网帧 FCS
    calculateIPChecksum()    计算 IPv4 首部校验和
    calculateTCPChecksum()   计算 TCP 校验和（含伪首部）
"""

from __future__ import annotations

from .datalink.ethernet import EthernetFrame
from .models import (
    ChatMessage,
    DecapsulationResult,
    EncapsulationConfig,
    EncapsulationResult,
    ForwardResult,
)
from .router.packet_forwarding import forward_frame
from .simulation.demo_runner import run_demo
from .stack.decapsulation import decapsulate as _decapsulate
from .stack.encapsulation import encapsulate as _encapsulate
from .utils.checksum import internet_checksum, tcp_checksum
from .utils.crc32 import verify_fcs


def encapsulate(
    message: ChatMessage | str,
    config: EncapsulationConfig | None = None,
) -> EncapsulationResult:
    return _encapsulate(message, config)


def decapsulate(data: bytes | str, **kwargs) -> DecapsulationResult:
    return _decapsulate(data, **kwargs)


def parseFrame(frame_bytes: bytes, verify: bool = True) -> EthernetFrame:
    """解析以太网帧；verify=True 时校验 FCS。"""
    return EthernetFrame.from_bytes(frame_bytes, verify_fcs_flag=verify)


def forwardPacket(frame_bytes: bytes, router_id: str, routing) -> ForwardResult:
    """路由器处理一帧：拆帧、TTL-1、重算校验和、按 B 的路由决策重封装。"""
    return forward_frame(frame_bytes, router_id, routing)


def verifyFCS(frame_bytes: bytes) -> bool:
    return verify_fcs(frame_bytes)


def calculateIPChecksum(header_with_zero: bytes) -> int:
    return internet_checksum(header_with_zero)


def calculateTCPChecksum(src_ip: str, dst_ip: str, segment_with_zero: bytes) -> int:
    return tcp_checksum(src_ip, dst_ip, segment_with_zero)


__all__ = [
    "encapsulate", "decapsulate", "parseFrame", "forwardPacket",
    "verifyFCS", "calculateIPChecksum", "calculateTCPChecksum", "run_demo",
    "ChatMessage", "EncapsulationConfig", "EncapsulationResult",
    "DecapsulationResult", "ForwardResult",
]
