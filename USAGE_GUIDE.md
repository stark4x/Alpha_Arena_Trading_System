# Alpha Arena 使用指南

[中文首页](README.md) · [English quick start](README.en.md) · [配置目录](config) · [问题排查](#问题排查)

## 先决定要启动哪个程序

| 目标 | 入口 | 会发生什么 |
| --- | --- | --- |
| 体验界面 | `python -m streamlit run src/dashboard/app.py`，选择「演示数据」 | 在本地生成示例数据，无需密钥，不发交易指令 |
| 查看已有结果 | 同一界面中选择「本地日志」 | 读取指定目录，控制按钮可写入暂停请求 |
| 测试 Claude | `CONFIG_PATH=config/claude_testnet.yaml python -m src.main` | 启动测试网交易引擎，使用真实模型 API，可能计费 |
| 运行离线测试 | `python -m pytest -q` | 使用模拟响应验证接口、风控、解析和界面 |

> [!WARNING]
> 交易引擎未指定 `CONFIG_PATH` 时使用 `config/default.yaml`，连接 Hyperliquid 主网，可能提交真实订单。切换仪表盘的数据来源不会改变引擎的网络。请在启动前核对配置文件、地址、签名钱包、账户与日志目录。

## 安装与界面

按[快速体验](README.md#快速体验)安装依赖。以下命令均在仓库根目录和已激活的虚拟环境中执行。macOS、Linux 也可使用 `bash run_dashboard.sh` 与 `bash run_tests.sh`。Windows PowerShell 下可用 `py -3.11 -m venv .venv` 创建环境，随后运行 `.\.venv\Scripts\Activate.ps1` 和 `python -m pip install -r requirements.txt`。

![中文界面的模拟数据](docs/assets/dashboard-zh.png)

- 仪表盘默认仅监听 `127.0.0.1`。地址栏可指定 `?lang=zh&mode=demo` 或 `?lang=en&mode=local`。未指定来源时，若日志目录存在 `metrics.json`，会优先显示本地记录。
- 收益率以本次运行的 `start_equity` 为基准，切换时间窗口只改变可见区间。账户充值、提取和不同的起始值都会影响比较。
- 最大回撤取本次运行内各采样点相对先前净值峰值下降的最大百分比。熔断使用当前相对峰值的回撤。重启引擎会重新初始化内存里的净值和熔断状态。
- 「设置」可以调整本地日志刷新间隔。代理状态来自上一次写入，需结合最近采样时间确认数据是否仍在更新。
- 演示曲线、交易和统计数据用于展示布局。请勿把演示截图当作回测报告或实际业绩。

## 选择配置

| 配置 | 网络 | 初始启用 | 输出协议 |
| --- | --- | --- | --- |
| [claude_testnet.yaml](config/claude_testnet.yaml) | 测试网 | Claude | 单行 |
| [testnet.yaml](config/testnet.yaml) | 测试网 | DeepSeek | 单行 |
| [monk_crypto.yaml](config/monk_crypto.yaml) | 测试网 | 四个代理 | Monk JSON，加密资产 |
| [monk_equities.yaml](config/monk_equities.yaml) | 测试网 | 四个代理 | Monk JSON，`xyz:` 标的 |
| [default.yaml](config/default.yaml) | **主网** | 四个代理 | 单行 |
| [monk_crypto_mainnet.yaml](config/monk_crypto_mainnet.yaml) | **主网** | 四个代理 | Monk JSON，加密资产 |

实际可用标的和交易权限取决于交易所环境。可将所选配置复制为已被 Git 忽略的 `config/local.yaml`，按需调整 `enabled`、`scheduler.model_timeout_sec`、`logging.dir` 和风控限制。请检查 `mode`、三个 `hl` 端点及钱包环境变量是否属于同一网络。仅更改 `mode` 无法切换端点。

## 用 Claude 验证测试网

1. 在仓库根目录执行 `cp -n .env.example .env`，保留已有的本地配置。只在 `.env` 或运行进程的环境变量中设置真实值。
2. 填写 `ANTHROPIC_API_KEY`、`HL_WALLET_ANTHROPIC_TESTNET` 与 `HL_ADDR_ANTHROPIC_TESTNET`，分别对应模型凭据、测试网签名私钥和查询账户的公共地址。请确保两者的授权关系正确。
3. 将 `ANTHROPIC_MODEL` 和 `ANTHROPIC_FALLBACK` 留空即可使用默认策略。检查外部环境有无同名变量。上游服务会收到行情与账户摘要，请先了解 [Fable 5.2 的数据保留要求](https://platform.claude.com/docs/en/models/fable-5-2/overview)。
4. 运行下列命令。请确认启动日志显示 `testnet`。第二条命令需在另一个终端运行。

```bash
CONFIG_PATH=config/claude_testnet.yaml python -m src.main
ARENA_LOG_DIR=./logs/claude-testnet python -m streamlit run src/dashboard/app.py
```

Windows PowerShell 可先在对应终端设置 `$env:CONFIG_PATH="config/claude_testnet.yaml"` 或 `$env:ARENA_LOG_DIR="./logs/claude-testnet"`，再单独执行相应的 Python 命令。

### Claude 降级规则

| 条件 | 该轮行为 |
| --- | --- |
| Fable 正常完成 | 使用可见文本，记录最近成功模型 |
| 模型访问或不存在错误（403、404），临时不可用或过载（503、529） | 仅对识别出的可降级错误尝试一次 Opus，共用本轮超时时间 |
| 鉴权、余额、限流、拒答、截断、超时或 Opus 也失败 | 跳过本轮，不将残缺结果交给订单解析器 |
| 下一轮 | 再次优先调用 Fable |

只用 Opus 时设置 `ANTHROPIC_MODEL=claude-opus-5-5`。只用 Fable 时保留默认模型并设置 `ANTHROPIC_FALLBACK=off`。重启引擎后生效。其他提供商可通过 [模型表](README.md#模型与降级) 中的变量覆盖同一提供商的模型 ID，参数兼容性需单独检查。

### 四代理配置

每个代理都需要匹配的 API 凭据、签名钱包和查询地址。下表列出测试网变量。主网和测试网应使用不同的私钥。

| 代理 | 模型凭据 | 测试网签名私钥 | 测试网账户地址 |
| --- | --- | --- | --- |
| `claude` | `ANTHROPIC_API_KEY` | `HL_WALLET_ANTHROPIC_TESTNET` | `HL_ADDR_ANTHROPIC_TESTNET` |
| `openai` | `OPENAI_API_KEY` | `HL_WALLET_OPENAI_TESTNET` | `HL_ADDR_OPENAI_TESTNET` |
| `gemini` | `GOOGLE_API_KEY` | `HL_WALLET_GOOGLE_TESTNET` | `HL_ADDR_GOOGLE_TESTNET` |
| `deepseek` | `DEEPSEEK_API_KEY` | `HL_WALLET_DEEPSEEK_TESTNET` | `HL_ADDR_DEEPSEEK_TESTNET` |

不同代理共用账户会互相影响仓位与净值。为区分实验，可为每个配置单独设置 `logging.dir` 并将仪表盘的 `ARENA_LOG_DIR` 指向同一目录。只有 Claude 单代理配置默认使用 `./logs/claude-testnet`，其他内置配置均沿用 `./logs`。

## 暂停与恢复

「代理控制」保存请求到 `control.json`。调度器在下一轮读取，已发出的请求与交易不会自动取消。暂停或退出也不会平仓。需要时应单独核对交易所中的订单与仓位。

- `PAUSED_AGENTS=claude,deepseek` 可在进程启动时锁定指定代理。界面不会取消环境变量、程序内暂停或回撤熔断。
- 遇到损坏的暂停文件，调度器会暂停代理。先备份并检查该文件的 JSON 结构与 `paused_agents` 列表，再决定是否恢复。
- v0.2 使用稳定代理名。读取旧控制文件时仍识别历史版本名。升级前请备份日志，为新的运行选择独立目录。

## 问题排查

| 现象 | 优先检查 |
| --- | --- |
| 没有图表 | 选择正确的数据来源，确认日志目录与 `logging.dir` 一致，并等待完成首轮采样 |
| 代理未运行 | 查看 `enabled`、密钥变量名和暂停状态，核对所选网络的账户授权 |
| 模型超时、拒答或解析失败 | 查看模型权限、限流和输出协议，检查 `scheduler.model_timeout_sec`。使用本地 `model_output.log` 排查，不要公开该文件 |
| 交易被拒绝 | 在 `main.log` 中核对杠杆、保证金、持仓上限及止盈止损检查 |
| 观察到 Opus | 在「代理控制」比较配置模型和最近响应模型，检查服务错误与本地覆盖变量 |

`agents.json`、`metrics.json`、`equity_history.json`、`trades.log` 与 `positions.log` 供仪表盘读取。`prompt.log`、`model_output.log` 和 `errors.log` 可能包含账户信息、原始输出和错误上下文。请勿提交日志、私钥、令牌或未脱敏的截图。反馈问题时只附必要的错误类型和复现步骤。

[返回中文首页](README.md) · [English](README.en.md)
