"""应用层：聊天消息的 UTF-8 编解码与字段描述。"""

from __future__ import annotations

from ..errors import MessageEncodingError
from ..models import ChatMessage, FieldInfo


def encode_content(content: str, encoding: str = "utf-8") -> bytes:
    """把聊天文本编码为字节流（统一使用 UTF-8）。"""
    try:
        return content.encode(encoding)
    except (UnicodeEncodeError, LookupError) as exc:
        raise MessageEncodingError(f"消息编码失败（{encoding}）：{exc}") from exc


def decode_content(data: bytes, encoding: str = "utf-8") -> str:
    """把应用层字节流还原为文本；解码失败时抛出 MessageEncodingError。"""
    try:
        return data.decode(encoding)
    except (UnicodeDecodeError, LookupError) as exc:
        raise MessageEncodingError(f"应用层解码失败（{encoding}）：{exc}") from exc


def application_fields(message: ChatMessage, data: bytes) -> list[FieldInfo]:
    """生成应用层字段说明，供报文详情面板展示。"""
    preview = message.content if len(message.content) <= 32 else message.content[:32] + "…"
    return [
        FieldInfo("消息编号", "—", f"{message.message_id:04d}", "应用层消息的唯一标识"),
        FieldInfo("源主机", "—", message.source, "消息发送方主机"),
        FieldInfo("目的主机", "—", message.destination, "消息接收方主机"),
        FieldInfo("字符编码", "—", message.encoding.upper(), "文本与字节流的转换规则，中文通常占 3 字节"),
        FieldInfo("内容长度", "—", f"{len(data)} 字节", "编码后的应用层数据长度，将作为 TCP 数据部分"),
        FieldInfo("消息内容", "—", preview, "用户输入的聊天文本"),
        FieldInfo("生成时间", "—", message.timestamp, "应用层产生该消息的时间"),
    ]
