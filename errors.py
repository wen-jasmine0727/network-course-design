"""成员 A 子系统异常类型定义。"""


class ProtocolError(Exception):
    """协议处理错误基类。"""


class ChecksumError(ProtocolError):
    """校验和或 FCS 校验失败。"""


class FrameFormatError(ProtocolError):
    """帧/报文格式非法（长度不足、字段越界等）。"""


class PacketTooLargeError(ProtocolError):
    """数据报超过链路 MTU。"""


class TTLExhaustedError(ProtocolError):
    """TTL 耗尽，数据报被丢弃。"""


class RouteNotFoundError(ProtocolError):
    """路由查询失败（无匹配路由）。"""


class MessageEncodingError(ProtocolError):
    """应用层消息编解码失败。"""
