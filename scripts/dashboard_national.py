"""India live tab: the national snapshot feed and the national hourly PM record (OpenAQ), as inline SVG and HTML.

Every function takes loaded DataFrames and returns a string; the page stays one static file with no JavaScript.
Text that comes from data files is HTML-escaped. Missing inputs give a short note, or "" when nothing exists yet.
"""

from __future__ import annotations

import html
import math
from pathlib import Path

import aqi_units
import dashboard_historical as dh
import dashboard_live as live
import numpy as np
import pandas as pd
from dashboard_colour import CATEGORY_COLOURS, ramp

NA = '<p class="muted">{}</p>'
# CPCB PM2.5 AQI categories on concentration (ug/m3): upper bound, colour, label
BANDS = [
    (30, CATEGORY_COLOURS[0], "0 to 30"),
    (60, CATEGORY_COLOURS[1], "31 to 60"),
    (90, CATEGORY_COLOURS[2], "61 to 90"),
    (120, CATEGORY_COLOURS[3], "91 to 120"),
    (250, CATEGORY_COLOURS[4], "121 to 250"),
    (1e9, CATEGORY_COLOURS[5], "above 250"),
]
LAT0, LAT1, LON0, LON1 = 6.0, 37.5, 68.0, 98.0


def _esc(x) -> str:
    return html.escape(str(x))


def band(conc: float) -> tuple[str, str]:
    for hi, colour, label in BANDS:
        if conc <= hi:
            return colour, label
    return BANDS[-1][1], BANDS[-1][2]


def read_snapshot(raw_dir: Path) -> pd.DataFrame | None:
    """The newest pull in the newest data/raw/cpcb_india_*.csv, with PM2.5 converted from sub-index to ug/m3."""
    files = sorted(raw_dir.glob("cpcb_india_*.csv"))
    if not files:
        return None
    d = pd.read_csv(files[-1])
    if d.empty:
        return None
    d = d[d["fetched_at_utc"] == d["fetched_at_utc"].max()].copy()
    d["pm25_ugm3"] = aqi_units.concentration_from_subindex("PM2.5", d["PM2.5"].astype(float))
    d["censored"] = aqi_units.is_censored(d["PM2.5"].astype(float))
    return d.dropna(subset=["pm25_ugm3", "latitude", "longitude"])


def _frame(width: int) -> tuple[list[str], float, float]:
    k = math.cos(math.radians(22))
    pw = width - 20
    ph = pw * (LAT1 - LAT0) / ((LON1 - LON0) * k)
    parts = [
        f'<svg viewBox="0 0 {width} {ph + 20:.0f}" class="map" role="img" aria-label="Map of India">',
        f'<rect x="10" y="10" width="{pw}" height="{ph:.0f}" rx="14" class="map-bg"/>',
    ]
    for i in range(1, 6):
        parts.append(
            f'<line x1="{10 + pw * i / 6:.0f}" x2="{10 + pw * i / 6:.0f}" y1="10" y2="{10 + ph:.0f}" class="grid"/>'
        )
        parts.append(
            f'<line x1="10" x2="{10 + pw}" y1="{10 + ph * i / 6:.0f}" y2="{10 + ph * i / 6:.0f}" class="grid"/>'
        )
    parts.append(dh.india_outline_svg(pw, ph, (LAT0, LAT1, LON0, LON1)))
    return parts, pw, ph


def _xy(lat: float, lon: float, pw: float, ph: float) -> tuple[float, float]:
    return 10 + (lon - LON0) / (LON1 - LON0) * pw, 10 + (LAT1 - lat) / (LAT1 - LAT0) * ph


