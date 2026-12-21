# Alpha Arena Trading System

复刻 Alpha Arena 的核心机制——让多个 LLM 代理在 Hyperliquid 交易所上进行并行交易竞技。

> **运行前请注意**　`config/default.yaml` 默认连接 Hyperliquid 主网，配置有效凭据后可能发出真实订单。首次调试请使用测试网专用钱包，并显式指定 `CONFIG_PATH=config/testnet.yaml`。单元测试无需任何密钥。

只在本地 `.env` 填写凭据。请勿把私钥、API 密钥、账户地址或交易日志贴到 GitHub 的提交、Issue 或截图里。

## 🎯 核心特性

- **多 LLM 代理竞技**: 支持 GPT-4、Claude、DeepSeek、Gemini 等多个模型同时交易
- **统一提示词**: 所有代理使用相同的系统提示词和观察片段
- **严格风控**: 杠杆限制、仓位管理、强制 TP/SL、防加仓等硬性规则
- **Hyperliquid 集成**: 支持测试网和主网,实时行情和订单执行
- **完整日志**: 提示词、模型输出、交易记录、持仓变化全程记录
- **性能指标**: 净值曲线、收益率、最大回撤、胜率等实时统计
- **实时 Dashboard**: 自动刷新的 Web 界面,显示真实净值曲线
- **TP/SL 同步**: 自动查询和同步 Hyperliquid 订单价格

## 📰 最新更新 (v0.1.1)

- ✅ 完善 TP/SL 订单查询和同步
- ✅ 实现完整的净值曲线跟踪
- ✅ 添加单元测试，当前 70 例通过
- ✅ 增强 Dashboard 实时性 (自动刷新)、可排序状态表、支持暂停/恢复代理

## 📋 系统要求

- Python 3.11+
- Poetry (推荐) 或 pip
- Hyperliquid 钱包私钥
- LLM API 密钥 (OpenAI/Anthropic/DeepSeek/Google)

## 🚀 快速开始

### 1. 安装依赖

```bash
git clone https://github.com/stark4x/Alpha_Arena_Trading_System.git
cd Alpha_Arena_Trading_System
```

使用 Poetry (推荐):
```bash
poetry install
```

或使用 pip:
```bash
pip install -r requirements.txt
```

### 2. 配置环境变量

首次使用时复制空白模板。如果已有本地 `.env`，请保留原有配置。
```bash
cp -n .env.example .env
```

测试网示例默认启用 DeepSeek。在本地 `.env` 中填写 `DEEPSEEK_API_KEY`、`HL_WALLET_DEEPSEEK_TESTNET` 和 `HL_ADDR_DEEPSEEK_TESTNET`，然后运行

```bash
CONFIG_PATH=config/testnet.yaml python -m src.main
```

以下是主网环境变量示例。使用测试网时请将主网字段留空。
```bash
# LLM API Keys
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
DEEPSEEK_API_KEY=
GOOGLE_API_KEY=

# 为公平对比,每个代理使用独立主网钱包私钥(不带 0x 前缀)
HL_WALLET_DEEPSEEK_MAINNET=
HL_WALLET_OPENAI_MAINNET=
HL_WALLET_ANTHROPIC_MAINNET=
HL_WALLET_GOOGLE_MAINNET=

# 每个代理对应的主网账户公共地址(0x...) —— /info 与 WS 用户流使用
HL_ADDR_DEEPSEEK_MAINNET=
HL_ADDR_OPENAI_MAINNET=
HL_ADDR_ANTHROPIC_MAINNET=
HL_ADDR_GOOGLE_MAINNET=
```

⚠️ **安全警告**: 
- 永远不要将私钥提交到版本控制
- 建议使用专门的测试钱包
- 主网使用前务必充分测试

### 3. 配置代理

编辑 `config/default.yaml`:
```yaml
mode: mainnet

agents:
  - name: deepseek_v3_2
    model: deepseek-chat
    api_key_env: DEEPSEEK_API_KEY
    wallet_env: HL_WALLET_DEEPSEEK_MAINNET
    start_equity: 10
    enabled: true
    account_address_env: HL_ADDR_DEEPSEEK_MAINNET
  - name: gpt5_latest
    model: gpt-5-2025-08-07
    api_key_env: OPENAI_API_KEY
    wallet_env: HL_WALLET_OPENAI_MAINNET
    start_equity: 10
    enabled: true
    account_address_env: HL_ADDR_OPENAI_MAINNET
  - name: claude_sonnet_4_5
    model: claude-sonnet-4-5-20250929
    api_key_env: ANTHROPIC_API_KEY
    wallet_env: HL_WALLET_ANTHROPIC_MAINNET
    start_equity: 10
    enabled: true
    account_address_env: HL_ADDR_ANTHROPIC_MAINNET
  - name: gemini_pro_2_5
    model: gemini-2.5-pro
    api_key_env: GOOGLE_API_KEY
    wallet_env: HL_WALLET_GOOGLE_MAINNET
    start_equity: 10
    enabled: true
    account_address_env: HL_ADDR_GOOGLE_MAINNET
```

