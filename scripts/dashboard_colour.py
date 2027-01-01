"""The one PM2.5 colour scale every map, calendar and heatmap on the page shares.

It runs smoothly through CPCB's category limits instead of jumping at them, so 88 and 92 look alike; the
limits themselves are marked on the scales. Values are 24-hour concentrations in ug/m3.
"""

from __future__ import annotations

RAMP = [
    (0, "#2f8f86"),
    (30, "#67b27a"),
    (60, "#d3d36a"),
    (90, "#f7c04a"),
    (120, "#f08a3c"),
    (185, "#dc4a3a"),
    (250, "#a92552"),
    (330, "#5b1a4f"),
]
LIMITS = [(0, "Good"), (30, "Satisfactory"), (60, "Moderate"), (90, "Poor"), (120, "Very poor"), (250, "Severe")]
DARK_FROM = 185  # from here up, white text reads better on the cell than dark text


def rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def mix(a: str, b: str, t: float) -> str:
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(rgb(a), rgb(b)))


def ramp(pm: float) -> str:
    pm = min(max(pm, RAMP[0][0]), RAMP[-1][0])
    for (lo, a), (hi, b) in zip(RAMP, RAMP[1:]):
        if pm <= hi:
            return mix(a, b, (pm - lo) / (hi - lo))
    return RAMP[-1][1]


def ramp_css(top: float) -> str:
    """A left-to-right CSS gradient of the scale from 0 to `top`."""
    stops = [(v, c) for v, c in RAMP if v < top] + [(top, ramp(top))]
    return "linear-gradient(90deg," + ",".join(f"{c} {v / top * 100:.1f}%" for v, c in stops) + ")"


# one colour per category, taken from inside each category's range
CATEGORY_COLOURS = [ramp(v) for v in (15, 45, 75, 105, 185, 300)]


def scale_html(top: float = RAMP[-1][0]) -> str:
    """The key: the whole scale with CPCB's limits marked under it."""
    marks = "".join(f'<span style="left:{v / top * 100:.1f}%"><b>{v}</b>{name}</span>' for v, name in LIMITS)
    return (
        f'<div class="scale"><i style="background:{ramp_css(top)}"></i>{marks}'
        "<small>24-hour PM2.5, &micro;g/m&sup3;. India&rsquo;s limit is 60.</small></div>"
    )
