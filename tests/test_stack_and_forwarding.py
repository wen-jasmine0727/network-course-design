"""A06–A10：封装、解封装、路由器转发、校验与端到端演示测试。"""

from __future__ import annotations

import unittest

from member_A.datalink.ethernet import EthernetFrame
from member_A.errors import ChecksumError, ProtocolError, RouteNotFoundError
from member_A.interfaces.routing import CallableRoutingAdapter, as_routing_service
from member_A.models import EncapsulationConfig, RouteDecision
from member_A.router.packet_forwarding import forward_frame
from member_A.simulation.demo_routing import DemoRoutingService
from member_A.simulation.demo_runner import (
    SCENARIO_CRC,
    SCENARIO_NORMAL,
    SCENARIO_TTL,
    run_demo,
)
from member_A.stack.decapsulation import decapsulate
from member_A.stack.encapsulation import encapsulate
from member_A.transport.tcp import PSH, ACK, TcpSegment
from member_A.network.ipv4 import IPv4Packet
from member_A.utils.checksum import verify_tcp_checksum
from member_A.utils.crc32 import crc32_bytes, verify_fcs


def _recompute_fcs(frame: bytes) -> bytes:
    body = frame[:-4]
    return body + crc32_bytes(body)


class EncapsulationTests(unittest.TestCase):
    def test_five_layer_encapsulation(self) -> None:
        config = EncapsulationConfig()
        encap = encapsulate("您好，CQUer", config)
        self.assertEqual(
            [s.key for s in encap.layer_snapshots],
            ["application", "transport", "network", "data_link", "physical"],
        )
        self.assertEqual(encap.app_data, "您好，CQUer".encode("utf-8"))
        self.assertEqual(len(encap.tcp.payload), 14)
        self.assertEqual(encap.ipv4.total_length, 20 + len(encap.tcp.payload) + 20)
        self.assertEqual(len(encap.frame_bytes), 14 + 54 + 4)
        self.assertEqual(len(encap.bitstream), len(encap.frame_bytes) * 8)
        self.assertTrue(verify_fcs(encap.frame_bytes))
        self.assertTrue(verify_tcp_checksum(config.src_ip, config.dst_ip, encap.tcp.to_bytes(config.src_ip, config.dst_ip)))
        # 物理层转换必须可以无损还原
        self.assertEqual(encap.bitstream.count("0") + encap.bitstream.count("1"), len(encap.bitstream))
        for snapshot in encap.layer_snapshots:
            self.assertTrue(snapshot.fields, snapshot.key)
            self.assertTrue(snapshot.checks, snapshot.key)


class DecapsulationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = EncapsulationConfig()
        self.encap = encapsulate("您好，CQUer", self.config)

    def test_T01_T02_english_and_chinese_roundtrip(self) -> None:
        for text in ("Hello Network!", "您好，CQUer"):
            encap = encapsulate(text, self.config)
            result = decapsulate(
                encap.bitstream, expected_dst_ip=self.config.dst_ip,
                source_host="H1", destination_host="H2",
            )
            self.assertTrue(result.success, result.error)
            self.assertEqual(result.message.content, text)
            self.assertEqual(result.app_data, text.encode("utf-8"))
            self.assertEqual(
                [s.key for s in result.layer_snapshots],
                ["physical", "data_link", "network", "transport", "application"],
            )
            self.assertTrue(all(s.ok for s in result.layer_snapshots))

    def test_accepts_raw_frame_bytes_and_skips_checks(self) -> None:
        result = decapsulate(self.encap.frame_bytes)
        self.assertTrue(result.success, result.error)
        self.assertEqual(result.message.content, "您好，CQUer")
        corrupted = bytearray(self.encap.frame_bytes)
        corrupted[-1] ^= 0x01  # 只破坏 FCS
        skipped = decapsulate(bytes(corrupted), verify_checksums=False)
        self.assertTrue(skipped.success, skipped.error)
        failed = decapsulate(bytes(corrupted))
        self.assertFalse(failed.success)
        self.assertEqual(failed.failed_layer, "data_link")
        self.assertIn("FCS", failed.error)

    def test_T16_bad_fcs(self) -> None:
        corrupted = bytearray(self.encap.frame_bytes)
        corrupted[20] ^= 0x01
        result = decapsulate(bytes(corrupted), expected_dst_ip=self.config.dst_ip)
        self.assertFalse(result.success)
        self.assertEqual(result.failed_layer, "data_link")
        self.assertIn("FCS", result.error)
        last = result.layer_snapshots[-1]
        self.assertFalse(last.ok)
        self.assertEqual(last.key, "data_link")

    def test_unsupported_ethertype(self) -> None:
        frame = EthernetFrame(
            dst_mac=self.config.dst_mac, src_mac=self.config.src_mac,
            payload=self.encap.ipv4.to_bytes(), ethertype=0x0806,
        )
        raw = frame.to_bytes()
        self.assertTrue(verify_fcs(raw))
        result = decapsulate(raw)
        self.assertFalse(result.success)
        self.assertEqual(result.failed_layer, "data_link")
        self.assertIn("EtherType", result.error)

    def test_ip_header_checksum_error(self) -> None:
        raw = bytearray(self.encap.frame_bytes)
        raw[14 + 8] = 63  # 修改 TTL，不更新 IP 校验和，但重算 FCS 以越过链路层
        corrupted = _recompute_fcs(bytes(raw))
        result = decapsulate(corrupted)
        self.assertFalse(result.success)
        self.assertEqual(result.failed_layer, "network")
        self.assertIn("IPv4 首部校验和", result.error)

    def test_TCP_checksum_error(self) -> None:
        raw = bytearray(self.encap.frame_bytes)
        raw[14 + 20 + 20] ^= 0x01  # 修改 TCP 数据第一个字节
        corrupted = _recompute_fcs(bytes(raw))  # 让 FCS 仍然正确
        result = decapsulate(corrupted)
        self.assertFalse(result.success)
        self.assertEqual(result.failed_layer, "transport")
        self.assertIn("TCP 校验和", result.error)

    def test_expected_destination_mismatch(self) -> None:
        result = decapsulate(self.encap.bitstream, expected_dst_ip="10.0.5.99")
        self.assertFalse(result.success)
        self.assertEqual(result.failed_layer, "network")
        self.assertIn("目的 IP 不匹配", result.error)

    def test_invalid_utf8_at_application(self) -> None:
        bad_payload = b"\xff\xfe"
        tcp = TcpSegment(src_port=50000, dst_port=8080, payload=bad_payload)
        tcp_bytes = tcp.to_bytes(self.config.src_ip, self.config.dst_ip)
        ip = IPv4Packet(
            src_ip=self.config.src_ip, dst_ip=self.config.dst_ip, payload=tcp_bytes, ttl=64
        )
        eth = EthernetFrame(
            dst_mac=self.config.dst_mac, src_mac=self.config.src_mac, payload=ip.to_bytes()
        )
        result = decapsulate(eth.to_bytes())
        self.assertFalse(result.success)
        self.assertEqual(result.failed_layer, "application")
        self.assertIn("应用层解码失败", result.error)

    def test_invalid_bitstream(self) -> None:
        result = decapsulate("0101")
        self.assertFalse(result.success)
        self.assertEqual(result.failed_layer, "physical")


class ForwardingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = DemoRoutingService()
        self.config = EncapsulationConfig()
        self.encap = encapsulate("Hello Network!", self.config)
        self.original_ip_payload = self.encap.ipv4.payload

    def test_T11_T12_T13_single_hop(self) -> None:
        before = self.encap.frame_bytes
        result = forward_frame(before, "A", self.service)
        self.assertTrue(result.accepted, result.drop_reason)
        self.assertEqual(result.ttl_before, 64)
        self.assertEqual(result.ttl_after, 63)
        self.assertNotEqual(result.checksum_before, result.checksum_after)
        self.assertEqual(result.dst_mac_before, "00:1a:2b:00:01:01")
        self.assertEqual(result.src_mac_after, "00:1a:2b:00:01:02")   # A-B 接口
        self.assertEqual(result.dst_mac_after, "00:1a:2b:00:02:01")   # B-A 接口
        out_ip = IPv4Packet.from_bytes(EthernetFrame.from_bytes(result.output_frame).payload)
        self.assertEqual(out_ip.src_ip, self.config.src_ip)
        self.assertEqual(out_ip.dst_ip, self.config.dst_ip)
        self.assertEqual(out_ip.ttl, 63)
        self.assertEqual(out_ip.payload, self.original_ip_payload)    # TCP 报文段逐字节不变
        self.assertTrue(verify_tcp_checksum(self.config.src_ip, self.config.dst_ip, out_ip.payload))
        self.assertTrue(verify_fcs(result.output_frame))
        # 输入帧不被原地修改
        self.assertTrue(verify_fcs(before))
        self.assertEqual(IPv4Packet.from_bytes(EthernetFrame.from_bytes(before).payload).ttl, 64)
        self.assertIn("目的 IP 10.0.5.2", "\n".join(result.logs))

    def test_T15_multi_router_forwarding_to_h2(self) -> None:
        frame = self.encap.frame_bytes
        ttls = []
        for router in ("A", "B", "E"):
            hop = forward_frame(frame, router, self.service)
            self.assertTrue(hop.accepted, hop.drop_reason)
            ttls.append(hop.ttl_after)
            frame = hop.output_frame
        self.assertEqual(ttls, [63, 62, 61])
        final = decapsulate(frame, expected_dst_ip=self.config.dst_ip)
        self.assertTrue(final.success, final.error)
        self.assertEqual(final.message.content, "Hello Network!")
        self.assertEqual(final.ipv4.ttl, 61)

    def test_T14_ttl_exhausted(self) -> None:
        encap = encapsulate("Hi", EncapsulationConfig(ttl=1))
        result = forward_frame(encap.frame_bytes, "A", self.service)
        self.assertFalse(result.accepted)
        self.assertIn("TTL 耗尽", result.drop_reason)
        self.assertEqual(result.ttl_after, 0)
        self.assertEqual(result.output_frame, b"")
        self.assertEqual(result.ip_after, None)

    def test_bad_fcs_frame_dropped(self) -> None:
        raw = bytearray(self.encap.frame_bytes)
        raw[16] ^= 0x40
        result = forward_frame(bytes(raw), "A", self.service)
        self.assertFalse(result.accepted)
        self.assertIn("FCS", result.drop_reason)

    def test_no_route_dropped(self) -> None:
        class NoRoute:
            def get_next_hop(self, router_id: str, destination_ip: str) -> RouteDecision:
                raise RouteNotFoundError("no route")

        result = forward_frame(self.encap.frame_bytes, "A", NoRoute())
        self.assertFalse(result.accepted)
        self.assertIn("路由查询失败", result.drop_reason)

    def test_camel_case_dict_interface_adapter(self) -> None:
        def b_like_get_next_hop(router_id: str, destination_ip: str) -> dict:
            return {
                "outInterface": "A-B",
                "nextHopIp": "10.0.1.2",
                "sourceMac": "00:1a:2b:00:01:02",
                "nextHopMac": "00:1a:2b:00:02:01",
                "linkId": "A-B",
            }

        service = as_routing_service(b_like_get_next_hop)
        result = forward_frame(self.encap.frame_bytes, "A", service)
        self.assertTrue(result.accepted, result.drop_reason)
        self.assertEqual(result.decision.out_interface, "A-B")
        self.assertEqual(result.decision.next_hop_ip, "10.0.1.2")

    def test_object_with_camel_case_method(self) -> None:
        class BProvider:
            def getNextHop(self, router_id: str, destination_ip: str) -> dict:
                return {
                    "out_interface": "A-B",
                    "next_hop_ip": "10.0.1.2",
                    "source_mac": "00:1a:2b:00:01:02",
                    "next_hop_mac": "00:1a:2b:00:02:01",
                    "link_id": "A-B",
                }

        result = forward_frame(self.encap.frame_bytes, "A", BProvider())
        self.assertTrue(result.accepted, result.drop_reason)


