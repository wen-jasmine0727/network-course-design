# 协议封装与解封装仿真系统

计算机网络课程设计《协议封装与解封装仿真系统设计与实现》——**课程设计小组共用仓库（成员 A / 成员 B）**。

## 启动 A/B 集成版

在 Windows 双击 [start.cmd](start.cmd) 启动立体网络仿真界面。使用 Python 3.10+ 在本机运行，也可在仓库根目录执行 `python -m member_B`。浏览器自动打开，运行中请保留服务窗口，结束时按 Ctrl+C。全部资源随代码提供，无需安装第三方包。详见 [运行与演示步骤](member_B/README.md)。

- 浏览器版支持 3D / 2D 拓扑切换、双向聊天、按轮收敛、逐跳转发、链路故障、TTL 耗尽、CRC 差错和报文解析。每个页面的仿真互相独立，刷新会重新开始。
- 原 Tkinter 集成版可双击 [start-tk.cmd](start-tk.cmd)，或运行 `python -m member_B --tk`。
- 原成员 A 独立演示保留静态路径，运行 `python -m member_A.main`。下文为 A 的独立模块说明，旧路径中的 `member_A/tests` 在此仓库对应根目录下的 `tests`。

---

成员 A 的子系统严格按照课程任务书与分工方案实现 **A01–A10**：完成聊天消息从应用层到物理层的五层封装、接收端五层解封装、路由器逐跳报文处理（TTL / IPv4 校验和 / MAC 重封装 / FCS），并提供可交互的协议栈与报文详情可视化界面。动态路由协议（RIP/OSPF）、网络拓扑动画和全局仿真调度由成员 B 负责；本模块通过清晰的 `RouteDecision` / `get_next_hop()` 接口与成员 B 对接，同时内置一个**仅用于独立演示与测试的静态路由桩**，不实现任何动态路由算法。

---

## 1. 快速开始

### 1.1 环境要求

- Python 3.10 及以上（开发与测试环境：Python 3.14 / 3.13）。
- 图形界面依赖标准库 `tkinter`，**无任何第三方依赖**。
- 本机 Python 环境中默认 `python` 可能未编译 tkinter；本机 `D:\python\python.exe` 已带 tkinter，推荐使用它启动界面。

在“课设”目录（`...\大三上\计网实验\课设`）下执行：

```bat
:: 启动独立演示界面（默认自动播放一条示例消息）
D:\python\python.exe -m member_A.main

:: 启动后不自动播放，等待手动输入/单步操作
D:\python\python.exe -m member_A.main --no-autostart

:: 运行全部自动化测试（核心协议 + GUI 冒烟）
D:\python\python.exe -m unittest discover -s member_A/tests -t . -v
```

如果使用默认 `python -m member_A.main` 而该解释器没有 tkinter，程序会给出明确提示并返回；核心协议测试仍可用它运行（GUI 测试自动跳过）：

```bat
python -m unittest discover -s member_A/tests -t .
:: 结果：Ran 51 tests ... OK (skipped=4)
```

当前完整测试结果（带 tkinter 的 Python 3.14）：

```text
Ran 51 tests in ~5.5s
OK
```

### 1.2 界面预览

![正常通信完成态](docs/screenshots/ui_final.png)

![CRC 差错检测](docs/screenshots/ui_crc_error.png)

![TTL 耗尽丢弃](docs/screenshots/ui_ttl_exhausted.png)

---

## 2. 目录结构

