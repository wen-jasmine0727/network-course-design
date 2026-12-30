"""运输层：TCP 报文段构建、序列化、解析与校验。"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from ..errors import ChecksumError, FrameFormatError
from ..models import FieldInfo
from ..utils.checksum import tcp_checksum, verify_tcp_checksum

# TCP 标志位（9 bit：NS CWR ECE URG ACK PSH RST SYN FIN）
FIN = 0x001
SYN = 0x002
RST = 0x004
PSH = 0x008
ACK = 0x010
URG = 0x020
ECE = 0x040
CWR = 0x080
NS = 0x100

_FLAG_ORDER = [
    (NS, "NS"), (CWR, "CWR"), (ECE, "ECE"), (URG, "URG"), (ACK, "ACK"),
    (PSH, "PSH"), (RST, "RST"), (SYN, "SYN"), (FIN, "FIN"),
]

TCP_HEADER_LEN = 20
TCP_MAX_HEADER_LEN = 60


def flags_to_string(flags: int) -> str:
    names = [name for bit, name in _FLAG_ORDER if flags & bit]
    return ", ".join(names) if names else "无"


def _validate_u16(name: str, value: int) -> None:
    if not 0 <= value <= 0xFFFF:
        raise ValueError(f"{name} 超出 16 位范围：{value}")


@dataclass
class TcpSegment:
    """TCP 报文段（固定 20 字节首部，支持可选选项）。"""

    src_port: int
    dst_port: int
    seq: int = 1
    ack: int = 0
    flags: int = PSH | ACK
    window: int = 65535
    urgent_pointer: int = 0
    options: bytes = b""
    payload: bytes = b""
    reserved: int = 0
    checksum: int = 0
    data_offset: int = field(init=False)

    def __post_init__(self) -> None:
        for name, value in (
            ("源端口", self.src_port), ("目的端口", self.dst_port),
            ("窗口", self.window), ("紧急指针", self.urgent_pointer),
        ):
            _validate_u16(name, value)
        if not 0 <= self.seq <= 0xFFFFFFFF:
            raise ValueError("TCP 序号超出 32 位范围")
        if not 0 <= self.ack <= 0xFFFFFFFF:
            raise ValueError("TCP 确认号超出 32 位范围")
        if not 0 <= self.flags <= 0x1FF:
            raise ValueError("TCP 标志位超出 9 位范围")
        if not 0 <= self.reserved <= 0x7:
            raise ValueError("TCP 保留字段超出 3 位范围")
        if len(self.options) % 4 != 0:
            raise ValueError("TCP 选项长度必须为 4 字节的整数倍")
        if len(self.options) > 40:
            raise ValueError("TCP 选项长度不能超过 40 字节")
        self.data_offset = (TCP_HEADER_LEN + len(self.options)) // 4

    @property
    def header_length(self) -> int:
        return self.data_offset * 4

    def header_bytes(self, checksum: int = 0) -> bytes:
        """构造首部字节；调用方需保证 checksum 已按伪首部规则算好。"""
        byte12 = (self.data_offset << 4) | ((self.reserved & 0x7) << 1) | ((self.flags >> 8) & 0x01)
        byte13 = self.flags & 0xFF
        header = struct.pack(
            "!HHIIBBHHH",
            self.src_port, self.dst_port, self.seq, self.ack,
            byte12, byte13, self.window, checksum, self.urgent_pointer,
        )
        return header + self.options

    def to_bytes(self, src_ip: str, dst_ip: str, auto_checksum: bool = True) -> bytes:
        """序列化为完整 TCP 报文段（含首部、选项与数据）。

        校验和覆盖伪首部 + TCP 首部 + TCP 数据，计算前校验和字段置 0。
        """
        base = self.header_bytes(0) + self.payload
        if auto_checksum:
            self.checksum = tcp_checksum(src_ip, dst_ip, base)
        segment = self.header_bytes(self.checksum) + self.payload
        # 用最终报文再次校验，确保写入的校验和位置正确
        if auto_checksum and tcp_checksum(src_ip, dst_ip, base) != self.checksum:
            raise ChecksumError("TCP 校验和回写失败")
        return segment

    @classmethod
    def from_bytes(
        cls,
        data: bytes,
        src_ip: str | None = None,
        dst_ip: str | None = None,
        verify_checksum: bool = True,
    ) -> "TcpSegment":
        """解析 TCP 报文段；校验和验证需要提供 IP 地址以构造伪首部。"""
        if len(data) < TCP_HEADER_LEN:
            raise FrameFormatError(f"TCP 报文段长度不足 20 字节（实际 {len(data)} 字节）")
        (
            src_port, dst_port, seq, ack, byte12, byte13, window, checksum, urgent_pointer
        ) = struct.unpack("!HHIIBBHHH", data[:TCP_HEADER_LEN])
        data_offset = byte12 >> 4
        reserved = (byte12 >> 1) & 0x07
        ns = byte12 & 0x01
        if data_offset < 5:
            raise FrameFormatError(f"TCP 数据偏移非法：{data_offset}（最小为 5）")
        header_len = data_offset * 4
        if header_len > len(data):
            raise FrameFormatError(
                f"TCP 首部长度 {header_len} 字节超过报文段总长度 {len(data)} 字节"
            )
        flags = (ns << 8) | byte13
        options = data[TCP_HEADER_LEN:header_len]
        payload = data[header_len:]
        if verify_checksum:
            if src_ip is None or dst_ip is None:
                raise ValueError("验证 TCP 校验和需要提供源 IP 与目的 IP")
            if not verify_tcp_checksum(src_ip, dst_ip, data):
                zeroed = data[:16] + bytes(2) + data[18:]
                expected = tcp_checksum(src_ip, dst_ip, zeroed)
                raise ChecksumError(
                    f"TCP 校验和错误：报文携带 0x{checksum:04X}，"
                    f"按伪首部重新计算应为 0x{expected:04X}"
                )
        return cls(
            src_port=src_port, dst_port=dst_port, seq=seq, ack=ack,
            flags=flags, window=window, urgent_pointer=urgent_pointer,
            options=options, payload=payload, reserved=reserved, checksum=checksum,
        )

    def fields(self, verified: bool = False, checksum_note: str | None = None) -> list[FieldInfo]:
        if checksum_note is None:
            checksum_note = "校验通过" if verified else "发送端计算值"
        result = [
            FieldInfo("源端口", "16 bit", f"{self.src_port} (0x{self.src_port:04X})",
                      "字节 0–1：发送端应用进程端口号"),
            FieldInfo("目的端口", "16 bit", f"{self.dst_port} (0x{self.dst_port:04X})",
                      "字节 2–3：接收端应用进程端口号"),
            FieldInfo("序号", "32 bit", f"{self.seq} (0x{self.seq:08X})",
                      "字节 4–7：本报文段数据第一个字节的序号"),
            FieldInfo("确认号", "32 bit", f"{self.ack} (0x{self.ack:08X})",
                      "字节 8–11：期望收到对方下一个字节的序号，ACK=1 时有效"),
            FieldInfo("数据偏移", "4 bit", f"{self.data_offset}（首部 {self.header_length} 字节）",
                      "字节 12 高 4 位：首部长度，单位 4 字节；无选项时为 5"),
            FieldInfo("保留字段", "3 bit", str(self.reserved),
                      "字节 12 第 4–6 位：保留，按规范置 0"),
            FieldInfo("标志位", "9 bit", f"0x{self.flags:03X}（{flags_to_string(self.flags)}）",
                      "字节 12 最低位 + 字节 13：NS/CWR/ECE/URG/ACK/PSH/RST/SYN/FIN"),
            FieldInfo("窗口大小", "16 bit", f"{self.window} (0x{self.window:04X})",
                      "字节 14–15：接收窗口，用于流量控制"),
            FieldInfo("校验和", "16 bit", f"0x{self.checksum:04X}（{checksum_note}）",
                      "字节 16–17：伪首部 + TCP 首部 + 数据 的 16 位反码和"),
            FieldInfo("紧急指针", "16 bit", str(self.urgent_pointer),
                      "字节 18–19：URG=1 时指出紧急数据末尾的位置"),
        ]
        if self.options:
            result.append(FieldInfo("选项", f"{len(self.options)} 字节",
                                    self.options.hex(" ").upper(),
                                    "可选字段，长度须为 4 字节的整数倍"))
        result.append(FieldInfo("数据", f"{len(self.payload)} 字节",
                                f"UTF-8 应用数据（{len(self.payload)} 字节）",
                                "TCP 数据部分，承载应用层聊天消息"))
        return result


def build_tcp_segment(
    src_port: int,
    dst_port: int,
    payload: bytes = b"",
    *,
    seq: int = 1,
    ack: int = 0,
    flags: int = PSH | ACK,
    window: int = 65535,
    urgent_pointer: int = 0,
    options: bytes = b"",
    src_ip: str = "10.0.0.2",
    dst_ip: str = "10.0.5.2",
) -> bytes:
    """便捷函数：直接构建并序列化一个 TCP 报文段。"""
    return TcpSegment(
        src_port=src_port, dst_port=dst_port, seq=seq, ack=ack, flags=flags,
        window=window, urgent_pointer=urgent_pointer, options=options, payload=payload,
    ).to_bytes(src_ip, dst_ip)
