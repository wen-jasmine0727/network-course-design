import unittest
from collections import deque
from ipaddress import IPv4Network

from member_A.api import run_demo, verifyFCS
from member_A.errors import RouteNotFoundError
from member_B.engine import Transmission
from member_B.rip import RipNetwork
from member_B.topology import LINKS, PORTS, ROUTERS


def reference_distances(start, down):
    """仅用于测试的 BFS，独立核对所有网段的最短距离。"""
    result = {}
    seen = {start}
    queue = deque([(start, 1)])
    while queue:
        node, depth = queue.popleft()
        for port in PORTS.values():
            if port.device != node or port.link in down:
                continue
            result.setdefault(port.network, depth)
            if port.peer in ROUTERS and port.peer not in seen:
                seen.add(port.peer)
                queue.append((port.peer, depth + 1))
    return result


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.net = RipNetwork()

    def test_interfaces(self):
        self.assertEqual(len(LINKS), 9)
        self.assertEqual(len(PORTS), 18)
        for field in ["ip", "mac"]:
            self.assertEqual(len({getattr(p, field) for p in PORTS.values()}), 18)
        for (a, b), p in PORTS.items():
            self.assertEqual(p.network, PORTS[b, a].network)
            self.assertEqual(p.link, PORTS[b, a].link)

    def test_learn_one_hop_per_round(self):
        dst = IPv4Network("10.0.5.0/24")
        self.assertNotIn(dst, self.net.tables["B"])
        self.net.advance()
        self.assertEqual(self.net.tables["B"][dst].metric, 2)
        self.assertNotIn(dst, self.net.tables["A"])
        self.net.advance()
        self.assertEqual(self.net.tables["A"][dst].metric, 3)
        self.net.advance()
        self.assertTrue(self.net.stable)
        self.assertEqual(self.net.round, 3)

    def test_all_512_link_states(self):
        for mask in range(1 << len(LINKS)):
            with self.subTest(mask=mask):
                net = RipNetwork()
                net.converge()
                for bit, link in enumerate(LINKS):
                    if mask & (1 << bit):
                        net.set_link(link, False)
                net.converge()
                for router in ROUTERS:
                    costs = {k: v.metric for k, v in net.tables[router].items()}
                    self.assertEqual(costs, reference_distances(router, net.down))
                    for route in net.tables[router].values():
                        self.assertNotIn(route.port.link, net.down)

    def test_decision_and_a_runner(self):
        self.net.converge()
        hop = self.net.get_next_hop("A", "10.0.5.2")
        self.assertEqual((hop.next_hop_device, hop.next_hop_ip), ("B", "10.0.1.2"))
        self.assertEqual(hop.source_mac, PORTS["A", "B"].mac)
        self.assertEqual(hop.next_hop_mac, PORTS["B", "A"].mac)
        self.net.set_link("B-E", False)
        self.net.converge()
        self.assertEqual(run_demo("路由对接", routing=self.net).path, ["H1", "A", "C", "E", "H2"])
        with self.assertRaises(RouteNotFoundError):
            self.net.get_next_hop("A", "172.16.1.2")


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.net = RipNetwork()
        self.net.converge()

    def send(self, **kwargs):
        run = Transmission(self.net, "您好，CQUer", **kwargs)
        events = list(run.events())
        self.assertTrue(events[-1].terminal)
        self.assertEqual(sum(e.terminal for e in events), 1)
        return run

    def test_both_directions(self):
        for src, path in [("H1", "H1 A B E H2"), ("H2", "H2 E B A H1")]:
            run = self.send(source=src)
            self.assertTrue(run.ok)
            self.assertEqual(run.path, path.split())
            self.assertEqual(run.dec.message.content, "您好，CQUer")
            self.assertEqual(run.dec.ipv4.ttl, 61)
            for h in run.hops:
                self.assertTrue(verifyFCS(h.output_frame))
                self.assertEqual(h.ip_before.payload, h.ip_after.payload)
                self.assertEqual(h.ttl_after, h.ttl_before-1)

    def test_change_at_arrival(self):
        run = Transmission(self.net, "途中新路由")
        for e in run.events():
            if e.kind == "arrive" and e.node == "A":
                self.net.set_link("B-E", False)
                self.net.converge()
        self.assertTrue(run.ok)
        self.assertEqual(run.path, ["H1", "A", "C", "E", "H2"])
        self.net.set_link("B-E", True)
        self.net.converge()
        self.assertEqual(self.send().path, ["H1", "A", "B", "E", "H2"])

    def test_in_flight_loss_even_if_restored(self):
        run = Transmission(self.net, "途中断链")
        for e in run.events():
            if e.kind == "link" and e.node == "A":
                for up in [False, True]:
                    self.net.set_link("A-B", up)
                    self.net.converge()
        self.assertFalse(run.ok)
        self.assertIn("丢失", run.error)
        self.assertEqual(run.path, ["H1", "A"])

    def test_disconnected_and_restore(self):
        self.net.set_link("E-H2", False)
        self.net.converge()
        self.assertIn("无法到达", self.send().error)
        self.net.set_link("E-H2", True)
        self.net.converge()
        self.assertTrue(self.send().ok)
        self.net.set_link("H1-A", False)
        self.net.converge()
        self.assertIn("未发出", self.send().error)

    def test_longer_path(self):
        for link in ["B-E", "C-E"]:
            self.net.set_link(link, False)
        self.net.converge()
        run = self.send()
        self.assertEqual(run.path, ["H1", "A", "B", "D", "E", "H2"])
        self.assertEqual(run.dec.ipv4.ttl, 60)

    def test_protocol_failures(self):
        self.assertIn("TTL", self.send(ttl=1).error)
        self.assertEqual(self.send(corrupt=True).dec.failed_layer, "data_link")
