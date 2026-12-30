"""A09 数据校验测试：Internet Checksum 与 CRC-32/FCS。"""

from __future__ import annotations

import unittest
import zlib

from member_A.errors import ChecksumError
from member_A.transport.tcp import ACK, PSH, TcpSegment
from member_A.utils.checksum import (
    build_tcp_pseudo_header,
    internet_checksum,
    ones_complement_sum,
    tcp_checksum,
    verify_internet_checksum,
    verify_tcp_checksum,
)
from member_A.utils.crc32 import crc32, crc32_bytes, verify_fcs


class ChecksumTests(unittest.TestCase):
    def test_ipv4_header_checksum_known_vector(self) -> None:
        # 经典 IPv4 首部示例：校验和字段置 0 后计算结果应为 0xB861
        header_zero = bytes.fromhex("450000730000400040110000c0a80001c0a800c7")
        checksum = internet_checksum(header_zero)
        self.assertEqual(checksum, 0xB861)
        header = header_zero[:10] + checksum.to_bytes(2, "big") + header_zero[12:]
        self.assertTrue(verify_internet_checksum(header))

    def test_odd_length_ones_complement_sum(self) -> None:
        # 奇数长度末尾补 0，不能抛异常
        self.assertEqual(ones_complement_sum(b"\x12\x34\x56"), ones_complement_sum(b"\x12\x34\x56\x00"))
        self.assertEqual(internet_checksum(b""), 0xFFFF)

    def test_pseudo_header_format(self) -> None:
        pseudo = build_tcp_pseudo_header("10.0.0.2", "10.0.5.2", 34)
        self.assertEqual(len(pseudo), 12)
        self.assertEqual(pseudo[:8], bytes([10, 0, 0, 2, 10, 0, 5, 2]))
        self.assertEqual(pseudo[8], 0)
        self.assertEqual(pseudo[9], 6)
        self.assertEqual(int.from_bytes(pseudo[10:12], "big"), 34)

    def test_tcp_checksum_roundtrip_and_detection(self) -> None:
        payload = "您好，CQUer".encode("utf-8")
        seg = TcpSegment(src_port=50000, dst_port=8080, seq=7, ack=0, flags=PSH | ACK, payload=payload)
        raw = seg.to_bytes("10.0.0.2", "10.0.5.2")
        self.assertTrue(verify_tcp_checksum("10.0.0.2", "10.0.5.2", raw))
        # 数据任意一位变化必须被发现
        corrupted = bytearray(raw)
        corrupted[-1] ^= 0x01
        self.assertFalse(verify_tcp_checksum("10.0.0.2", "10.0.5.2", bytes(corrupted)))
        # 伪首部中的源 IP 变化也必须被发现
        self.assertFalse(verify_tcp_checksum("10.0.0.3", "10.0.5.2", raw))
        # 校验和字段重新计算应与原始一致
        zeroed = raw[:16] + b"\x00\x00" + raw[18:]
        self.assertEqual(tcp_checksum("10.0.0.2", "10.0.5.2", zeroed), int.from_bytes(raw[16:18], "big"))

    def test_tcp_checksum_odd_payload(self) -> None:
        seg = TcpSegment(src_port=1234, dst_port=80, payload=b"abc")
        raw = seg.to_bytes("192.168.1.2", "192.168.1.3")
        self.assertTrue(verify_tcp_checksum("192.168.1.2", "192.168.1.3", raw))
        self.assertEqual(len(raw), 23)


class Crc32Tests(unittest.TestCase):
    def test_standard_vector(self) -> None:
        self.assertEqual(crc32(b"123456789"), 0xCBF43926)

    def test_matches_zlib(self) -> None:
        for data in (b"", b"a", b"hello", bytes(range(256)), "中文CRC测试".encode("utf-8")):
            self.assertEqual(crc32(data), zlib.crc32(data) & 0xFFFFFFFF)

    def test_fcs_little_endian(self) -> None:
        self.assertEqual(crc32_bytes(b"123456789"), bytes.fromhex("2639F4CB"))

    def test_fcs_verify_detects_corruption(self) -> None:
        body = b"ethernet-frame-body" + b"\x00" * 46
        frame = body + crc32_bytes(body)
        self.assertTrue(verify_fcs(frame))
        corrupted = bytearray(frame)
        corrupted[3] ^= 0x80
        self.assertFalse(verify_fcs(bytes(corrupted)))
        self.assertFalse(verify_fcs(b"abc"))


if __name__ == "__main__":
    unittest.main()
