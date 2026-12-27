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
import glob
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import dashboard_extras as ex
import dashboard_historical as dh
import dashboard_national as dn
import dashboard_theme as theme
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROC_DIR = PROJECT_ROOT / "data" / "processed"
OUT_PATH = PROJECT_ROOT / "dashboard" / "index.html"
LOGS_DIR = PROJECT_ROOT / "logs"
REPO_URL = "https://github.com/HalcyonVector/AQI-Network-Integrity-System"
GITHUB_URL = "https://github.com/HalcyonVector"
# Logo: a monitoring ring, a drifting air-quality wave, and three linked station nodes. Inline so the
# page stays a single file; the favicon is the same mark (xmlns is percent-encoded to keep the page
# free of any http:// address).
LOGO_SVG = (
    '<svg class="logo" viewBox="0 0 48 48" role="img" aria-label="AQI NIS logo">'
    '<defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a3d2b8"/><stop offset="1" stop-color="#5fb3d6"/></linearGradient></defs>'
    '<rect x="2" y="2" width="44" height="44" rx="13" fill="rgba(111,191,178,.10)" stroke="url(#lg)" stroke-width="1.6"/>'
    '<path d="M8 29 C13 21 17 21 22 28 S31 35 40 22" fill="none" stroke="url(#lg)" stroke-width="2.4" stroke-linecap="round"/>'
    '<path d="M14 15 L24 11 L34 16" fill="none" stroke="#a3d2b8" stroke-opacity=".55" stroke-width="1.3"/>'
    '<circle cx="14" cy="15" r="2.6" fill="#a3d2b8"/><circle cx="24" cy="11" r="2.6" fill="#dfb277"/><circle cx="34" cy="16" r="2.6" fill="#a3d2b8"/></svg>'
)
FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http%3A//www.w3.org/2000/svg' viewBox='0 0 48 48'%3E"
    "%3Crect x='2' y='2' width='44' height='44' rx='13' fill='%230c171b' stroke='%236fbfb2' stroke-width='2'/%3E"
    "%3Cpath d='M8 29 C13 21 17 21 22 28 S31 35 40 22' fill='none' stroke='%23a3d2b8' stroke-width='3' stroke-linecap='round'/%3E"
    "%3Ccircle cx='14' cy='15' r='3' fill='%23a3d2b8'/%3E%3Ccircle cx='24' cy='11' r='3' fill='%23dfb277'/%3E%3Ccircle cx='34' cy='16' r='3' fill='%23a3d2b8'/%3E%3C/svg%3E"
)
LICENSE_URL = REPO_URL + "/blob/master/LICENSE"
# Footer content. Every URL was checked to resolve; with the project links they are the only external
# addresses the page carries.
# (name, url, what it provides)
FOOTER_DATA = [
    (
        "CPCB real-time AQI via data.gov.in",
        "https://www.data.gov.in/catalog/real-time-air-quality-index-various-locations",
        "Hourly AQI sub-indices for every station in India (the live feed), plus the NCR-only file.",
    ),
    (
        "CPCB yearly station files (Vonter/india-cpcb-aqi, ODbL)",
        "https://github.com/Vonter/india-cpcb-aqi",
        "15-minute station records for 2015 to 2025, republished from CPCB&rsquo;s data repository.",
    ),
    ("OpenAQ", "https://docs.openaq.org", "Hourly PM2.5 concentrations from the same stations, in &micro;g/m&sup3;."),
    (
        "NASA FIRMS",
        "https://firms.modaps.eosdis.nasa.gov",
        "Satellite active-fire detections and their radiative power, live and the 2015 to 2025 archive.",
    ),
    (
        "MODIS MAIAC AOD, Earth Engine",
        "https://developers.google.com/earth-engine/datasets/catalog/MODIS_061_MCD19A2_GRANULES",
        "Aerosol optical depth, sampled at each station.",
    ),
    (
        "ERA5, Copernicus CDS",
        "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels",
        "Wind, boundary-layer height, temperature and rain.",
    ),
]
# (citation, url)
FOOTER_REFS = [
    ("Benjamini and Hochberg (1995), controlling the false discovery rate", "https://www.jstor.org/stable/2346101"),
    ("Lyapustin et al. (2018), MAIAC aerosol retrieval for MODIS", "https://doi.org/10.5194/amt-11-5741-2018"),
    ("Giglio et al. (2016), MODIS Collection 6 active fire detection", "https://doi.org/10.1016/j.rse.2016.02.054"),
    (
        "Hersbach et al. (2020), the ERA5 reanalysis (dataset page)",
        "https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels",
    ),
    ("Air quality index categories (India section)", "https://en.wikipedia.org/wiki/Air_quality_index#India"),
]
FOOTER_URLS = [GITHUB_URL, REPO_URL, LICENSE_URL] + [u for _, u, _ in FOOTER_DATA] + [u for _, u in FOOTER_REFS]


