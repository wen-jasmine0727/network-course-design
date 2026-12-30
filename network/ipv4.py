"""网络层：IPv4 数据报构建、序列化、解析与首部校验。"""

from __future__ import annotations

import ipaddress
import struct
from dataclasses import dataclass, replace

from ..errors import ChecksumError, FrameFormatError, PacketTooLargeError, TTLExhaustedError
from ..models import FieldInfo
from ..utils.checksum import internet_checksum, verify_internet_checksum

IPV4_VERSION = 4
IPV4_HEADER_LEN = 20
IPV4_MAX_HEADER_LEN = 60
PROTO_TCP = 6

FLAG_RESERVED = 0b100
FLAG_DF = 0b010
FLAG_MF = 0b001


def ip_to_bytes(ip: str) -> bytes:
    try:
        return ipaddress.IPv4Address(ip).packed
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"非法 IPv4 地址：{ip!r}") from exc


def bytes_to_ip(data: bytes) -> str:
    return str(ipaddress.IPv4Address(data))


def trim_ethernet_padding(ethernet_payload: bytes) -> bytes:
    """根据 IPv4 总长度字段去掉以太网最小帧填充字节。

    若数据不足以判断，则原样返回，交由 IPv4 解析阶段报告格式错误。
    """
    if len(ethernet_payload) < 4:
        return ethernet_payload
    total_length = int.from_bytes(ethernet_payload[2:4], "big")
    if IPV4_HEADER_LEN <= total_length <= len(ethernet_payload):
        return ethernet_payload[:total_length]
    return ethernet_payload