```text
member_A/
├── __init__.py
├── api.py                         # 对外统一 API 门面（接口名与分工方案一致）
├── main.py                        # Tkinter 图形界面入口
├── models.py                      # 公共数据结构：ChatMessage / RouteDecision / LayerSnapshot ...
├── errors.py                      # 协议异常体系
├── application/
│   ├── message.py                 # A01 UTF-8 编解码、应用层字段说明
│   └── chat_handler.py            # A01 ChatSession：发送/接收记录与状态
├── transport/
│   └── tcp.py                     # A02 TCP 首部构建、序列化、解析、校验和
├── network/
│   └── ipv4.py                    # A03 IPv4 数据报构建、解析、首部校验和、TTL 处理
├── datalink/
│   └── ethernet.py                # A04 以太网 II 帧构建、解析、填充、FCS
├── physical/
│   └── bitstream.py               # A05 字节 <-> 比特流（MSB 展示序 / LSB 线路序）
├── stack/
│   ├── encapsulation.py           # A06 五层逐层封装 + 快照
│   └── decapsulation.py           # A07 五层逐层解析、逐层校验、结构化失败结果
├── router/
│   └── packet_forwarding.py       # A08 路由器拆帧、TTL-1、重算校验和、重封装
├── utils/
│   ├── checksum.py                # A09 16 位反码求和、IPv4 / TCP（含伪首部）校验和
│   ├── crc32.py                   # A09 CRC-32 / FCS（多项式 0xEDB88320）
│   └── formatting.py              # hexdump / binary / MAC 格式化
├── interfaces/
│   └── routing.py                 # RoutingService 协议、CallableRoutingAdapter
├── simulation/
│   ├── demo_routing.py            # A 独立测试用静态路由桩（非 B 的正式路由实现）
│   └── demo_runner.py             # 端到端演示运行器、步骤列表、正常/TTL/CRC 场景
├── visualization/
│   ├── theme.py                   # 深色主题、ttk 样式、按钮工具
│   ├── protocol_stack_view.py     # 五层协议栈卡片（等待/处理中/完成/失败）
│   ├── chat_view.py               # 聊天气泡组件（Canvas，中文自动换行）
│   ├── packet_detail_view.py      # 字段详情表 + HEX/BIN 原始数据 + 逐跳对比
│   └── app.py                     # 独立演示主窗口、步骤控制、动画协调
├── tests/
│   ├── test_checksum.py           # A09 校验和 / CRC-32 测试
│   ├── test_protocol_layers.py    # A01–A05 各层构建与解析测试
│   ├── test_stack_and_forwarding.py # A06–A08 封装、解封装、转发、演示场景测试
│   └── test_gui_smoke.py          # A10 界面单步/失败场景/重置冒烟测试
└── docs/
    └── screenshots/               # 运行界面截图
```

---

## 3. A01–A10 实现对照

