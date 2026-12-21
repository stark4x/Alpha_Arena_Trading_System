# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Run with python -m streamlit run src/dashboard/app.py from the repository root."""

import os
import sys
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import __author__, __license__
from src.dashboard.charts import MARK, cards, comparison, model_title, ranked, utc
from src.dashboard.data import demo_snapshot, number, read_snapshot, set_pause
from src.dashboard.i18n import translator

ROOT = "https://github.com/stark4x/Alpha_Arena_Trading_System"


def choose(label, options, labels, key, default):
    return st.segmented_control(
        label,
        options,
        key=key,
        default=default,
        required=True,
        format_func=labels,
        label_visibility="collapsed",
    )


def header(root):
    language = st.session_state.get("arena_lang") or st.query_params.get("lang", "zh")
    language = language if language in ("zh", "en") else "zh"
    t = translator(language)
    mode = st.query_params.get("mode")
    if mode not in ("demo", "local"):
        mode = "local" if (root / "metrics.json").is_file() else "demo"
    with st.container(key="arena_top"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.html(MARK, width="stretch")
            with st.container(width="content"):
                mode = choose(t("source"), ["demo", "local"], t, "arena_mode", mode)
            with st.container(width="content"):
                language = choose(
                    t("language"),
                    ["zh", "en"],
                    {"zh": "中文", "en": "English"}.__getitem__,
                    "arena_lang",
                    language,
                )
            with st.popover(t("settings"), icon=":material/tune:"):
                refresh = st.toggle(t("auto"), value=True, key="auto_refresh")
                seconds = st.slider(t("interval"), 5, 60, 10, key="interval", disabled=not refresh)
                st.caption(t("dir"))
    if st.query_params.get("lang") != language or st.query_params.get("mode") != mode:
        st.query_params.update(lang=language, mode=mode)
    return language, mode == "demo", seconds if refresh and mode == "local" else None


def heading(view, t, demo):
    networks = {info.get("network") for info in view.status.values() if info.get("network")}
    network = next(iter(networks)) if len(networks) == 1 else "unknown"
    if network not in ("mainnet", "testnet"):
        network = "unknown"
    kind = "demo" if demo else network
    note = t("demo_note") if demo else f"{t('live_note')} · {t(network)}"
    last = max((series[-1][0] for series in view.history.values() if series), default=0)
    stamp = f"{t('asof')}  {utc(last):%Y-%m-%d %H:%M} UTC" if last else ""
    st.html(f"""<div class="arena-heading"><h1>{t("title")}</h1>
      <div class="arena-heading-meta">
        <span class="arena-mode {kind}"><i class="arena-dot"></i>{note}</span>
        <span>{stamp}</span>
      </div></div>""")


def masked(value):
    if not isinstance(value, str) or len(value) < 12:
        return "—"
    return value[:6] + "…" + value[-4:]


def timestamp(value):
    seconds = number(value)
    return utc(seconds).strftime("%Y-%m-%d %H:%M") if 0 < seconds < 253402300800 else "—"


def standings(view, t):
    rows = []
    for key in ranked(view):
        data, status = view.metrics[key], view.status.get(key, {})
        current = number(data.get("current_equity"))
        state = (
            "paused"
            if status.get("paused")
            else ("active" if status.get("enabled") else "disabled")
        )
        last_ts = max((number(r.get("ts")) for r in view.trades if r["agent"] == key), default=0)
        rows.append(
            {
                t("model"): model_title(view, key),
                t("ret"): number(data.get("total_return_pct")),
                t("equity"): current,
                t("pnl"): current - number(data.get("start_equity")),
                t("dd"): number(data.get("max_drawdown_pct")),
                t("count"): int(number(data.get("total_trades"))),
                t("win"): number(data.get("win_rate_pct")) if data.get("total_trades") else None,
                t("fees"): number(data.get("total_fees")),
                t("status"): t(state) if status else "—",
                t("last_trade") + " · UTC": timestamp(last_ts),
                t("agent"): key,
            }
        )
    if not rows:
        st.info(t("empty"))
        return
    formats = {t(k): st.column_config.NumberColumn(format="%.2f%%") for k in ("ret", "dd", "win")}
    formats.update(
        {t(k): st.column_config.NumberColumn(format="$%.2f") for k in ("equity", "pnl", "fees")}
    )
    st.dataframe(pd.DataFrame(rows), column_config=formats, hide_index=True, width="stretch")
    st.caption(t("no_trades_note"))


def activity(view, events, t, positions=False):
    if not events:
        st.info(t("no_positions" if positions else "no_trades"))
        return
    rows = []
    for event in events[:30]:
        key = event["agent"]
        row = {t("agent"): key}
        if event.get("ts"):
            row[t("time") + " · UTC"] = timestamp(event["ts"])
        else:
            row[t("raw_time")] = event.get("time", "—")
        for field in (
            "symbol",
            "action",
            "side",
            "size",
            "entry",
            "leverage",
            "notional",
            "tp",
            "sl",
        ):
            if field in event:
                value = event[field]
                row[t(field)] = t(str(value)) if field in ("action", "side") else value
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def controls(view, t, demo, root):
    if demo:
        st.info(t("readonly"))
    else:
        st.warning(t("control_note"))
    if not view.status:
        st.info(t("no_status"))
    for name, info in view.status.items():
        with st.container(border=True):
            details, button = st.columns([4, 1], vertical_alignment="center")
            requested = name in view.pending
            locked = info.get("pause_locked", False)
            with details:
                st.text(f"{name}   ·   {t('configured')}  {info.get('model') or '—'}")
                st.text(f"{t('last_model')}   {info.get('last_model') or '—'}")
                if not demo:
                    st.caption(
                        f"{t('wallet')} {masked(info.get('wallet_address'))}   ·   "
                        f"{t('account')} {masked(info.get('account_address'))}"
                    )
                if locked:
                    st.caption(t("locked"))
                elif requested != bool(info.get("paused")):
                    st.caption(t("pending"))
            with button:
                action = "resume" if requested else "pause"
                disabled = (
                    demo
                    or locked
                    or not info.get("enabled", True)
                    or "control.json" in view.warnings
                )
                if st.button(
                    t(action), key=f"control_{action}_{name}", disabled=disabled, width="stretch"
                ):
                    try:
                        if not demo and not disabled:
                            set_pause(root, name, not requested)
                            st.toast(t("sent"))
                            st.rerun()
                    except (OSError, ValueError):
                        st.error(t("control_error"))


def guide(t, language):
    st.subheader(t("guide_title"))
    st.write(t("guide_body"))
    st.write(t("guide_models"))
    st.info(t("guide_start"))
    st.code("python -m pytest -q", language="bash")
    st.caption(t("guide_privacy"))
    readme = "README.en.md" if language == "en" else "README.md"
    st.link_button(t("docs"), f"{ROOT}/blob/main/{readme}")


def dashboard(language, demo, root):
    t = translator(language)
    view = demo_snapshot() if demo else read_snapshot(root)
    heading(view, t, demo)
    if view.warnings:
        st.warning(t("failed") + " · " + ", ".join(view.warnings))
    if view.metrics:
        st.html(cards(view, t))
        with st.container(key="arena_plot"):
            with st.container(horizontal=True, vertical_alignment="center", gap="small"):
                st.html(
                    f'<div class="arena-plot-title">{t("chart")}<span class="unit">UTC</span></div>'
                )
                with st.container(width="content"):
                    metric = choose(t("metric"), ["ret", "equity"], t, "metric", "ret")
                with st.container(width="content"):
                    window = choose(t("window"), ["day", "week", "all"], t, "window", "week")
            figure = comparison(view, t, metric, window)
            if figure.data:
                st.plotly_chart(
                    figure,
                    theme=None,
                    width="stretch",
                    alt=t("chart"),
                    key="performance",
                    config={"displayModeBar": False, "scrollZoom": False, "responsive": True},
                )
                st.html('<div class="arena-note">' + escape(t("legend")) + "</div>")
            else:
                st.info(t("no_curve"))
    labels = ["ranking", "trades", "positions", "controls", "help"]
    tabs = st.tabs([t(k) for k in labels])
    with tabs[0]:
        standings(view, t)
    with tabs[1]:
        activity(view, view.trades, t)
    with tabs[2]:
        activity(view, view.positions, t, True)
    with tabs[3]:
        controls(view, t, demo, root)
    with tabs[4]:
        guide(t, language)


def main():
    st.set_page_config(page_title="Alpha Arena", page_icon="📈", layout="wide")
    st.html(Path(__file__).with_name("style.css"))
    root = Path(os.environ.get("ARENA_LOG_DIR") or "./logs")
    language, demo, refresh = header(root)
    st.fragment(run_every=refresh)(dashboard)(language, demo, root)
    license_label = "许可证" if language == "zh" else "License"
    st.caption(
        f"Alpha Arena · © 2026 [@{__author__}](https://github.com/{__author__}) · "
        f"[{__license__} {license_label}]({ROOT}/blob/main/LICENSE)"
    )


if __name__ == "__main__":
    main()
