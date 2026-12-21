# Alpha Arena Clone - 使用指南

## 📖 目录

1. [系统概述](#系统概述)
2. [安装步骤](#安装步骤)
3. [配置说明](#配置说明)
4. [运行系统](#运行系统)
5. [监控和调试](#监控和调试)
6. [常见问题](#常见问题)
7. [最佳实践](#最佳实践)

## 系统概述

Alpha Arena Clone 是一个多 LLM 代理自动化交易系统,让不同的 AI 模型在相同条件下进行交易竞技。

### 核心组件

- **MarketData**: 从 Hyperliquid 获取实时行情
- **AccountState**: 管理每个代理的账户状态
- **PromptComposer**: 生成统一的提示词
- **ModelManager**: 管理多个 LLM 客户端
- **OutputParser**: 解析 LLM 的交易决策
- **RiskController**: 执行风控规则
- **HLExecutor**: 在 Hyperliquid 上执行交易
- **Scheduler**: 协调整个系统的心跳循环

## 安装步骤

### 1. 克隆仓库

```bash
git clone https://github.com/stark4x/Alpha_Arena_Trading_System.git
cd Alpha_Arena_Trading_System
```

### 2. 安装 Python 依赖

**使用 Poetry (推荐)**:
```bash
# 安装 Poetry
curl -sSL https://install.python-poetry.org | python3 -

# 安装依赖
poetry install
```

**使用 pip**:
```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或
venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 3. 准备 Hyperliquid 钱包

> ⚠️ **主网风险提示**
>
> - 始终使用专用的交易钱包,避免将个人资产暴露给自动化系统。
> - 本仓库默认已切换至 **Hyperliquid 主网** 并将单个代理的 `start_equity` 设为 **10 USDC**。请确保钱包中仅存放你愿意承担的测试金额。
> - 在测试网演练时，请使用测试网专用钱包与代币，运行 `CONFIG_PATH=config/testnet.yaml python -m src.main`。

准备主网钱包的建议流程:

1. 在 Hyperliquid 或任一 EVM 钱包中创建全新地址,只注入极少量 USDC (例如 10 USDC)。
2. 记录钱包地址,导出 **私钥**(去掉 `0x` 前缀),后续将其写入 `.env`。
3. 妥善备份私钥,确保本地运行环境安全。

### 4. 获取 LLM API 密钥

#### OpenAI
- 访问 https://platform.openai.com/api-keys
- 创建新的 API 密钥

#### Anthropic
- 访问 https://console.anthropic.com/
- 创建 API 密钥

#### DeepSeek
- 访问 https://platform.deepseek.com/
- 注册并获取 API 密钥

#### Google (Gemini)
- 访问 https://makersuite.google.com/app/apikey
- 创建 API 密钥

## 配置说明

### 1. 环境变量配置

复制示例文件:
```bash
cp -n .env.example .env
```

编辑 `.env`:
```bash
# LLM API Keys
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
DEEPSEEK_API_KEY=
GOOGLE_API_KEY=

# Mainnet: 每个代理独立私钥（hex，可带或不带 0x）
HL_WALLET_DEEPSEEK_MAINNET=
HL_WALLET_OPENAI_MAINNET=
HL_WALLET_ANTHROPIC_MAINNET=
HL_WALLET_GOOGLE_MAINNET=

# Mainnet: 每个代理对应的主网公共地址(0x...) —— /info 与 WS 用户流使用
HL_ADDR_DEEPSEEK_MAINNET=
HL_ADDR_OPENAI_MAINNET=
HL_ADDR_ANTHROPIC_MAINNET=
HL_ADDR_GOOGLE_MAINNET=

# Testnet: 推荐每个代理独立私钥与地址(可参考 config/testnet.yaml)
HL_WALLET_DEEPSEEK_TESTNET=
HL_WALLET_OPENAI_TESTNET=
HL_WALLET_ANTHROPIC_TESTNET=
HL_WALLET_GOOGLE_TESTNET=
HL_ADDR_DEEPSEEK_TESTNET=
HL_ADDR_OPENAI_TESTNET=
HL_ADDR_ANTHROPIC_TESTNET=
HL_ADDR_GOOGLE_TESTNET=
```

### 2. 系统配置

编辑 `config/default.yaml`:

```yaml
# 运行模式: mainnet 建议仅做小额验证
mode: mainnet

# Hyperliquid 配置
hl:
  rpc_url: "https://api.hyperliquid.xyz/info"
  wss_url: "wss://api.hyperliquid.xyz/ws"
  exchange_url: "https://api.hyperliquid.xyz/exchange"
  fee_rate: 0.0005

# 调度器配置
scheduler:
  tick_interval_sec: 120  # 每 120 秒执行一次决策

# 交易标的
symbols: [BTC, ETH, SOL, XRP, DOGE, BNB]

# 杠杆范围
leverage:
  min: 10
  max: 20

# 风控参数
risk:
  max_margin_utilization: 0.5    # 单笔最大保证金占比 50%
  max_positions_per_agent: 6     # 最大持仓数 6
  no_pyramiding: true            # 禁止加仓
  cash_buffer_ratio: 0.3         # 保留 30% 现金缓冲
  kill_switch_drawdown: 0.8      # 80% 回撤触发熔断

# 日志配置
logging:
  level: INFO
  dir: ./logs

# 代理配置（Mainnet 示例）
agents:
  - name: deepseek_v3_2
    model: deepseek-chat
    api_key_env: DEEPSEEK_API_KEY
    wallet_env: HL_WALLET_DEEPSEEK_MAINNET
    account_address_env: HL_ADDR_DEEPSEEK_MAINNET
    start_equity: 10
    enabled: true
  - name: gpt5_latest
    model: gpt-5-2025-08-07
    api_key_env: OPENAI_API_KEY
    wallet_env: HL_WALLET_OPENAI_MAINNET
    account_address_env: HL_ADDR_OPENAI_MAINNET
    start_equity: 10
    enabled: true
  - name: claude_sonnet_4_5
    model: claude-sonnet-4-5-20250929
    api_key_env: ANTHROPIC_API_KEY
    wallet_env: HL_WALLET_ANTHROPIC_MAINNET
    account_address_env: HL_ADDR_ANTHROPIC_MAINNET
    start_equity: 10
    enabled: true
  - name: gemini_pro_2_5
    model: gemini-2.5-pro
    api_key_env: GOOGLE_API_KEY
    wallet_env: HL_WALLET_GOOGLE_MAINNET
    account_address_env: HL_ADDR_GOOGLE_MAINNET
    start_equity: 10
    enabled: true
```

### 3. 添加/删除代理

在 `agents` 列表中添加或注释代理:

```yaml
agents:
  # 启用的代理
  - name: my_agent
    model: gpt-4o
    api_key_env: OPENAI_API_KEY
    wallet_env: HL_WALLET_MY_AGENT
    start_equity: 10

  
```

## 运行系统

### 启动交易系统

#### 1. 默认模式 (mainnet, line 输出)

以下命令使用主网配置。请先核对环境和账户。
```bash
# 使用 Poetry
poetry run python -m src.main

# 或使用 Python
python -m src.main
```

若使用本地虚拟环境并显式指定配置:

```bash
CONFIG_PATH=config/default.yaml .venv/bin/python -m src.main
```

#### 2. Monk 模式 (testnet, JSON 输出)

Monk 模式使用更严格的风控和 JSON 输出协议,并区分两类资产:

- 加密资产 Monk 模式:
  ```bash
  CONFIG_PATH=config/monk_crypto.yaml .venv/bin/python -m src.main
  ```

- 合成美股 Monk 模式:
  ```bash
  CONFIG_PATH=config/monk_equities.yaml .venv/bin/python -m src.main
  ```

这两份配置会:

- 将 `output_mode` 设为 `monk_json`, 启用 Monk JSON 解析器
- 使用 DeepSeek `deepseek-chat` 作为核心 Monk 代理 (`deepseek_v3_2`)
- 启用 Monk 风控参数 (`min_confidence`, `min_rr`, `enforce_risk_fraction`, 只加盈利仓位等)

### 启动 Dashboard

在另一个终端窗口:

```bash
chmod +x run_dashboard.sh
./run_dashboard.sh
```

或:
```bash
streamlit run src/dashboard/app.py
```

Dashboard 将在浏览器中打开 (通常是 http://localhost:8501)

## 监控和调试

### 日志文件

系统会在 `logs/` 目录生成以下日志:

1. **main.log**: 系统主日志
   - 启动/停止事件
   - Tick 执行信息
   - 一般性错误

2. **prompt.log**: 提示词日志
   - 发送给每个代理的完整提示词
   - 包含市场数据和账户状态

3. **model_output.log**: 模型输出日志
   - LLM 的原始响应
   - 解析结果
   - 解析错误

4. **trades.log**: 交易日志
   - 所有交易执行记录
   - 订单 ID
   - 价格、数量、TP/SL

5. **positions.log**: 持仓日志
   - 持仓变化
   - UPL 更新

6. **errors.log**: 错误日志
   - 所有错误和异常
   - 堆栈跟踪

7. **metrics.json**: 性能指标
   - 实时更新的 JSON 文件
   - 包含所有代理的统计数据

### 实时监控

使用 `tail` 命令实时查看日志:

```bash
# 查看主日志
tail -f logs/main.log

# 查看交易日志
tail -f logs/trades.log

# 查看错误日志
tail -f logs/errors.log
```

### 调试模式

修改 `config/default.yaml` 启用调试日志:

```yaml
logging:
  level: DEBUG  # 改为 DEBUG
  dir: ./logs
```

## 常见问题

### Q: 系统无法连接到 Hyperliquid

**A**: 检查以下几点:
1. 网络连接是否正常
2. API URL 是否正确 (测试网 vs 主网)
3. 防火墙是否阻止 WebSocket 连接

### Q: LLM 响应超时

**A**: 
1. 检查 API 密钥是否有效
2. 检查网络连接
3. 增加超时时间 (在 `scheduler.py` 中修改)

### Q: 解析失败频繁

**A**:
1. 查看 `model_output.log` 了解 LLM 的实际输出
2. 可能需要调整系统提示词
3. 某些模型可能需要更明确的指令

### Q: 交易被风控拒绝

**A**: 查看 `main.log` 中的拒绝原因:
- 杠杆超出范围
- 保证金不足
- TP/SL 价格不合理
- 违反加仓规则
- 超过最大持仓数

### Q: 如何停止系统

**A**: 按 `Ctrl+C` 优雅停止系统

## 最佳实践

### 1. 测试流程

1. **先在测试网运行**: 充分测试所有功能
2. **小额测试**: 使用小额资金验证系统
3. **监控运行**: 至少观察 24 小时
4. **检查日志**: 确保没有异常错误

### 2. 风控设置

1. **保守的杠杆**: 建议从 10-15x 开始
2. **充足的缓冲**: cash_buffer_ratio 至少 0.3
3. **严格的止损**: 确保所有交易都有 SL
4. **熔断机制**: 设置合理的 kill_switch_drawdown

### 3. 监控建议

1. **定期检查**: 每天至少检查一次系统状态
2. **审查交易**: 定期审查交易记录
3. **性能分析**: 关注胜率、回撤等指标
4. **及时调整**: 根据表现调整配置

### 4. 安全建议

1. **密钥管理**: 
   - 使用环境变量
   - 不要提交到版本控制
   - 定期轮换 API 密钥

2. **资金安全**:
   - 使用专用钱包
   - 仅投入可承受损失的资金
   - 定期提取利润

3. **系统安全**:
   - 在安全的环境运行
   - 定期更新依赖
   - 监控异常活动

### 5. 优化建议

1. **Tick 间隔**: 根据策略调整 (60-300 秒)
2. **模型选择**: 测试不同模型的表现
3. **提示词优化**: 根据结果调整提示词
4. **风控参数**: 根据市场条件调整

## 技术支持

如遇到问题:
1. 查看日志文件
2. 检查配置文件
3. 参考 README.md
4. 在 Issue 中描述复现步骤。只提供脱敏后的最少错误信息，勿上传原始日志、环境变量、账户地址或订单记录。

## 更新日志

查看 [README](README.md) 了解版本更新信息。
