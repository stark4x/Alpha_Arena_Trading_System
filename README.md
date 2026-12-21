<p align="center"><strong>简体中文</strong> · <a href="README.en.md">English</a></p>

![Alpha Arena · Hyperliquid 多模型交易实验室](docs/assets/cover.png)

# Alpha Arena 多模型交易实验室

由 [**@stark4x**](https://github.com/stark4x) 独立开发与维护 · [MIT 许可证](LICENSE) · [提交问题](https://github.com/stark4x/Alpha_Arena_Trading_System/issues)

同一轮行情里，四个模型会做出怎样的决定？Alpha Arena 把同一份 Hyperliquid 行情快照和各自的账户状态交给模型，再按配置检查交易指令。你可以在本地对照净值、回撤和交易记录，追踪每个代理的表现。

**[快速体验](#快速体验) · [模型与降级](#模型与降级) · [决策流程](#决策流程) · [测试网](#测试网) · [使用指南](USAGE_GUIDE.md)**

![中文仪表盘的四个模型卡片、七天收益率对比与排名表，均为模拟数据](docs/assets/dashboard-zh.png)

*截图取自内置演示。曲线、排名和订单均由程序模拟，不能用来评估模型优劣或预测收益。*

## 快速体验

用 Python 3.11 或更高版本，在 macOS 或 Linux 上运行以下命令。演示无需 API Key、钱包或交易所连接。

```bash
git clone https://github.com/stark4x/Alpha_Arena_Trading_System.git
cd Alpha_Arena_Trading_System
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run src/dashboard/app.py
```

打开 [中文演示](http://127.0.0.1:8501/?lang=zh&mode=demo) 或 [English demo](http://127.0.0.1:8501/?lang=en&mode=demo)。右上角可随时切换语言。

- **看趋势**　切换收益率或账户净值，选取 24 小时、7 天或全部历史。点击图例可单独隐藏某条曲线。
- **查明细**　在排名、交易记录和持仓事件中交叉查看同一个代理。时间统一按 UTC 展示，原始日志时间另行标注。
- **接入本地记录**　选择「本地日志」查看运行数据。「代理控制」显示配置模型和最近成功响应的模型。演示模式禁用控制操作。

## 模型与降级

以下为 2026 年 12 月 21 日核对的 API 配置。点击模型名称可查看厂商说明。

| 代理 | 默认模型 | API 模型 ID | 本地覆盖变量 |
| --- | --- | --- | --- |
| `claude` | [Claude Fable 5.2](https://platform.claude.com/docs/en/models/fable-5-2/overview) | `claude-fable-5-2` | `ANTHROPIC_MODEL` |
| `openai` | [GPT-6.3 Astra](https://developers.openai.com/api/docs/guides/latest-model) | `gpt-6.3-astra` | `OPENAI_MODEL` |
| `gemini` | [Gemini 4 Carbon](https://aistudio.google.com/docs/models/gemini-4-carbon) | `gemini-4-carbon` | `GOOGLE_MODEL` |
| `deepseek` | [DeepSeek V4.1 Flash 1214](https://api-docs.deepseek.com/quick_start/pricing/) | `deepseek-flash` | `DEEPSEEK_MODEL` |

**Claude 默认先用 Fable 5.2。** 如果服务端明确提示模型无权限、找不到模型或服务暂时过载，系统在同一超时预算内尝试一次 [Opus 5.5](https://platform.claude.com/docs/en/models/opus-5-5/overview)。下一轮重新从 Fable 开始。鉴权失败、余额不足、限流、拒答和不完整输出均不会触发降级。

| 想要的行为 | 本地 `.env` 设置 |
| --- | --- |
| Fable 优先，必要时尝试 Opus | `ANTHROPIC_MODEL` 和 `ANTHROPIC_FALLBACK` 都留空 |
| 只用 Opus | `ANTHROPIC_MODEL=claude-opus-5-5` |
| 只用 Fable | `ANTHROPIC_MODEL` 留空，设置 `ANTHROPIC_FALLBACK=off` |

> [!IMPORTANT]
> 运行交易引擎时，模型提供商会收到行情、仓位和账户摘要。Anthropic 对 [Fable 5.2](https://platform.claude.com/docs/en/models/fable-5-2/overview) 要求保留数据 30 天。启用前请确认账户权限、数据政策和 API 费用。不要把私钥或令牌写进提示词、配置文件或公开日志。

## 决策流程

![同一轮行情与独立账户输入模型，解析单行或 JSON 输出，检查风险后提交或跳过交易](docs/assets/flow-zh.png)

每轮由 [调度器](src/scheduler.py) 依次处理已启用的代理。传统模式读取单行指令，Monk 模式读取 JSON。开仓指令须通过 [风控检查](src/risk_controller.py) 才会交给 [执行器](src/executor_hl.py)。仪表盘独立运行，读取本地日志即可展示结果。

## 测试网

> [!WARNING]
> **直接运行 `python -m src.main` 且未设置 `CONFIG_PATH` 时，默认配置连接主网，可能发送真实订单。** 只查看界面时运行上面的 Streamlit 命令即可。暂停代理或关闭程序不会自动撤单或平仓。

先用 `cp -n .env.example .env` 创建本地配置。在 `.env` 填写 `ANTHROPIC_API_KEY`、`HL_WALLET_ANTHROPIC_TESTNET` 和 `HL_ADDR_ANTHROPIC_TESTNET`。确认只使用测试网账户后，分别在两个已激活虚拟环境的终端运行以下命令。

```bash
# 终端一，启动 Claude 单代理测试网引擎。模型 API 可能计费。
CONFIG_PATH=config/claude_testnet.yaml python -m src.main

# 终端二，查看该次测试的独立日志
ARENA_LOG_DIR=./logs/claude-testnet python -m streamlit run src/dashboard/app.py
```

其他配置见 [配置目录](config)。`testnet.yaml` 仅启用 DeepSeek，`monk_crypto.yaml` 和 `monk_equities.yaml` 为四代理测试网配置。`default.yaml` 与 `monk_crypto_mainnet.yaml` 使用主网。

## 开发与验证

```bash
python -m pytest -q
python -m ruff check src tests
```

[使用指南](USAGE_GUIDE.md) · [设计说明](Alpha_Arena_Trading_System_Design.md) · [模型适配器](src/model_manager) · [仪表盘源码](src/dashboard) · [离线测试](tests)

## 作者与授权

我是 [@stark4x](https://github.com/stark4x)，一个不会写代码的交易员。我用 AI 把自己的交易想法做成了 Alpha Arena。这次把老项目重新整理开源，更新了模型适配，也加上了不需要钱包就能体验的双语仪表盘。

**Copyright © 2026 stark4x** · 本项目采用 [MIT 许可证](LICENSE)。可以使用、修改、分发和商用。分发软件副本或实质部分时，请保留原版权声明和许可声明。完整条款与免责声明见许可证原文。

**社区友链**　[LINUX DO](https://linux.do/) · 感谢社区提供交流和分享开源项目的空间。

本项目用于研究和工程验证，不构成投资建议。杠杆交易可能造成损失。