| 编号 | 功能 | 实现文件 | 关键实现要点 |
|---|---|---|---|
| A01 | 应用层聊天消息 | `application/message.py`、`chat_handler.py` | 中文/英文/符号统一 UTF-8；`ChatMessage` 包含编号、源/目的主机、内容、编码、时间、状态；`ChatSession` 管理发送/接收记录；`decode_content` 对非法 UTF-8 抛 `MessageEncodingError` |
| A02 | 运输层 TCP | `transport/tcp.py` | 20 字节标准首部，支持 0–40 字节选项；`struct` 按网络字节序打包；4 bit 数据偏移 + 3 bit 保留 + 9 bit 标志位（NS/CWR/ECE/URG/ACK/PSH/RST/SYN/FIN）；校验和覆盖 **IPv4 伪首部 + TCP 首部 + 数据**；解析时可按首部长度提取选项与数据 |
| A03 | 网络层 IPv4 | `network/ipv4.py` | 标准 20 字节首部（支持选项，IHL 可变）；总长度自动计算；首部校验和只覆盖首部；解析自动用总长度剥离以太网填充；`decrement_ttl()` 在 TTL≤1 时抛 `TTLExhaustedError`；数据报超过 65535 字节抛 `PacketTooLargeError` |
| A04 | 数据链路层 Ethernet | `datalink/ethernet.py` | Ethernet II：目的 MAC(6)+源 MAC(6)+类型(2)+数据(46–1500)+FCS(4)；不足 46 字节自动补 0；最大 1500 字节 MTU 校验；FCS 使用 CRC-32 并以**小端序**写入帧尾；解析先校验 FCS 再解析，并根据 IPv4 总长度识别/剥离填充 |
| A05 | 物理层比特流 | `physical/bitstream.py` | 字节 ↔ 0/1 字符串；展示采用 MSB-first（每字节高位在前），同时给出传统以太网 LSB-first 线路发送顺序；严格校验字符合法性与 8 bit 对齐 |
| A06 | 五层封装 | `stack/encapsulation.py` | `encapsulate(message, config)` 按 应用层→TCP→IPv4→Ethernet→物理层 处理；每层只封装本层首部；保存每层 `LayerSnapshot`（首部、载荷、原始字节、字段表、校验说明） |
| A07 | 五层解封装 | `stack/decapsulation.py` | `decapsulate(bits_or_frame, ...)` 反向逐层解析；每层验证 FCS / IPv4 首部校验和 / TCP 校验和；任一失败立即停止并返回 `failed_layer`、错误原因与失败层快照；校验通过才进入下一层 |
| A08 | 路由器逐跳处理 | `router/packet_forwarding.py` | `forward_frame(frame, router_id, routing)`：FCS 校验 → 拆以太网首部 → 解析 IPv4 并校验首部校验和 → TTL 减 1（为 0 丢弃）→ 调用 B 的 `get_next_hop()` → 用出接口源 MAC 与下一跳 MAC 重封装以太网帧 → 重算 IP 首部校验和与 FCS；**不修改源/目的 IP、TCP 字段与数据，不重算 TCP 校验和** |
| A09 | 数据校验 | `utils/checksum.py`、`utils/crc32.py` | 16 位反码求和（奇数长度末尾补 0，进位回卷）；IPv4 首部校验和；TCP 伪首部（源/目的 IP、0、协议号 6、TCP 长度）；CRC-32（初值 0xFFFFFFFF、多项式 0xEDB88320、结果异或 0xFFFFFFFF）；标准向量 `123456789 → 0xCBF43926` |
| A10 | 协议栈可视化 | `visualization/*`、`simulation/demo_runner.py` | 五层协议栈逐层高亮（H1 自上而下、H2 自下而上）；字段详情表 + HEX/BIN 原始数据；聊天记录气泡；逐跳转发前后对比表；步骤进度与仿真日志；正常 / TTL 耗尽 / CRC 差错三种演示场景 |

### 关键字段与算法说明

1. **TCP 首部布局**：任务书未限定具体位宽，本实现采用 RFC 标准 20 字节首部（数据偏移 4 bit、保留 3 bit、标志 9 bit，含 URG/ACK/PSH/RST/SYN/FIN 及 NS/CWR/ECE）。`数据偏移` 以 4 字节为单位，无选项时为 5（20 字节）。
2. **TCP 校验和**：计算前将校验和字段置 0，输入为 `IP 伪首部(12B) + TCP 首部 + TCP 数据`；数据长度奇数时按 RFC 1071 末尾补 0 参与计算，但不改变实际报文长度。
3. **IPv4 首部校验和**：仅覆盖 IPv4 首部（含选项），不包含数据部分；计算前首部校验和字段置 0；验证用“含校验和的整个首部反码和为 0xFFFF”或重新计算比较。
4. **以太网 FCS 字节序**：CRC-32 计算结果按小端序写入 4 字节（低字节先发送）。例如 `b"123456789"` 的 CRC 为 `0xCBF43926`，写入帧尾为 `26 39 F4 CB`。
5. **最小帧与填充**：以太网数据字段不足 46 字节时自动补 `0x00`，使帧长不小于 64 字节；解析时仅对 IPv4（EtherType `0x0800`）根据 IPv4 总长度剥离填充，其他协议保留完整数据字段。
6. **MTU 与分片**：任务书未要求 IP 分片，本实现采用“超限拒绝”策略：IPv4 数据报总长度超过 65535 或以太网数据部分超过 1500 字节时抛出 `PacketTooLargeError`；未实现分片与重组。
7. **TTL**：H1 初始 TTL 默认 64；每台路由器减 1 并重算 IP 首部校验和；TTL=1 时不再转发，减 1 后为 0 时丢弃并返回原因。
8. **路由器不重算 TCP 校验和**：普通 IPv4 转发不修改源/目的 IP 与 TCP 报文段，TCP 校验和仍然有效；只有 TTL 变化导致 IPv4 首部校验和变化，以太网 FCS 因帧内容变化必须重算。