def _a(url: str, text: str) -> str:
    return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'


def footer_html() -> str:
    data = "".join(f"<li>{_a(u, html.escape(n))}<span>{d}</span></li>" for n, u, d in FOOTER_DATA)
    refs = "".join(f"<li>{_a(u, html.escape(n))}</li>" for n, u in FOOTER_REFS)
    return (
        '<footer class="foot"><div class="foot-grid">'
        "<div><h3>About</h3><p>Checks whether India&rsquo;s air-quality monitoring network can be trusted: data health, station drift and neighbour checks nationally, "
        "with Delhi NCR as a deeper case that adds gap filling, weather, satellite and fire evidence. It is exploratory analysis,  not an official AQI or a health advisory. "
        f"{_a(REPO_URL, 'Source code')}.</p></div>"
        f"<div><h3>Data</h3><ul>{data}</ul></div>"
        f"<div><h3>References</h3><ul>{refs}</ul></div></div>"
        '<div class="foot-bar"><span>Built by <b>Sagnik</b></span>'
        f"{_a(GITHUB_URL, 'GitHub @HalcyonVector')}{_a(REPO_URL, 'Repository')}{_a(LICENSE_URL, 'License')}</div></footer>"
    )


# name, file pattern, what the date in the filename means, normal publication lag in days
SOURCES = [
    ("CPCB feed (data.gov.in)", "cpcb_ncr_*.csv", "fetch date", 1),
    ("OpenAQ archive", "openaq_hourly_*.csv", "observation date", 7),
    ("NASA FIRMS fires", "firms_acq_*.csv", "acquisition date", 1),
    ("Satellite AOD", "aod_ncr_*.csv", "observation date", 8),
    ("ERA5 weather", "era5_wind_*.csv", "observation date", 6),
]
STALE_GRACE_DAYS = 3  # beyond lag + this, a source is "stale"
DOWN_AFTER_DAYS = 10  # beyond lag + this, a source is "down"
HOLE_WINDOW_DAYS = 30
EXPOSURE_COLUMNS = ["hit_frp_925", "hit_frp_k1.0"]  # first one present wins (set in the analysis)
PM25_STANDARD = 60.0  # India's NAAQS 24-hour PM2.5 limit, ug/m3


# ---------------------------------------------------------------- pipeline health


def file_dates(pattern: str, raw_dir: Path = RAW_DIR) -> list[date]:
    out = []
    for f in glob.glob(str(raw_dir / pattern)):
        m = re.search(r"(\d{4}-\d{2}-\d{2})\.csv$", f)
        if m:
            out.append(datetime.strptime(m.group(1), "%Y-%m-%d").date())
    return sorted(set(out))


