"""接收端五层解封装：物理层 -> 数据链路层 -> 网络层 -> 运输层 -> 应用层。"""

from __future__ import annotations

import ipaddress
from typing import Optional

from ..application.message import application_fields, decode_content
from ..datalink.ethernet import ETHER_TYPE_IPV4, EthernetFrame
from ..errors import FrameFormatError, MessageEncodingError, ProtocolError
from ..models import (
    ChatMessage,
    DecapsulationResult,
    FieldInfo,
    LayerSnapshot,
)
from ..network.ipv4 import PROTO_TCP, IPv4Packet
from ..physical.bitstream import bits_to_bytes, bytes_to_bits, bytes_to_wire_bits, physical_fields
from ..transport.tcp import TcpSegment
from ..utils.checksum import internet_checksum, tcp_checksum, verify_internet_checksum, verify_tcp_checksum
from ..utils.crc32 import crc32, verify_fcs


def _fail(
    result: DecapsulationResult,
    *,
    key: str,
    name: str,
    protocol: str,
    error: str,
    header: bytes = b"",
    payload: bytes = b"",
    raw: bytes = b"",
    bits: str = "",
    fields: Optional[list[FieldInfo]] = None,
    checks: Optional[list[str]] = None,
    summary: str = "处理失败",
) -> DecapsulationResult:
    """记录失败层快照并返回结构化失败结果，便于界面定位错误阶段。"""
    result.success = False
    result.error = error
    result.failed_layer = key
    result.layer_snapshots.append(
        LayerSnapshot(
            key=key, name=name, protocol=protocol, summary=summary,
            header=header, payload=payload, raw=raw, bits=bits,
            fields=fields or [FieldInfo("错误", "—", "协议处理失败", error)],
            checks=checks or [],
            ok=False, error=error,
        )
    )
    result.logs.append(f"[失败] {name}：{error}")
    return result