def snapshot_map_svg(snap: pd.DataFrame | None, status: pd.DataFrame | None = None, width: int = 620) -> str:
    """Every station in the newest snapshot; a ring marks the ones the health check flagged."""
    if snap is None or snap.empty:
        return NA.format("National snapshot not available.")
    parts, pw, ph = _frame(width)
    for r in snap.sort_values("pm25_ugm3").itertuples():  # worst on top
        if not (LAT0 <= r.latitude <= LAT1 and LON0 <= r.longitude <= LON1):
            continue
        x, y = _xy(r.latitude, r.longitude, pw, ph)
        lbl = f"{r.pm25_ugm3:.0f}{'+' if r.censored else ''} ug/m3"
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{ramp(r.pm25_ugm3)}" stroke="var(--stroke)" stroke-width=".5"><title>{_esc(r.station)}: {lbl}</title></circle>'
        )
    flagged = pd.DataFrame()
    if status is not None and {"level", "latitude", "longitude"} <= set(status.columns):
        flagged = status[status["level"] == "flag"].dropna(subset=["latitude", "longitude"])
    for r in flagged.itertuples():
        x, y = _xy(r.latitude, r.longitude, pw, ph)
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" class="ring"><title>{_esc(r.name)}: flagged</title></circle>'
        )
    parts.append("</svg>")
    return "".join(parts)


def health_map_svg(status: pd.DataFrame | None, width: int = 560) -> str:
    if status is None or status.empty:
        return NA.format("Station health not available.")
    s = status.dropna(subset=["latitude", "longitude"])
    parts, pw, ph = _frame(width)
    for level in ("none", "ok", "watch", "flag"):
        for r in s[s["level"] == level].itertuples():
            if not (LAT0 <= r.latitude <= LAT1 and LON0 <= r.longitude <= LON1):
                continue
            x, y = _xy(r.latitude, r.longitude, pw, ph)
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.4" fill="{dh.LEVEL_COLOUR[level]}" fill-opacity=".88" stroke="var(--stroke)" stroke-width=".5">'
                f"<title>{_esc(r.name)}: {dh.LEVEL_LABEL[level]}</title></circle>"
            )
    parts.append("</svg>")
    leg = "".join(
        f'<span><i class="dotc" style="background:{dh.LEVEL_COLOUR[l]}"></i>{dh.LEVEL_LABEL[l]}</span>'
        for l in ("ok", "watch", "flag", "none")
    )
    return "".join(parts) + f'<div class="legend">{leg}</div>'


