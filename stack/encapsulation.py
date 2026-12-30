"""发送端五层封装：应用层 -> 运输层 -> 网络层 -> 数据链路层 -> 物理层。"""

from __future__ import annotations

from ..application.message import application_fields, encode_content
from ..datalink.ethernet import EthernetFrame
from ..models import (
    ChatMessage,
    EncapsulationConfig,
    EncapsulationResult,
    LayerSnapshot,
)
from ..network.ipv4 import IPv4Packet
from ..physical.bitstream import bytes_to_bits, bytes_to_wire_bits, physical_fields
from ..transport.tcp import TcpSegment, flags_to_string


def encapsulate(
    message: ChatMessage | str,
    config: EncapsulationConfig | None = None,
) -> EncapsulationResult:
    """把一条聊天消息按五层协议逐层封装为以太网帧与二进制比特流。

    每一层只处理本层首部，并把上层 PDU 作为本层的数据部分；同时保存每层快照，
    供可视化面板展示真实字段值。
    """
    cfg = config or EncapsulationConfig()
    if isinstance(message, str):
        message = ChatMessage(
            message_id=1,
            source=cfg.src_host,
            destination=cfg.dst_host,
            content=message,
        )

    # 1. 应用层：文本 -> UTF-8 字节流
    app_data = encode_content(message.content, message.encoding)
    app_snapshot = LayerSnapshot(
        key="application",
        name="应用层",
        protocol="Application",
        summary=f"聊天消息「{message.content}」→ UTF-8 {len(app_data)} 字节",
        header=b"",
        payload=app_data,
        raw=app_data,
        fields=application_fields(message, app_data),
        checks=[f"UTF-8 编码完成：{len(message.content)} 个字符 → {len(app_data)} 字节"],
    )

    # 2. 运输层：添加 TCP 首部（含伪首部校验和）
    tcp = TcpSegment(
        src_port=cfg.src_port,
        dst_port=cfg.dst_port,
        seq=cfg.seq,
        ack=cfg.ack,
        flags=cfg.tcp_flags,
        window=cfg.window,
        urgent_pointer=cfg.urgent_pointer,
        options=cfg.tcp_options,
        payload=app_data,
    )
    tcp_bytes = tcp.to_bytes(cfg.src_ip, cfg.dst_ip)
    tcp_header = tcp_bytes[:tcp.header_length]
    tcp_snapshot = LayerSnapshot(
        key="transport",
        name="运输层",
        protocol="TCP",
        summary=f"TCP 报文段：首部 {tcp.header_length} 字节 + 数据 {len(tcp.payload)} 字节，共 {len(tcp_bytes)} 字节",
        header=tcp_header,
        payload=tcp.payload,
        raw=tcp_bytes,
        fields=tcp.fields(verified=False),
        checks=[
            f"TCP 校验和 = 0x{tcp.checksum:04X}（伪首部 + TCP 首部 + 数据）",
            f"源端口 {cfg.src_port} → 目的端口 {cfg.dst_port}，标志位 {flags_to_string(tcp.flags)}",
        ],
    )

    # 3. 网络层：添加 IPv4 首部（仅对首部计算校验和）
    ip = IPv4Packet(
        src_ip=cfg.src_ip,
        dst_ip=cfg.dst_ip,
        payload=tcp_bytes,
        ttl=cfg.ttl,
        identification=cfg.identification,
        flags=cfg.ip_flags,
        dscp=cfg.dscp,
        protocol=6,
    )
    ip_bytes = ip.to_bytes()
    ip_header = ip_bytes[:ip.header_length]
    ip_snapshot = LayerSnapshot(
        key="network",
        name="网络层",
        protocol="IPv4",
        summary=f"IPv4 数据报：首部 {ip.header_length} 字节 + TCP 报文段 {len(tcp_bytes)} 字节，总长度 {ip.total_length} 字节",
        header=ip_header,
        payload=tcp_bytes,
        raw=ip_bytes,
        fields=ip.fields(verified=False),
        checks=[
            f"IPv4 首部校验和 = 0x{ip.checksum:04X}（仅覆盖 {ip.header_length} 字节首部）",
            f"源 IP {cfg.src_ip} → 目的 IP {cfg.dst_ip}，初始 TTL = {ip.ttl}",
        ],
    )

    # 4. 数据链路层：添加以太网首部、必要时填充、计算 FCS
    eth = EthernetFrame(
        dst_mac=cfg.dst_mac,
        src_mac=cfg.src_mac,
        payload=ip_bytes,
        ethertype=cfg.ethertype,
    )
    frame_bytes = eth.to_bytes()
    eth_header = frame_bytes[:14]
    eth_snapshot = LayerSnapshot(
        key="data_link",
        name="数据链路层",
        protocol="Ethernet II",
        summary=f"以太网帧：{eth.total_length} 字节（首部 14 + 数据字段 {len(eth.data_field)} + FCS 4）",
        header=eth_header,
        payload=ip_bytes,
        raw=frame_bytes,
        fields=eth.fields(verified=False),
        checks=[
            f"FCS = 0x{eth.fcs:08X}（CRC-32，小端写入）",
            f"源 MAC {eth.src_mac} → 目的 MAC {eth.dst_mac}（第一跳网关）",
        ],
    )

    # 5. 物理层：字节流 -> 二进制比特流
    bits = bytes_to_bits(frame_bytes)          # MSB-first，用于显示与还原
    wire_bits = bytes_to_wire_bits(frame_bytes)  # LSB-first，每字节低位先发送
    phy_snapshot = LayerSnapshot(
        key="physical",
        name="物理层",
        protocol="Bitstream",
        summary=f"比特流：{len(frame_bytes)} 字节 → {len(bits)} bit",
        header=b"",
        payload=b"",
        raw=frame_bytes,
        bits=bits,
        fields=physical_fields(frame_bytes, bits, wire_bits),
        checks=[f"比特流长度 {len(bits)} bit，可无损还原为 {len(frame_bytes)} 字节"],
    )

    return EncapsulationResult(
        message=message,
        config=cfg,
        app_data=app_data,
        tcp=tcp,
        ipv4=ip,
        ethernet=eth,
        frame_bytes=frame_bytes,
        bitstream=bits,
        wire_bitstream=wire_bits,
        layer_snapshots=[
            app_snapshot, tcp_snapshot, ip_snapshot, eth_snapshot, phy_snapshot
        ],
    )
