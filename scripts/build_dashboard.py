"""
Build a self-contained static dashboard (dashboard/index.html): no server, no JavaScript, no
external requests (system fonts only; charts are inline SVG; gradients are CSS/SVG).

Leads with PIPELINE HEALTH because this project's worst problems were silent data holes (seven
fire-data days with zero detections, an API dead for weeks, a satellite product publishing 4-7
days late). Findings are shown next to their caveats, not instead of them.

Everything that comes from data (station names, reasons) is HTML-escaped.

Usage:
    python scripts/build_dashboard.py [--today YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import html
import sys
from datetime import date, datetime
from pathlib import Path

import dashboard_extras as ex
import dashboard_national as dn
import dashboard_theme as theme
import pandas as pd
from dashboard_charts import line_bar_svg
from dashboard_config import LOGS_DIR, OUT_PATH, PROC_DIR, RAW_DIR, REPO_URL
from dashboard_footer import FAVICON, FOOTER_URLS, LOGO_SVG, footer_html
from dashboard_panels import (
    _read,
    _result_2026,
    decoupling_html,
    health_html,
    hero_stats,
    history_html,
    stations_html,
    stubble_html,
)
from source_health import HOLE_WINDOW_DAYS, all_source_health, file_dates, source_status

__all__ = [
    "CSS",
    "FOOTER_URLS",
    "HOLE_WINDOW_DAYS",
    "REPO_URL",
    "STYLES",
    "TAB_DEFS",
    "_read",
    "decoupling_html",
    "file_dates",
    "line_bar_svg",
    "main",
    "render",
    "source_status",
    "stations_html",
    "stubble_html",
    "tabs_css",
    "tabs_html",
]


STYLES = (
    "base",
    "charts",
    "map-ranking",
    "calm-base",
    "calm-charts",
    "calm-footer-tabs",
)  # later files override earlier ones
CSS = "\n".join(
    (Path(__file__).parent / "dashboard_css" / f"{name}.css").read_text(encoding="utf-8") for name in STYLES
)


TAB_DEFS = [  # (id, label, hint, accent, icon path, section keys)
    (
        "indialive",
        "India live",
        "National network",
        "#7fb2d6",
        "M12 3a7 7 0 0 1 7 7c0 5-7 11-7 11S5 15 5 10a7 7 0 0 1 7-7zM12 8v4",
        ["indialive"],
    ),
    (
        "india",
        "India history",
        "2015 to 2025, seasons",
        "#a3d2b8",
        "M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14",
        ["india", "seasons"],
    ),
    ("overview", "NCR now", "Delhi region", "#6fbfb2", "M3 12h4l3-8 4 16 3-8h4", ["now"]),
    (
        "fires",
        "NCR fires",
        "and weather",
        "#dfb277",
        "M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 1-9z",
        ["fires"],
    ),
    (
        "stations",
        "Stations",
        "Health, all India",
        "#d9897c",
        "M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3zM9 12l2 2 4-4",
        ["natstations", "natsat", "health", "sat"],
    ),
    (
        "data",
        "Data and pipeline",
        "Flow, gaps, runs",
        "#7fb2d6",
        "M4 19V5M4 19h16M8 15l3-4 3 2 5-6",
        ["flow", "quality", "heat", "ops"],
    ),
]


def tabs_css() -> str:
    """Rules for the CSS-only tabs: a hidden radio per tab selects its panel and highlights its label (no JavaScript)."""
    out = []
    for tid, *_ in TAB_DEFS:
        out.append(f"#t-{tid}:checked ~ #p-{tid}{{display:block}}")
        out.append(
            f"#t-{tid}:checked ~ .tabbar label[for=t-{tid}]{{background:color-mix(in srgb,var(--c) 15%,transparent);border-color:color-mix(in srgb,var(--c) 42%,transparent);color:var(--fg)}}"
        )
        out.append(f"#t-{tid}:checked ~ .tabbar label[for=t-{tid}] svg{{opacity:1}}")
        out.append(
            f"#t-{tid}:focus-visible ~ .tabbar label[for=t-{tid}]{{outline:2px solid var(--c);outline-offset:2px}}"
        )
    return "\n".join(out)


def tabs_html(sections: dict[str, str]) -> str:
    """The tab bar and its panels. A tab whose sections are all empty (for example the history before the backfill has run) is left out."""
    tabs = [(t, "".join(sections.get(k, "") for k in t[5])) for t in TAB_DEFS]
    tabs = [(t, body) for t, body in tabs if body.strip()]
    inputs = "".join(
        f'<input class="tabin" type="radio" name="tab" id="t-{t[0]}" aria-label="{html.escape(t[1])}"{" checked" if i == 0 else ""}>'
        for i, (t, _) in enumerate(tabs)
    )
    labels = "".join(
        f'<label for="t-{t[0]}" style="--c:{t[3]}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="{t[4]}"/></svg>'
        f"<span><b>{html.escape(t[1])}</b><small>{html.escape(t[2])}</small></span></label>"
        for t, _ in tabs
    )
    panels = "".join(f'<div class="panel" id="p-{t[0]}">{body}</div>' for t, body in tabs)
    return f'<div class="tabs">{inputs}<nav class="tabbar" aria-label="Dashboard sections">{labels}</nav>{panels}</div>'


def render(today: date, raw_dir: Path = RAW_DIR, proc_dir: Path = PROC_DIR) -> str:
    health = all_source_health(today, raw_dir)
    bad = [r for r in health if r["status"] in ("gaps", "stale", "down", "none")]
    banner = (
        ""
        if not bad
        else '<div class="banner"><b>Attention:</b> '
        + html.escape(", ".join(f"{r['name']} is {r['status'].upper()}" for r in bad))
        + ".</div>"
    )
    stubble_daily = _read("stubble_transport_daily.csv", proc_dir)
    feed = ex.latest_feed(raw_dir)
    filled = _read("pm25_hourly_filled.csv", proc_dir)
    health_df = _read("neighbor_station_health.csv", proc_dir)

    fires = ex.fire_daily(raw_dir)
    if fires.empty:
        fire_chart = '<p class="muted">Fire data not available.</p>'
    else:
        fire_chart = (
            '<div class="legend chart-legend"><span><i class="sw line-sw"></i>Total fire radiative power, all regional detections (left axis, MW)</span>'
            '<span><i class="sw bar-sw"></i>Detections per day (right axis)</span></div>'
            + line_bar_svg(
                list(fires["acq_date"]),
                [float(v) for v in fires["frp"]],
                [float(v) for v in fires["fires"]],
                "Fire radiative power",
                "Detections",
            )
        )

    diurnal = ex.diurnal_values(filled)
    diurnal_chart = (
        ""
        if diurnal is None
        else line_bar_svg(
            [f"-----{h:02d}:00" for h in range(24)], diurnal, None, "PM2.5 by hour", "", tick_fmt=lambda t: t[5:7]
        )
    )

    sat_scatter = '<p class="muted">Satellite or PM data not available.</p>'
    aod = ex.aod_daily(raw_dir)
    if stubble_daily is not None and not aod.empty and "pm25_delhi" in stubble_daily:
        j2 = aod[aod["n"] >= 10].merge(stubble_daily[["date", "pm25_delhi"]].dropna(), on="date")
        sat_scatter = ex.scatter_svg(
            list(j2["aod"]),
            list(j2["pm25_delhi"]),
            list(j2["date"]),
            "Network-mean satellite AOD (550 nm)",
            "Delhi PM2.5 (ug/m3)",
            width=860,
            height=360,
        )

    history_india, history_seasons = history_html(proc_dir)
    nat_dir = proc_dir / "national"
    nat_status = pd.read_csv(nat_dir / "station_status.csv") if (nat_dir / "station_status.csv").exists() else None
    nat_daily = pd.read_csv(nat_dir / "national_daily.csv") if (nat_dir / "national_daily.csv").exists() else None
    nat_cities = pd.read_csv(nat_dir / "city_latest.csv") if (nat_dir / "city_latest.csv").exists() else None
    nat_delhi = pd.read_csv(nat_dir / "delhi_daily.csv") if (nat_dir / "delhi_daily.csv").exists() else None
    nat_qc = pd.read_csv(nat_dir / "qc_summary.csv") if (nat_dir / "qc_summary.csv").exists() else None
    snap = dn.read_snapshot(raw_dir)
    sec_indialive = dn.national_html(snap, nat_status, nat_daily, nat_cities, nat_qc)
    sec_flow = f"""<section class="card" id="flow"><h2>Is the Delhi NCR data flowing?</h2>
