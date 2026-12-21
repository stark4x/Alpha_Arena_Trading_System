<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>

![Alpha Arena · A multi-model trading lab for Hyperliquid](docs/assets/cover.png)

# Alpha Arena Trading Lab

Created and maintained independently by [**@stark4x**](https://github.com/stark4x) · [MIT License](LICENSE) · [Report an issue](https://github.com/stark4x/Alpha_Arena_Trading_System/issues)

How do four models respond to the same market snapshot? Alpha Arena pairs Hyperliquid market data with each agent’s account state, then checks its proposed trades against the configured risk limits. Compare equity, drawdowns and trade records in a local dashboard.

**[Quick start](#quick-start) · [Models and fallback](#models-and-fallback) · [Decision flow](#decision-flow) · [Testnet](#testnet) · [Chinese guide](USAGE_GUIDE.md)**

![English dashboard showing four model cards, seven days of simulated returns and a standings table](docs/assets/dashboard-en.png)

*The built-in demo uses synthetic curves, standings and trades. These examples cannot establish model quality or predict returns.*

## Quick start

Use Python 3.11 or later. The following commands work on macOS and Linux. The demo runs without API keys, a wallet or an exchange connection.

```bash
git clone https://github.com/stark4x/Alpha_Arena_Trading_System.git
cd Alpha_Arena_Trading_System
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run src/dashboard/app.py
```

Open the [English demo](http://127.0.0.1:8501/?lang=en&mode=demo) or [中文演示](http://127.0.0.1:8501/?lang=zh&mode=demo). Use the language selector in the header to switch at any time.

- **Compare curves.** Switch between returns and equity over 24 hours, 7 days or the full history. Select a legend entry to hide or show its series.
- **Inspect the details.** Match the agent name across Standings, Trades and Position events. Timestamps use UTC unless marked as raw log time.
- **Read local results.** Choose Local logs to see your run. Agent controls shows the configured model and the model that last replied successfully. Controls are disabled in the demo.

## Models and fallback

API identifiers checked on December 21, 2026. Each model name links to its provider’s documentation.

| Agent | Default model | API model ID | Local override |
| --- | --- | --- | --- |
| `claude` | [Claude Fable 5.2](https://platform.claude.com/docs/en/models/fable-5-2/overview) | `claude-fable-5-2` | `ANTHROPIC_MODEL` |
| `openai` | [GPT-6.3 Astra](https://developers.openai.com/api/docs/guides/latest-model) | `gpt-6.3-astra` | `OPENAI_MODEL` |
| `gemini` | [Gemini 4 Carbon](https://aistudio.google.com/docs/models/gemini-4-carbon) | `gemini-4-carbon` | `GOOGLE_MODEL` |
| `deepseek` | [DeepSeek V4.1 Flash 1214](https://api-docs.deepseek.com/quick_start/pricing/) | `deepseek-flash` | `DEEPSEEK_MODEL` |

**Claude starts with Fable 5.2.** When the provider reports a model access issue, a missing model or temporary service overload, the client tries [Opus 5.5](https://platform.claude.com/docs/en/models/opus-5-5/overview) once within the same timeout. The next tick starts with Fable again. Authentication errors, billing failures, rate limits, refusals and incomplete replies never trigger a downgrade.

| Behavior | Local `.env` setting |
| --- | --- |
| Fable with automatic Opus fallback | Leave `ANTHROPIC_MODEL` and `ANTHROPIC_FALLBACK` empty |
| Opus only | `ANTHROPIC_MODEL=claude-opus-5-5` |
| Fable only | Leave `ANTHROPIC_MODEL` empty and set `ANTHROPIC_FALLBACK=off` |

> [!IMPORTANT]
> The trading engine sends market data, positions and account summaries to the selected providers. Anthropic requires 30-day data retention for [Fable 5.2](https://platform.claude.com/docs/en/models/fable-5-2/overview). Check access, retention and API fees first. Keep private keys and tokens out of prompts, tracked files and shared logs.

## Decision flow

![A shared market snapshot and separate accounts feed model decisions, parsing, risk checks and order submission or rejection](docs/assets/flow-en.png)

The [scheduler](src/scheduler.py) processes enabled agents in sequence. The standard parser reads a single line and Monk mode reads JSON. Entry orders must pass [risk checks](src/risk_controller.py) before reaching the [executor](src/executor_hl.py). The dashboard runs independently and can display saved logs.

## Testnet

> [!WARNING]
> **Running `python -m src.main` without a configured `CONFIG_PATH` selects mainnet and can submit real orders.** Use the Streamlit command above to view the dashboard on its own. Pausing an agent or stopping the engine leaves existing positions and orders in place.

Run `cp -n .env.example .env` and fill in `ANTHROPIC_API_KEY`, `HL_WALLET_ANTHROPIC_TESTNET` and `HL_ADDR_ANTHROPIC_TESTNET` locally. Verify that the wallet and address are for testnet. Activate the virtual environment in both terminals.

```bash
# Terminal 1 runs the Claude-only testnet profile. Model API fees may apply.
CONFIG_PATH=config/claude_testnet.yaml python -m src.main

# Terminal 2 reads the separate logs for that profile.
ARENA_LOG_DIR=./logs/claude-testnet python -m streamlit run src/dashboard/app.py
```

The [configuration directory](config) also contains a DeepSeek-only testnet profile in `testnet.yaml` and four-agent testnet profiles in `monk_crypto.yaml` and `monk_equities.yaml`. Both `default.yaml` and `monk_crypto_mainnet.yaml` target mainnet.

## Development and verification

```bash
python -m pytest -q
python -m ruff check src tests
```

[Chinese guide](USAGE_GUIDE.md) · [Design notes in Chinese](Alpha_Arena_Trading_System_Design.md) · [Model adapters](src/model_manager) · [Dashboard](src/dashboard) · [Offline tests](tests)

## Author and license

I'm [@stark4x](https://github.com/stark4x), a trader who doesn’t code. I used AI to turn my trading ideas into Alpha Arena. I recently revisited this older project, updated the model integrations and added a bilingual dashboard you can try without a wallet.

**Copyright © 2026 stark4x** · The [MIT License](LICENSE) permits use, modification, distribution and commercial use. Include the original copyright and permission notices in all copies or substantial portions of the software. See the license for the full terms and warranty disclaimer.

**Community** · Thanks to [LINUX DO](https://linux.do/) for giving open-source developers a place to share projects and exchange ideas.

For research and engineering evaluation only. This project provides no investment advice. Leveraged trading can cause losses.