---

## 4. 与成员 B 的接口约定

### 4.1 成员 A 对外提供的接口（`member_A/api.py`）

| 接口 | 说明 | 调用场景 |
|---|---|---|
| `encapsulate(message, config)` | 五层封装，返回 `EncapsulationResult`（含 `frame_bytes`、`bitstream`、各层快照） | H1 发送消息 |
| `decapsulate(data, **kwargs)` | 五层解封装，支持以太网帧字节或 0/1 比特流字符串；返回 `DecapsulationResult` | H2 接收消息 |
| `parseFrame(frame_bytes, verify=True)` | 解析以太网帧并校验 FCS，返回 `EthernetFrame` | 路由器/接收端收帧 |
| `forwardPacket(frame_bytes, router_id, routing)` | 路由器单跳处理：TTL-1、重算校验和、重封装；返回 `ForwardResult` | 数据报到达路由器 |
| `verifyFCS(frame_bytes)` | 检查以太网帧 FCS | 每跳收帧 |
| `calculateIPChecksum(header_with_zero)` | 计算 IPv4 首部校验和 | IPv4 封装/转发 |
| `calculateTCPChecksum(src_ip, dst_ip, segment_with_zero)` | 计算 TCP 校验和（含伪首部） | TCP 封装/验证 |

`EncapsulationConfig` 汇总了发送端各层参数（源/目的 IP、端口、TCP 序号/标志/窗口、TTL、标识、首部 MAC 等），默认值对应独立演示拓扑中的 H1。正式集成时可由成员 B 的地址规划/网络配置模块生成并传入。

### 4.2 成员 A 需要成员 B 提供的接口

核心接口只有一个：

```python
get_next_hop(router_id: str, destination_ip: str) -> RouteDecision
```

`RouteDecision`（`member_A/models.py`）：

| 字段 | 含义 |
|---|---|
| `router_id` | 当前路由器编号（如 `"A"`） |
| `destination_ip` | 目的 IP |
| `out_interface` | 出接口标识（如 `"A-B"`） |
| `next_hop_ip` | 下一跳 IP |
| `source_mac` | 当前路由器**出接口**的源 MAC |
| `next_hop_mac` | 下一跳设备接口的目的 MAC |
| `link_id` | 链路标识 |
| `next_hop_device` | 可选扩展：独立演示时表示下一台路由器/主机编号（`"B"`、`"H2"`）；正式集成可不填，路径推进由 B 的 `transmit()`/`runSimulation()` 控制 |

为了降低联调成本，`member_A.interfaces.as_routing_service(provider)` 支持三种形式：

1. 实现 `get_next_hop(router_id, destination_ip)` 的对象；
2. 实现 `getNextHop(router_id, destination_ip)` 的对象（成员 B 可使用驼峰命名）；
3. 返回 `RouteDecision` 或 `dict` 的普通函数/可调用对象（`dict` 支持 `out_interface`/`outInterface`、`next_hop_ip`/`nextHopIp`、`source_mac`/`sourceMac`、`next_hop_mac`/`nextHopMac`、`link_id`/`linkId` 等命名）。

### 4.3 联调示例

