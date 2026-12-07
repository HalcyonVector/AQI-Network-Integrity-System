import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "historical"))
import stubble_2026_test as t  # noqa: E402


def full_wind():
    times = pd.date_range(t.WIND_FROM, t.WIND_TO, freq="3h")
    return pd.DataFrame({"time": times.astype(str), "u925_ms": 1.0, "v925_ms": 1.0})


def test_complete_wind_has_no_missing_steps():
    assert t.missing_wind_steps(full_wind()) == []


def test_a_gap_or_blank_925_wind_is_reported():
    w = full_wind()
    w.loc[3, "u925_ms"] = None
    assert len(t.missing_wind_steps(w.drop(index=10))) == 2


def test_missing_rain_days_cover_the_whole_window():
    rain = pd.DataFrame({"date": pd.date_range(t.FIRST, t.LAST).strftime("%Y-%m-%d")})
    assert t.missing_rain_days(rain) == []
    assert t.missing_rain_days(rain.iloc[:-2]) == ["2026-11-29", "2026-11-30"]
