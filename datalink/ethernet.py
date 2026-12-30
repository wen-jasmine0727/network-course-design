"""数据链路层：以太网 II 帧构建、解析与 FCS 校验。"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from ..errors import ChecksumError, FrameFormatError, PacketTooLargeError
from ..models import FieldInfo
from ..utils.crc32 import crc32, crc32_bytes, verify_fcs
from ..utils.formatting import bytes_to_mac, mac_to_bytes, normalize_mac

ETHERNET_HEADER_LEN = 14
FCS_LEN = 4
MIN_PAYLOAD = 46          # 以太网最小数据字段（不含 FCS）
MAX_PAYLOAD = 1500        # 普通以太网 MTU
MIN_FRAME_LEN = 64        # 14 + 46 + 4
MAX_FRAME_LEN = 1518      # 14 + 1500 + 4
ETHER_TYPE_IPV4 = 0x0800


@dataclass
class EthernetFrame:
    """以太网 II 帧（不含前导码与帧起始定界符，FCS 由本模块计算）。"""

    dst_mac: str
    src_mac: str
    payload: bytes = b""
    ethertype: int = ETHER_TYPE_IPV4
    padding_len: int | None = None
    fcs: int = 0

    def __post_init__(self) -> None:
        self.dst_mac = normalize_mac(self.dst_mac)
        self.src_mac = normalize_mac(self.src_mac)
        if not 0 <= self.ethertype <= 0xFFFF:
            raise ValueError("EtherType 超出 16 位范围")
        if len(self.payload) > MAX_PAYLOAD:
            raise PacketTooLargeError(
                f"以太网帧数据部分 {len(self.payload)} 字节超过 MTU {MAX_PAYLOAD} 字节"
            )
        if self.padding_len is None:
            self.padding_len = max(0, MIN_PAYLOAD - len(self.payload))
        if self.padding_len < 0:
            raise ValueError("填充长度不能为负数")

    @property
    def data_field(self) -> bytes:
        """以太网数据字段（实际载荷 + 0 填充）。"""
        return self.payload + b"\x00" * self.padding_len

    @property
    def total_length(self) -> int:
        return ETHERNET_HEADER_LEN + len(self.payload) + self.padding_len + FCS_LEN

    def _body(self, fcs: int) -> bytes:
        return (
            mac_to_bytes(self.dst_mac)
            + mac_to_bytes(self.src_mac)
            + struct.pack("!H", self.ethertype)
            + self.data_field
            + fcs.to_bytes(4, "little")
        )

    def to_bytes(self) -> bytes:
        """序列化完整帧并自动计算 FCS（CRC-32，小端写入 4 字节）。"""
        body_without_fcs = (
            mac_to_bytes(self.dst_mac)
            + mac_to_bytes(self.src_mac)
            + struct.pack("!H", self.ethertype)
            + self.data_field
        )
        self.fcs = crc32(body_without_fcs)
        return body_without_fcs + self.fcs.to_bytes(4, "little")

    @classmethod
    def from_bytes(cls, raw: bytes, verify_fcs_flag: bool = True) -> "EthernetFrame":
        """解析以太网帧；默认校验 FCS，校验失败抛出 ChecksumError。"""
        if len(raw) < MIN_FRAME_LEN:
            raise FrameFormatError(
                f"以太网帧长度不足 64 字节（实际 {len(raw)} 字节），可能缺少填充或 FCS"
            )
        if len(raw) > MAX_FRAME_LEN:
            raise FrameFormatError(
                f"以太网帧长度 {len(raw)} 字节超过普通以太网最大帧长 {MAX_FRAME_LEN} 字节"
            )
        if verify_fcs_flag and not verify_fcs(raw):
            stored = int.from_bytes(raw[-4:], "little")
            actual = crc32(raw[:-4])
            raise ChecksumError(
                f"以太网帧 FCS 校验失败：帧尾 FCS=0x{stored:08X}，"
                f"按接收内容重新计算为 0x{actual:08X}"
            )
        dst_mac = bytes_to_mac(raw[0:6])
        src_mac = bytes_to_mac(raw[6:12])
        (ethertype,) = struct.unpack("!H", raw[12:14])
        data_field = raw[14:-4]
        # 根据 IPv4 总长度字段识别并剥离最小帧填充，便于上层直接解析
        payload, padding_len = data_field, 0
        if ethertype == ETHER_TYPE_IPV4 and len(data_field) >= 20:
            version = data_field[0] >> 4
            total_length = int.from_bytes(data_field[2:4], "big")
            if version == 4 and 20 <= total_length <= len(data_field):
                payload = data_field[:total_length]
                padding_len = len(data_field) - total_length
        fcs = int.from_bytes(raw[-4:], "little")
        return cls(
            dst_mac=dst_mac, src_mac=src_mac, payload=payload, ethertype=ethertype,
            padding_len=padding_len, fcs=fcs,
        )

    def fields(self, verified: bool = False, fcs_note: str | None = None) -> list[FieldInfo]:
        if fcs_note is None:
            fcs_note = "CRC-32 校验通过" if verified else "发送端计算值"
        ethertype_note = "IPv4" if self.ethertype == ETHER_TYPE_IPV4 else "其他协议"
        return [
            FieldInfo("目的 MAC 地址", "48 bit", self.dst_mac,
                      "字节 0–5：当前链路下一跳接口的 MAC 地址（逐跳变化）"),
            FieldInfo("源 MAC 地址", "48 bit", self.src_mac,
                      "字节 6–11：当前链路发送接口的 MAC 地址（逐跳变化）"),
            FieldInfo("类型", "16 bit", f"0x{self.ethertype:04X}（{ethertype_note}）",
                      "字节 12–13：上层协议类型，0x0800 表示 IPv4"),
            FieldInfo("数据", f"{len(self.payload)} 字节",
                      f"原始数据 {len(self.payload)} 字节；数据字段共 {len(self.data_field)} 字节",
                      "字节 14 起：承载 IPv4 数据报；不足 46 字节时补 0 填充"),
            FieldInfo("填充", f"{self.padding_len} 字节",
                      "无需填充" if self.padding_len == 0 else f"补 {self.padding_len} 个 0x00",
                      "保证数据字段不少于 46 字节，使帧长至少为 64 字节"),
            FieldInfo("FCS", "32 bit", f"0x{self.fcs:08X}（{fcs_note}）",
                      "帧尾 4 字节：对目的 MAC、源 MAC、类型、数据、填充做 CRC-32，小端序写入"),
        ]
