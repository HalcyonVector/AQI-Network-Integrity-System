"""
The dashboard's look: a header of landmarks from six cities across India, each fading into haze computed from that
city's own 24-hour PM2.5 in the newest CPCB snapshot, and the haze colour the page below starts from.

A landmark fades into its horizon colour by 1 - exp(-k * PM2.5 * distance), the same form as light extinction
through haze, with k chosen by eye. It is not a visibility estimate, and the page says so. No JavaScript and no
external files.
"""

from __future__ import annotations

import html
import math
import random

import dashboard_national as dn
import pandas as pd
from dashboard_colour import mix, ramp_css
from dashboard_live import LIMIT_24H

CATEGORY = ["Good", "Satisfactory", "Moderate", "Poor", "Very poor", "Severe"]  # CPCB, same breaks as dn.BANDS
MIN_SNAPSHOT_STATIONS = 100  # a thinner pull is treated as a partial fetch and not used as the headline
# PM2.5 -> (top of sky, middle, horizon)
SKY = [
    (0, "#12304a", "#2f6685", "#9cc7d1"),
    (60, "#152b3d", "#44636f", "#c3bf9c"),
    (120, "#1b2630", "#66594b", "#d0a268"),
    (250, "#211d1d", "#694632", "#b9763f"),
    (400, "#1c1514", "#533126", "#8d5236"),
]


def sky_colours(pm: float) -> tuple[str, str, str]:
    pm = min(max(pm, SKY[0][0]), SKY[-1][0])
    for lo, hi in zip(SKY, SKY[1:]):
        if pm <= hi[0]:
            t = (pm - lo[0]) / (hi[0] - lo[0])
            return tuple(mix(a, b, t) for a, b in zip(lo[1:], hi[1:]))  # type: ignore[return-value]
    return SKY[-1][1:]


def ground_haze(pm: float | None) -> str:
    """Where the sky meets the page: the horizon colour, lightened so dark text reads on it at any level."""
    return mix(sky_colours(60.0 if pm is None else pm)[2], "#f3e6cb", 0.56)


def haze(pm: float, distance: float) -> float:
    """Share of the horizon colour a row of buildings takes on: 0 is clear, 1 has vanished."""
    return 1 - math.exp(-0.0042 * max(pm, 0) * distance)


def category(pm: float) -> tuple[int, str, str]:
    colour, _ = dn.band(pm)
    i = [c for _, c, _ in dn.BANDS].index(colour)
    return i, CATEGORY[i], colour


# (city as named in city_latest.csv, landmark, shape drawn in a 200 x 240 cell standing on y=240), west to east
CITIES = [
    (
        "Mumbai",
        "Gateway of India",
        "M28 240V132H34V120H46V132H60V112H64V98H76V112H124V98H136V112H140V132H154V120H166V132H172V240H150V186A11 11 0 0 0 128 186V240H124V176A24 24 0 0 0 76 176V240H72V186A11 11 0 0 0 50 186V240Z"
        "M76 108Q80 84 100 82Q120 84 124 108ZM98 70H102V84H98Z",
    ),
    (
        "Delhi",
        "Qutub Minar",
        "M78 240L85 158H82V152H87L91 104H88V99H92L95 62H92V58H96L98 34H97V31H99Q100 22 101 31H103V34H102L104 58H108V62H105L108 99H112V104H109L113 152H118V158H115L122 240Z"
        "M128 240V214H134Q134 194 150 190V184H153V190Q169 194 169 214H176V240H160V226Q151 212 143 226V240ZM28 240V206H34V214H40V206H46V214H52V206H58V214H64V206H70V240Z",
    ),
    (
        "Bengaluru",
        "Vidhana Soudha",
        "M8 240V190H16V180H30V190H68V170H74V160H80Q80 130 98 126V112H102V126Q120 130 120 160H126V170H132V190H170V180H184V190H192V240H184V202H176V240H168V202H160V240H152V202H144V240H136V202H128V240H121V184H114V240H107V184H93V240H86V184H79V240H72V202H64V240H56V202H48V240H40V202H32V240H24V202H16V240Z"
        "M15 180Q16 168 23 166Q30 168 31 180ZM169 180Q170 168 177 166Q184 168 185 180Z",
    ),
    (
        "Hyderabad",
        "Charminar",
        "M34 240V112H30V106H34V78H31V73H35Q35 58 42 52Q49 58 49 73H53V78H50V106H54V112H60V104H66V112H72V104H78V112H84V104H90V112H96V104H104V112H110V104H116V112H122V104H128V112H134V104H140V112H146V106H150V78H147V73H151Q151 58 158 52Q165 58 165 73H169V78H166V106H170V112H166V240H134V192Q132 164 100 150Q68 164 66 192V240Z"
        "M66 100V84H63V80H67Q67 70 72 66Q77 70 77 80H81V84H78V100ZM122 100V84H119V80H123Q123 70 128 66Q133 70 133 80H137V84H134V100Z",
    ),
    (
        "Chennai",
        "temple gopuram",
        "M36 240V206H42V200H47V182H52V176H56V158H61V152H65V134H70V128H74V110H78V104H82V90H78Q80 76 84 74V66H88V74H92V64H96V74H98V62H102V74H104V64H108V74H112V66H116V74Q120 76 122 90H118V104H122V110H126V128H130V134H135V152H139V158H144V176H148V182H153V200H158V206H164V240H114V212H86V240Z"
        "M92 196H108V184H92ZM93 170H107V160H93ZM94 146H106V138H94ZM95 122H105V116H95Z",
    ),
    ("Kolkata", "Howrah Bridge", ""),
]
# the bridge is a truss, so it is drawn in strokes instead of a filled shape
HOWRAH = (
    '<path d="M0 212H200M0 204H200" stroke-width="3"/><path d="M0 196L46 110L70 160Q100 178 130 160L154 110L200 196M46 110V240M154 110V240M40 240V122M160 240V122" stroke-width="5"/>'
    '<path d="M12 204V176L24 204V153L36 204V130M58 204V136L70 204V160L85 204V170L100 204V172L115 204V170L130 204V160L142 204V136M164 204V130L176 204V153L188 204V176" stroke-width="2"/>'
)


