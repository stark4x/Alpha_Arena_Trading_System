# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Local, read-only snapshots plus a deterministic offline example."""

from __future__ import annotations

import json
import math
import os
import random
import re
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path

from src.catalog import MODELS, agent_key

LOG_LINE = re.compile(r"^(.*?)\s*\[([^\]]+)\]\s+(.*)$")


@dataclass
class Snapshot:
    metrics: dict = field(default_factory=dict)
    history: dict = field(default_factory=dict)
    status: dict = field(default_factory=dict)
    trades: list = field(default_factory=list)
    positions: list = field(default_factory=list)
    pending: set = field(default_factory=set)
    warnings: list = field(default_factory=list)


def number(value, default=0.0):
    try:
        val = float(value)
        return val if math.isfinite(val) else default
    except (ValueError, TypeError, OverflowError):
        return default


def read_dict(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def pause_names(data: dict, agents) -> set[str]:
    values = data.get("paused_agents", [])
    if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
        raise ValueError("Invalid control file")
    return {agent_key(value, agents) for value in values}


def set_pause(root: Path, name: str, pause: bool) -> None:
    """Read the latest list, preserve unrelated fields, and replace it atomically."""
    status = read_dict(root / "agents.json")
    if name not in status or not isinstance(status[name], dict) or status[name].get("pause_locked"):
        raise ValueError("Unknown or locked agent")
    destination = root / "control.json"
    data = read_dict(destination)
    paused = pause_names(data, status)
    if pause:
        paused.add(name)
    else:
        paused.discard(name)
    data["paused_agents"] = sorted(paused)
    with tempfile.NamedTemporaryFile(dir=root, delete=False, mode="w", encoding="utf-8") as tmp:
        try:
            json.dump(data, tmp, ensure_ascii=False, indent=2)
            tmp.close()
            os.replace(tmp.name, destination)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def events(path: Path, agents, limit=100):
    """Whitelist columns. Raw exchange payloads and wallet IDs stay off the screen."""
    rows = deque(maxlen=limit)
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", errors="replace") as file:
        # Seek only within the tail of a large append-only log.
        if path.stat().st_size > 1_000_000:
            file.seek(path.stat().st_size - 1_000_000)
            file.readline()
        for line in file:
            match = LOG_LINE.match(line)
            if not match:
                continue
            header, name, body = match.groups()
            row = {"agent": agent_key(name, agents), "time": header[:19]}
            if path.name == "positions.log":
                head, sep, body = body.partition(": ")
                if not sep or " " not in head:
                    continue
                row["symbol"], row["action"] = head.rsplit(" ", 1)
            try:
                item = json.loads(body)
            except ValueError:
                continue
            if not isinstance(item, dict):
                continue
            if "event" in item and isinstance(item["event"], dict):
                item = item["event"]
            for k in (
                "symbol",
                "side",
                "size",
                "entry",
                "leverage",
                "notional",
                "tp",
                "sl",
                "ts",
                "action",
            ):
                if k in item and isinstance(item[k], (str, float, int)):
                    row[k] = item[k]
            if not row.get("symbol"):
                row["symbol"] = item.get("coin", "—")
            rows.append(row)
    return list(reversed(rows))


def read_snapshot(root: Path) -> Snapshot:
    snapshot = Snapshot()

    def read(filename):
        try:
            return read_dict(root / filename)
        except (OSError, ValueError):
            snapshot.warnings.append(filename)
            return {}

    for attr, filename in (("metrics", "metrics.json"), ("status", "agents.json")):
        setattr(snapshot, attr, {k: v for k, v in read(filename).items() if isinstance(v, dict)})
    agents = list(snapshot.metrics) or list(snapshot.status)
    for name, points in read("equity_history.json").items():
        if isinstance(points, list):
            snapshot.history[agent_key(name, agents)] = sorted(
                (number(p.get("timestamp")), number(p.get("equity")))
                for p in points
                if isinstance(p, dict)
                and 0 < number(p.get("timestamp")) < 253402300800
                and number(p.get("equity"), None) is not None
            )
    try:
        snapshot.pending = pause_names(read("control.json"), snapshot.status)
    except ValueError:
        snapshot.warnings.append("control.json")
    for attr in ("trades", "positions"):
        try:
            setattr(snapshot, attr, events(root / f"{attr}.log", agents))
        except OSError:
            snapshot.warnings.append(f"{attr}.log")
    return snapshot


def demo_snapshot() -> Snapshot:
    """Fixed synthetic curves. Never read the environment, open logs or make requests."""
    view = Snapshot()
    start = 1767225600  # 2026-01-01 UTC
    count = 7 * 24
    for i, (key, model) in enumerate(MODELS.items()):
        seed = random.Random(425 + i)
        steps = [0.0]
        for _ in range(count):
            steps.append(steps[-1] + seed.gauss(0.0, 0.30))
        target = (8.42, 5.71, 3.16, -1.83)[i]
        peak, dd, values = 10_000.0, 0.0, []
        for j, noise in enumerate(steps):
            pct = noise + (target - steps[-1]) * j / count
            value = round(10_000 + pct * 100, 2)
            peak = max(peak, value)
            dd = max(dd, 100 * (peak - value) / peak)
            values.append((start + 3600 * j, value))
        view.history[key] = values
        trades, wins = [(32, 19), (28, 16), (24, 13), (22, 9)][i]
        view.metrics[key] = {
            "start_equity": 10_000,
            "current_equity": value,
            "total_return_pct": target,
            "max_drawdown_pct": dd,
            "total_trades": trades,
            "win_rate_pct": 100 * wins / trades,
            "total_fees": [12.35, 11.72, 8.94, 10.16][i],
        }
        view.status[key] = {"model": model, "last_model": model, "enabled": True, "paused": False}
    for j in range(12):
        key = list(MODELS)[j % 4]
        symbol, entry, size = [("BTC", 91000, 0.02), ("ETH", 3200, 0.4), ("SOL", 165, 8)][j % 3]
        sign = -1 if j % 3 == 1 else 1
        view.trades.append(
            {
                "agent": key,
                "ts": start + 3600 * count - 1200 * (j + 1),
                "symbol": symbol,
                "side": "LONG" if sign == 1 else "SHORT",
                "entry": entry,
                "size": size,
                "leverage": 3,
                "notional": entry * size,
                "tp": entry * (1 + 0.05 * sign),
                "sl": entry * (1 - 0.02 * sign),
            }
        )
        if j % 2 == 0:
            view.positions.append({**view.trades[-1], "action": "open"})
    return view
