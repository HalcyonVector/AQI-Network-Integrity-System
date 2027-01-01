"""The pieces of the India live tab that compare places, days and stations: HTML and inline SVG, no JavaScript."""

from __future__ import annotations

import html

import dashboard_historical as dh
import pandas as pd
from dashboard_colour import DARK_FROM, ramp, ramp_css, scale_html

LIMIT_24H = 60  # India's 24-hour PM2.5 standard, ug/m3
CITY_SCALE_TOP = 300
# a stuck run worth showing: station prefix, shown from, shown to, the stuck hours
STUCK = ("JNU,", "2026-09-24 12:00", "2026-09-26 12:00", "2026-09-25 00:00", "2026-09-25 10:59")


def worst_cities_html(cities: pd.DataFrame | None, top: int = 16) -> str:
    """Each city's mean as a dot on the shared scale, with a line out to its worst station."""
    if cities is None or cities.empty:
        return '<p class="muted">City levels not available.</p>'
    at = lambda v: min(v, CITY_SCALE_TOP) / CITY_SCALE_TOP * 100
    rows = []
    for r in cities.sort_values("pm25", ascending=False).head(top).itertuples():
        city = html.escape(str(r.city))
        tip = f"{city}, {html.escape(str(r.state))}: mean {r.pm25:.0f}, worst station {r.worst:.0f}, {int(r.stations)} stations"
        rows.append(
            f'<li title="{tip}"><span>{city}</span><div class="wc-t">'
            f'<u style="left:{at(r.pm25):.1f}%;width:{at(r.worst) - at(r.pm25):.1f}%"></u>'
            f'<i style="left:{at(r.pm25):.1f}%;background:{ramp(r.pm25)}"></i></div><b>{r.pm25:.0f}</b></li>'
        )
    ticks = "".join(f'<span style="left:{at(v):.1f}%">{v}</span>' for v in (0, 60, 120, 250))
    return (
        f'<div class="wc" style="--scale:{ramp_css(CITY_SCALE_TOP)}"><div class="wc-x"><div>{ticks}</div></div>'
        f"<ol>{''.join(rows)}</ol></div>"
    )


def calendar_html(daily: pd.DataFrame | None, column: str, label: str) -> str:
    """One square per day, a column per week. A day without data stays an empty dashed square."""
    if daily is None or column not in daily or not daily[column].notna().any():
        return ""
    d = daily.dropna(subset=[column])
    values = dict(zip(pd.to_datetime(d["date"]), d[column].astype(float)))
    first, last = min(values), max(values)
    monday = first - pd.Timedelta(days=first.weekday())
    week = lambda t: (t - monday).days // 7 + 2  # column 1 holds the weekday names
    cells = []
    for t in pd.date_range(first, last):
        place = f"grid-area:{t.weekday() + 2}/{week(t)}"
        if t in values:
            v = values[t]
            ink = ' class="lt"' if v > DARK_FROM else ""
            cells.append(f'<i{ink} style="{place};background:{ramp(v)}" title="{t:%d %b}: {v:.0f} ug/m3">{v:.0f}</i>')
        else:
            cells.append(f'<i class="gap" style="{place}" title="{t:%d %b}: no data"></i>')
    names = "".join(f'<span style="grid-area:{i + 2}/1">{n}</span>' for i, n in ((0, "Mon"), (2, "Wed"), (4, "Fri")))
    firsts = [t for t in pd.date_range(first, last) if t.day == 1]
    if not firsts or week(firsts[0]) - week(first) > 2:  # name the opening month only where its name fits
        firsts.insert(0, first)
    names += "".join(f'<span style="grid-area:1/{week(t)}/2/span 3">{t:%B}</span>' for t in firsts)
    over = sum(v > LIMIT_24H for v in values.values())
    return (
        f'<div><div class="sub-h">{label}: {over} of {len(values)} days over {LIMIT_24H}</div>'
        f'<div class="scroll"><div class="cal" style="--weeks:{week(last) - 1}">{names}{"".join(cells)}</div></div></div>'
    )


def levels_html(delhi: pd.DataFrame | None, national: pd.DataFrame | None, trend: str) -> str:
    calendars = calendar_html(national, "median_pm25", "India&rsquo;s middle station") + calendar_html(
        delhi, "pm25", "Delhi"
    )
    if not calendars:
        return ""
    return f"""<section class="card mid" id="levels"><h2>Day by day against the limit</h2>
{scale_html()}<div class="split">{calendars}</div>
<div class="note">Dashed squares are days the data never arrived; they stay empty and are never filled in. OpenAQ publishes full days a few
days late, so the calendars end before the reading at the top.</div>
<div class="sub-h">India&rsquo;s middle station as a line</div><div class="scroll">{trend}</div>
<div class="note">Median of station-day means (a day needs at least 18 hours); hover a point for the station count. The line breaks where no day
was available.</div></section>"""