def _cluster(seed: int) -> str:
    """Plain buildings behind a landmark, lower towards the cell edges (seeded, so every build draws the same ones)."""
    rng, x, d = random.Random(seed), -2, "M-2 240"
    while x < 202:
        w = rng.randint(11, 24)
        h = 18 + (1 - abs(x + w / 2 - 100) / 110) * rng.randint(20, 78)
        x = min(x + w, 202)
        d += f"V{240 - h:.0f}H{x}"
    return d + "V240Z"


def city_levels(cities: pd.DataFrame | None) -> list[tuple[str, str, str, float | None]]:
    """(city, landmark, shape, latest level or None) for the six header cities."""
    vals = (
        {}
        if cities is None or not {"city", "pm25"} <= set(cities.columns)
        else dict(zip(cities["city"], cities["pm25"]))
    )
    return [(c, l, d, float(vals[c]) if c in vals and pd.notna(vals[c]) else None) for c, l, d in CITIES]


def panorama_html(cities: pd.DataFrame | None, fallback: float | None) -> tuple[str, str]:
    """The sky and the row of landmarks. The glow on the horizon and each silhouette follow that city's own reading."""
    ink, cells, stops = "#141e25", [], []
    base = 60.0 if fallback is None else fallback
    levels = city_levels(cities)
    for i, (city, landmark, shape, pm) in enumerate(levels):
        hor = sky_colours(base if pm is None else pm)[2]
        stops.append(f"{hor} {(i + 0.5) / len(levels) * 100:.1f}%")
        far, near = (mix(ink, hor, haze(0 if pm is None else pm, d)) for d in (3.6, 1.5))
        body = (
            f'<g fill="none" stroke="{near}" stroke-linejoin="round">{HOWRAH}</g>'
            if not shape
            else f'<path d="{shape}" fill="{near}" fill-rule="evenodd"/>'
        )
        val = "no data" if pm is None else f"{pm:.0f}"
        dot = "" if pm is None else f'<i style="background:{dn.band(pm)[0]}"></i>'
        desc = f"{landmark}, {city}: " + (
            "no current reading" if pm is None else f"PM2.5 {pm:.0f} ug/m3, {category(pm)[1]}"
        )
        cells.append(
            f'<div class="pc" title="{html.escape(desc)}"><svg viewBox="0 0 200 240" role="img" aria-label="{html.escape(desc)}">'
            f'<path d="{_cluster(i + 3)}" fill="{far}"/>{body}</svg><p>{city}<b>{dot}{val}</b></p></div>'
        )
    top, mid, _ = sky_colours(base)
    return (
        f'<div class="sky-bg" style="background:linear-gradient(180deg,{top},{mid} 78%)"></div>'
        f'<div class="glow" style="background:linear-gradient(90deg,{",".join(stops)})"></div>',
        f'<div class="pano"><div class="wrap">{"".join(cells)}</div></div>',
    )


