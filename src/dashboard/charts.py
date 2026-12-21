# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Self-contained, responsive performance cards and Plotly comparison chart."""

from __future__ import annotations

from base64 import b64encode
from datetime import datetime, timezone
from html import escape

import plotly.graph_objects as go

from src.catalog import LABELS, LEGACY_NAMES
from src.dashboard.data import number

COLORS = {"deepseek": "#5AE6C1", "openai": "#91AAFF", "claude": "#FFB47F", "gemini": "#D394FD"}


def _image(svg):
    encoded = b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<img alt="" src="data:image/svg+xml;base64,{encoded}">'


ICON = _image("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 36">
<path d="M1 33 18 3h7L8 33Z" fill="#5ae6c1"/>
<path d="m14 33 8-14h7L21 33Z" fill="#7a9dff"/>
<path d="M23 12 27 5l12 28h-8Z" fill="#5ae6c1"/>
</svg>""")
MARK = f"""<div class="arena-brand">{ICON}<div class="arena-brand-name">Alpha<span>Arena</span></div>
<span class="arena-badge">v0.2</span></div>"""


def utc(seconds):
    return datetime.fromtimestamp(seconds, tz=timezone.utc)


def model_title(snapshot, name):
    info = snapshot.status.get(name, {})
    selected = info.get("last_model") or info.get("model") or name
    return str(LABELS.get(str(selected), selected))


def color(name, i):
    return COLORS.get(LEGACY_NAMES.get(name, name), list(COLORS.values())[i % len(COLORS)])


def ranked(snapshot):
    return sorted(
        snapshot.metrics, key=lambda k: -number(snapshot.metrics[k].get("total_return_pct"))
    )


def spark(points, accent):
    if len(points) < 2:
        return ""
    values = [v for _, v in points[-48:]]
    lo, hi = min(values), max(values)
    coords = " ".join(
        f"{2 + 110 * i / (len(values) - 1):.1f},{26 - 22 * (value - lo) / (hi - lo or 1):.1f}"
        for i, value in enumerate(values)
    )
    return _image(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 114 30" preserveAspectRatio="none">'
        f'<polygon points="2,30 {coords} 112,30" fill="{accent}" opacity=".07"/>'
        f'<polyline points="{coords}" fill="none" stroke="{accent}" stroke-linejoin="round" '
        'stroke-linecap="round" stroke-width="1.8"/></svg>'
    )


def cards(snapshot, t):
    rows = []
    for i, name in enumerate(ranked(snapshot)):
        m = snapshot.metrics[name]
        status = snapshot.status.get(name, {})
        change = number(m.get("total_return_pct"))
        equity = number(m.get("current_equity"))
        accent = color(name, i)
        title = escape(model_title(snapshot, name))
        flags = []
        if status.get("paused"):
            flags.append(t("paused"))
        if status.get("last_model") and status.get("model") != status["last_model"]:
            flags.append(t("fallback"))
        flag = '<div class="arena-flag">' + " · ".join(flags) + "</div>" if flags else ""
        rows.append(f"""
        <article class="arena-card" style="--accent:{accent}">
          <div class="arena-card-name"><i class="arena-dot"></i>
          <span title="{title}">{title}</span><span class="arena-rank">#{i + 1:02d}</span></div>
          <div class="arena-value">${equity:,.2f}</div>
          <div class="arena-card-bottom"><span class="arena-return {"loss" if change < 0 else ""}">
          {change:+.2f}%</span>{spark(snapshot.history.get(name, []), accent)}</div>{flag}
        </article>""")
    return (
        f'<div class="arena-card-grid" style="--columns:{min(len(rows), 4)}">{"".join(rows)}</div>'
    )


def comparison(snapshot, t, metric, period):
    chart = go.Figure()
    last = max((seq[-1][0] for seq in snapshot.history.values() if seq), default=0)
    start = last - {"day": 86400, "week": 7 * 86400}.get(period, last)
    returns = metric == "ret"
    for i, name in enumerate(ranked(snapshot)):
        series = [(ts, val) for ts, val in snapshot.history.get(name, []) if ts >= start]
        initial = number(snapshot.metrics[name].get("start_equity"))
        if not series or (returns and initial <= 0):
            continue
        title = escape(model_title(snapshot, name))
        values = [100 * (v / initial - 1) if returns else v for _, v in series]
        # Bound points while keeping start, end and local high/low values for each bucket.
        indices = list(range(len(series)))
        if len(indices) > 1600:
            stride = (len(indices) + 749) // 750
            sampled = {0, len(indices) - 1}
            for offset in range(0, len(indices), stride):
                chunk = indices[offset : offset + stride]
                sampled.update(
                    (min(chunk, key=values.__getitem__), max(chunk, key=values.__getitem__))
                )
            indices = sorted(sampled)
        accent = color(name, i)
        chart.add_trace(
            go.Scatter(
                x=[utc(series[j][0]) for j in indices],
                y=[values[j] for j in indices],
                name=title,
                mode="lines" if len(series) > 1 else "markers",
                line={"color": accent, "width": 2.35},
                marker={"color": accent, "size": 7},
                hovertemplate=title
                + ("  %{y:+.2f}%" if returns else "  $%{y:,.2f}")
                + "<extra></extra>",
            )
        )
    chart.update_layout(
        height=332,
        margin=dict(l=0, r=8, b=4, t=4),
        template="none",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hovermode="x unified",
        hoverlabel=dict(bgcolor="#152132", bordercolor="#37465D", font_color="#f4f7fc"),
        font=dict(family="Arial, sans-serif", color="#a4b5ca", size=12),
        xaxis=dict(
            type="date",
            showgrid=False,
            zeroline=False,
            nticks=7,
            automargin=True,
            ticklabelstandoff=7,
            tickformat="%H:%M" if period == "day" else "%m/%d",
            hoverformat="%Y-%m-%d %H:%M UTC",
            fixedrange=True,
        ),
        yaxis=dict(
            gridcolor="#253142",
            zeroline=returns,
            zerolinecolor="#53667c",
            ticksuffix="%" if returns else "",
            tickprefix="" if returns else "$",
            tickformat=",.1f" if returns else ",.2f",
            fixedrange=True,
            automargin=True,
            nticks=10,
        ),
        legend=dict(
            orientation="h",
            y=-0.11,
            x=0,
            yanchor="top",
            xanchor="left",
            font=dict(color="#d5dfea", size=12),
            bgcolor="rgba(0,0,0,0)",
        ),
        showlegend=True,
        uirevision=f"{metric}-{period}",
    )
    return chart