def station_dots_html(status: pd.DataFrame) -> str:
    dots = "".join(
        f'<i class="{level}" title="{html.escape(str(name))}: {dh.LEVEL_LABEL[level]}"></i>'
        for level in ("flag", "watch", "ok", "none")
        for name in status.loc[status["level"] == level, "name"]
    )
    return f'<div class="dots" role="img" aria-label="One dot per station, by check result">{dots}</div>'


def stuck_sensor_html(filled: pd.DataFrame | None) -> str:
    """A real stuck run beside the network median for the same hours, or "" when those hours are not loaded."""
    if filled is None or not {"hour_start_ist", "station", "pm25_measured"} <= set(filled.columns):
        return ""
    prefix, start, end, stuck_from, stuck_to = STUCK
    d = filled.assign(hour=pd.to_datetime(filled["hour_start_ist"]))
    d = d[(d["hour"] >= start) & (d["hour"] <= end)]
    table = d.pivot_table(index="hour", columns="station", values="pm25_measured")
    names = [s for s in table.columns if s.startswith(prefix)]
    if not names:
        return ""
    sensor, network = table[names[0]], table.median(axis=1)
    top = max(sensor.max(), network.max()) * 1.1
    hours = (table.index[-1] - table.index[0]).total_seconds()
    x = lambda t: 40 + (t - table.index[0]).total_seconds() / hours * 560
    y = lambda v: 200 - v / top * 185

    def path(series: pd.Series, css: str) -> str:
        out, previous = "", None
        for t, v in series.dropna().items():
            joined = previous is not None and t - previous <= pd.Timedelta(hours=1)
            out += f"{'L' if joined else 'M'}{x(t):.1f} {y(v):.1f}"
            previous = t
        return f'<path d="{out}" class="{css}"/>'

    x0, x1 = x(pd.Timestamp(stuck_from)), x(pd.Timestamp(stuck_to))
    grid = "".join(
        f'<line x1="40" x2="600" y1="{y(v):.1f}" y2="{y(v):.1f}" class="grid"/>'
        f'<text x="30" y="{y(v) + 4:.1f}" class="tick" text-anchor="end">{v}</text>'
        for v in range(0, int(top), 20)
    )
    days = "".join(
        f'<text x="{x(t):.1f}" y="222" class="tick" text-anchor="middle">{t:%d %b, %H:%M}</text>'
        for t in pd.date_range(start, end, freq="12h")[1:-1]
    )
    return f"""<div class="sub-h">What a stuck sensor looks like</div>
<p>JNU in Delhi kept reading exactly 1 in the early hours of 25 September (yellow) while the middle Delhi NCR station (pale line) kept moving.</p>
<svg viewBox="0 0 610 230" class="chart stuck" role="img" aria-label="Hourly PM2.5 at JNU and at the median station, 24 to 26 September">
<rect x="{x0:.1f}" y="10" width="{x1 - x0:.1f}" height="190" class="stuck-run"/>{grid}{path(network, "net")}{path(sensor, "sensor")}{days}</svg>"""


def trust_html(status: pd.DataFrame | None, filled: pd.DataFrame | None) -> str:
    if status is None or status.empty or "level" not in status or "name" not in status:
        return ""
    n = status["level"].value_counts()
    count = lambda level: int(n.get(level, 0))
    flagged = status[status["level"] == "flag"]
    reasons = flagged["reason"] if "reason" in flagged else [""] * len(flagged)
    items = "".join(
        f"<li><b>{html.escape(str(name))}</b>{html.escape(str(why).split(' (')[0].split(' x')[0])}</li>"
        for name, why in zip(flagged["name"], reasons)
    )
    flagged_list = f'<div class="sub-h">Flagged now</div><ul class="flags">{items}</ul>' if items else ""
    return f"""<section class="card night" id="trust"><h2>Can you trust the number?</h2>
<p>Of {len(status)} stations, {count("ok")} agree with their neighbours, <span class="k flag">{count("flag")} are flagged</span> and
<span class="k watch">{count("watch")} are on watch</span>. The other {count("none")} (hollow) can&rsquo;t be checked: no neighbour close enough,
or too few hours.</p>{station_dots_html(status)}
<div class="split"><div>{stuck_sensor_html(filled)}</div><div>{flagged_list}</div></div>
<div class="note">A flag means someone should look, not that the station is broken. The Stations tab has the reasons in full.</div></section>"""
