"""
The dashboard's look: a header of landmarks from six cities across India, each fading into haze computed from that
city's own 24-hour PM2.5 in the newest CPCB snapshot, a season strip that compares the national median with Delhi, and the style layer the
rest of the page inherits.

A landmark fades into its horizon colour by 1 - exp(-k * PM2.5 * distance), the same form as light extinction
through haze, with k chosen by eye. It is not a visibility estimate, and the page says so. No JavaScript and no
external files.
"""

from __future__ import annotations

import html
import math
import random

import pandas as pd

import dashboard_national as dn

LIMIT_24H = 60  # India's 24-hour PM2.5 standard, ug/m3
CATEGORY = ["Good", "Satisfactory", "Moderate", "Poor", "Very poor", "Severe"]  # CPCB, same breaks as dn.BANDS
GROUND = "#10151a"
MIN_SNAPSHOT_STATIONS = 100  # a thinner pull is treated as a partial fetch and not used as the headline
# PM2.5 -> (top of sky, middle, horizon)
SKY = [
    (0, "#12304a", "#2f6685", "#9cc7d1"),
    (60, "#152b3d", "#44636f", "#c3bf9c"),
    (120, "#1b2630", "#66594b", "#d0a268"),
    (250, "#211d1d", "#694632", "#b9763f"),
    (400, "#1c1514", "#533126", "#8d5236"),
]


def _rgb(c: str) -> tuple[int, int, int]:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def mix(a: str, b: str, t: float) -> str:
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b)))


def sky_colours(pm: float) -> tuple[str, str, str]:
    pm = min(max(pm, SKY[0][0]), SKY[-1][0])
    for lo, hi in zip(SKY, SKY[1:]):
        if pm <= hi[0]:
            t = (pm - lo[0]) / (hi[0] - lo[0])
            return tuple(mix(a, b, t) for a, b in zip(lo[1:], hi[1:]))  # type: ignore[return-value]
    return SKY[-1][1:]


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
    """The large national reading and where it falls on CPCB's six categories."""
    if pm is None:
        return '<div class="reading"><p class="r-cat">The national PM2.5 level is not available</p></div>'
    i, name, colour = category(pm)
    edges = [0] + [hi for hi, _, _ in dn.BANDS[:-1]] + [500]
    pos = (i + min((pm - edges[i]) / (edges[i + 1] - edges[i]), 1)) / len(CATEGORY) * 100
    segs = "".join(f'<i style="background:{c}"></i>' for _, c, _ in dn.BANDS)
    ticks = "".join(f"<span>{e}</span>" for e in edges[:-1])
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
<div class="r-scale" aria-hidden="true"><div class="r-segs">{segs}</div><em style="left:{pos:.1f}%"></em><div class="r-ticks">{ticks}</div></div></div>"""


def season_strip_html(delhi: pd.DataFrame | None, national: pd.DataFrame | None) -> str:
    """One cell per day for the national median and for Delhi, on the same colour scale; a missing day stays empty.

    Delhi is national/delhi_daily.csv, averaged like the city figures above it, so the two agree for the same day
    whenever the header falls back to the latest full day."""
    rows = []
    for label, df, col in (("India, median station", national, "median_pm25"), ("Delhi", delhi, "pm25")):
        if df is not None and col in df and df[col].notna().any():
            d = df.dropna(subset=[col])
            rows.append((label, dict(zip(pd.to_datetime(d["date"]), d[col].astype(float)))))
    if not rows:
        return ""
    days = pd.date_range(min(min(v) for _, v in rows), max(max(v) for _, v in rows))
    out = []
    for label, vals in rows:
        cells = "".join(
            f'<i style="background:{dn.band(vals[t])[0]}" title="{t:%d %b}: {vals[t]:.0f} ug/m3"></i>'
            if t in vals
            else f'<i class="gap" title="{t:%d %b}: no data"></i>'
            for t in days
        )
        over = sum(v > LIMIT_24H for v in vals.values())
        out.append(
            f'<div class="s-row"><div class="s-lab"><b>{label}</b><span>{over} of {len(vals)} days over {LIMIT_24H}</span></div>'
            f'<div class="s-cells" style="grid-template-columns:repeat({len(days)},1fr)">{cells}</div></div>'
        )
    months = "".join(
        f'<span style="left:{i / len(days) * 100:.1f}%">{t:%d %b}</span>'
        for i, t in enumerate(days)
        if i == 0 or (t.day == 1 and 5 < i < len(days) - 4)
    )
    key = "".join(f'<span><i style="background:{c}"></i>{n}</span>' for (_, c, _), n in zip(dn.BANDS, CATEGORY))
    return (
        f'<div class="season">{"".join(out)}<div class="s-row s-axis"><div></div><div class="s-months">{months}</div></div>'
        f'<div class="s-key">{key}<span><i class="gap"></i>No data</span></div></div>'
    )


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
    stats: list[tuple[str, str, str]],
    delhi: pd.DataFrame | None,
    national: pd.DataFrame | None,
    cities: pd.DataFrame | None,
    snap: pd.DataFrame | None = None,
) -> str:
    pm, day, source = None, "", "City daily means in &micro;g/m&sup3; for the latest full day."
    full_day, note = None, ""
    if national is not None and "median_pm25" in national and national["median_pm25"].notna().any():
        last = national.dropna(subset=["median_pm25"]).sort_values("date").iloc[-1]
        full_day = pd.Timestamp(last["date"])
        pm, day = float(last["median_pm25"]), f"{full_day:%d %b %Y}"
        note = f'<p class="s-note">Full days only, to {full_day:%d %b}: OpenAQ publishes them a few days late, so the strip ends before the reading at the top.</p>'
    now = snapshot_levels(snap)
    if now is not None and (full_day is None or now[1] >= full_day + pd.Timedelta(days=1)):
        pm, cities = now[0], now[2]
        day = f"24 hours to {now[1]:%d %b %Y, %H:%M}"
        source = "City averages in &micro;g/m&sup3; from the same CPCB snapshot."
    else:
        note = ""
    facts = "".join(
        f'<div class="fact"><b>{html.escape(v)}</b><span>{html.escape(label)}</span><small>{sub}</small></div>'
        for v, label, sub in stats
    )
    back, pano = panorama_html(cities, pm)
    return f"""<header class="sky">{back}
