"""数据链路层模块。"""

from .ethernet import (
    ETHER_TYPE_IPV4,
    ETHERNET_HEADER_LEN,
    FCS_LEN,
    MAX_PAYLOAD,
    MIN_FRAME_LEN,
    EthernetFrame,
)

__all__ = [
    "EthernetFrame", "ETHER_TYPE_IPV4", "ETHERNET_HEADER_LEN", "FCS_LEN",
    "MAX_PAYLOAD", "MIN_FRAME_LEN",
]