def source_status(dates: list[date], lag_days: int, today: date) -> dict:
    """Status of one source: ok / gaps / stale / down / none, plus its newest date and holes (missing
    dates between the first of the last HOLE_WINDOW_DAYS and the newest)."""
    if not dates:
        return {"status": "none", "latest": None, "age_days": None, "holes": [], "dates": []}
    latest = dates[-1]
    age = (today - latest).days
    status = "ok" if age <= lag_days + STALE_GRACE_DAYS else ("stale" if age <= lag_days + DOWN_AFTER_DAYS else "down")
    start = max(dates[0], latest - timedelta(days=HOLE_WINDOW_DAYS))
    have = set(dates)
    holes, d = [], start
    while d <= latest:
        if d not in have:
            holes.append(d)
        d += timedelta(days=1)
    if status == "ok" and holes:
        # Fresh newest file, but days are missing behind it: green would be a lie.
        status = "gaps"
    return {"status": status, "latest": latest, "age_days": age, "holes": holes, "dates": dates}


def all_source_health(today: date, raw_dir: Path = RAW_DIR) -> list[dict]:
    rows = []
    for name, pattern, meaning, lag in SOURCES:
        s = source_status(file_dates(pattern, raw_dir), lag, today)
        rows.append({"name": name, "meaning": meaning, "lag": lag, **s})
    return rows


def day_strip(dates: list[date], today: date, n: int = HOLE_WINDOW_DAYS) -> str:
    """The last n days as a row of cells. ok = a file exists; miss = no file although the source had
    started and had published later days; pend = after the newest file (not yet published, which is
    normal, so NOT shown as missing); pre = before the source's first file."""
    have = set(dates)
    first, last = (dates[0], dates[-1]) if dates else (None, None)
    cells = []
    for i in range(n - 1, -1, -1):
        d = today - timedelta(days=i)
        if d in have:
            cls = "ok"
        elif first is None or d < first:
            cls = "pre"
        elif d > last:
            cls = "pend"
        else:
            cls = "miss"
        cells.append(f'<span class="cell {cls}" title="{d.strftime("%d %b")}"></span>')
    return '<div class="strip">' + "".join(cells) + "</div>"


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


# ---------------------------------------------------------------- HTML pieces


def _read(name: str, proc_dir: Path = PROC_DIR) -> pd.DataFrame | None:
    p = proc_dir / name
    return pd.read_csv(p) if p.exists() else None


LABEL = {"ok": "OK", "gaps": "GAPS", "stale": "STALE", "down": "DOWN", "none": "NO DATA"}


def health_html(rows: list[dict], today: date | None = None) -> str:
    today = today or date.today()
    out = ['<div class="sources">']
    for r in rows:
        latest = r["latest"].strftime("%d %b %Y") if r["latest"] else "-"
        age = "no files" if r["age_days"] is None else f"{r['age_days']} d old &middot; normal lag {r['lag']} d"
        miss = len(r["holes"])
        miss_txt = (
            f'<span class="miss-n">{miss} missing day{"s" if miss != 1 else ""}</span>'
            if miss
            else '<span class="ok-n">no missing days</span>'
        )
        out.append(
            f'<div class="src"><div class="src-top"><div><div class="src-name">{html.escape(r["name"])}</div>'
            f'<div class="muted">{html.escape(r["meaning"])}</div></div>'
            f'<span class="chip {r["status"]}">{LABEL[r["status"]]}</span></div>'
            f'<div class="src-meta"><span><b>{latest}</b> newest</span><span>{age}</span>{miss_txt}</div>'
            f"{day_strip(r.get('dates', []), today)}</div>"
        )
    out.append("</div>")
    out.append(
        '<div class="legend"><span><i class="cell ok"></i>file present</span><span><i class="cell miss"></i>missing</span>'
        '<span><i class="cell pend"></i>not yet expected</span><span><i class="cell pre"></i>before first file</span>'
        '<span class="muted">last 30 days, oldest on the left</span></div>'
    )
    return "".join(out)


