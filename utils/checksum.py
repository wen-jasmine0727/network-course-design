"""校验和算法：16 位反码求和（Internet Checksum）。"""

from __future__ import annotations

import struct


def ones_complement_sum(data: bytes) -> int:
    """按 16 位大端分组做反码求和（带回卷进位），返回折叠后的 16 位值。

    数据长度为奇数时，在末尾补一个 0 字节，符合 RFC 1071 规定。
    """
    if not data:
        return 0
    if len(data) % 2 == 1:
        data = data + b"\x00"
    total = 0
    for (word,) in struct.iter_unpack("!H", data):
        total += word
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total & 0xFFFF


def internet_checksum(data: bytes) -> int:
    """计算 RFC 1071 校验和：反码求和后取反码。"""
    return (~ones_complement_sum(data)) & 0xFFFF


def verify_internet_checksum(data_with_checksum: bytes) -> bool:
    """验证包含校验和字段的数据：反码和应为 0xFFFF。"""
    return ones_complement_sum(data_with_checksum) == 0xFFFF


def _ipv4_bytes(ip: str) -> bytes:
    import ipaddress

    return ipaddress.IPv4Address(ip).packed


def build_tcp_pseudo_header(src_ip: str, dst_ip: str, tcp_length: int) -> bytes:
    """构造 TCP 校验和使用的 IPv4 伪首部（12 字节）。"""
    if not 0 <= tcp_length <= 0xFFFF:
        raise ValueError("TCP 长度超出 16 位范围")
    return (
        _ipv4_bytes(src_ip)
        + _ipv4_bytes(dst_ip)
        + b"\x00"
        + bytes([6])                     # 协议号：TCP = 6
        + struct.pack("!H", tcp_length)
    )


def tcp_checksum(src_ip: str, dst_ip: str, tcp_segment: bytes) -> int:
    """计算 TCP 校验和：伪首部 + TCP 首部（校验和字段置 0）+ TCP 数据。"""
    pseudo = build_tcp_pseudo_header(src_ip, dst_ip, len(tcp_segment))
    return internet_checksum(pseudo + tcp_segment)


def verify_tcp_checksum(src_ip: str, dst_ip: str, tcp_segment: bytes) -> bool:
    """验证 TCP 报文段校验和（重新计算并与首部中的校验和字段比较）。"""
    if len(tcp_segment) < 20:
        return False
    stored = int.from_bytes(tcp_segment[16:18], "big")
    zeroed = tcp_segment[:16] + b"\x00\x00" + tcp_segment[18:]
    return tcp_checksum(src_ip, dst_ip, zeroed) == stored
