"""纯事件驱动的逐跳传输。界面每次拉取一个事件，允许在途中修改链路。"""
from dataclasses import dataclass
from collections.abc import Iterator

from member_A.api import encapsulate, decapsulate, forwardPacket
from member_A.models import EncapsulationConfig, ForwardResult, LayerSnapshot
from member_A.physical.bitstream import bytes_to_bits
from .rip import RipNetwork
from .topology import GATEWAYS, PORTS


@dataclass(frozen=True)
class Event:
    kind: str
    node: str
    text: str
    peer: str = ""
    layer: LayerSnapshot | None = None
    terminal: bool = False


class Transmission:
    def __init__(self, network: RipNetwork, message: str, source="H1", ttl=64, corrupt=False):
        self.network = network
        self.source = source
        self.target = "H2" if source == "H1" else "H1"
        self.corrupt = corrupt
        gateway = GATEWAYS[source]
        src = PORTS[source, gateway]
        dst = PORTS[self.target, GATEWAYS[self.target]]
        self.config = EncapsulationConfig(
            src_host=source, dst_host=self.target, src_ip=src.ip, dst_ip=dst.ip,
            src_mac=src.mac, dst_mac=PORTS[gateway, source].mac, ttl=ttl,
            src_port=50000 if source == "H1" else 8080,
            dst_port=8080 if source == "H1" else 50000)
        self.enc = encapsulate(message, self.config)
        self.dec = None
        self.path = [source]
        self.hops: list[ForwardResult] = []
        self.ok = False
        self.error = ""

    def _drop(self, node, text, layer=None):
        self.error = text
        return Event("drop", node, text, layer=layer, terminal=True)

    def events(self) -> Iterator[Event]:
        for snap in self.enc.layer_snapshots:
            yield Event("send", self.source, snap.summary, layer=snap)
        frame = self.enc.frame_bytes
        node, peer = self.source, GATEWAYS[self.source]
        while True:
            link = PORTS[node, peer].link
            if link in self.network.down:
                yield self._drop(node, f"链路 {link} 已断开，帧未发出")
                return
            version = self.network.versions[link]
            yield Event("link", node, f"{node} → {peer}   ·   {len(frame)} 字节以太网帧", peer)
            if version != self.network.versions[link]:
                yield self._drop(node, f"传输途中链路 {link} 中断，当前帧丢失")
                return
            node = peer
            self.path.append(node)
            if node == self.target:
                break
            yield Event("arrive", node, f"{node} 收到帧，待查目标地址 {self.config.dst_ip}")
            hop = forwardPacket(frame, node, self.network)
            self.hops.append(hop)
            if not hop.accepted:
                yield self._drop(node, hop.drop_reason)
                return
            frame = hop.output_frame
            peer = hop.decision.next_hop_device
            yield Event("forward", node, f"{node} 经 {hop.decision.out_interface} 转发至 {peer}"
                        f"   ·   TTL {hop.ttl_before} → {hop.ttl_after}")
        if self.corrupt:
            frame = frame[:14] + bytes([frame[14] ^ 1]) + frame[15:]
        self.dec = decapsulate(bytes_to_bits(frame), expected_dst_ip=self.config.dst_ip,
                               source_host=self.source, destination_host=self.target)
        for snap in self.dec.layer_snapshots:
            if not snap.ok:
                yield self._drop(node, self.dec.error, snap)
                return
            self.ok = snap.key == "application" and self.dec.success
            yield Event("receive", node, snap.summary, layer=snap, terminal=self.ok)
