# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""All user-facing dashboard copy in one place."""

COPY = {
    "language": ("界面语言", "Language"),
    "source": ("数据源", "Data source"),
    "demo": ("演示数据", "Demo"),
    "local": ("本地日志", "Local logs"),
    "settings": ("设置", "Settings"),
    "auto": ("自动刷新本地日志", "Auto-refresh local logs"),
    "interval": ("刷新间隔（秒）", "Refresh interval (seconds)"),
    "dir": (
        "日志目录由服务器的 ARENA_LOG_DIR 设置，默认使用 ./logs。",
        "Set ARENA_LOG_DIR on the server to change the default ./logs directory.",
    ),
    "title": ("模型表现", "Model performance"),
    "demo_note": ("模拟数据 · 未连接交易所", "Simulated data · Exchange disconnected"),
    "live_note": ("本地日志快照", "Local log snapshot"),
    "testnet": ("测试网", "Testnet"),
    "mainnet": ("主网", "Mainnet"),
    "unknown": ("网络未确认", "Network unknown"),
    "empty": (
        "还没有可显示的净值数据。切换至「演示数据」即可体验完整界面，无需密钥。",
        "No equity data yet. Switch to Demo to explore the dashboard without credentials.",
    ),
    "failed": ("暂时无法读取以下文件", "Unable to read"),
    "asof": ("最近采样", "Last sample"),
    "pnl": ("累计盈亏", "Profit / loss"),
    "ret": ("收益率", "Return"),
    "equity": ("账户净值", "Equity"),
    "metric": ("纵轴指标", "Chart metric"),
    "chart": ("净值对比", "Equity comparison"),
    "window": ("时间范围", "Time range"),
    "day": ("24 小时", "24h"),
    "week": ("7 天", "7d"),
    "all": ("全部", "All"),
    "time": ("时间", "Time"),
    "no_curve": ("尚无净值记录。", "No equity samples yet."),
    "legend": (
        "点击图例可隐藏或显示曲线。收益率按期初净值计算。",
        "Select a legend entry to toggle a series. Returns use starting equity.",
    ),
    "ranking": ("排名", "Standings"),
    "model": ("模型", "Model"),
    "agent": ("代理", "Agent"),
    "fallback": ("已降级", "Fallback"),
    "configured": ("配置模型", "Configured model"),
    "last_model": ("上次成功响应", "Last successful response"),
    "dd": ("最大回撤", "Max drawdown"),
    "trades": ("交易记录", "Trades"),
    "count": ("已结算交易", "Closed trades"),
    "fees": ("手续费", "Fees"),
    "win": ("胜率", "Win rate"),
    "positions": ("持仓事件", "Position events"),
    "controls": ("代理控制", "Agent controls"),
    "help": ("使用指南", "Guide"),
    "active": ("运行中", "Running"),
    "paused": ("已暂停", "Paused"),
    "disabled": ("已停用", "Disabled"),
    "status": ("状态", "Status"),
    "pending": ("等待调度器确认", "Awaiting scheduler"),
    "locked": ("环境或风控已锁定", "Locked by environment or risk controls"),
    "readonly": (
        "演示模式只读，不会修改本地代理。",
        "Demo is read-only. Local agents are unaffected.",
    ),
    "pause": ("暂停", "Pause"),
    "resume": ("恢复", "Resume"),
    "sent": ("已提交请求，在下一次调度时生效。", "Request saved for the next scheduler tick."),
    "control_note": (
        "暂停仅停止后续决策，不撤单、不平仓。恢复后可能产生真实订单。",
        "Pause stops future decisions only. Open orders and positions remain. Resuming can submit real orders.",
    ),
    "control_error": (
        "状态已变化或控制文件不可写。请检查本地状态。",
        "Status changed or control file unavailable. Check local logs.",
    ),
    "no_status": ("等待调度器写入 agents.json。", "Waiting for agents.json from the scheduler."),
    "no_trades": ("尚无交易记录。", "No trades recorded."),
    "no_positions": ("尚无持仓更新。", "No position updates."),
    "wallet": ("钱包", "Wallet"),
    "account": ("账户", "Account"),
    "symbol": ("标的", "Symbol"),
    "action": ("事件", "Event"),
    "side": ("方向", "Side"),
    "LONG": ("多", "Long"),
    "SHORT": ("空", "Short"),
    "open": ("开仓", "Open"),
    "close": ("平仓", "Close"),
    "ws_update": ("交易所更新", "Exchange update"),
    "entry": ("入场价", "Entry"),
    "size": ("数量", "Size"),
    "notional": ("名义金额", "Notional"),
    "leverage": ("杠杆", "Leverage"),
    "tp": ("止盈", "Take profit"),
    "sl": ("止损", "Stop loss"),
    "last_trade": ("最近交易", "Last trade"),
    "guide_title": ("从行情到执行", "From markets to execution"),
    "guide_body": (
        "每轮采集行情，为各代理加入独立账户快照。模型输出经解析后，开仓和加仓须通过风控校验。仪表盘从日志读取结果。",
        "Each tick combines a market snapshot with each agent’s own account. The engine parses model replies and validates new exposure before execution. This dashboard reads the resulting logs.",
    ),
    "guide_models": (
        "Claude 首选 Fable 5.2。若模型无权访问、未找到或服务过载，可改用 Opus 5.5。使用 ANTHROPIC_MODEL=claude-opus-5-5 固定模型，或用 ANTHROPIC_FALLBACK=off 禁用降级。",
        "Claude starts with Fable 5.2. If access is unavailable, the model is missing or the service is overloaded, it can try Opus 5.5. Pin ANTHROPIC_MODEL=claude-opus-5-5 or disable fallback with ANTHROPIC_FALLBACK=off.",
    ),
    "guide_start": (
        "先离线测试。交易引擎的默认配置连接主网。测试网需要独立测试钱包，模型请求仍可能计费。只在本地 .env 保存凭据。",
        "Run offline tests first. The default engine profile uses mainnet. Testnet requires a dedicated test wallet and model calls may still incur fees. Keep credentials in a private .env.",
    ),
    "guide_privacy": (
        "交易引擎会将账户快照发送给所选模型服务商。Fable 5.2 要求保留数据 30 天。请勿公开钱包信息、原始日志或运行中的控制面板。",
        "The engine sends account snapshots to the selected model provider. Fable 5.2 requires 30-day retention. Keep wallets, raw logs and the running controls private.",
    ),
    "docs": ("项目文档", "Project documentation"),
    "no_trades_note": (
        "已结算交易和胜率取自指标文件，与订单事件数可能不同。",
        "Closed trades and win rates come from metrics and can differ from order event counts.",
    ),
    "raw_time": ("日志时间", "Log time"),
}


def translator(lang):
    index = 1 if lang == "en" else 0

    def t(key):
        return COPY[key][index] if key in COPY else str(key)

    return t