```python
from member_A.api import encapsulate, decapsulate, forwardPacket
from member_A.interfaces import as_routing_service
from member_A.models import EncapsulationConfig

routing = as_routing_service(b_service)          # B 的路由模块对象/函数

# ① H1 封装（参数由 B 的地址规划提供；以下为默认值示例）
enc = encapsulate("您好，CQUer", EncapsulationConfig())

# ② B 的 transmit() 将 enc.frame_bytes 发送到路由器 A 后，A 处理一帧
result_a = forwardPacket(enc.frame_bytes, "A", routing)
if result_a.accepted:
    frame_to_next = result_a.output_frame
    # 由 B 决定链路传输、下一台路由器以及动画调度

# ③ 后续每台路由器同理：forwardPacket(frame, router_id, routing)
#    注意：A 只处理“一帧到达路由器后的协议处理”，路径选择与链路推进属于 B。

# ④ 最后一跳到达 H2 后解封装
dec = decapsulate(
    frame_to_next,
    expected_dst_ip="10.0.5.2",
    source_host="H1",
    destination_host="H2",
)
assert dec.success and dec.message.content == "您好，CQUer"
```

若成员 B 需要一次性演示完整链路，可调用 `member_A.simulation.demo_runner.run_demo()`；该函数内部使用 `DemoRoutingService`（静态路由桩）或传入的 B 接口，仅用于成员 A 独立验证和界面演示。

### 4.4 独立演示用静态配置（仅用于测试与 GUI 演示）

任务书拓扑包含 H1、H2 与路由器 A/B/C/D/E；独立演示选择示例路径 **H1 → A → B → E → H2**（与任务书示例路径一致）。

| 设备 | 接口/角色 | IP 地址 | MAC 地址 |
|---|---|---|---|
| H1 | 主机 | 10.0.0.2/24 | `00:1a:2b:00:00:01` |
| A | A-H1（默认网关） | 10.0.0.1/24 | `00:1a:2b:00:01:01` |
| A | A-B | 10.0.1.1/24 | `00:1a:2b:00:01:02` |
| B | B-A | 10.0.1.2/24 | `00:1a:2b:00:02:01` |
| B | B-E | 10.0.4.1/24 | `00:1a:2b:00:02:03` |
| E | E-B | 10.0.4.2/24 | `00:1a:2b:00:05:01` |
| E | E-H2 | 10.0.5.1/24 | `00:1a:2b:00:05:04` |
| H2 | 主机 | 10.0.5.2/24 | `00:1a:2b:00:00:02` |

静态路由桩仅配置了 A/B/E 到达 `10.0.5.0/24` 的三条演示路由；拓扑中 C、D 及其余接口地址在 `simulation/demo_routing.py` 中保留，供成员 B 的完整地址规划/路由模块对接时参考。**成员 B 接入后，只需把 `MemberAApp.routing` 替换为 `as_routing_service(B模块)`，并在 `forwardPacket` 中传入同一对象即可。**

---

## 5. 界面与演示

启动 `D:\python\python.exe -m member_A.main` 后默认自动播放一条消息“您好，CQUer”。界面布局：

- **顶部**：演示场景（正常通信 / TTL 耗尽 / CRC 差错注入）、倍速（2× / 1× / 0.5×）、自动演示（暂停/继续）、单步执行、重置。
- **左侧 H1 协议栈**：五层卡片自上而下封装高亮，状态：等待 / 处理中 / 完成 / 失败；下方聊天输入与示例。
- **中间**：独立演示路径条（H1-A-B-E-H2，当前节点与失败节点高亮）、当前步骤说明与进度条、聊天气泡、仿真日志。
- **右侧 H2 协议栈**：五层卡片自下而上解封装高亮；下方接收状态、FCS/IP/TCP 校验标记与最新消息。
- **底部报文详情**：
  - 五个协议层页签：字段 / 长度 / 数值 / 含义表；右侧实时 HEX 或 BIN 原始数据（可切换）。
  - “逐跳转发”页签：按路由器分列对比处理前后的 MAC、TTL、IP 校验和、IP 地址、下一跳、FCS。