<div class="wrap sky-in"><div class="brand">{logo}<b class="brand-n">AQI NIS</b></div>
<div class="sky-cols"><div><h1>India air&#8209;quality network integrity</h1>
<p class="sub">Can India&rsquo;s monitoring stations be trusted? Each station&rsquo;s PM2.5 is checked against its neighbours and the satellite record, with Delhi NCR in depth.</p></div>
{reading_html(pm, day)}</div></div>{pano}</header>
<div class="wrap ground"><p class="cap">{source} Each landmark fades by its own city&rsquo;s reading; this is an illustration, not a visibility estimate.</p>
{season_strip_html(delhi, national)}{note}<div class="facts">{facts}</div><p class="stamp">{stamp}</p></div>"""


THEME_CSS = """
/* ---- haze theme: the skyline header, then the rest of the page in the same dusk palette (overrides the layers above) ---- */
:root{--bg1:#10151a;--bg2:#10151a;--bg3:#0c1014;--fg:#ece9e2;--muted:#a3a49f;--line:rgba(236,225,205,.11);--edge:rgba(236,225,205,.12);--grid:rgba(236,225,205,.08);
--sage:#d9c7a3;--ink:#10151a;--panel:#161c21;--panel-in:#1c2328;--glass:var(--panel);--glass-in:var(--panel-in);
--disp:"Bahnschrift","DIN Alternate","Avenir Next Condensed","Roboto Condensed","Arial Narrow",var(--sans)}
body{background:linear-gradient(180deg,var(--bg1),var(--bg3)) fixed}
main,.wrap{max-width:1160px;margin:0 auto;padding-left:24px;padding-right:24px}
main{padding-top:0}
.sky{position:relative;overflow:hidden;color:#fff}
.sky-bg,.glow{position:absolute;inset:0}
.glow{top:34%;-webkit-mask-image:linear-gradient(180deg,transparent,#000 82%);mask-image:linear-gradient(180deg,transparent,#000 82%);animation:haze 16s ease-in-out infinite alternate}
@keyframes haze{from{opacity:.82}to{opacity:1}}
.pano{position:relative;margin-top:8px}.pano .wrap{display:grid;grid-template-columns:repeat(6,minmax(0,1fr))}
.pc svg{display:block;width:100%;height:auto}
.pano:after{content:"";position:absolute;left:0;right:0;bottom:0;height:44px;background:var(--bg1);z-index:0}
.pc p{position:relative;z-index:1;margin:0;height:44px;display:flex;align-items:center;justify-content:center;gap:10px;font-size:14px;color:#d9d6cd}
.pc b{display:inline-flex;align-items:center;gap:6px;font:600 20px/1 var(--disp);color:#fff}.pc b i{width:9px;height:9px;border-radius:50%}
.cap{margin:0 0 20px;font-size:12.5px;color:var(--muted);text-align:center}
@media (prefers-reduced-motion:reduce){.glow{animation:none}html{scroll-behavior:auto}}
.sky-in{position:relative;z-index:1;padding-top:28px}
.brand{margin-bottom:38px}.brand-n{color:#fff;letter-spacing:.2em}
.sky-cols{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:56px;align-items:start}
.sky h1{margin:0;font:600 clamp(34px,5vw,58px)/1.04 var(--disp);letter-spacing:-.015em;text-wrap:balance;max-width:15ch}
.sky .sub{margin:16px 0 0;max-width:50ch;font-size:16px;line-height:1.55;color:rgba(255,255,255,.88)}
.reading p{margin:0}.r-top{font-size:14px;color:rgba(255,255,255,.88)}
.r-num{font:600 clamp(84px,11vw,136px)/.92 var(--disp);letter-spacing:-.03em;margin:4px 0 8px!important}
.r-num small{font:500 18px/1 var(--sans);letter-spacing:0;margin-left:10px;color:rgba(255,255,255,.85)}
.r-cat{font-size:15px}.r-cat b{font-weight:700}
.r-scale{position:relative;margin-top:16px;max-width:380px}
.r-segs{display:grid;grid-template-columns:repeat(6,1fr);gap:2px}.r-segs i{height:10px}.r-segs i:first-child{border-radius:5px 0 0 5px}.r-segs i:last-child{border-radius:0 5px 5px 0}
.r-scale em{position:absolute;top:-5px;width:4px;height:20px;margin-left:-2px;border-radius:2px;background:#fff;box-shadow:0 0 0 2px rgba(16,21,26,.75)}
.r-ticks{display:grid;grid-template-columns:repeat(6,1fr);font-size:12px;margin-top:5px;color:rgba(255,255,255,.88);font-variant-numeric:tabular-nums}
.ground{position:relative;padding-top:6px}
.s-row{display:grid;grid-template-columns:170px minmax(0,1fr);gap:18px;align-items:center;margin-top:8px}
.s-lab b{display:block;font-weight:600;font-size:14px;line-height:1.3}.s-lab span{font-size:12.5px;color:var(--muted)}
.s-cells{display:grid;gap:1px;height:34px}.s-cells i{display:block;border-radius:1.5px}.s-cells i:hover{outline:2px solid #fff;outline-offset:1px}
.gap{background:repeating-linear-gradient(135deg,rgba(236,225,205,.16) 0 2px,transparent 2px 5px)}
.s-axis{margin-top:4px}.s-months{position:relative;height:18px;font-size:12px;color:var(--muted)}.s-months span{position:absolute;white-space:nowrap}
.s-key{display:flex;flex-wrap:wrap;gap:4px 16px;margin:4px 0 0 188px;font-size:12.5px;color:var(--muted)}.s-key span{display:inline-flex;align-items:center;gap:6px}.s-key i{width:12px;height:12px;border-radius:2px}
.s-note{margin:8px 0 0 188px;font-size:12.5px;color:var(--muted)}
.facts{display:grid;grid-template-columns:repeat(3,1fr);margin-top:26px;border-top:1px solid var(--edge);border-bottom:1px solid var(--edge)}
.fact{padding:16px 18px 15px;border-left:1px solid var(--edge)}.fact:first-child{border-left:0;padding-left:0}
.fact b{display:block;font:600 34px/1.05 var(--disp);letter-spacing:-.01em}.fact span{display:block;font-size:14px;font-weight:600;margin-top:4px}.fact small{font-size:12.5px;color:var(--muted)}
.ground .stamp{margin:12px 0 0;font-size:12.5px;color:var(--muted)}
.banner{margin-top:18px;border-radius:8px}
.tabs{margin-top:22px}
.tabbar{border-radius:10px;background:rgba(22,28,33,.94);padding:5px}.tabbar label{border-radius:7px}
.card{border-radius:12px;background:var(--panel);box-shadow:none;backdrop-filter:none;-webkit-backdrop-filter:none;padding:30px 30px 24px}
.card h2{font:600 27px/1.15 var(--disp);letter-spacing:-.01em;text-transform:none;color:var(--fg);margin-bottom:16px}.card h2:before{content:none}
.sub-h{font:600 15px/1.35 var(--sans);letter-spacing:0;text-transform:none;color:var(--fg);margin:28px 0 10px}
.tbl th,.city-n,.foot h3{font-size:12.5px;letter-spacing:0;text-transform:none}.foot h3{font-size:14px;color:var(--fg)}
.tbl th,.tbl td{padding-left:7px;padding-right:7px}.split .tbl{font-size:12.5px}.split .tbl th{font-size:11.5px}
.tile .l{font-size:13px;letter-spacing:0;text-transform:none;color:var(--muted)}.tile .v{font-family:var(--disp)}.fact small{display:block;line-height:1.4;margin-top:2px}
.tile,.src,.mini,.meter,.count-i,.city,.run,.scard,details.how{border-radius:8px}
.city-v,.count-n,.stat-v,.mini-v{font-family:var(--disp)}.count-n{color:var(--fg)}
.note{border:0;border-left:2px solid var(--teal);border-radius:0;background:none;padding:2px 0 2px 16px;color:#c9c8c1;max-width:88ch}
.note.warn{background:none;border-left-color:var(--amber)}
.map-bg{fill:#12181c}.map .outline{fill:#20292e;stroke:#6b7472}
.foot{border-radius:12px;background:var(--panel)}.foot p{color:#c9c8c1}
a:focus-visible,summary:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
@media (max-width:760px){.pc p{flex-direction:column;gap:2px;font-size:11px;height:48px;justify-content:flex-start;padding-top:8px}.pano:after{height:48px}.pc b{font-size:16px}.pano .wrap{padding:0 8px}main,.wrap{padding-left:16px;padding-right:16px}.card{padding:22px 16px 18px}.card h2{font-size:23px}
.brand{margin-bottom:24px}.sky-cols{grid-template-columns:minmax(0,1fr);gap:22px}.r-num{font-size:84px}
.s-row{grid-template-columns:minmax(0,1fr);gap:5px;margin-top:12px}.s-lab{display:flex;justify-content:space-between;align-items:baseline}.s-axis>div:first-child{display:none}.s-key,.s-note{margin-left:0}.s-cells{gap:0}
.fact,.fact:first-child{padding:13px 10px}.fact:first-child{padding-left:0}.fact b{font-size:27px}.fact span{font-size:13px;line-height:1.3}}
"""
