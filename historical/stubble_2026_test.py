"""The 2026 season's own pre-registered stubble test, as fixed in docs/STUBBLE_REPLICATION_PROTOCOL.md.

Same statistic as the 2015 to 2025 replication, on the live inputs: NOAA-20 and NOAA-21 near-real-time fires, 925 hPa
ERA5T winds, Delhi PM2.5 from the live OpenAQ pull with the stuck-sensor check, window 5 October to 30 November.

    python historical/stubble_2026_test.py --structure-only   # coverage and day counts; no association computed
    python historical/stubble_2026_test.py                    # the test (once; refuses to run again)

Writes data/processed/historical/stubble_2026_daily.csv and stubble_2026_result.json.
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "historical"))

import analyze_stubble_transport as st  # noqa: E402
import stubble_replication as rep  # noqa: E402
from qc import drop_flatlined_hours  # noqa: E402
from windfield import build_wind_field  # noqa: E402

FIRST, LAST = "2026-10-05", "2026-11-30"
WIND_FROM, WIND_TO = "2026-10-01 00:00", "2026-11-30 21:00"  # UTC; what the window needs, as in each past season
OUT = ROOT / "data" / "processed" / "historical"
RESULT = OUT / "stubble_2026_result.json"


def missing_wind_steps(wind_raw: pd.DataFrame) -> list[pd.Timestamp]:
    """3-hourly UTC steps the window needs that have no 925 hPa wind."""
    have = set(pd.to_datetime(wind_raw.dropna(subset=["u925_ms", "v925_ms"])["time"]))
    return [t for t in pd.date_range(WIND_FROM, WIND_TO, freq="3h") if t not in have]


def missing_rain_days(precip_daily: pd.DataFrame) -> list[str]:
    """Window dates without a complete rain record."""
    have = set(precip_daily["date"])
    return [d for d in pd.date_range(FIRST, LAST).strftime("%Y-%m-%d") if d not in have]


def season_inputs() -> tuple[pd.DataFrame, dict]:
    fires, wind_raw, openaq = st.load_fires(), st._read_many("era5_wind_*.csv"), st._read_many("openaq_hourly_*.csv")
    precip = st.delhi_daily_precip(st._read_many("era5_precip_*.csv"))
    gaps = {"wind_steps_missing": len(missing_wind_steps(wind_raw)), "rain_days_missing": missing_rain_days(precip)}
    openaq, _ = drop_flatlined_hours(openaq)
    station_city = {}
    for f in sorted(glob.glob(str(st.RAW_DIR / "cpcb_ncr_*.csv"))):
        d = pd.read_csv(f, usecols=["station", "city"])
        station_city.update(dict(zip(d["station"], d["city"])))
    wind = build_wind_field(wind_raw.dropna(subset=["u925_ms", "v925_ms"]), "u925_ms", "v925_ms")
    daily = st.baseline_fire_counts(fires)
    daily = daily.merge(st.delhi_daily_pm_and_wind(openaq, station_city), on="date", how="left")
    daily = daily.merge(st.delhi_daily_met(wind_raw), on="date", how="left")
    daily = daily.merge(precip, on="date", how="left")
    e = st.daily_exposure(st.advect_fires(fires, wind, speed_factor=1.0))
    daily = daily.merge(
        e.rename(columns={"hit_fires": "hit_fires_925", "hit_frp": "hit_frp_925"}), on="date", how="left"
    )
    for c in ("hit_fires_925", "hit_frp_925"):
        daily[c] = daily[c].fillna(0.0)
    daily["fires_near400_f"] = daily["fires_near400"].astype(float)
    daily = daily[(daily["date"] >= FIRST) & (daily["date"] <= LAST)].sort_values("date").reset_index(drop=True)
    return daily, {**gaps, "sources": sorted(fires["source"].unique())}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--structure-only", action="store_true")
    args = ap.parse_args()
    if RESULT.exists() and not args.structure_only:
        print(f"{RESULT.name} exists: the test is run once. Not running again.")
        return 1
    daily, info = season_inputs()
    dry = daily[daily["washout"] == False]  # noqa: E712  (no rain record is not rain-free)
    n_dry = len(dry.dropna(subset=["pm25_delhi", *st.MET_CONTROLS]))
    info.update(
        {
            "window_first": FIRST,
            "window_last": LAST,
            "days_in_window": len(daily),
            "days_with_pm": int(daily["pm25_delhi"].notna().sum()),
            "dry_days_with_pm": n_dry,
        }
    )
    print(json.dumps(info, indent=2))
    if args.structure_only:
        print("structure only: no association computed, nothing written")
        return 0
    if info["wind_steps_missing"] or info["rain_days_missing"]:
        print("Weather is incomplete for the window; not running.")
        return 1
    if n_dry < rep.MIN_DRY_DAYS:
        print("Fewer than the minimum rain-free days; not testable.")
        return 1
    main_stat, base, allday = (
        rep.partial_stat(dry, "hit_frp_925"),
        rep.partial_stat(dry, "fires_near400_f"),
        rep.partial_stat(daily, "hit_frp_925"),
    )
    result = {
        **info,
        "n": main_stat["n"],
        "rho": main_stat["rho"],
        "p_two_sided": main_stat["p_two_sided"],
        "p_one_sided": rep.one_sided_p(main_stat["p_two_sided"], main_stat["rho"]),
        "circ_p": main_stat["circ_p"],
        "baseline400_rho": base["rho"],
        "baseline400_p": base["p_two_sided"],
        "all_days_n": allday["n"],
        "all_days_rho": allday["rho"],
    }
    result = {k: (round(float(v), 5) if isinstance(v, (float, np.floating)) else v) for k, v in result.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    daily.to_csv(OUT / "stubble_2026_daily.csv", index=False)
    RESULT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
