"""The page's panels: source health, stations, stubble, the opening figures and history."""

from __future__ import annotations

import glob
import html
import json
from datetime import date
from pathlib import Path

import dashboard_historical as dh
import pandas as pd
from dashboard_charts import line_bar_svg
from dashboard_config import PROC_DIR, RAW_DIR
from source_health import EXPOSURE_COLUMNS, PM25_STANDARD, all_source_health, day_strip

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
