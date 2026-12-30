"""十六进制 / 二进制 / MAC 等文本格式化工具（供可视化与日志使用）。"""

from __future__ import annotations

import re

_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")


def format_hex(data: bytes, sep: str = " ") -> str:
    return sep.join(f"{b:02X}" for b in data)


def format_hexdump(data: bytes, width: int = 16) -> str:
    """生成标准 hexdump 文本：偏移 + 十六进制 + ASCII。"""
    if not data:
        return "(空)"
    lines: list[str] = []
    for offset in range(0, len(data), width):
        chunk = data[offset:offset + width]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        hex_part = hex_part.ljust(width * 3 - 1)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{offset:08X}  {hex_part}  |{ascii_part}|")
    return "\n".join(lines)


def format_binary(data: bytes, group: int = 8, per_line: int = 20) -> str:
    """按字节输出二进制（每字节高位在前，MSB-first）。"""
    bits = "".join(f"{b:08b}" for b in data)
    groups = [bits[i:i + group] for i in range(0, len(bits), group)]
    lines = [" ".join(groups[i:i + per_line]) for i in range(0, len(groups), per_line)]
    return "\n".join(lines) if lines else "(空)"


def format_bitstream_lines(bits: str, bytes_per_line: int = 8) -> str:
    """把连续的 0/1 字符串按字节分组换行展示。"""
    if not bits:
        return "(空)"
    chunks = [bits[i:i + 8] for i in range(0, len(bits), 8)]
    lines = [" ".join(chunks[i:i + bytes_per_line]) for i in range(0, len(chunks), bytes_per_line)]
    return "\n".join(lines)


def is_valid_mac(mac: str) -> bool:
    return bool(_MAC_RE.match(mac))


def normalize_mac(mac: str) -> str:
    """校验并规范化为小写冒号十六进制形式。"""
    if not is_valid_mac(mac):
        raise ValueError(f"非法 MAC 地址：{mac!r}（应为 xx:xx:xx:xx:xx:xx）")
    return mac.lower()


def mac_to_bytes(mac: str) -> bytes:
    return bytes(int(part, 16) for part in normalize_mac(mac).split(":"))


def bytes_to_mac(data: bytes) -> str:
    if len(data) != 6:
        raise ValueError("MAC 地址必须为 6 字节")
    return ":".join(f"{b:02x}" for b in data)