def stations_html(health: pd.DataFrame | None) -> str:
    if health is None or health.empty:
        return '<p class="muted">Station-health results not available.</p>'
    shown = health[health["level"].isin(["flag", "watch"])]
    if shown.empty:
        return "<p>No stations flagged or on watch.</p>"
    out = ['<div class="cards">']
    for _, r in shown.iterrows():
        level = html.escape(str(r["level"]))
        out.append(
            f'<div class="scard {level}"><div class="scard-top"><span class="sname">{html.escape(str(r["station"]))}</span>'
            f'<span class="chip {level}">{level.upper()}</span></div><p>{html.escape(str(r["reason"]))}</p></div>'
        )
    out.append("</div>")
    return "".join(out)


def decoupling_html(df: pd.DataFrame | None) -> str:
    if df is None or df.empty:
        return '<p class="muted">Satellite-consistency results not available.</p>'
    flagged = df[df["flag"]]
    watch = df[df["reason"].astype(str).str.startswith("watch")]
    n = len(df)
    head = f"<p>{n} stations tested; <b>{len(flagged)} flagged</b>, {len(watch)} borderline.</p>"
    if watch.empty and flagged.empty:
        return head
    median = float(df["network_median_rho"].iloc[0])
    pct = lambda r: max(0.0, min(100.0, (float(r) + 1) / 2 * 100))  # noqa: E731
    out = [
        head,
        '<div class="gauges">',
        '<div class="g-head"><span>-1 moves opposite the satellite</span><span>0</span><span>+1 moves with it</span></div>',
    ]
    for _, r in pd.concat([flagged, watch]).drop_duplicates("station").iterrows():
        out.append(
            f'<div class="g-row"><div class="g-name">{html.escape(str(r["station"]))}<div class="muted">{int(r["n_days"])} days &middot; q {r["q_value"]:.2f}</div></div>'
            f'<div class="g-track"><span class="g-med" style="left:{pct(median):.1f}%" title="network median {median:.2f}"></span>'
            f'<span class="g-dot" style="left:{pct(r["rho"]):.1f}%"></span></div>'
            f'<div class="g-val">{r["rho"]:+.2f}<div class="muted">median {median:.2f}</div></div></div>'
        )
    out.append("</div>")
    return "".join(out)


def stubble_html(daily: pd.DataFrame | None) -> str:
    if daily is None or daily.empty or "pm25_delhi" not in daily:
        return '<p class="muted">Attribution results not available.</p>'
    col = next((c for c in EXPOSURE_COLUMNS if c in daily.columns), None)
    d = daily.dropna(subset=["pm25_delhi"]).sort_values("date")
    if col is None or d.empty:
        return '<p class="muted">Attribution results not available.</p>'
    rain = None
    if "precip_delhi_mm" in d.columns and d["precip_delhi_mm"].notna().any():
        rain = [None if pd.isna(v) else float(v) for v in d["precip_delhi_mm"]]
    svg = line_bar_svg(
        list(d["date"]),
        [float(v) for v in d["pm25_delhi"]],
        [None if pd.isna(v) else float(v) for v in d[col]],
        "Delhi PM2.5 (ug/m3)",
        "Fire exposure index",
        rain=rain,
        threshold=PM25_STANDARD,
    )
    legend = (
        '<div class="legend chart-legend"><span><i class="sw line-sw"></i>Delhi PM2.5, daily mean (left axis, &micro;g/m&sup3;)</span>'
        '<span><i class="sw bar-sw"></i>Fire exposure index (right axis)</span>'
        + ('<span><i class="sw rain-sw"></i>Rain, hanging from the top (mm)</span>' if rain else "")
        + "</div>"
    )
    return (
        legend
        + svg
        + (
            '<p class="muted">Delhi PM2.5 here is averaged hour by hour across stations, as the stubble test was fixed in advance. '
            "The daily strip at the top averages each station&rsquo;s day first, so the two can differ by a few &micro;g/m&sup3;.</p>"
        )
    )


