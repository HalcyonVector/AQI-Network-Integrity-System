"""The line and bar chart, drawn as inline SVG."""

from __future__ import annotations

import html

# ---------------------------------------------------------------- charts (inline SVG)


def _scale(v, lo, hi, a, b):
    return a if hi == lo else a + (v - lo) / (hi - lo) * (b - a)


def line_bar_svg(
    dates: list[str],
    line: list[float | None],
    bars: list[float | None] | None,
    line_label: str,
    bar_label: str,
    width: int = 760,
    height: int = 280,
    rain: list[float | None] | None = None,
    threshold: float | None = None,
    tick_fmt=lambda s: s[5:],
) -> str:
    """Line (left axis) over bars (right axis), as an SVG string. None values leave gaps.

    Optional: `rain` draws cyan bars hanging from the top (own scale, at most a third of the height);
    `threshold` draws a dashed reference line on the left axis (e.g. the PM2.5 standard)."""
    ml, mr, mt, mb = 52, 52, 30, 44
    pw, ph = width - ml - mr, height - mt - mb
    n = len(dates)
    if n == 0:
        return '<p class="muted">No data to chart.</p>'
    has_bars = bars is not None and any(b is not None for b in bars)
    bars = bars if bars is not None else [None] * n
    lvals = [v for v in line if v is not None]
    bvals = [v for v in bars if v is not None]
    lmax = max(lvals + ([threshold] if threshold else [])) * 1.12 if lvals else 1
    bmax = max(bvals) * 1.12 if bvals else 1
    step = pw / n
    x = lambda i: ml + step * (i + 0.5)  # noqa: E731
    base = mt + ph
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(line_label)} and {html.escape(bar_label)}" class="chart">',
        "<defs>"
        '<linearGradient id="gLine" x1="0" x2="1" y1="0" y2="0"><stop offset="0" stop-color="#f59e0b"/><stop offset="0.55" stop-color="#f43f5e"/><stop offset="1" stop-color="#d946ef"/></linearGradient>'
        '<linearGradient id="gArea" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#f43f5e" stop-opacity="0.34"/><stop offset="1" stop-color="#f43f5e" stop-opacity="0"/></linearGradient>'
        '<linearGradient id="gBar" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#a78bfa" stop-opacity="0.95"/><stop offset="1" stop-color="#6366f1" stop-opacity="0.55"/></linearGradient>'
        '<linearGradient id="gRain" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#22d3ee" stop-opacity="0.95"/><stop offset="1" stop-color="#38bdf8" stop-opacity="0.35"/></linearGradient>'
        "</defs>",
    ]
    for frac in (0, 0.25, 0.5, 0.75, 1):  # grid + both axes' labels
        y = mt + ph * (1 - frac)
        parts.append(f'<line x1="{ml}" x2="{ml + pw}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>')
        parts.append(f'<text x="{ml - 8}" y="{y + 4:.1f}" class="tick" text-anchor="end">{lmax * frac:.0f}</text>')
        if has_bars:
            parts.append(f'<text x="{ml + pw + 8}" y="{y + 4:.1f}" class="tick tick-r">{bmax * frac:.0f}</text>')
    if threshold:
        ty = base - _scale(threshold, 0, lmax, 0, ph)
        parts.append(f'<line x1="{ml}" x2="{ml + pw}" y1="{ty:.1f}" y2="{ty:.1f}" class="std"/>')
        parts.append(f'<text x="{ml + 6}" y="{ty - 5:.1f}" class="std-label">{threshold:.0f} = India 24 h limit</text>')
    for i, v in enumerate(bars):
        if v is None:
            continue
        h = _scale(v, 0, bmax, 0, ph)
        parts.append(
            f'<rect x="{x(i) - step * 0.35:.1f}" y="{base - h:.1f}" width="{step * 0.7:.1f}" height="{h:.1f}" rx="3" class="bar"><title>{html.escape(dates[i])}: {v:.0f}</title></rect>'
        )
    if rain:
        rvals = [v for v in rain if v is not None and v > 0]
        rmax = max(rvals) if rvals else 1
        for i, v in enumerate(rain):
            if v is None or v <= 0:
                continue
            h = max(5.0, _scale(v, 0, rmax, 0, ph * 0.33))
            w = step * 0.44
            parts.append(
                f'<path d="M{x(i) - w / 2:.1f},{mt:.1f} h{w:.1f} v{h - 3:.1f} q0,3 -3,3 h-{max(w - 6, 0):.1f} q-3,0 -3,-3 z" class="rain"><title>{html.escape(dates[i])}: {v:.1f} mm rain</title></path>'
            )
    seg, path = [], []
    for i, v in enumerate(line):
        if v is None:
            if seg:
                path.append(seg)
                seg = []
            continue
        seg.append((x(i), base - _scale(v, 0, lmax, 0, ph), dates[i], v))
    if seg:
        path.append(seg)
    for s in path:
        if len(s) > 1:
            pts = " ".join(f"{px:.1f},{py:.1f}" for px, py, _, _ in s)
            parts.append(
                f'<path class="area" d="M{s[0][0]:.1f},{base:.1f} L{pts.replace(" ", " L")} L{s[-1][0]:.1f},{base:.1f} Z"/>'
            )
            parts.append(f'<polyline class="line" points="{pts}"/>')
        for px, py, d, v in s:
            parts.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" class="dot"><title>{html.escape(d)}: {v:.1f}</title></circle>'
            )
    every = max(1, n // 8)
    for i in range(0, n, every):
        parts.append(
            f'<text x="{x(i):.1f}" y="{base + 18}" class="tick" text-anchor="middle">{html.escape(tick_fmt(dates[i]))}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)