### 4. 运行系统

默认使用 `config/default.yaml`(主网、传统 line 输出模式):

```bash
poetry run python -m src.main
```

或:
```bash
python -m src.main
```

若使用本地虚拟环境:

```bash
CONFIG_PATH=config/default.yaml .venv/bin/python -m src.main
```

#### Monk 模式 (测试网, JSON 输出)

本仓库内置了两套 Monk 模式配置,使用更保守的风控与 JSON 输出协议:

- **加密资产 Monk 模式 (Hyperliquid Testnet)**  
  ```bash
  CONFIG_PATH=config/monk_crypto.yaml .venv/bin/python -m src.main
  ```

- **合成美股 Monk 模式 (Hyperliquid Testnet)**  
  ```bash
  CONFIG_PATH=config/monk_equities.yaml .venv/bin/python -m src.main
  ```

这两份配置均:

- 使用 `output_mode: monk_json` 启用 Monk JSON 解析路径
- 将 DeepSeek 代理配置为 `deepseek_v3_2` + `model: deepseek-chat`
- 使用单独的 Testnet 钱包私钥和地址(见 `config/testnet.yaml` 示例)

## 📁 项目结构

```
Alpha_Arena_Trading_System/
├── config/
│   └── default.yaml          # 系统配置
├── src/
│   ├── main.py              # 主入口
│   ├── models.py            # 数据模型
│   ├── market_data.py       # 行情数据
│   ├── account_state.py     # 账户状态
│   ├── prompt_composer.py   # 提示词组合
│   ├── output_parser.py     # 输出解析
│   ├── risk_controller.py   # 风控校验
│   ├── executor_hl.py       # Hyperliquid 执行器
│   ├── scheduler.py         # 调度器
│   ├── logging_utils.py     # 日志工具
│   └── model_manager/       # LLM 客户端
│       ├── base.py
│       ├── openai_client.py
│       ├── anthropic_client.py
│       ├── deepseek_client.py
│       └── gemini_client.py
├── tests/                   # 单元测试
├── logs/                    # 本地运行时生成，已忽略
└── README.md
```

## 🔧 配置说明

### 风控参数

```yaml
risk:
  max_margin_utilization: 0.5      # 单笔最大保证金占比
  max_positions_per_agent: 6       # 最大持仓数
  no_pyramiding: true              # 禁止加仓(默认模式)
  cash_buffer_ratio: 0.3           # 现金缓冲比例
  kill_switch_drawdown: 0.8        # 熔断回撤阈值
```

在 Monk 模式配置(`config/monk_crypto.yaml`, `config/monk_equities.yaml`) 中,额外启用了:

```yaml
risk:
  min_confidence: 0.7          # 置信度低于 0.7 的交易直接拒绝
  min_rr: 1.5                  # 要求 Reward/Risk ≥ 1.5
  enforce_risk_fraction: true  # 要求 risk_usd ≈ margin * r, r ∈ [0.2, 0.9]
  no_pyramiding: false         # 允许加仓,但仅对盈利仓位(由调度器约束)
```

对应逻辑已经压进 `RiskController` 和 `Scheduler._handle_monk_output`:

- 杠杆范围来自 `leverage.min/max` (Monk 默认 2–10 倍)。
- `min_confidence`、`min_rr` 会在风控层硬性校验。
- 当 `enforce_risk_fraction=true` 时,`risk_usd / margin` 必须落在 `[0.2, 0.9]` 区间。

### 杠杆范围

```yaml
leverage:
  min: 10
  max: 20
```

### 交易标的

```yaml
symbols: [BTC, ETH, SOL, XRP, DOGE, BNB]
```

### 心跳间隔

```yaml
scheduler:
  tick_interval_sec: 120  # 每 120 秒执行一次决策
```

## 📊 日志文件

系统会在 `logs/` 目录下生成以下日志:

- `prompt.log`: 发送给 LLM 的提示词
- `model_output.log`: LLM 的原始输出和解析结果
- `trades.log`: 交易执行记录
- `positions.log`: 持仓变化
- `errors.log`: 错误日志
- `main.log`: 系统主日志
- `metrics.json`: 性能指标

## 🧪 运行测试

