"""Simple Streamlit dashboard for monitoring trading agents"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import json
from pathlib import Path
import time


def load_metrics(log_dir: str = "./logs") -> dict:
    """Load metrics from JSON file"""
    metrics_file = Path(log_dir) / "metrics.json"
    if metrics_file.exists():
        with open(metrics_file, "r") as f:
            return json.load(f)
    return {}


def load_equity_history(log_dir: str = "./logs") -> dict:
    """Load equity history from JSON file"""
    equity_file = Path(log_dir) / "equity_history.json"
    if equity_file.exists():
        with open(equity_file, "r") as f:
            return json.load(f)
    return {}


def load_trades(log_dir: str = "./logs") -> list:
    """Load trade history from log file"""
    trades_file = Path(log_dir) / "trades.log"
    trades = []

    if trades_file.exists():
        with open(trades_file, "r") as f:
            for line in f:
                try:
                    # Parse log line
                    if "[" in line and "]" in line:
                        agent_part = line.split("[")[1].split("]")[0]
                        json_part = line.split("] ")[1]
                        trade_data = json.loads(json_part)
                        trade_data["agent"] = agent_part
                        trades.append(trade_data)
                except Exception:
                    continue

    return trades


def load_agents_status(log_dir: str = "./logs") -> dict:
    status_file = Path(log_dir) / "agents.json"
    if status_file.exists():
        try:
            with open(status_file, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def load_control(log_dir: str = "./logs") -> dict:
    ctrl_file = Path(log_dir) / "control.json"
    if ctrl_file.exists():
        try:
            with open(ctrl_file, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_control(data: dict, log_dir: str = "./logs") -> None:
    ctrl_file = Path(log_dir) / "control.json"
    with open(ctrl_file, "w") as f:
        json.dump(data, f, indent=2)


def load_positions(log_dir: str = "./logs") -> list:
    """Load position updates from log file"""
    positions_file = Path(log_dir) / "positions.log"
    positions = []

    if positions_file.exists():
        with open(positions_file, "r") as f:
            for line in f:
                try:
                    if "[" in line and "]" in line:
                        agent_part = line.split("[")[1].split("]")[0]
                        rest = line.split("] ")[1]
                        positions.append({"agent": agent_part, "info": rest.strip()})
                except Exception:
                    continue

    return positions


def main():
    """Main dashboard application"""
    st.set_page_config(
        page_title="Alpha Arena Clone Dashboard",
        page_icon="📊",
        layout="wide",
    )

    st.title("📊 Alpha Arena Clone - Trading Dashboard")

    # Sidebar
    st.sidebar.header("Settings")
    log_dir = st.sidebar.text_input("Log Directory", value="./logs")
    auto_refresh = st.sidebar.checkbox("Auto Refresh", value=True)
    refresh_interval = st.sidebar.slider("Refresh Interval (s)", 5, 60, 10)

    # Load data
    metrics = load_metrics(log_dir)
    equity_history = load_equity_history(log_dir)
    trades = load_trades(log_dir)
    agents_status = load_agents_status(log_dir)
    control = load_control(log_dir)
    paused_agents = set(control.get("paused_agents", []))
    positions = load_positions(log_dir)

    if not metrics:
        st.warning("No metrics data found. Make sure the system is running.")
        return

    # Overview metrics
    st.header("📈 Performance Overview")

    cols = st.columns(len(metrics))
    for idx, (agent_name, agent_metrics) in enumerate(metrics.items()):
        with cols[idx]:
            st.subheader(agent_name)

            equity = agent_metrics.get("current_equity", 0)

            st.metric(
                "Current Equity",
                f"${equity:,.2f}",
                f"{agent_metrics.get('total_return_pct', 0):.2f}%",
            )

            # Stats
            st.metric("Max Drawdown", f"{agent_metrics.get('max_drawdown_pct', 0):.2f}%")
            st.metric("Total Trades", agent_metrics.get("total_trades", 0))
            st.metric("Win Rate", f"{agent_metrics.get('win_rate_pct', 0):.1f}%")
            st.metric("Total Fees", f"${agent_metrics.get('total_fees', 0):.2f}")

    # Equity curves
    st.header("💰 Equity Curves")

    if equity_history:
        fig = go.Figure()

        for agent_name, history in equity_history.items():
            if not history:
                continue

            # Extract timestamps and equity values
            timestamps = [pd.to_datetime(point["timestamp"], unit="s") for point in history]
            equities = [point["equity"] for point in history]

            fig.add_trace(
                go.Scatter(
                    x=timestamps,
                    y=equities,
                    mode="lines+markers",
                    name=agent_name,
                    hovertemplate="<b>%{fullData.name}</b><br>"
                    + "Time: %{x}<br>"
                    + "Equity: $%{y:,.2f}<br>"
                    + "<extra></extra>",
                )
            )

        fig.update_layout(
            xaxis_title="Time",
            yaxis_title="Equity ($)",
            hovermode="x unified",
            height=400,
            showlegend=True,
        )

        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No equity history data yet. System needs to run for a while to generate curves.")

    # Trade history
    st.header("📋 Recent Trades")

    if trades:
        df_trades = pd.DataFrame(trades[-20:])  # Last 20 trades

        # Format columns
        if "price" in df_trades.columns:
            df_trades["price"] = df_trades["price"].apply(lambda x: f"${x:,.2f}")
        if "notional" in df_trades.columns:
            df_trades["notional"] = df_trades["notional"].apply(lambda x: f"${x:,.2f}")
        if "tp" in df_trades.columns:
            df_trades["tp"] = df_trades["tp"].apply(lambda x: f"${x:,.2f}")
        if "sl" in df_trades.columns:
            df_trades["sl"] = df_trades["sl"].apply(lambda x: f"${x:,.2f}")

        st.dataframe(df_trades, use_container_width=True)
    else:
        st.info("No trades yet")

    # Current positions
    st.header("📊 Current Positions")

    if positions:
        # Show last few position updates
        st.text_area(
            "Recent Position Updates",
            "\n".join([f"[{p['agent']}] {p['info']}" for p in positions[-10:]]),
            height=200,
        )
    else:
        st.info("No position updates")

    # Agent controls
    st.header("🛠️ Agent Controls")
    if agents_status:
        for agent_name, info in agents_status.items():
            with st.container(border=True):
                c1, c2, c3, c4, c5 = st.columns([2, 3, 3, 2, 3])
                with c1:
                    st.markdown(f"**{agent_name}**")
                with c2:
                    st.caption(f"Wallet: {info.get('wallet_address', '-')}")
                with c3:
                    st.caption(f"Account: {info.get('account_address', '-')}")
                with c4:
                    st.caption(f"Enabled: {info.get('enabled', True)}")
                with c5:
                    is_paused = info.get("paused", False)
                    st.caption(f"Paused: {is_paused}")

                colA, colB = st.columns(2)
                with colA:
                    if st.button(f"⏸️ 暂停 {agent_name}", key=f"pause_{agent_name}"):
                        paused_agents.add(agent_name)
                        save_control({"paused_agents": sorted(paused_agents)}, log_dir)
                        st.success(f"已请求暂停 {agent_name}")
                with colB:
                    if st.button(f"▶️ 恢复 {agent_name}", key=f"resume_{agent_name}"):
                        paused_agents.discard(agent_name)
                        save_control({"paused_agents": sorted(paused_agents)}, log_dir)
                        st.success(f"已请求恢复 {agent_name}")
    else:
        st.info("等待 agents 状态文件 (agents.json)。请确认调度器已启动。")

    # Agents status table (sortable)
    st.header("🧭 Agents Status Table")

    rows = []

    # Build quick lookups
    last_trade_ts = {}
    if trades:
        for t in trades:
            ag = t.get("agent")
            ts = t.get("ts") or t.get("timestamp")
            if ts is not None:
                last_trade_ts[ag] = max(last_trade_ts.get(ag, 0), float(ts))

    for agent_name, agent_metrics in metrics.items():
        st_eq = agent_metrics.get("start_equity", 0.0)
        cur_eq = agent_metrics.get("current_equity", 0.0)
        pnl_abs = float(cur_eq) - float(st_eq)
        total_ret = agent_metrics.get("total_return_pct", 0.0)
        max_dd = agent_metrics.get("max_drawdown_pct", 0.0)
        total_trades = agent_metrics.get("total_trades", 0)
        win_rate = agent_metrics.get("win_rate_pct", 0.0)
        fees = agent_metrics.get("total_fees", 0.0)

        ainfo = agents_status.get(agent_name, {}) if agents_status else {}
        wallet_addr = ainfo.get("wallet_address", "-")
        account_addr = ainfo.get("account_address", "-")
        enabled = ainfo.get("enabled", True)
        paused = ainfo.get("paused", False)

        ts_val = last_trade_ts.get(agent_name)
        last_trade = pd.to_datetime(ts_val, unit="s") if ts_val else pd.NaT

        rows.append(
            {
                "Agent": agent_name,
                "Wallet": wallet_addr,
                "Account": account_addr,
                "Enabled": enabled,
                "Paused": paused,
                "Last Trade": last_trade,
                "Equity": cur_eq,
                "PnL": pnl_abs,
                "Return %": total_ret,
                "Max DD %": max_dd,
                "Total Trades": total_trades,
                "Win Rate %": win_rate,
                "Fees": fees,
            }
        )

    if rows:
        df = pd.DataFrame(rows)

        # Nice formatting for numeric columns
        def fmt_pct(x):
            try:
                return f"{float(x):.2f}%"
            except Exception:
                return x

        def fmt_usd(x):
            try:
                return f"${float(x):,.2f}"
            except Exception:
                return x

        show = df.copy()
        if not df["Last Trade"].isna().all():
            show["Last Trade"] = df["Last Trade"].dt.strftime("%Y-%m-%d %H:%M:%S")
        show["Equity"] = df["Equity"].map(fmt_usd)
        if "PnL" in df.columns:
            show["PnL"] = df["PnL"].map(fmt_usd)
        show["Return %"] = df["Return %"].map(fmt_pct)
        show["Max DD %"] = df["Max DD %"].map(fmt_pct)
        show["Win Rate %"] = df["Win Rate %"].map(fmt_pct)
        show["Fees"] = df["Fees"].map(fmt_usd)

        st.dataframe(show, use_container_width=True)
    else:
        st.info("暂无代理状态数据。")

    # Auto refresh
    if auto_refresh:
        time.sleep(refresh_interval)
        st.rerun()


if __name__ == "__main__":
    main()
