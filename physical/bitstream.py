"""物理层：字节流与二进制比特流相互转换。"""

from __future__ import annotations

from ..errors import FrameFormatError
from ..models import FieldInfo


def bytes_to_bits(data: bytes, lsb_first: bool = False) -> str:
    """字节数组 -> 连续 0/1 字符串。

    默认按高位优先（MSB-first）输出，便于阅读与逐层展示；
    lsb_first=True 时每字节按低位优先输出，对应传统以太网线路发送顺序。
    """
    if lsb_first:
        return "".join(f"{byte:08b}"[::-1] for byte in data)
    return "".join(f"{byte:08b}" for byte in data)


def bits_to_bytes(bits: str, lsb_first: bool = False) -> bytes:
    """连续 0/1 字符串 -> 字节数组（严格校验长度与字符）。"""
    cleaned = "".join(bits.split())
    if not cleaned:
        return b""
    if any(ch not in "01" for ch in cleaned):
        raise FrameFormatError("比特流包含非 0/1 字符")
    if len(cleaned) % 8 != 0:
        raise FrameFormatError(f"比特流长度 {len(cleaned)} 不是 8 的整数倍")
    result = bytearray()
    for i in range(0, len(cleaned), 8):
        chunk = cleaned[i:i + 8]
        if lsb_first:
            chunk = chunk[::-1]
        result.append(int(chunk, 2))
    return bytes(result)


def bytes_to_wire_bits(data: bytes) -> str:
    """按传统以太网每字节 LSB-first 的线路顺序输出比特流。"""
    return bytes_to_bits(data, lsb_first=True)


def wire_bits_to_bytes(bits: str) -> bytes:
    """按 LSB-first 线路顺序还原字节数组。"""
    return bits_to_bytes(bits, lsb_first=True)


def physical_fields(data: bytes, bits: str, wire_bits: str) -> list[FieldInfo]:
    preview_bits = bits[:64] + (" …" if len(bits) > 64 else "")
    wire_preview = wire_bits[:64] + (" …" if len(wire_bits) > 64 else "")
    return [
        FieldInfo("上层数据", "—", f"{len(data)} 字节", "来自数据链路层的完整以太网帧"),
        FieldInfo("比特流长度", "—", f"{len(bits)} bit", "字节数 × 8，不含任何额外编码开销"),
        FieldInfo("显示顺序", "—", "MSB-first", "每字节高位在前，用于阅读与逐层调试展示"),
        FieldInfo("比特流前缀", "—", preview_bits, "实际由以太网帧逐字节转换得到的二进制比特"),
        FieldInfo("线路顺序", "—", "LSB-first", "传统以太网物理层每字节低位先发送的比特顺序"),
        FieldInfo("线路比特前缀", "—", wire_preview, "与上方向同源，仅字节内比特顺序相反"),
    ]
