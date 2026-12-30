"""A01–A05 协议层构建与解析测试。"""

from __future__ import annotations

import unittest

from member_A.application.chat_handler import ChatSession
from member_A.application.message import decode_content, encode_content
from member_A.datalink.ethernet import EthernetFrame
from member_A.errors import (
    ChecksumError,
    FrameFormatError,
    MessageEncodingError,
    PacketTooLargeError,
    TTLExhaustedError,
)
from member_A.network.ipv4 import IPv4Packet, trim_ethernet_padding
from member_A.physical.bitstream import (
    bits_to_bytes,
    bytes_to_bits,
    bytes_to_wire_bits,
    wire_bits_to_bytes,
)
from member_A.transport.tcp import ACK, PSH, SYN, TcpSegment, flags_to_string
from member_A.utils.crc32 import crc32_bytes, verify_fcs


class ApplicationTests(unittest.TestCase):
    def test_utf8_chinese_and_english(self) -> None:
        text = "您好，CQUer"
        data = encode_content(text)
        self.assertEqual(len(data), 14)  # 3 个中文符号 ×3 + 5 个 ASCII
        self.assertEqual(decode_content(data), text)

    def test_invalid_utf8_rejected(self) -> None:
        with self.assertRaises(MessageEncodingError):
            decode_content(b"\xff\xfe\xfd")

    def test_chat_session(self) -> None:
        session = ChatSession()
        msg = session.compose("Hello Network!")
        self.assertEqual((msg.message_id, msg.source, msg.destination), (1, "H1", "H2"))
        payload = session.payload(msg)
        received = session.receive(payload)
        self.assertEqual(received.content, "Hello Network!")
        self.assertEqual(received.message_id, 2)
        self.assertEqual(session.inbox[0].content, "Hello Network!")


class TcpTests(unittest.TestCase):
    def test_header_layout_and_parse(self) -> None:
        seg = TcpSegment(
            src_port=50000, dst_port=8080, seq=0x12345678, ack=0x9ABCDEF0,
            flags=PSH | ACK, window=0x4000, urgent_pointer=0, payload=b"Hello",
        )
        raw = seg.to_bytes("10.0.0.2", "10.0.5.2")
        self.assertEqual(len(raw), 25)
        self.assertEqual(raw[0:2], b"\xC3\x50")            # 50000
        self.assertEqual(raw[2:4], b"\x1F\x90")            # 8080
        self.assertEqual(raw[4:8], bytes.fromhex("12345678"))
        self.assertEqual(raw[8:12], bytes.fromhex("9ABCDEF0"))
        self.assertEqual(raw[12] >> 4, 5)                 # 数据偏移 = 5
        self.assertEqual(raw[12] & 0x0F, 0)               # 保留 + NS = 0
        self.assertEqual(raw[13], PSH | ACK)              # 标志低 8 位
        self.assertEqual(raw[14:16], b"\x40\x00")
        parsed = TcpSegment.from_bytes(raw, "10.0.0.2", "10.0.5.2")
        self.assertEqual((parsed.src_port, parsed.dst_port), (50000, 8080))
        self.assertEqual(parsed.seq, 0x12345678)
        self.assertEqual(parsed.ack, 0x9ABCDEF0)
        self.assertEqual(parsed.flags, PSH | ACK)
        self.assertEqual(parsed.window, 0x4000)
        self.assertEqual(parsed.payload, b"Hello")
        self.assertEqual(parsed.checksum, seg.checksum)
        self.assertEqual(parsed.header_length, 20)

    def test_options_data_offset(self) -> None:
        seg = TcpSegment(src_port=1, dst_port=2, options=b"\x01\x01\x08\x0A", payload=b"x")
        raw = seg.to_bytes("10.0.0.2", "10.0.5.2")
        self.assertEqual(seg.data_offset, 6)
        self.assertEqual(len(raw), 20 + 4 + 1)
        parsed = TcpSegment.from_bytes(raw, "10.0.0.2", "10.0.5.2")
        self.assertEqual(parsed.options, b"\x01\x01\x08\x0A")
        self.assertEqual(parsed.payload, b"x")

    def test_flags_and_checksum_error(self) -> None:
        self.assertEqual(flags_to_string(SYN), "SYN")
        raw = bytearray(TcpSegment(src_port=1, dst_port=2, payload=b"abc").to_bytes("10.0.0.2", "10.0.5.2"))
        raw[-1] ^= 0xFF
        with self.assertRaises(ChecksumError):
            TcpSegment.from_bytes(bytes(raw), "10.0.0.2", "10.0.5.2")
        with self.assertRaises(FrameFormatError):
            TcpSegment.from_bytes(b"\x00" * 19)