@dataclass
class IPv4Packet:
    """IPv4 数据报（默认 20 字节首部，支持 IPv4 选项）。"""

    src_ip: str
    dst_ip: str
    payload: bytes = b""
    ttl: int = 64
    identification: int = 1
    flags: int = 0               # 3 bit：保留位 / DF / MF
    fragment_offset: int = 0     # 13 bit，单位为 8 字节
    dscp: int = 0                # 8 bit：DSCP(6) + ECN(2)
    protocol: int = PROTO_TCP
    options: bytes = b""
    total_length: int = 0        # 0 表示构建时按实际长度计算
    checksum: int = 0
    version: int = IPV4_VERSION

    def __post_init__(self) -> None:
        ip_to_bytes(self.src_ip)
        ip_to_bytes(self.dst_ip)
        if not 0 <= self.ttl <= 255:
            raise ValueError("TTL 超出 8 位范围")
        if not 0 <= self.identification <= 0xFFFF:
            raise ValueError("IPv4 标识超出 16 位范围")
        if not 0 <= self.flags <= 0b111:
            raise ValueError("IPv4 标志位超出 3 位范围")
        if not 0 <= self.fragment_offset <= 0x1FFF:
            raise ValueError("片偏移超出 13 位范围")
        if not 0 <= self.dscp <= 0xFF:
            raise ValueError("区分服务字段超出 8 位范围")
        if not 0 <= self.protocol <= 0xFF:
            raise ValueError("协议字段超出 8 位范围")
        if len(self.options) % 4 != 0:
            raise ValueError("IPv4 选项长度必须为 4 字节的整数倍")
        if len(self.options) > 40:
            raise ValueError("IPv4 选项长度不能超过 40 字节")

    @property
    def ihl(self) -> int:
        return (IPV4_HEADER_LEN + len(self.options)) // 4

    @property
    def header_length(self) -> int:
        return self.ihl * 4

    def _header_bytes(self, checksum: int) -> bytes:
        total_len = self.header_length + len(self.payload)
        flags_and_offset = ((self.flags & 0x7) << 13) | (self.fragment_offset & 0x1FFF)
        header = struct.pack(
            "!BBHHHBBH4s4s",
            ((self.version & 0xF) << 4) | (self.ihl & 0xF),
            self.dscp,
            total_len,
            self.identification,
            flags_and_offset,
            self.ttl,
            self.protocol,
            checksum,
            ip_to_bytes(self.src_ip),
            ip_to_bytes(self.dst_ip),
        )
        return header + self.options

    def to_bytes(self, auto_checksum: bool = True) -> bytes:
        """序列化为完整 IPv4 数据报；自动计算总长度与首部校验和。"""
        total_len = self.header_length + len(self.payload)
        if total_len > 0xFFFF:
            raise PacketTooLargeError(
                f"IPv4 数据报总长度 {total_len} 超过 65535 字节上限"
            )
        self.total_length = total_len
        if auto_checksum:
            self.checksum = internet_checksum(self._header_bytes(0))
        return self._header_bytes(self.checksum) + self.payload

    @classmethod
    def from_bytes(cls, data: bytes, verify_checksum: bool = True) -> "IPv4Packet":
        """解析 IPv4 数据报；自动忽略以太网填充的尾部多余字节。"""
        if len(data) < IPV4_HEADER_LEN:
            raise FrameFormatError(f"IPv4 数据报长度不足 20 字节（实际 {len(data)} 字节）")
        version_ihl = data[0]
        version = version_ihl >> 4
        ihl = version_ihl & 0x0F
        if version != IPV4_VERSION:
            raise FrameFormatError(f"不支持的 IP 版本：{version}（仅支持 IPv4）")
        if ihl < 5:
            raise FrameFormatError(f"IPv4 首部长度非法：IHL={ihl}（最小为 5）")
        header_len = ihl * 4
        if header_len > len(data):
            raise FrameFormatError(
                f"IPv4 首部长度 {header_len} 字节超过数据报实际长度 {len(data)} 字节"
            )
        dscp, total_length, identification, flags_offset = struct.unpack("!BHHH", data[1:8])
        ttl, protocol, checksum = struct.unpack("!BBH", data[8:12])
        src_ip = bytes_to_ip(data[12:16])
        dst_ip = bytes_to_ip(data[16:20])
        if total_length < header_len:
            raise FrameFormatError(
                f"IPv4 总长度 {total_length} 小于首部长度 {header_len}"
            )
        if total_length > len(data):
            raise FrameFormatError(
                f"IPv4 数据报不完整：总长度字段为 {total_length}，实际仅 {len(data)} 字节"
            )
        header = data[:header_len]
        if verify_checksum and not verify_internet_checksum(header):
            zeroed = header[:10] + bytes(2) + header[12:]
            expected = internet_checksum(zeroed)
            raise ChecksumError(
                f"IPv4 首部校验和错误：报文携带 0x{checksum:04X}，"
                f"重新计算应为 0x{expected:04X}"
            )
        packet_bytes = data[:total_length]
        flags = (flags_offset >> 13) & 0x07
        fragment_offset = flags_offset & 0x1FFF
        return cls(
            src_ip=src_ip,
            dst_ip=dst_ip,
            payload=packet_bytes[header_len:],
            ttl=ttl,
            identification=identification,
            flags=flags,
            fragment_offset=fragment_offset,
            dscp=dscp,
            protocol=protocol,
            options=header[IPV4_HEADER_LEN:],
            total_length=total_length,
            checksum=checksum,
            version=version,
        )

    def decrement_ttl(self) -> "IPv4Packet":
        """返回 TTL 减 1 的新数据报（校验和清零，序列化时自动重算）。"""
        if self.ttl <= 1:
            raise TTLExhaustedError(f"TTL={self.ttl}，减 1 后为 0，数据报被丢弃")
        return replace(self, ttl=self.ttl - 1, checksum=0, total_length=0)

    def fields(self, verified: bool = False, checksum_note: str | None = None) -> list[FieldInfo]:
        flag_names = []
        flag_names.append("保留=1" if self.flags & FLAG_RESERVED else "保留=0")
        flag_names.append("DF=1" if self.flags & FLAG_DF else "DF=0")
        flag_names.append("MF=1" if self.flags & FLAG_MF else "MF=0")
        if checksum_note is None:
            checksum_note = "首部校验通过" if verified else "发送端计算值"
        protocol_note = "TCP" if self.protocol == PROTO_TCP else f"协议号 {self.protocol}"
        result = [
            FieldInfo("版本", "4 bit", f"{self.version}（IPv4）",
                      "字节 0 高 4 位：IP 协议版本号"),
            FieldInfo("首部长度", "4 bit", f"{self.ihl}（{self.header_length} 字节）",
                      "字节 0 低 4 位：首部长度，单位 4 字节；无选项时为 5"),
            FieldInfo("区分服务", "8 bit", f"0x{self.dscp:02X}",
                      "字节 1：DSCP 服务质量标记 + ECN 拥塞通知"),
            FieldInfo("总长度", "16 bit",
                      f"{self.total_length} 字节（首部 {self.header_length} + 数据 {len(self.payload)}）",
                      "字节 2–3：IPv4 首部与数据的总字节数，最大 65535"),
            FieldInfo("标识", "16 bit", f"{self.identification} (0x{self.identification:04X})",
                      "字节 4–5：同一数据报的分片共享相同标识"),
            FieldInfo("标志", "3 bit", f"{self.flags:03b}（{'，'.join(flag_names)}）",
                      "字节 6 高 3 位：控制是否允许分片以及是否还有分片"),
            FieldInfo("片偏移", "13 bit", f"{self.fragment_offset}（×8 = {self.fragment_offset * 8} 字节）",
                      "字节 6 低 5 位 + 字节 7：该分片在原始数据报中的位置"),
            FieldInfo("TTL", "8 bit", f"{self.ttl}",
                      "字节 8：生存时间；每经过一台路由器减 1，为 0 时丢弃"),
            FieldInfo("协议", "8 bit", f"{self.protocol}（{protocol_note}）",
                      "字节 9：上层协议类型，TCP 对应 6"),
            FieldInfo("首部校验和", "16 bit", f"0x{self.checksum:04X}（{checksum_note}）",
                      "字节 10–11：仅对 IPv4 首部做 16 位反码求和（计算时该字段置 0）"),
            FieldInfo("源 IP 地址", "32 bit", self.src_ip,
                      "字节 12–15：端到端发送主机地址，转发过程中保持不变"),
            FieldInfo("目的 IP 地址", "32 bit", self.dst_ip,
                      "字节 16–19：端到端接收主机地址，转发过程中保持不变"),
        ]
        if self.options:
            result.append(FieldInfo("选项", f"{len(self.options)} 字节",
                                    self.options.hex(" ").upper(),
                                    "可选字段，长度须为 4 字节的整数倍"))
        result.append(FieldInfo("数据", f"{len(self.payload)} 字节",
                                f"承载 {len(self.payload)} 字节上层 TCP 报文段",
                                "IPv4 数据部分；普通转发时内容不变"))
        return result
