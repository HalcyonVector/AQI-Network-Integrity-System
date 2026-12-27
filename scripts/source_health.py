"""How fresh each data source is."""

from __future__ import annotations

import glob
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from dashboard_config import RAW_DIR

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