- **状态栏**：当前状态与校验链提示。

三种演示场景：

1. **正常通信（TTL=64）**：13 个步骤（5 层封装 + 3 台路由器转发 + 5 层解封装），最终 TTL=61，H2 还原“您好，CQUer”。
2. **TTL 耗尽（TTL=1）**：封装完成后到达路由器 A 时 TTL 减为 0 被丢弃，H2 不显示消息，界面标红失败节点与原因。
3. **CRC 差错演示**：在最后一跳链路注入 1 bit 错误，H2 数据链路层 FCS 校验失败，后续层不再解封装，界面显示错误详情。

界面中的协议栈视图 `ProtocolStackView`、聊天视图 `ChatView`、报文详情 `PacketDetailView` 均为独立 `tk.Frame` 组件，可由成员 B 的主框架直接嵌入复用。

---

## 6. 测试与验证

### 6.1 自动化测试覆盖（对应分工方案 T01–T16）

| 编号 | 测试场景 | 对应测试 |
|---|---|---|
| T01 | 英文消息正确还原 | `test_T01_T02_english_and_chinese_roundtrip` |
| T02 | 中文消息无乱码 | `test_T01_T02_english_and_chinese_roundtrip`、`ApplicationTests.test_utf8_chinese_and_english` |
| T03 | TCP 首部字段与位置正确 | `TcpTests.test_header_layout_and_parse`、`test_options_data_offset` |
| T04 | IPv4 首部字段正确 | `Ipv4Tests.test_build_parse_and_checksum` |
| T05 | 以太网帧与 MAC 正确 | `EthernetTests.*`、`ForwardingTests.test_T11_T12_T13_single_hop` |
| T06 | TCP 校验和验证 | `ChecksumTests.test_tcp_checksum_roundtrip_and_detection`、`DecapsulationTests.test_TCP_checksum_error` |
| T07 | IPv4 校验和验证 | `ChecksumTests.test_ipv4_header_checksum_known_vector`、`DecapsulationTests.test_ip_header_checksum_error` |
| T08 | CRC 错误注入可检测 | `Crc32Tests.*`、`DecapsulationTests.test_T16_bad_fcs`、`DemoRunnerTests.test_crc_scenario` |
| T09 | 五层封装得到正确比特流 | `EncapsulationTests.test_five_layer_encapsulation` |
| T10 | 五层解封装恢复消息 | `DecapsulationTests.test_T01_T02_english_and_chinese_roundtrip` |
| T11 | TTL 逐跳减 1 | `ForwardingTests.test_T11_T12_T13_single_hop`、`test_T15_multi_router_forwarding_to_h2` |
| T12 | MAC 地址逐跳变化 | `ForwardingTests.test_T11_T12_T13_single_hop` |
| T13 | 源/目的 IP 转发前后不变 | `ForwardingTests.test_T11_T12_T13_single_hop` |
| T14 | TTL 耗尽丢弃 | `ForwardingTests.test_T14_ttl_exhausted`、`DemoRunnerTests.test_ttl_scenario` |
| T15 | 多路由器转发到达 H2 | `ForwardingTests.test_T15_multi_router_forwarding_to_h2`、`DemoRunnerTests.test_normal_scenario` |
| T16 | 错误报文识别与拒绝 | `DecapsulationTests.test_T16_bad_fcs`、`test_unsupported_ethertype`、`test_invalid_utf8_at_application`、`test_invalid_bitstream` |

补充覆盖：

- CRC-32 标准向量与 `zlib.crc32` 一致性、FCS 小端字节序；
- IPv4 选项、TCP 选项、奇数长度 TCP 数据；
- 超大 IPv4 数据报 / 超 MTU 以太网帧拒绝；
- 路由器：坏 FCS 丢弃、无路由丢弃、驼峰命名/dict 接口适配；
- 成员 B 风格函数接口的端到端集成测试 `test_integration_with_b_like_routing_function`；
- GUI：单步成功、TTL 失败、CRC 失败、重置（4 个 GUI 冒烟测试）。

