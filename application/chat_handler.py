"""应用层：聊天会话管理（发送记录、接收记录、状态维护）。"""

from __future__ import annotations

from datetime import datetime

from ..models import ChatMessage
from .message import decode_content, encode_content


class ChatSession:
    """维护一轮仿真中的聊天消息历史，并负责 UTF-8 编解码。"""

    def __init__(self, local_host: str = "H1", remote_host: str = "H2") -> None:
        self.local_host = local_host
        self.remote_host = remote_host
        self._next_id = 1
        self.outbox: list[ChatMessage] = []
        self.inbox: list[ChatMessage] = []

    def _new_id(self) -> int:
        value = self._next_id
        self._next_id += 1
        return value

    def compose(self, content: str, status: str = "待发送") -> ChatMessage:
        """H1 应用层：生成待发送的聊天消息对象。"""
        message = ChatMessage(
            message_id=self._new_id(),
            source=self.local_host,
            destination=self.remote_host,
            content=content,
            status=status,
            timestamp=datetime.now().strftime("%H:%M:%S"),
        )
        self.outbox.append(message)
        return message

    def receive(self, data: bytes, status: str = "已送达") -> ChatMessage:
        """H2 应用层：将解封装得到的字节流还原为聊天消息。"""
        content = decode_content(data)
        message = ChatMessage(
            message_id=self._new_id(),
            source=self.local_host,
            destination=self.remote_host,
            content=content,
            status=status,
            timestamp=datetime.now().strftime("%H:%M:%S"),
        )
        self.inbox.append(message)
        return message

    @staticmethod
    def payload(message: ChatMessage) -> bytes:
        return encode_content(message.content, message.encoding)

    def mark_status(self, message: ChatMessage, status: str) -> None:
        message.status = status

    def reset(self) -> None:
        self._next_id = 1
        self.outbox.clear()
        self.inbox.clear()
