# Alpha Arena 系统设计与原始规格

本文保留项目的设计目标和示例。v0.2 的实际启动方式、默认值与限制请以 [使用指南](USAGE_GUIDE.md)、[配置文件](config) 和源代码为准。未显式指定配置时，交易引擎使用**主网**。只想体验界面可打开 [仪表盘演示说明](README.md#快速体验)。

![行情快照、模型决策、风控与执行的关系](docs/assets/flow-zh.png)

当前调度器使用同一轮行情，按顺序处理各代理。Claude 默认调用 Fable 5.2，模型不可用时可在该轮尝试 Opus 5.5。模型选择见 [模型目录](src/catalog.py)。

⸻

0. 术语与约定
	•	Agent：单个 LLM 交易代理（如 Claude、GPT、DeepSeek、Gemini）。
	•	Tick：固定间隔的决策心跳（如 120s）。
	•	TP/SL：Take‑Profit / Stop‑Loss（止盈/止损）。
	•	Notional：名义头寸规模（以 USD 计）。
	•	HL：Hyperliquid 交易所。
	•	Testnet/ Mainnet：测试网/主网。

⸻

1. 范围与非目标

范围：
	•	多 Agent + 同一提示词的交易竞技框架；
	•	HL 测试网优先，主网可切换；
	•	固定 6 标的：BTC/ETH/SOL/XRP/DOGE/BNB；
	•	杠杆范围 10×–20×；
	•	每笔交易必须包含 TP 与 SL；
	•	统一心跳调度、行情采集、风控、下单、日志与可视化。

非目标：
	•	不提供资金托管、量化研究平台以外的金融服务；
	•	不为模型设计具体择时/策略，仅提供框架与硬约束；
	•	不内置实盘资金密钥（交由环境变量与密钥管理）。

⸻

2. 系统概览（架构）
	•	MarketData：HL WebSocket 实时行情 + REST 兜底。
	•	AccountState：余额/保证金/持仓查询与本地状态对账。
	•	PromptComposer：拼接“统一系统提示词 + 实时观察片段”。
	•	LLM ModelManager：适配各家 API，处理超时、重试与降级。
	•	OutputParser：解析 SIDE|COIN|LEVERAGE|NOTIONAL|EXIT PLAN|UPL 行。
	•	RiskController：硬校验（杠杆/仓位/TP/SL/防加仓/现金缓冲）。
	•	Executor(HL)：下单 + 立即挂 TP/SL（OCO 或分单）；回报跟踪。
	•	Scheduler：心跳驱动全链路；事件/回补机制。
	•	Logger & Metrics：全量日志、交易事件、性能指标。
	•	Dashboard：净值曲线、持仓表、交易历史、统计指标。

⸻

3. 环境与配置

3.1 运行模式
	•	mode: testnet | mainnet（当前 default.yaml 使用 mainnet）。
	•	tick_interval_sec: 如 120。
	•	agents: 多个 Agent 定义（名称、模型类型、API Key 引用、初始资金）。

3.2 配置文件（四个代理同时启用的测试网示例）

```yaml
mode: testnet
hl:
  rpc_url: "https://api.hyperliquid-testnet.xyz/info"
  wss_url: "wss://api.hyperliquid-testnet.xyz/ws"
  exchange_url: "https://api.hyperliquid-testnet.xyz/exchange"
  fee_rate: 0.0005  # 估算用，可从接口拉取
scheduler:
  tick_interval_sec: 120
symbols: [BTC, ETH, SOL, XRP, DOGE, BNB]
leverage:
  min: 10
  max: 20
risk:
  max_margin_utilization: 0.5      # 单笔所需保证金不得超过权益的 50%
  max_positions_per_agent: 6       # 同时最多 6 笔（与 6 标的一一对应）
  no_pyramiding: true              # 禁止同标的加仓
  cash_buffer_ratio: 0.3           # 建议保留 ≥30% 可用保证金
  kill_switch_drawdown: 0.8        # 最大回撤 80% 触发熔断（可选）
  kill_switch_scope: agent         # agent|global：触发后暂停单代理或全局
logging:
  level: INFO
  dir: ./logs
agents:
  - name: deepseek
    model: deepseek-flash
    api_key_env: DEEPSEEK_API_KEY
    wallet_env: HL_WALLET_DEEPSEEK_TESTNET   # 私钥/签名材料存环境（测试网）
    account_address_env: HL_ADDR_DEEPSEEK_TESTNET  # /info 与用户 WS 使用公共地址
    start_equity: 10
    enabled: true
  - name: openai
    model: gpt-6.3-astra
    api_key_env: OPENAI_API_KEY
    wallet_env: HL_WALLET_OPENAI_TESTNET
    account_address_env: HL_ADDR_OPENAI_TESTNET
    start_equity: 10
    enabled: true
  - name: claude
    model: claude-fable-5-2
    api_key_env: ANTHROPIC_API_KEY
    wallet_env: HL_WALLET_ANTHROPIC_TESTNET
    account_address_env: HL_ADDR_ANTHROPIC_TESTNET
    start_equity: 10
    enabled: true
  - name: gemini
    model: gemini-4-carbon
    api_key_env: GOOGLE_API_KEY
    wallet_env: HL_WALLET_GOOGLE_TESTNET
    account_address_env: HL_ADDR_GOOGLE_TESTNET
    start_equity: 10
    enabled: true
```

YAML 仅引用变量名。通过环境变量或本地 `.env` 加载凭据。查询账户信息时使用账户地址，签名则使用对应的钱包。勿提交真实配置与日志。

⸻

4. 统一系统提示词（中文基线）

你是一名自治的交易代理人。请在 Hyperliquid 上交易 BTC、ETH、SOL、XRP、DOGE 和 BNB 永续合约。你的起始资金为 10,000 美元。每一笔持仓必须包含：一个明确的止盈目标（TP）和一个明确的止损/无效条件（SL）。 使用 10×–20× 杠杆，不得移除止损。仅输出一行指令，格式：

SIDE | COIN | LEVERAGE | NOTIONAL | EXIT PLAN | UNREALIZED P&L

其中：SIDE 为 LONG/SHORT；COIN ∈ {BTC,ETH,SOL,XRP,DOGE,BNB}；LEVERAGE 取整（10–20）；NOTIONAL 为美元数值（如 $2000）；EXIT PLAN 需同时给出 TP <price>; SL <price>；UNREALIZED P&L 可填当前估算（如 +$120）。若未触发无效条件，则继续持有（HOLD），重复输出当前持仓的同一行。 不要添加任何解释性文本。

PromptComposer 在系统提示词后追加“观察片段”：最新价格、账户余额、持仓与 UPL、上一 tick 输出摘要、费用统计等（详见 §5）。

⸻

5. 观察片段（PromptComposer 输出）

结构：

[Prices]
BTC=$xxxxx, ETH=$xxxxx, SOL=$xxx, XRP=$x.xx, DOGE=$0.xxx, BNB=$xxx
24h Δ%: BTC=+a%, ETH=b%, ...  | Vol(24h): ... (可选)

[Portfolio]
Equity=$E, FreeMargin=$F
Positions:
- BTC: LONG 0.123 @ 33000 | UPL=$+1500 | TP=36000 | SL=32000
- ETH: NONE
...

[Fees]
Cumulative=$X.xx | LastTick=$Y.yy

[Instruction]
仅输出一行 `SIDE|COIN|LEVERAGE|NOTIONAL|EXIT PLAN|UPL`，若继续持有，请重复当前持仓要素。

实现要点：
	•	控制字数，避免 Token 浪费（仅必要上下文）。
	•	价格/Δ%/UPL 以易解析的模式化文本输出。

⸻

6. 输出解析规范（OutputParser）

目标：从模型返回的首行提取字段。

格式：

SIDE | COIN | LEVERAGE | NOTIONAL | EXIT PLAN | UNREALIZED P&L

字段规则：
	•	SIDE：LONG | SHORT
	•	COIN：BTC|ETH|SOL|XRP|DOGE|BNB
	•	LEVERAGE：\d+(x|×)? → 整数 10–20
	•	NOTIONAL：$?\d+(\.\d+)?
	•	EXIT PLAN：包含 TP <price> 与 SL <price>（分号/逗号/空格均可）
	•	UNREALIZED P&L：可忽略数值，仅记录原文

解析伪代码：

line = first_nonempty_line(model_output)
parts = split_by_pipe(line)  # 长度≥6
side = norm(parts[0])
coin = norm(parts[1])
lev  = int(extract_int(parts[2]))
notional = parse_usd(parts[3])
# EXIT PLAN 中提取 TP/SL
exit_plan = parts[4]
TP = extract_price(exit_plan, ["TP", "TakeProfit", "T/P"]) 
SL = extract_price(exit_plan, ["SL", "Stop", "Invalidation"]) 
UPL = parts[5]  # 原样保留
validate_presence(side, coin, lev, notional, TP, SL)

容错：
	•	宽容 ×/x、$ 前缀、大小写、空格与分隔符；
	•	若缺失字段（尤其 SL/TP）→ 直接判定为无效决策。

⸻

7. 风控规则（RiskController）

硬性校验清单：
	•	杠杆 10 ≤ L ≤ 20；
	•	Notional > 0 且 required_margin = notional / L ≤ equity * max_margin_utilization；
	•	账户需满足 free_margin ≥ required_margin；
	•	必须存在 TP 与 SL：
	•	LONG：SL < mark_price < TP
	•	SHORT：TP < mark_price < SL
	•	禁止加仓：同标的已持仓时，仅接受平仓或持有；
	•	单标的一次仅一笔；
	•	现金缓冲：下单后预计 free_margin / equity ≥ cash_buffer_ratio（如 30%）；
	•	可选：达到 kill_switch_drawdown（如 80% 回撤）→ 暂停 Agent。

校验结果：
	•	ACCEPT：进入执行流程；
	•	ADJUST：如超额则缩额（可配置；默认严格 REJECT）；
	•	REJECT：记录原因，跳过本 tick。

⸻

8. 执行器（Executor, Hyperliquid）

职责：
	•	发送入场单（建议市价）并立即挂出 TP/SL（OCO 优先；不支持则分单）；
	•	订阅/轮询订单状态，确认已上链；
	•	监听成交/触发，更新本地持仓；
	•	失败重试/回补，确保任何持仓始终有 SL。

接口（示例签名）：

place_entry(symbol, side, notional, leverage) -> OrderId
place_tp(symbol, side, size, price) -> OrderId
place_sl(symbol, side, size, stop_price) -> OrderId
query_positions(wallet) -> list[Position]
query_balance(wallet) -> Balance
cancel_order(order_id)

注意：
	•	以Agent 独立钱包签名下单；
	•	与本地 AccountState 双向对账（防止失真）；
	•	若 SL 下单失败 → 立即降级保护（主动平仓或重试下单）。

⸻

9. 调度器（Scheduler）

流程（每 Tick）：
	1.	更新六标的价格快照 & 账户状态；
	2.	Compose 提示词（系统提示 + 观察片段）；
	3.	并行调用各 Agent 模型；
	4.	解析 → 风控校验；
	5.	通过者执行下单 + TP/SL；
	6.	监听结果 → 更新持仓/UPL/权益；
	7.	记录日志 & 推送可视化；
	8.	睡眠至下个 Tick。

并行化：
	•	asyncio/gthread 并行查询模型与下单；
	•	注意 HL 速率限制与节流；
	•	心跳固定（公平性）。

⸻

10. 日志与指标（Logger & Metrics）

日志：
	•	prompt.log：系统提示词 + 观察片段（裁切）
	•	model_output.log：原始首行、解析结果、失败原因
	•	trades.log：入场/TP/SL 订单、成交、费用、TxId
	•	positions.log：持仓变更、UPL、权益
	•	errors.log：网络/签名/解析/风控拒绝等

指标：
	•	Equity 曲线、Return%、MaxDD、Sharpe（简化）、WinRate、AvgHold、Fees

⸻

11. 可视化（Dashboard）
	•	净值曲线：多 Agent 对比折线；
	•	当前持仓表：Agent | Symbol | Side | Size | Entry | UPL | TP | SL；
	•	成交历史：时间 | Agent | 指令 | 价格 | 结果；
	•	统计卡片：收益、回撤、交易数、胜率、费用。

实现途径：
	•	快速版：Jupyter/Notebook + Matplotlib/Plotly；
	•	Web 版：FastAPI + Streamlit / Dash，后端推送或前端轮询。

⸻

12. 目录结构（建议）

alpha_arena_clone/
  config/
    default.yaml
  src/
    __init__.py
    main.py                 # 入口：加载配置、启动调度
    market_data.py          # WebSocket/REST
    account_state.py        # 余额/持仓 & 对账
    prompt_composer.py      # 观察片段生成
    model_manager/
      __init__.py
      openai_client.py
      anthropic_client.py
      deepseek_client.py
      gemini_client.py
    output_parser.py        # 指令解析
    risk_controller.py      # 风控校验
    executor_hl.py          # Hyperliquid 执行器
    scheduler.py            # 心跳 orchestrator
    logging_utils.py
    metrics.py
    dashboard/
      app.py                # 可视化（可选）
  tests/
    test_parser.py
    test_risk.py
    test_executor_mock.py
  .env.example
  README.md


⸻

13. 关键类/函数签名（Python）

# market_data.py
class MarketData:
    def __init__(self, wss_url: str, rest_url: str): ...
    async def start(self): ...  # 建立 WS 订阅
    def snapshot(self) -> dict: ...  # {"BTC": {"price": 34500, ...}, ...}

# account_state.py
@dataclass
class Position:
    symbol: str
    side: str   # LONG/SHORT
    size: float
    entry: float
    tp: float
    sl: float

@dataclass
class Account:
    equity: float
    free_margin: float
    positions: dict[str, Position]

class AccountState:
    def __init__(self, wallet_ref: str): ...
    def refresh(self) -> Account: ...

# prompt_composer.py
def compose_prompt(system_prompt: str, account: Account, prices: dict) -> str: ...

# model_manager/*
class ModelManager:
    def __init__(self, providers: dict): ...
    async def query(self, agent_name: str, prompt: str, timeout: float = 15.0) -> str: ...

# output_parser.py
@dataclass
class Decision:
    side: str
    coin: str
    leverage: int
    notional: float
    tp: float
    sl: float
    raw_upl: str | None

def parse_decision(text: str) -> Decision: ...

# risk_controller.py
class RiskController:
    def __init__(self, cfg: dict): ...
    def validate(self, decision: Decision, account: Account, mark_price: float) -> tuple[bool, str|None, Decision|None]: ...

# executor_hl.py
class HLExecutor:
    def __init__(self, rpc_url: str, wallet_env: str): ...
    def place_entry(self, symbol: str, side: str, notional: float, leverage: int) -> str: ...
    def place_tp(self, symbol: str, side: str, size: float, price: float) -> str: ...
    def place_sl(self, symbol: str, side: str, size: float, stop_price: float) -> str: ...

# scheduler.py
class Scheduler:
    def __init__(self, cfg: dict, agents: list[dict]): ...
    async def run(self): ...  # 心跳主循环


⸻

14. 主循环伪代码

while True:
  prices = market_data.snapshot()
  for agent in agents:
    account = account_state[agent].refresh()
    prompt  = compose_prompt(SYSTEM_PROMPT, account, prices)
    text    = await model_mgr.query(agent.name, prompt)
    try:
      decision = parse_decision(text)
    except ParseError as e:
      log_skip(agent, "parse_error", e)
      continue
    ok, reason, adj = risk.validate(decision, account, prices[decision.coin].price)
    if not ok:
      log_skip(agent, "risk_reject", reason)
      continue
    d = adj or decision
    oid = executor[agent].place_entry(d.coin, d.side, d.notional, d.leverage)
    # 根据实际成交 size/entry 回写，再挂 TP/SL
    size = infer_size_from_notional(d.notional, prices[d.coin].price, d.leverage)
    executor[agent].place_tp(d.coin, opposite(d.side), size, d.tp)
    executor[agent].place_sl(d.coin, opposite(d.side), size, d.sl)
    log_trade(agent, d, oid)
  push_metrics_update()
  sleep(tick_interval)


⸻

15. 错误处理矩阵（摘要）
	•	模型超时：重试一次→失败则跳过本 tick；
	•	解析失败：记错误 → 跳过；
	•	风控拒绝：记录原因（如缺失 SL/越界杠杆/保证金不足）；
	•	下单失败：指数退避重试；连败则告警并暂停该 Agent；
	•	SL 下单失败：立即重试；若仍失败→紧急平仓保护；
	•	WS 断线：重连；期间使用最近价；超时则暂停交易。

⸻

16. 测试计划
	•	单元：Parser（多样格式）、Risk（边界/反例）、Executor（Mock HL）。
	•	集成：端到端干跑（禁下单），回放录制行情；
	•	试运行：HL 测试网小规模并发，验证 TP/SL 始终在位；
	•	对账：本地与链上/接口数据一致性校验。

⸻

17. 安全与密钥管理
	•	所有密钥走环境变量/密钥管控；
	•	只读最小权限；
	•	日志切勿输出私钥/完整签名；
	•	主网启用前，二人复核 + 熔断预案。

⸻

18. 部署建议
	•	Python 3.11+；Poetry/uv 打包；
	•	进程管理：Docker + docker-compose / systemd；
	•	监控：Prometheus 指标端点 + Grafana 仪表板（可选）。

⸻

19. 可扩展方向
	•	事件触发型额外 Tick（大幅波动）；
	•	引入简要技术指标（MA/ATR）仅作为观察片段输入；
	•	多账户拆分对手盘实验；
	•	On‑chain 公开地址与交易哈希以增强透明度。

⸻

20. 交付物清单（代码生成期望）
	•	可运行的 src/ 代码骨架 + 配置文件；
	•	单元测试（Parser/Risk/Executor Mock）；
	•	简单 Notebook 或 Web Dashboard 演示；
	•	README：启动、配置、测试、HL 测试网说明；
	•	.env.example：所需环境变量名占位；
	•	禁用主网的安全开关（默认 testnet）。

⸻

备注：上线主网请务必逐步灰度、严格风控与监控。本框架旨在公平复现实验设定，并将“幻觉/越界”拦截在执行前。