### 6.2 手工综合验证步骤

1. 启动界面，观察自动播放完成态：H1/H2 协议栈全部“完成”，路径全亮，聊天气泡出现“您好，CQUer”。
2. 点击“重置”，输入 `Hello Network!`，点击“单步执行”逐层观察：
   - H1 应用层→物理层高亮，底部字段表随层切换；
   - 路由器 A/B/E 步骤时底部显示逐跳对比表：TTL 64→63→62→61，MAC 按链路变化，IP 地址不变；
   - H2 物理层→应用层自下而上高亮，FCS/IP/TCP 依次打勾。
3. 选择“TTL 耗尽演示（TTL=1）”并发送，确认在路由器 A 处丢弃，H2 不收到消息。
4. 选择“CRC 差错演示”并发送，确认 H2 数据链路层标红、详情显示 FCS 校验失败。

---

## 7. 开发边界与后续扩展

**已实现（任务书要求范围内）**

- 五层协议数据单元构建/解析/校验；TCP 首部、IPv4 首部、Ethernet 帧、比特流。
- 真实报文序列化与解析（非静态展示），界面展示的字段值、校验和、帧字节均来自实际运算。
- 路由器逐跳处理与三台路由器转发验证。
- 端到端通信、TTL 耗尽、CRC 差错检测演示。

**未实现 / 由成员 B 负责**

- RIP/OSPF 路由协议、路由表动态更新与收敛、链路/节点故障与重路由：属于成员 B。
- 网络拓扑绘制、数据包链路移动动画、全局仿真调度与播放控制：属于成员 B；本界面的路径条/控制条只是 A 独立演示用替身。
- ARP 协议：未实现；下一跳 MAC 由成员 B 的地址规划/路由决策直接提供。
- IP 分片与重组、TCP 三次握手/四次挥手、完整 TCP 状态机、流量控制/拥塞控制：任务书未强制要求，当前按“TCP 首部构建 + 校验 + 数据承载”实现，可作为后续拓展。

**可选拓展建议**

- 在 `EncapsulationConfig` 中增加更多 TCP 选项并展示选项字段；
- 增加 IP 分片与重组实验（需扩展 `IPv4Packet` 的标识/标志/片偏移使用）；
- 将 `RoutingService` 直接替换为成员 B 的 `getNextHop()`，实现 RIP/OSPF 路由收敛与逐跳转发联动；
- 增加 TCP 三次握手/四次挥手独立动画页签（复用 `TcpSegment` 的 SYN/ACK/FIN 标志位构建能力）。

---

## 8. 答辩演示要点（成员 A 部分）

1. **真实协议实现，不是画图**：展示底部 HEX/BIN 与字段表来自真实 `struct` 打包与校验计算；可现场修改数据观察 CRC/IP/TCP 校验失败（CRC 场景）。
2. **封装/解封装对称性**：一条中文消息经过 `encapsulate → decapsulate` 前后逐字节对比一致；UTF-8 中文长度与字段值现场核对。
3. **路由器处理边界**：重点说明“IP 地址不变、MAC 逐跳改变、TTL 逐跳减 1、TCP 校验和不变、IP 校验和与 FCS 重算”，并展示逐跳对比表。
4. **与 B 的协作接口**：`forwardPacket(frame, router_id, routing)` 只调用 `get_next_hop()` 获取 `RouteDecision`，A 不依赖 B 的路由算法实现；将独立演示中的 `DemoRoutingService` 替换为 B 的路由模块即可完成联调。
5. **异常场景**：现场切换 TTL 耗尽与 CRC 差错场景，说明丢弃/校验失败定位到具体层与原因。