```bash
poetry run pytest
```

或:
```bash
pytest tests/
```

## 📝 LLM 输出格式

在默认(line 模式)下,代理必须输出以下格式的单行指令:

```
SIDE | COIN | LEVERAGE | NOTIONAL | EXIT PLAN | UNREALIZED P&L
```

示例:
```
LONG | BTC | 15x | $2000 | TP 36000; SL 32000 | +$120
```

字段说明:
- **SIDE**: LONG 或 SHORT
- **COIN**: BTC/ETH/SOL/XRP/DOGE/BNB
- **LEVERAGE**: 10-20 的整数
- **NOTIONAL**: 美元金额 (如 $2000)
- **EXIT PLAN**: 必须包含 TP 和 SL 价格
- **UNREALIZED P&L**: 当前未实现盈亏 (可选)

### Monk 模式 JSON 输出

在 Monk 模式 (`output_mode: monk_json`) 下,LLM 不再输出单行文本,而是返回一个**仅包含 JSON 对象**的响应:

```json
{
  "BTC": {
    "coin": "BTC",
    "signal": "hold",
    "is_add": false,
    "quantity": 0.5,
    "leverage": 5,
    "profit_target": 75000.0,
    "stop_loss": 68000.0,
    "invalidation_condition": "If BTC loses the higher low at 68k on closing basis",
    "risk_usd": 500.0,
    "confidence": 0.82,
    "justification": "1–3 sentences explaining why this action is better than staying flat."
  }
}
```

关键约束(由 `MonkJSONParser` + `Scheduler._handle_monk_output` + `RiskController` 强制执行):

- 顶层必须是 `symbol -> action` 的 JSON 对象; 不允许返回空 `{}`。
- `signal` 取值: `"hold" | "close" | "buy_to_enter" | "sell_to_enter"`。
- 对于**已有持仓的标的**,每个 tick 至少输出 `"hold"` 或 `"close"`。
- `buy_to_enter` / `sell_to_enter`(新开或加仓)必须提供:
  - `quantity > 0`, `leverage`, `profit_target`, `stop_loss`, `risk_usd`, `confidence`。
- 在 Monk 配置中 `no_pyramiding: false`, 但调度器仅允许对**当前盈利的仓位**加仓(`unrealized_pnl > 0`)。
- 符号大小写必须与 Hyperliquid 一致,例如合成美股使用 `xyz:TSLA` 这类 symbol。

## ⚠️ 风险提示

1. **测试优先**: 始终先在测试网充分测试
2. **小额开始**: 主网使用时从小额资金开始
3. **监控运行**: 密切监控系统运行状态
4. **熔断机制**: 配置合理的熔断阈值
5. **密钥安全**: 妥善保管所有私钥和 API 密钥

## 🔐 安全建议

- 使用环境变量管理所有密钥
- 不要在日志中输出完整私钥
- 定期审查交易记录
- 设置合理的风控参数
- 主网启用前进行二人复核

## 📈 性能指标

系统自动跟踪以下指标:

- 净值曲线
- 总收益率
- 最大回撤
- 胜率
- 平均持仓时间
- 累计手续费
- 交易次数

## 🛠️ 故障排查

### 无法连接 Hyperliquid

检查网络连接和 API URL 配置:
```yaml
hl:
  rpc_url: "https://api.hyperliquid-testnet.xyz/info"
  wss_url: "wss://api.hyperliquid-testnet.xyz/ws"
```

### LLM 超时

增加超时时间或检查 API 密钥:
```python
response = await model_manager.query(agent_name, prompt, timeout=30.0)
```

### 解析失败

检查 `model_output.log` 查看原始输出,确保 LLM 遵循输出格式。

## 📚 文档

- [使用指南](USAGE_GUIDE.md)
- [系统设计](Alpha_Arena_Trading_System_Design.md)
- [Monk 模式加密资产提示词](Monk_Mode_System_Prompt_Crypto_Hyperliquid_FULL.md)
- [Monk 模式合成美股提示词](Monk_Mode_System_Prompt_Equities_Hyperliquid_FULL.md)

## 📚 扩展方向

- 事件触发型额外 Tick (大幅波动时)
- 引入技术指标 (MA/ATR) 作为观察输入
- 多账户对手盘实验
- On-chain 交易哈希公开展示
- Web Dashboard 可视化

## 📄 许可证

MIT License

## 🤝 贡献

欢迎提交 Issue 和 Pull Request!

## ⚡ 免责声明

本系统仅供学习和研究使用。加密货币交易存在高风险,可能导致资金损失。使用本系统进行实盘交易的一切后果由使用者自行承担。
