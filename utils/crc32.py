"""以太网 CRC-32 / FCS 实现（IEEE 802.3，反射多项式 0xEDB88320）。"""

from __future__ import annotations

POLY = 0xEDB88320


def _make_table() -> list[int]:
    table: list[int] = []
    for byte in range(256):
        crc = byte
        for _ in range(8):
            crc = (crc >> 1) ^ POLY if crc & 1 else crc >> 1
        table.append(crc & 0xFFFFFFFF)
    return table


_TABLE = _make_table()


def crc32(data: bytes, crc: int = 0) -> int:
    """标准 CRC-32：初值 0xFFFFFFFF，结果异或 0xFFFFFFFF。

    与 zlib.crc32 结果一致，测试向量 b"123456789" -> 0xCBF43926。
    """
    value = (crc ^ 0xFFFFFFFF) & 0xFFFFFFFF
    for byte in data:
        value = (value >> 8) ^ _TABLE[(value ^ byte) & 0xFF]
    return (value ^ 0xFFFFFFFF) & 0xFFFFFFFF


def crc32_bytes(data: bytes) -> bytes:
    """返回写入以太网帧的 4 字节 FCS（小端序：低字节先发送）。"""
    return crc32(data).to_bytes(4, "little")


def verify_fcs(frame: bytes) -> bool:
    """验证完整以太网帧（含末尾 4 字节 FCS）的 FCS 是否正确。"""
    if len(frame) < 4:
        return False
    body, fcs = frame[:-4], frame[-4:]
    return crc32_bytes(body) == fcs