<div class="scroll">{health_html(health, today)}</div>
<div class="note"><b>OK</b> = as fresh as that source normally is. <b>GAPS</b> = fresh, but days are missing behind it. <b>STALE / DOWN</b> = nothing new
for longer than usual. A gap in the CPCB feed cannot be recovered from that feed (it serves only the current snapshot); OpenAQ may cover some of it.</div>
</section>"""
    sec_now = f"""<section class="card" id="now"><h2>The Delhi NCR network right now</h2>
<div class="sub-h">By city</div>{ex.city_cards_html(feed)}
<div class="split" style="margin-top:22px"><div><div class="sub-h">Station map</div>{ex.station_map_svg(feed, health_df)}</div>
<div><div class="sub-h">Highest and lowest stations</div>{ex.ranking_html(feed)}</div></div>
<div class="note">Colours are the CPCB AQI category of each station&rsquo;s PM2.5 <i>sub-index</i> in the newest feed snapshot (not a concentration). Rings mark stations the health check flagged or put on watch.</div>
</section>"""
    result_2026 = _result_2026(proc_dir)
    test_status = (
        "The pre-registered test on rain-free days has now been run (below)."
        if result_2026
        else "The pre-registered test on rain-free days has not been run yet (see the counter below)."
    )
    test_block = (
        f'<div class="sub-h">The 2026 test</div>{ex.stubble_result_html(result_2026)}'
        if result_2026
        else f'<div class="sub-h">How close is the real test?</div>{ex.dry_day_counter(stubble_daily)}'
    )
    sec_fires = f"""<section class="card" id="fires"><h2>Delhi PM2.5, fires and weather</h2>