def daily_line_svg(daily: pd.DataFrame | None, width: int = 1330, height: int = 260) -> str:
    """National median station-day PM2.5 by day; the station count is in each point's hover text."""
    if daily is None or len(daily) < 2:
        return NA.format("Not enough days yet for a national trend.")
    d = daily.copy()
    d["date"] = pd.to_datetime(d["date"])
    full = pd.date_range(d["date"].min(), d["date"].max())
    ml, mr, mt, mb = 40, 12, 12, 26
    w, h = width - ml - mr, height - mt - mb
    step = 50 if float(d["p90_pm25"].max()) > 120 else 25
    top = math.ceil(max(float(d["p90_pm25"].max()), 10) / step) * step
    x = lambda t: ml + (t - full[0]).days / max((full[-1] - full[0]).days, 1) * w  # noqa: E731
    y = lambda v: mt + h - v / top * h  # noqa: E731
    parts = [f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" aria-label="National daily PM2.5">']
    for v in range(0, int(top) + 1, step):
        parts.append(
            f'<line x1="{ml}" x2="{ml + w}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/><text x="{ml - 6}" y="{y(v) + 3:.1f}" class="tick" text-anchor="end">{v:.0f}</text>'
        )
    seg, segs = [], []
    for t in full:  # a missing day breaks the line instead of being bridged
        row = d[d["date"] == t]
        if row.empty:
            if len(seg) > 1:
                segs.append(seg)
            seg = []
        else:
            seg.append((x(t), y(float(row["median_pm25"].iloc[0]))))
    if len(seg) > 1:
        segs.append(seg)
    for s in segs:
        parts.append(
            '<polyline fill="none" stroke="var(--s1)" stroke-width="2" points="'
            + " ".join(f"{a:.1f},{b:.1f}" for a, b in s)
            + '"/>'
        )
    for r in d.itertuples():
        parts.append(
            f'<circle cx="{x(r.date):.1f}" cy="{y(r.median_pm25):.1f}" r="2.4" fill="var(--s1)"><title>{r.date:%d %b}: median {r.median_pm25:.0f} ug/m3 over {int(r.stations)} stations</title></circle>'
        )
    for t in full[:: max(len(full) // 6, 1)]:
        anchor = "end" if x(t) > ml + w - 20 else "middle"
        parts.append(f'<text x="{x(t):.1f}" y="{height - 8}" class="tick" text-anchor="{anchor}">{t:%d %b}</text>')
    parts.append("</svg>")
    return "".join(parts)


def city_table_html(cities: pd.DataFrame | None, top: int = 12) -> str:
    if cities is None or cities.empty:
        return NA.format("City table not available.")
    rows = "".join(
        f'<tr><td>{_esc(r.city)}<span class="muted"> {_esc(r.state)}</span></td><td class="n">{int(r.stations)}</td>'
        f'<td class="n">{r.pm25:.0f}</td><td class="n">{r.worst:.0f}</td></tr>'
        for r in cities.head(top).itertuples()
    )
    return (
        '<div class="scroll"><table class="tbl"><thead><tr><th>City</th><th class="n">Stations</th><th class="n">Mean PM2.5</th><th class="n">Worst station</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )


def flagged_list_html(status: pd.DataFrame | None, top: int = 8) -> str:
    """The stations with the largest share of hours flagged, with the reason the audit gave."""
    if status is None or status.empty:
        return NA.format("Station health not available.")
    status = status.assign(
        **{
            c: status[c] if c in status else (0.0 if c == "failing_share" else "")
            for c in ("failing_share", "reason", "city", "name")
        }
    )
    status["failing_share"] = status["failing_share"].fillna(0.0)
    d = status[status["level"].isin(["flag", "watch"])].sort_values("failing_share", ascending=False).head(top)
    if d.empty:
        return NA.format("No station is flagged or on watch.")
    rows = "".join(
        f'<tr><td>{_esc(r.name)}<span class="muted">{_esc(r.city)}</span><div class="why">{_esc(str(r.reason)[:90])}</div></td>'
        f'<td class="n">{r.failing_share * 100:.0f}%</td></tr>'
        for r in d.itertuples()
    )
    return (
        '<div class="scroll"><table class="tbl"><thead><tr><th>Station and reason</th><th class="n">Hours flagged</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )


def state_summary_html(status: pd.DataFrame | None) -> str:
    """One row per state: stations in the record, how many could be checked, flagged, on watch, and the mean share of hours flagged."""
    if status is None or status.empty:
        return NA.format("Station health not available.")
    d = status.dropna(subset=["state"]).assign(
        failing_share=lambda x: x["failing_share"] if "failing_share" in x else np.nan
    )
    g = (
        d.groupby("state")
        .agg(
            stations=("openaq_id", "count"),
            checkable=("level", lambda v: int(v.isin(["ok", "watch", "flag"]).sum())),
            flagged=("level", lambda v: int((v == "flag").sum())),
            watch=("level", lambda v: int((v == "watch").sum())),
            share=("failing_share", "mean"),
            completeness=("completeness", "mean"),
        )
        .reset_index()
    )
    g = g.sort_values(["flagged", "stations"], ascending=False)
    rows = "".join(
        f'<tr><td>{_esc(r.state)}</td><td class="n">{r.stations}</td><td class="n">{r.checkable}</td><td class="n">{r.flagged}</td><td class="n">{r.watch}</td>'
        f'<td class="n">{"-" if pd.isna(r.share) else f"{r.share * 100:.1f}%"}</td><td class="n">{r.completeness * 100:.0f}%</td></tr>'
        for r in g.itertuples()
    )
    return (
        '<div class="scroll"><table class="tbl"><thead><tr><th>State</th><th class="n">Stations</th><th class="n">Checkable</th><th class="n">Flagged</th><th class="n">Watch</th>'
        '<th class="n">Hours flagged</th><th class="n">Hours reported</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
    )


def stations_by_state_html(status: pd.DataFrame | None) -> str:
    """Every flagged or watched station, one collapsible group per state (CSS-free: native details elements)."""
    if status is None or status.empty:
        return ""
    st = status.assign(
        **{
            c: status[c] if c in status else (0.0 if c == "failing_share" else "")
            for c in ("failing_share", "reason", "city", "name")
        }
    )
    st["failing_share"] = st["failing_share"].fillna(0.0)
    d = st[st["level"].isin(["flag", "watch"])].dropna(subset=["state"])
    if d.empty:
        return NA.format("No station is flagged or on watch.")
    out = []
    for state, g in sorted(d.groupby("state"), key=lambda kv: -len(kv[1])):
        rows = "".join(
            f'<tr><td>{_esc(r.name)}<span class="muted">{_esc(r.city)}</span><div class="why">{_esc(str(r.reason)[:110])}</div></td>'
            f'<td class="n">{r.failing_share * 100:.0f}%</td><td>{dh.LEVEL_LABEL[r.level].split(" (")[0] if r.level in ("watch", "flag") else ""}</td></tr>'
            for r in g.sort_values("failing_share", ascending=False).itertuples()
        )
        out.append(
            f'<details class="how"><summary>{_esc(state)}: {len(g)} station(s)</summary><div class="scroll"><table class="tbl"><thead><tr>'
            f'<th>Station and reason</th><th class="n">Hours flagged</th><th>Level</th></tr></thead><tbody>{rows}</tbody></table></div></details>'
        )
    return "".join(out)


def level_counts_html(status: pd.DataFrame | None) -> str:
    if status is None or status.empty:
        return ""
    n = status["level"].value_counts()
    checkable = int(status["level"].isin(["ok", "watch", "flag"]).sum())
    cards = [
        (f"{len(status)}", "stations in the record"),
        (f"{checkable}", "could be checked against neighbours"),
        (f"{int(n.get('flag', 0))}", "flagged"),
        (f"{int(n.get('watch', 0))}", "on watch"),
    ]
    return (
        '<div class="tiles">'
        + "".join(f'<div class="tile"><div class="v">{a}</div><div class="l">{b}</div></div>' for a, b in cards)
        + "</div>"
    )


def national_html(snap, status, daily, cities, qc, delhi=None, filled=None) -> str:
    """The whole tab, or "" when neither the snapshot nor the hourly record exists yet."""
    if snap is None and (status is None or status.empty):
        return ""
    latest = ""
    if status is not None and not status.empty and pd.notna(status["latest_day"].iloc[0]):
        latest = pd.Timestamp(status["latest_day"].iloc[0]).strftime("%d %b %Y")
    removed = ""
    if qc is not None and not qc.empty:
        r = qc[qc["parameter"] == "pm25"].iloc[0]
        removed = (
            f" Cleaning removed {int(r.removed_range):,} out-of-range and {int(r.removed_flatline):,} stuck-sensor PM2.5 hours "
            f"({(r.removed_range + r.removed_flatline) / max(r.hours_raw, 1) * 100:.1f}% of {int(r.hours_raw):,})."
        )
    flagged = 0 if status is None or "level" not in status else int((status["level"] == "flag").sum())
    return f"""<section class="card" id="indialive"><div class="split wide"><div><h2>Every station, and which ones to doubt</h2>
<p>Each dot is a station&rsquo;s PM2.5 in the newest national feed ({0 if snap is None else len(snap)} stations). A ring marks the {flagged} stations whose readings
disagree with their neighbours.</p>{snapshot_map_svg(snap, status)}</div>
<div><h3>The worst cities, on one scale</h3><p>Dot: the city&rsquo;s average on the latest full day{", " + latest if latest else ""}, in &micro;g/m&sup3;.
Line: out to its worst station. India&rsquo;s 24-hour limit is 60.</p>{live.worst_cities_html(cities)}
<details class="how"><summary>The same cities as a table</summary>{city_table_html(cities, top=16)}</details></div></div>
<div class="note warn"><b>Read with care.</b> The map shows the feed&rsquo;s PM2.5 sub-index converted back to a concentration; it is capped at 500 on the index scale
(about 500 ug/m3), so very high values are lower bounds. Cities need at least two stations reporting that day.{removed}</div></section>
{live.levels_html(delhi, daily, daily_line_svg(daily))}{live.trust_html(status, filled)}"""


def national_stations_html(status: pd.DataFrame | None, audit_days: int = 30) -> str:
    """Station integrity for every station in the national hourly record: counts, map, state table and the flagged list by state."""
    if status is None or status.empty:
        return ""
    return f"""<section class="card" id="natstations"><h2>Station health, all India (last {audit_days} days)</h2>
<p class="muted" style="margin-top:-6px">Each station&rsquo;s hourly PM2.5 is compared with up to six stations within 25 km, and checked for stuck runs and drift.</p>
{level_counts_html(status)}
<div class="split" style="margin-top:14px"><div>{health_map_svg(status)}</div><div><div class="sub-h">By state</div>{state_summary_html(status)}</div></div>
<div class="sub-h">Flagged or on watch, by state</div>{stations_by_state_html(status)}
<div class="note warn"><b>Read with care.</b> A flag means &ldquo;have someone look&rdquo;, not &ldquo;faulty&rdquo;: a station beside a road or kiln legitimately differs from its
neighbours. Stations with no neighbour within 25 km cannot be checked and are shown in grey. The satellite check below covers Delhi NCR only.</div>
</section>"""


def national_satellite_html(stations: pd.DataFrame | None, groups: pd.DataFrame | None) -> str:
    """Regional satellite check: a table of regions with their signal strength, and the stations flagged or on watch."""
    if stations is None or groups is None or stations.empty or groups.empty:
        return ""
    g = groups.sort_values(["flagged", "tested"], ascending=False)
    rows = "".join(
        f'<tr><td>{_esc(r.region)}<span class="muted">region</span></td><td class="n">{int(r.tested)}</td><td class="n">{r.median_days:.0f}</td>'
        f'<td class="n">{r.median_rho:+.2f}</td><td class="n">{"off: weak signal" if r.gated else int(r.flagged)}</td></tr>'
        for r in g.itertuples()
    )
    d = stations[stations["flag"] | stations["reason"].str.startswith("watch")].sort_values("p_low").head(12)
    lst = "".join(
        f'<tr><td>{_esc(r.name)}<span class="muted">{_esc(r.region)}</span></td><td class="n">{r.rho:+.2f}</td><td class="n">{r.q_global:.3f}</td>'
        f"<td>{'flagged' if r.flag else 'watch'}</td></tr>"
        for r in d.itertuples()
    )
    flagged = int(stations["flag"].sum())
    return f"""<section class="card night" id="natsat"><h2>Agreement with the satellite, all India</h2>
<p class="muted" style="margin-top:-6px">Does each station&rsquo;s PM2.5 follow MODIS aerosol optical depth, day to day, like the stations near it?</p>
<div class="split"><div><div class="sub-h">Regions tested</div><div class="scroll"><table class="tbl"><thead><tr><th>Region</th><th class="n">Stations</th><th class="n">Days</th>
<th class="n">Typical correlation</th><th class="n">Flagged</th></tr></thead><tbody>{rows}</tbody></table></div></div>
<div><div class="sub-h">Flagged or on watch</div>{('<div class="scroll"><table class="tbl"><thead><tr><th>Station</th><th class="n">Correlation</th><th class="n">q</th><th>Level</th></tr></thead><tbody>' + lst + "</tbody></table></div>") if lst else NA.format("No station is flagged or on watch.")}</div></div>
<div class="note">{len(stations)} stations tested in {len(groups)} regions, {flagged} flagged. Stations are compared only with others within about 150 km, and a region where the
satellite does not track PM2.5 at all is switched off rather than flagged. The correction for multiple testing runs across the whole country.</div>
<div class="note warn"><b>Read with care.</b> Satellite aerosol is a column measurement and PM2.5 a point reading at the surface; cloud and monsoon cut the number of usable days.
A flag means the station follows the satellite less than its neighbours, which can be a local source as easily as a sensor fault.</div>
</section>"""