def reading_html(pm: float | None, day: str) -> str:
    """The large national reading and where it falls on the shared PM2.5 scale."""
    if pm is None:
        return '<div class="reading"><p class="r-cat">The national PM2.5 level is not available</p></div>'
    _, name, colour = category(pm)
    top = 300
    ticks = "".join(f'<span style="left:{v / top * 100:.1f}%">{v}</span>' for v in (0, 60, 120, 250))
    ratio = pm / LIMIT_24H
    versus = (
        f"{ratio:.1f} times India&rsquo;s 24-hour limit of {LIMIT_24H}"
        if ratio >= 1.05
        else (
            f"under India&rsquo;s 24-hour limit of {LIMIT_24H}"
            if ratio < 0.95
            else f"about India&rsquo;s 24-hour limit of {LIMIT_24H}"
        )
    )
    return f"""<div class="reading" style="--c:{colour}"><p class="r-top">PM2.5 at India&rsquo;s median station, {html.escape(day)}</p>
<p class="r-num">{pm:.0f}<small>&micro;g/m&sup3;</small></p><p class="r-cat"><b>{name}</b>, {versus}</p>
<div class="r-scale" aria-hidden="true"><i style="background:{ramp_css(top)}"></i><em style="left:{min(pm / top, 1) * 100:.1f}%"></em><div class="r-ticks">{ticks}</div></div></div>"""


def snapshot_levels(snap: pd.DataFrame | None) -> tuple[float, pd.Timestamp, pd.DataFrame] | None:
    """(national median, time of the reading, city means) from the newest CPCB snapshot, or None if it is unusable.

    The feed's PM2.5 is a trailing 24-hour mean, so it can be held against the 24-hour limit. Stations whose last
    update is over 6 hours behind the newest are dropped, and a city needs at least 2 stations.
    """
    if snap is None or not {"city", "last_update", "pm25_ugm3"} <= set(snap.columns):
        return None
    d = snap.assign(at=pd.to_datetime(snap["last_update"], format="%d-%m-%Y %H:%M:%S", errors="coerce")).dropna(
        subset=["at", "pm25_ugm3"]
    )
    d = d[d["at"] >= d["at"].max() - pd.Timedelta(hours=6)]
    if len(d) < MIN_SNAPSHOT_STATIONS:
        return None
    g = d.groupby("city")["pm25_ugm3"].agg(["mean", "size"])
    cities = g.loc[g["size"] >= 2, "mean"].rename("pm25").reset_index()
    return float(d["pm25_ugm3"].median()), d["at"].max(), cities


def header_html(
    logo: str,
    stamp: str,
    national: pd.DataFrame | None,
    cities: pd.DataFrame | None,
    snap: pd.DataFrame | None = None,
) -> tuple[str, str]:
    """(the skyline header, the colour its haze settles into, which the page below starts from)."""
    pm, day, source = None, "", "City daily means in &micro;g/m&sup3; for the latest full day."
    full_day = None
    if national is not None and "median_pm25" in national and national["median_pm25"].notna().any():
        last = national.dropna(subset=["median_pm25"]).sort_values("date").iloc[-1]
        full_day = pd.Timestamp(last["date"])
        pm, day = float(last["median_pm25"]), f"{full_day:%d %b %Y}"
    now = snapshot_levels(snap)
    if now is not None and (full_day is None or now[1] >= full_day + pd.Timedelta(days=1)):
        pm, cities = now[0], now[2]
        day = f"24 hours to {now[1]:%d %b %Y, %H:%M}"
        source = "City averages in &micro;g/m&sup3; from the same CPCB snapshot."
    back, pano = panorama_html(cities, pm)
    page = f"""<header class="sky">{back}
<div class="wrap sky-in"><div class="brand">{logo}<b class="brand-n">AQI NIS</b></div>
<div class="sky-cols"><div><h1>India air&#8209;quality network integrity</h1>
<p class="sub">Can India&rsquo;s monitoring stations be trusted? Each station&rsquo;s PM2.5 is checked against its neighbours and the satellite record, with Delhi NCR in depth.</p></div>
{reading_html(pm, day)}</div></div>{pano}</header>
<p class="wrap cap">{source} Each landmark fades by its own city&rsquo;s reading; this is an illustration, not a visibility estimate. {stamp}</p>"""
    return page, ground_haze(pm)