class Ipv4Tests(unittest.TestCase):
    def test_build_parse_and_checksum(self) -> None:
        pkt = IPv4Packet(
            src_ip="10.0.0.2", dst_ip="10.0.5.2", payload=b"tcp-segment",
            ttl=64, identification=0x1234, flags=0b010,
        )
        raw = pkt.to_bytes()
        self.assertEqual(len(raw), 20 + 11)
        self.assertEqual(raw[0], 0x45)
        self.assertEqual(int.from_bytes(raw[2:4], "big"), 31)
        self.assertEqual(raw[8], 64)
        self.assertEqual(raw[9], 6)
        self.assertEqual((raw[6] >> 6) & 1, 1)  # DF=1
        parsed = IPv4Packet.from_bytes(raw)
        self.assertEqual(parsed.payload, b"tcp-segment")
        self.assertEqual(parsed.src_ip, "10.0.0.2")
        self.assertEqual(parsed.total_length, 31)
        self.assertTrue(parsed.checksum != 0)

    def test_detects_header_error(self) -> None:
        raw = bytearray(IPv4Packet(src_ip="10.0.0.2", dst_ip="10.0.5.2", payload=b"abc").to_bytes())
        raw[8] = 63  # 修改 TTL 但不更新校验和
        with self.assertRaises(ChecksumError):
            IPv4Packet.from_bytes(bytes(raw))

    def test_ttl_decrement_and_exhaust(self) -> None:
        pkt = IPv4Packet(src_ip="10.0.0.2", dst_ip="10.0.5.2", payload=b"abc", ttl=2)
        pkt.to_bytes()
        updated = pkt.decrement_ttl()
        updated_bytes = updated.to_bytes()
        self.assertEqual(updated.ttl, 1)
        self.assertNotEqual(updated.checksum, pkt.checksum)
        IPv4Packet.from_bytes(updated_bytes)  # 新校验和必须有效
        with self.assertRaises(TTLExhaustedError):
            IPv4Packet(src_ip="10.0.0.2", dst_ip="10.0.5.2", ttl=1).decrement_ttl()

    def test_oversize_and_truncated(self) -> None:
        with self.assertRaises(PacketTooLargeError):
            IPv4Packet(src_ip="10.0.0.2", dst_ip="10.0.5.2", payload=b"x" * 65516).to_bytes()
        with self.assertRaises(FrameFormatError):
            IPv4Packet.from_bytes(b"\x45\x00")
        raw = IPv4Packet(src_ip="10.0.0.2", dst_ip="10.0.5.2", payload=b"abc").to_bytes()
        with self.assertRaises(FrameFormatError):
            IPv4Packet.from_bytes(raw[:-1])

    def test_trim_padding(self) -> None:
        raw = IPv4Packet(src_ip="10.0.0.2", dst_ip="10.0.5.2", payload=b"abc").to_bytes()
        padded = raw + b"\x00" * 20
        self.assertEqual(trim_ethernet_padding(padded), raw)


class EthernetTests(unittest.TestCase):
    SRC = "00:1a:2b:00:00:01"
    DST = "00:1a:2b:00:01:01"

    def test_minimum_frame_and_padding(self) -> None:
        frame = EthernetFrame(
            dst_mac=self.DST, src_mac=self.SRC, payload=b"hello", ethertype=0x88B5
        )
        raw = frame.to_bytes()
        self.assertEqual(len(raw), 64)
        self.assertEqual(frame.padding_len, 41)
        self.assertTrue(verify_fcs(raw))
        parsed = EthernetFrame.from_bytes(raw)
        self.assertEqual(parsed.dst_mac, self.DST)
        self.assertEqual(parsed.src_mac, self.SRC)
        self.assertEqual(parsed.ethertype, 0x88B5)
        # 非 IPv4 协议无法根据上层长度判断有效载荷，解析结果保留 46 字节数据字段
        self.assertEqual(len(parsed.data_field), 46)
        self.assertTrue(parsed.data_field.startswith(b"hello"))
        self.assertEqual(parsed.fcs, frame.fcs)

    def test_corruption_detected(self) -> None:
        raw = bytearray(EthernetFrame(dst_mac=self.DST, src_mac=self.SRC, payload=b"hello").to_bytes())
        raw[18] ^= 0x01
        with self.assertRaises(ChecksumError):
            EthernetFrame.from_bytes(bytes(raw))

    def test_oversize_rejected(self) -> None:
        with self.assertRaises(PacketTooLargeError):
            EthernetFrame(dst_mac=self.DST, src_mac=self.SRC, payload=b"x" * 1501)

    def test_ipv4_padding_stripped(self) -> None:
        ip_raw = IPv4Packet(src_ip="10.0.0.2", dst_ip="10.0.5.2", payload=b"abc").to_bytes()
        frame = EthernetFrame(dst_mac=self.DST, src_mac=self.SRC, payload=ip_raw)
        raw = frame.to_bytes()
        self.assertEqual(len(raw), 64)  # 14 + 46 + 4，IP 只有 23 字节，需要 23 字节填充
        parsed = EthernetFrame.from_bytes(raw)
        self.assertEqual(parsed.payload, ip_raw)
        self.assertEqual(parsed.padding_len, 23)


class PhysicalTests(unittest.TestCase):
    def test_roundtrip_msb_and_wire_order(self) -> None:
        data = bytes(range(256))
        bits = bytes_to_bits(data)
        self.assertEqual(len(bits), 2048)
        self.assertEqual(bits_to_bytes(bits), data)
        wire = bytes_to_wire_bits(data)
        self.assertEqual(wire_bits_to_bytes(wire), data)
        self.assertEqual(bytes_to_bits(b"\x48")[:8], "01001000")
        self.assertEqual(bytes_to_wire_bits(b"\x48"), "00010010")

    def test_invalid_bitstream(self) -> None:
        with self.assertRaises(FrameFormatError):
            bits_to_bytes("0102")
        with self.assertRaises(FrameFormatError):
            bits_to_bytes("0101010")


if __name__ == "__main__":
    unittest.main()
