# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Offline dashboard checks. Only write under pytest's temporary directories."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

from src.catalog import FABLE, OPUS
from src.dashboard.charts import cards, comparison
from src.dashboard.data import demo_snapshot, read_snapshot, set_pause
from src.dashboard.i18n import translator
from src.logging_utils import MetricsCollector
from src.model_manager import ModelManager
from src.scheduler import Scheduler


def app(monkeypatch, tmp_path):
    monkeypatch.setenv("ARENA_LOG_DIR", str(tmp_path))
    entry = Path(__file__).resolve().parents[1] / "src/dashboard/app.py"
    return AppTest.from_file(str(entry), default_timeout=15)


def test_demo_language_and_range(monkeypatch, tmp_path):
    page = app(monkeypatch, tmp_path).run()
    assert not page.exception and page.tabs[0].label == "排名"
    assert page.query_params["mode"] == "demo"
    assert all(b.disabled for b in page.button if b.key and b.key.startswith("control_"))
    page.segmented_control(key="arena_lang").set_value("en").run()
    assert [tab.label for tab in page.tabs] == [
        "Standings",
        "Trades",
        "Position events",
        "Agent controls",
        "Guide",
    ]
    page.segmented_control(key="window").set_value("day").run()
    page.segmented_control(key="metric").set_value("equity").run()
    assert not page.exception and page.query_params["lang"] == "en"
    assert page.segmented_control(key="window").value == "day"
    assert page.dataframe[0].value.shape[0] == 4
    assert not list(tmp_path.iterdir())


def test_demo_does_not_read_private_logs(monkeypatch, tmp_path):
    (tmp_path / "metrics.json").write_text("PRIVATE")
    page = app(monkeypatch, tmp_path)
    page.query_params.update({"mode": "demo", "lang": "en"})
    page.run()
    assert not page.warning and not page.exception
    assert page.tabs[0].label == "Standings"
    page.segmented_control(key="arena_mode").set_value("local").run()
    assert not page.exception and page.warning
    assert not page.dataframe
    assert page.query_params["mode"] == "local"


def test_example_curves_match_cards():
    state = demo_snapshot()
    t = translator("en")
    fig = comparison(state, t, "ret", "day")
    assert len(fig.data) == 4 and len(fig.data[0].x) == 25
    assert fig.data[0].y[-1] == pytest.approx(8.42)
    state.status["claude"]["last_model"] = OPUS
    html = cards(state, t)
    assert "Claude Opus 5.5" in html and "Fallback" in html
    state.status["claude"]["last_model"] = "<script>invalid()</script>"
    assert "<script>" not in cards(state, t)


def test_read_logs_and_hide_private_payload_fields(tmp_path):
    (tmp_path / "metrics.json").write_text('{"claude":{"start_equity":100}}')
    (tmp_path / "trades.log").write_text(
        "invalid line\n2026-01-01 00:00:00 - INFO - [claude_sonnet_4_5] "
        '{"symbol":"BTC","side":"LONG","size":2,"oid":"PRIVATE"}\n'
    )
    (tmp_path / "positions.log").write_text(
        "2026-01-01 00:00:01 - INFO - [claude] xyz:NVDA ws_update: "
        '{"event":{"size":2,"address":"PRIVATE"}}\n'
    )
    view = read_snapshot(tmp_path)
    assert view.trades[0]["agent"] == "claude"
    assert view.positions[0]["symbol"] == "xyz:NVDA"
    assert "PRIVATE" not in str(view.trades + view.positions)


def test_pause_controls_and_dashboard(monkeypatch, tmp_path):
    agent_info = {"enabled": True, "model": FABLE, "last_model": OPUS, "network": "testnet"}
    (tmp_path / "agents.json").write_text(json.dumps({"claude": agent_info}))
    (tmp_path / "metrics.json").write_text('{"claude":{"start_equity":100,"current_equity":110}}')
    control = tmp_path / "control.json"
    control.write_text('{"paused_agents":["deepseek"],"dashboard":1}')
    page = app(monkeypatch, tmp_path).run()
    assert not page.exception and page.query_params["mode"] == "local"
    page.button(key="control_pause_claude").click().run()
    assert not page.exception
    assert json.loads(control.read_text()) == {
        "paused_agents": ["claude", "deepseek"],
        "dashboard": 1,
    }
    page.button(key="control_resume_claude").click().run()
    assert json.loads(control.read_text())["paused_agents"] == ["deepseek"]
    agent_info["pause_locked"] = True
    (tmp_path / "agents.json").write_text(json.dumps({"claude": agent_info}))
    with pytest.raises(ValueError):
        set_pause(tmp_path, "claude", False)


def test_scheduler_preserves_env_and_fuse_pauses(tmp_path, monkeypatch):
    scheduler = Scheduler(
        {"logging": {"dir": str(tmp_path)}, "mode": "testnet"},
        [
            SimpleNamespace(name=name, model=FABLE, account_address=None)
            for name in ("claude", "gemini")
        ],
        None,
        ModelManager(),
        None,
        None,
        None,
    )
    control = tmp_path / "control.json"
    control.write_text('{"paused_agents":["claude_sonnet_4_5"]}')
    monkeypatch.setenv("PAUSED_AGENTS", "gemini_pro_2_5")
    scheduler._refresh_pauses()
    assert scheduler.paused_agents == {"gemini", "claude"}
    scheduler._write_agents_status()
    info = json.loads((tmp_path / "agents.json").read_text())
    assert info["gemini"]["pause_locked"] and not info["claude"]["pause_locked"]
    monkeypatch.delenv("PAUSED_AGENTS")
    scheduler._refresh_pauses()
    assert scheduler.paused_agents == {"claude"}
    scheduler._fused_agents.add("gemini")
    control.write_text('{"paused_agents":[]}')
    scheduler._refresh_pauses()
    assert scheduler.paused_agents == {"gemini"}
    scheduler._global_fused = True
    scheduler._refresh_pauses()
    assert scheduler.paused_agents == {"claude", "gemini"}


def test_peak_and_max_drawdown_survive_recovery(tmp_path):
    metrics = MetricsCollector(tmp_path)
    metrics.init_agent("deepseek", 100)
    for value in (120, 90, 135):
        metrics.update_equity("deepseek", value)
    result = metrics.get_metrics("deepseek")
    assert result["peak_equity"] == 135 and result["max_drawdown_pct"] == 25.0