def hero_stats(
    today: date, raw_dir: Path = RAW_DIR, proc_dir: Path = PROC_DIR, health: list[dict] | None = None
) -> list[tuple[str, str, str]]:
    """Four headline numbers: (value, label, sub). Every one degrades to a dash if its data is missing."""
    health = health if health is not None else all_source_health(today, raw_dir)
    ok = sum(1 for r in health if r["status"] == "ok")
    stats = [(f"{ok}/{len(health)}", "sources healthy", "OK = fresh and no missing days")]

    stations = "-"
    feeds = sorted(glob.glob(str(raw_dir / "cpcb_india_*.csv"))) or sorted(glob.glob(str(raw_dir / "cpcb_ncr_*.csv")))
    if feeds:
        try:
            stations = str(pd.read_csv(feeds[-1], usecols=["station"])["station"].nunique())
        except Exception:
            pass
    stats.append((stations, "stations in the feed", "newest CPCB snapshot"))

    pm, pm_sub = "-", "no data"
    daily = _read("stubble_transport_daily.csv", proc_dir)
    if daily is not None and "pm25_delhi" in daily and daily["pm25_delhi"].notna().any():
        last = daily.dropna(subset=["pm25_delhi"]).sort_values("date").iloc[-1]
        pm, pm_sub = (
            f"{last['pm25_delhi']:.0f}",
            f"&micro;g/m&sup3; &middot; Delhi mean, {pd.Timestamp(last['date']):%d %b}",
        )
    stats.append((pm, "Delhi PM2.5", pm_sub))

    flagged, sub = "-", "station health not available"
    h = _read("national/station_status.csv", proc_dir)
    if h is None or "level" not in h:
        h = _read("neighbor_station_health.csv", proc_dir)
    if h is not None and "level" in h:
        flagged = str(int((h["level"] == "flag").sum()))
        sub = f"{int((h['level'] == 'watch').sum())} on watch &middot; of {int(h['level'].isin(['ok', 'watch', 'flag']).sum())} checkable"
    stats.append((flagged, "stations flagged", sub))
    return stats


CSS = Path(__file__).with_name("dashboard.css").read_text(encoding="utf-8")