def decapsulate(
    data: bytes | str,
    *,
    expected_dst_ip: Optional[str] = None,
    verify_checksums: bool = True,
    source_host: Optional[str] = None,
    destination_host: Optional[str] = None,
    message_id: int = 1,
) -> DecapsulationResult:
    """把比特流或以太网帧逐层解析回聊天消息。

    参数：
        data: 以太网帧字节（bytes）或 0/1 比特流字符串（MSB-first，可含空白）。
        expected_dst_ip: 若提供，则验证 IPv4 目的地址是否为接收主机地址。
        verify_checksums: 是否验证 FCS、IPv4 首部校验和、TCP 校验和。
        source_host / destination_host: 还原 ChatMessage 时使用的主机名标识。
    """
    result = DecapsulationResult(success=False)

    # ------------------------------------------------------------------ 物理层
    if isinstance(data, str):
        bits = "".join(data.split())
        try:
            frame_bytes = bits_to_bytes(bits)
        except FrameFormatError as exc:
            return _fail(
                result, key="physical", name="物理层", protocol="Bitstream",
                error=str(exc), bits=bits,
                fields=[FieldInfo("错误", "—", "比特流格式错误", str(exc))],
            )
    elif isinstance(data, (bytes, bytearray, memoryview)):
        frame_bytes = bytes(data)
        bits = bytes_to_bits(frame_bytes)
    else:
        raise TypeError("decapsulate 仅接受 bytes 或 0/1 比特流字符串")

    result.bitstream = bits
    result.frame_bytes = frame_bytes
    wire_bits = bytes_to_wire_bits(frame_bytes)
    result.layer_snapshots.append(
        LayerSnapshot(
            key="physical", name="物理层", protocol="Bitstream",
            summary=f"接收比特流 {len(bits)} bit → 还原 {len(frame_bytes)} 字节以太网帧",
            raw=frame_bytes, bits=bits,
            fields=physical_fields(frame_bytes, bits, wire_bits),
            checks=[f"比特流长度 {len(bits)} bit，按每 8 bit 一组还原为 {len(frame_bytes)} 字节"],
        )
    )
    result.logs.append(f"[物理层] 比特流 {len(bits)} bit -> {len(frame_bytes)} 字节")

    # ------------------------------------------------------------ 数据链路层
    try:
        eth_probe = EthernetFrame.from_bytes(frame_bytes, verify_fcs_flag=False)
    except (FrameFormatError, ValueError) as exc:
        return _fail(
            result, key="data_link", name="数据链路层", protocol="Ethernet II",
            error=str(exc), raw=frame_bytes,
            fields=[FieldInfo("错误", "—", "以太网帧格式错误", str(exc))],
        )

    if verify_checksums and not verify_fcs(frame_bytes):
        stored = int.from_bytes(frame_bytes[-4:], "little")
        actual = crc32(frame_bytes[:-4])
        error = (
            f"以太网帧 FCS 校验失败：帧尾 FCS=0x{stored:08X}，"
            f"按接收内容重新计算为 0x{actual:08X}"
        )
        fields = eth_probe.fields(fcs_note="帧尾携带值，校验失败") + [
            FieldInfo("校验结果", "—", "FCS 校验失败", error)
        ]
        return _fail(
            result, key="data_link", name="数据链路层", protocol="Ethernet II",
            error=error, header=frame_bytes[:14], payload=eth_probe.payload,
            raw=frame_bytes, fields=fields, checks=["FCS 校验失败"],
        )

    if eth_probe.ethertype != ETHER_TYPE_IPV4:
        error = f"不支持的 EtherType：0x{eth_probe.ethertype:04X}（仅支持 IPv4 0x0800）"
        fields = eth_probe.fields(verified=verify_checksums) + [
            FieldInfo("校验结果", "—", "类型不支持", error)
        ]
        return _fail(
            result, key="data_link", name="数据链路层", protocol="Ethernet II",
            error=error, header=frame_bytes[:14], payload=eth_probe.payload,
            raw=frame_bytes, fields=fields,
        )

    eth = eth_probe
    result.ethernet = eth
    fcs_note = "校验通过" if verify_checksums else "已跳过校验"
    result.layer_snapshots.append(
        LayerSnapshot(
            key="data_link", name="数据链路层", protocol="Ethernet II",
            summary=(
                f"解析以太网帧 {len(frame_bytes)} 字节，FCS {fcs_note}，"
                f"剥离 {eth.padding_len} 字节填充后上交 IPv4 数据报"
            ),
            header=frame_bytes[:14], payload=eth.payload, raw=frame_bytes,
            fields=eth.fields(verified=verify_checksums, fcs_note=("CRC-32 校验通过" if verify_checksums else "已跳过校验")),
            checks=[
                f"FCS = 0x{eth.fcs:08X}（CRC-32 {fcs_note}）",
                f"数据字段 {len(eth.data_field)} 字节 = IPv4 数据报 {len(eth.payload)} 字节 + 填充 {eth.padding_len} 字节",
                "EtherType = 0x0800（IPv4）",
            ],
        )
    )
    result.logs.append(
        f"[数据链路层] FCS {fcs_note}（0x{eth.fcs:08X}），剥离以太网首部，"
        f"上交 IPv4 数据报 {len(eth.payload)} 字节"
    )

    # ------------------------------------------------------------------ 网络层
    ip_bytes = eth.payload
    try:
        ip = IPv4Packet.from_bytes(ip_bytes, verify_checksum=False)
    except (FrameFormatError, ValueError) as exc:
        return _fail(
            result, key="network", name="网络层", protocol="IPv4",
            error=str(exc), raw=ip_bytes,
            fields=[FieldInfo("错误", "—", "IPv4 数据报格式错误", str(exc))],
        )

    if verify_checksums and not verify_internet_checksum(ip_bytes[:ip.header_length]):
        zeroed = ip_bytes[:10] + bytes(2) + ip_bytes[12:ip.header_length]
        actual = internet_checksum(zeroed)
        error = (
            f"IPv4 首部校验和错误：报文携带 0x{ip.checksum:04X}，"
            f"重新计算应为 0x{actual:04X}"
        )
        fields = ip.fields(checksum_note="报文携带值，校验失败") + [
            FieldInfo("校验结果", "—", "首部校验和失败", error)
        ]
        return _fail(
            result, key="network", name="网络层", protocol="IPv4",
            error=error, header=ip_bytes[:ip.header_length], payload=ip.payload,
            raw=ip_bytes, fields=fields, checks=["IPv4 首部校验和失败"],
        )

    if ip.protocol != PROTO_TCP:
        error = f"IPv4 协议字段为 {ip.protocol}，本系统仅支持 TCP（6）"
        fields = ip.fields(verified=verify_checksums) + [
            FieldInfo("校验结果", "—", "上层协议不支持", error)
        ]
        return _fail(
            result, key="network", name="网络层", protocol="IPv4",
            error=error, header=ip_bytes[:ip.header_length], payload=ip.payload,
            raw=ip_bytes, fields=fields,
        )

    if expected_dst_ip is not None:
        expected = str(ipaddress.IPv4Address(expected_dst_ip))
        if ip.dst_ip != expected:
            error = f"目的 IP 不匹配：期望 {expected}，实际 {ip.dst_ip}"
            fields = ip.fields(verified=verify_checksums) + [
                FieldInfo("校验结果", "—", "目的地址不匹配", error)
            ]
            return _fail(
                result, key="network", name="网络层", protocol="IPv4",
                error=error, header=ip_bytes[:ip.header_length], payload=ip.payload,
                raw=ip_bytes, fields=fields,
            )

    result.ipv4 = ip
    ip_checks = []
    if verify_checksums:
        ip_checks.append(f"IPv4 首部校验和 = 0x{ip.checksum:04X}，校验通过（仅覆盖首部）")
    else:
        ip_checks.append(f"IPv4 首部校验和 = 0x{ip.checksum:04X}，已跳过校验")
    ip_checks.extend([
        f"总长度 {ip.total_length} 字节 = 首部 {ip.header_length} 字节 + 数据 {len(ip.payload)} 字节",
        f"TTL = {ip.ttl}，协议 = TCP（6），目的 IP = {ip.dst_ip}",
    ])
    result.layer_snapshots.append(
        LayerSnapshot(
            key="network", name="网络层", protocol="IPv4",
            summary=(
                f"解析 IPv4 数据报：总长度 {ip.total_length} 字节，TTL={ip.ttl}，"
                f"提取 TCP 报文段 {len(ip.payload)} 字节"
            ),
            header=ip_bytes[:ip.header_length], payload=ip.payload, raw=ip_bytes,
            fields=ip.fields(verified=verify_checksums, checksum_note=("首部校验通过" if verify_checksums else "已跳过校验")),
            checks=ip_checks,
        )
    )
    result.logs.append(
        f"[网络层] IPv4 首部校验通过，TTL={ip.ttl}，"
        f"提取 TCP 报文段 {len(ip.payload)} 字节"
    )
    tcp_bytes = ip.payload

    # ------------------------------------------------------------------ 运输层
    try:
        tcp = TcpSegment.from_bytes(
            tcp_bytes, src_ip=ip.src_ip, dst_ip=ip.dst_ip, verify_checksum=False
        )
    except (FrameFormatError, ValueError) as exc:
        return _fail(
            result, key="transport", name="运输层", protocol="TCP",
            error=str(exc), raw=tcp_bytes,
            fields=[FieldInfo("错误", "—", "TCP 报文段格式错误", str(exc))],
        )

    if verify_checksums and not verify_tcp_checksum(ip.src_ip, ip.dst_ip, tcp_bytes):
        zeroed = tcp_bytes[:16] + bytes(2) + tcp_bytes[18:]
        actual = tcp_checksum(ip.src_ip, ip.dst_ip, zeroed)
        error = (
            f"TCP 校验和错误：报文携带 0x{tcp.checksum:04X}，"
            f"按伪首部重新计算应为 0x{actual:04X}"
        )
        fields = tcp.fields(checksum_note="报文携带值，校验失败") + [
            FieldInfo("校验结果", "—", "TCP 校验和失败", error)
        ]
        return _fail(
            result, key="transport", name="运输层", protocol="TCP",
            error=error, header=tcp_bytes[:tcp.header_length], payload=tcp.payload,
            raw=tcp_bytes, fields=fields, checks=["TCP 校验和失败"],
        )

    result.tcp = tcp
    tcp_checks = []
    if verify_checksums:
        tcp_checks.append(f"TCP 校验和 = 0x{tcp.checksum:04X}，校验通过（伪首部 + 首部 + 数据）")
    else:
        tcp_checks.append(f"TCP 校验和 = 0x{tcp.checksum:04X}，已跳过校验")
    tcp_checks.extend([
        f"首部长度 {tcp.header_length} 字节（数据偏移 {tcp.data_offset}），数据 {len(tcp.payload)} 字节",
        f"源端口 {tcp.src_port} → 目的端口 {tcp.dst_port}",
    ])
    result.layer_snapshots.append(
        LayerSnapshot(
            key="transport", name="运输层", protocol="TCP",
            summary=(
                f"解析 TCP 报文段：首部 {tcp.header_length} 字节，"
                f"提取应用数据 {len(tcp.payload)} 字节"
            ),
            header=tcp_bytes[:tcp.header_length], payload=tcp.payload, raw=tcp_bytes,
            fields=tcp.fields(verified=verify_checksums, checksum_note=("校验通过" if verify_checksums else "已跳过校验")),
            checks=tcp_checks,
        )
    )
    result.logs.append(
        f"[运输层] TCP 校验和通过，提取应用数据 {len(tcp.payload)} 字节"
    )
    app_data = tcp.payload

    # ------------------------------------------------------------------ 应用层
    try:
        content = decode_content(app_data)
    except MessageEncodingError as exc:
        return _fail(
            result, key="application", name="应用层", protocol="Application",
            error=str(exc), payload=app_data, raw=app_data,
            fields=[FieldInfo("错误", "—", "UTF-8 解码失败", str(exc))],
        )

    message = ChatMessage(
        message_id=message_id,
        source=source_host or ip.src_ip,
        destination=destination_host or ip.dst_ip,
        content=content,
        status="已送达",
    )
    result.app_data = app_data
    result.message = message
    result.success = True
    result.layer_snapshots.append(
        LayerSnapshot(
            key="application", name="应用层", protocol="Application",
            summary=f"UTF-8 解码成功，还原聊天消息「{content}」",
            header=b"", payload=app_data, raw=app_data,
            fields=application_fields(message, app_data),
            checks=[f"UTF-8 解码成功：{len(app_data)} 字节 → {len(content)} 个字符"],
        )
    )
    result.logs.append(f"[应用层] UTF-8 解码成功：{content!r}")
    return result