<div class="sub-h">Delhi PM2.5 and regional fire exposure</div>
<div class="scroll">{stubble_html(stubble_daily)}</div>
<div class="note warn"><b>Read with care.</b> Delhi PM2.5 stepped up the same day regional fire plumes started arriving, but the days before were
<i>rainy</i> (about 9 mm on 26 Sep, 4 mm on 27 Sep) and 30 Sep was the first fully dry day, so rain stopping explains the step without stubble.
The first look at rain-free days only, with about 10 of them, was moderate and not significant. {test_status} Suggestive, not established, and <b>not</b> a share of Delhi's pollution attributable to stubble burning.</div>
{test_block}
<div class="sub-h">Regional fire activity</div><div class="scroll">{fire_chart}</div>
<div class="sub-h">Delhi weather (the controls)</div>{ex.weather_html(stubble_daily)}
</section>"""
    sec_heat = f"""<section class="card" id="heat"><h2>Delhi NCR: every station, every day</h2>
<div class="scroll">{ex.heatmap_svg(filled)}</div>
<div class="note">Daily mean PM2.5 from the gap-filled series, stations sorted from highest to lowest overall. A uniform band is a station that matches its neighbours; a block of empty cells is an outage; one odd row is worth a look.</div>
</section>"""
    sec_quality = f"""<section class="card" id="quality"><h2>Delhi NCR data completeness and daily rhythm</h2>
<div class="scroll">{ex.completeness_html(filled)}</div>
<div class="sub-h">Typical day: network-mean PM2.5 by hour (IST)</div><div class="scroll">{diurnal_chart}</div>
</section>"""
    sec_health = f"""<section class="card" id="health"><h2>Delhi NCR station health (neighbour consistency)</h2>
<div class="scroll">{stations_html(health_df)}</div>
<div class="note">A flag means "have someone look", not "faulty". A station beside a road or kiln legitimately differs from its neighbours. Flatlines
(a sensor repeating one exact value for hours) are the clearest evidence; drift needs weeks of data to confirm.</div>
</section>"""
    sec_sat = f"""<section class="card" id="sat"><h2>Delhi NCR: agreement with the satellite</h2>
<div class="scroll">{decoupling_html(_read("station_temporal_decoupling.csv", proc_dir))}</div>
<div class="sub-h">Satellite AOD against Delhi PM2.5, day by day</div><div class="scroll">{sat_scatter}</div>
<div class="note">The satellite tracks the city's day-to-day PM2.5 but not differences between stations on the same day, so it can only check whether a
station <i>follows the same day-to-day pattern as its peers</i>. Treat every row as a lead: a result counts only if it survives the multiple-testing correction.</div>
</section>"""
    sec_ops = f"""<section class="card" id="ops"><h2>Pipeline and what&rsquo;s next</h2>
<div class="sub-h">Coming up</div>{ex.countdown_html(today)}
<div class="sub-h">Recent scheduled runs</div>{ex.run_log_html(LOGS_DIR)}
<details class="how"><summary>How to read this page</summary>
<p><b>Sub-index vs concentration.</b> The CPCB feed reports AQI sub-indices; 100 for PM2.5 equals 60 &micro;g/m&sup3;. The header and the India map convert them back to a 24-hour concentration; the other charts in &micro;g/m&sup3; come from OpenAQ.</p>
<p><b>Flags are leads, not verdicts.</b> Every statistical result here is exploratory with a few weeks of data; the README lists the limits and docs/PIPELINE.md every retraction.</p>
<p><b>Nothing here is a source attribution.</b> The stubble panels show association with fire exposure, not the share of pollution caused by it.</p></details>
</section>"""
    # Delhi already has its reading under its landmark, so it is not repeated among the facts
    facts = [f for f in hero_stats(today, raw_dir, proc_dir, health) if f[1] != "Delhi PM2.5"]
    header = theme.header_html(LOGO_SVG, f"Built {today:%d %b %Y}.", facts, nat_delhi, nat_daily, nat_cities, snap)
    body = f"""{banner}

{tabs_html({"flow": sec_flow, "now": sec_now, "fires": sec_fires, "heat": sec_heat, "quality": sec_quality, "health": sec_health, "sat": sec_sat, "ops": sec_ops, "india": history_india, "indialive": sec_indialive, "natstations": dn.national_stations_html(nat_status), "natsat": dn.national_satellite_html(_read("national/satellite_station.csv", proc_dir), _read("national/satellite_groups.csv", proc_dir)), "seasons": history_seasons})}

{footer_html()}
"""
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<link rel="icon" href="{FAVICON}">'
        f"<title>India AQI network integrity</title><style>{CSS}{tabs_css()}{theme.THEME_CSS}</style></head><body>{header}<main>{body}</main></body></html>"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--today", help="YYYY-MM-DD (default: today)")
    args = parser.parse_args()
    today = datetime.strptime(args.today, "%Y-%m-%d").date() if args.today else date.today()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(render(today), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.0f} KB)")
    for r in all_source_health(today):
        print(f"  {r['name']:26} {r['status'].upper():8} newest {r['latest']}  holes: {len(r['holes'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