class DemoRunnerTests(unittest.TestCase):
    def test_normal_scenario(self) -> None:
        run = run_demo("您好，CQUer")
        self.assertTrue(run.ok, run.error)
        self.assertEqual(run.scenario, SCENARIO_NORMAL)
        self.assertEqual(run.path, ["H1", "A", "B", "E", "H2"])
        self.assertEqual([h.router_id for h in run.hops], ["A", "B", "E"])
        self.assertEqual([h.ttl_after for h in run.hops], [63, 62, 61])
        self.assertEqual(len(run.steps), 13)
        self.assertEqual(run.steps[0].kind, "encap")
        self.assertEqual(run.steps[5].hop_index, 0)
        self.assertEqual(run.steps[6].hop_index, 1)
        self.assertEqual(run.steps[7].hop_index, 2)
        self.assertEqual(run.steps[-1].kind, "decap")
        self.assertTrue(all(s.ok for s in run.steps))
        self.assertEqual(run.decap.message.content, "您好，CQUer")

    def test_ttl_scenario(self) -> None:
        run = run_demo("您好，CQUer", scenario=SCENARIO_TTL)
        self.assertFalse(run.ok)
        self.assertEqual(run.path, ["H1", "A"])
        self.assertEqual(len(run.hops), 1)
        self.assertIn("TTL 耗尽", run.error)
        self.assertEqual(len(run.steps), 6)
        self.assertTrue(run.steps[-1].is_failure)
        self.assertIsNone(run.decap)

    def test_crc_scenario(self) -> None:
        run = run_demo("您好，CQUer", scenario=SCENARIO_CRC)
        self.assertFalse(run.ok)
        self.assertEqual(run.path, ["H1", "A", "B", "E", "H2"])
        self.assertEqual(len(run.hops), 3)
        self.assertIn("FCS", run.error)
        self.assertEqual(run.decap.failed_layer, "data_link")
        self.assertFalse(run.steps[-1].ok)
        self.assertEqual(run.steps[-1].kind, "decap")
        self.assertEqual(run.steps[-1].layer_key, "data_link")

    def test_integration_with_b_like_routing_function(self) -> None:
        decisions = {
            "A": ("A-B", "10.0.1.2", "00:1a:2b:00:01:02", "00:1a:2b:00:02:01", "B"),
            "B": ("B-E", "10.0.4.2", "00:1a:2b:00:02:03", "00:1a:2b:00:05:01", "E"),
            "E": ("E-H2", "10.0.5.2", "00:1a:2b:00:05:04", "00:1a:2b:00:00:02", "H2"),
        }

        def b_routing(router_id: str, destination_ip: str) -> dict:
            out_if, next_ip, src_mac, dst_mac, next_dev = decisions[router_id]
            return {
                "out_interface": out_if, "next_hop_ip": next_ip,
                "source_mac": src_mac, "next_hop_mac": dst_mac,
                "link_id": out_if, "next_hop_device": next_dev,
            }

        run = run_demo("Integration Test", routing=b_routing)
        self.assertTrue(run.ok, run.error)
        self.assertEqual(len(run.hops), 3)
        self.assertEqual(run.decap.message.content, "Integration Test")


if __name__ == "__main__":
    unittest.main()