def history_html(proc_dir: Path = PROC_DIR) -> tuple[str, str]:
    """The 2015-2025 panels: (network audit, seasons). Empty strings when the backfill has not been run here."""
    master = _read("historical/station_master.csv", proc_dir)
    audit = _read("historical/station_year_audit.csv", proc_dir)
    league = _read("historical/city_league.csv", proc_dir)
    qc = _read("historical/silver_qc_summary.csv", proc_dir)
    comp = _read("historical/completeness_state_month.csv", proc_dir)
    delhi = _read("historical/delhi_pm25_daily.csv", proc_dir)
    fires = _read("historical/fire_daily.csv", proc_dir)
    if all(x is None for x in (master, audit, league, qc, comp, delhi, fires)):
        return (
            "",
            "",
        )  # the backfill has not been run on this machine: show nothing rather than a page of "not available"
    local = proc_dir.parent / "historical"
    count = lambda sub, pat: len(list((local / sub).glob(pat))) if (local / sub).exists() else 0  # noqa: E731
    sources = [
        (
            "CPCB station files, 15-minute",
            count("bronze/cpcb", "cpcb-air-quality-*.parquet"),
            11,
            "One file per year, 2015 to 2025, from the CPCB data repository.",
        ),
        (
            "NASA FIRMS archive",
            count("firms", "firms_*.csv"),
            19,
            "October and November, Suomi NPP from 2015 and NOAA-20 from 2018.",
        ),
        (
            "ERA5 history (winds, rain)",
            count("era5", "era5_*.nc"),
            6,
            "925 hPa winds, boundary-layer height, temperature and hourly rain for October and November, 2015 to 2025.",
        ),
    ]
    years = sorted(int(y) for y in audit["year"].unique()) if audit is not None and not audit.empty else []
    hy = years[-1] if years else 0
    season_years = sorted({int(str(d)[:4]) for d in delhi["date"]}) if delhi is not None and not delhi.empty else []
    n_audited = int(audit[audit["year"] == hy]["level"].isin(["ok", "watch", "flag"]).sum()) if hy else 0
    n_total = int((audit["year"] == hy).sum()) if hy else 0
    n_flag = int((audit[audit["year"] == hy]["level"] == "flag").sum()) if hy else 0
    india = f"""<section class="card" id="india"><h2>India, 2015 to 2025: the station network</h2>
<p class="muted" style="margin-top:-6px">A pan-India backfill of the CPCB station network, run through the same cleaning and neighbour checks as the live data.</p>
<div class="sub-h">Backfill health</div>{dh.backfill_html(qc, sources)}
<div class="note">Early years are thin: there were few continuous stations before 2018, so a season before then rests on 5 to 7 Delhi stations. Station counts are
shown on every table so that a quiet year is not mistaken for a clean one.</div>

<div class="sub-h">How much of each month was reported</div><div class="scroll">{dh.completeness_matrix_svg(comp)}</div>

<div class="sub-h">Station integrity across India, {hy}</div>
<div class="split"><div>{dh.india_map_svg(master, audit, hy)}</div>
<div><div class="sub-h">Cities with the most flagged hours, {hy}</div>{dh.league_html(league, hy)}</div></div>
<div class="note warn"><b>Read with care.</b> A flag means "have someone look", not "faulty": a station beside a road or kiln legitimately differs from its neighbours.
Only {n_audited} of the {n_total} stations reporting in {hy} could be checked at all, because the test compares each station with others within 25 km and many
stations have none. Of those {n_audited}, {n_flag} carry a flag, which needs just one stuck-sensor run or one sustained departure, so most flags are brief:
"hours flagged" is the share of a station&rsquo;s reported hours inside such an episode, and is a few percent even in the worst cities. "Days flagged" counts days instead: a day fails when at least 6 of its hours sit inside such an episode, as a share of the days the station reported anything. The two agree closely (in 2025, 0.5% of station-days against 0.4% of station-hours), because most episodes are short.</div>

<div class="sub-h">Stations that drifted against their neighbours</div>{dh.drift_watchlist_html(audit, master)}
<div class="note">Confirmed means the slope survived the multiple-testing correction and was large enough to matter. The shift is the straight-line change over that
year&rsquo;s days, so there is no single start date to give. Cleared means the station was audited in a later year and was not drifting; unresolved means it
is still drifting in the latest year or has no later data. A station can drift because it was moved, recalibrated or re-sited, which the data cannot tell
apart from a failing sensor.</div>
</section>"""
    rep_path = proc_dir / "historical" / "stubble_replication_summary.json"
    replication = dh.replication_html(
        _read("historical/stubble_replication.csv", proc_dir),
        json.loads(rep_path.read_text(encoding="utf-8")) if rep_path.exists() else None,
        _result_2026(proc_dir),
    )
    seasons = f"""<section class="card" id="seasons"><h2>Delhi, ten burning seasons</h2>
<div class="sub-h">Delhi in each burning season</div><div class="scroll">{dh.season_multiples_svg(delhi, fires, season_years)}</div>
<div class="note">Descriptive only. These panels do not control for rain or wind, so a season with more fires and higher PM2.5 shows nothing about cause.
Fire detections fall from about 100,000 a season around 2021 to under 15,000 in 2025 in this region.</div>

<div class="sub-h">Does the stubble signal repeat across seasons?</div>{replication}
</section>"""
    return india, seasons


def _result_2026(proc_dir) -> dict | None:
    path = proc_dir / "historical" / "stubble_2026_result.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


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
