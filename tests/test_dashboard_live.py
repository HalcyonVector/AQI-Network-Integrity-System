import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import dashboard_colour as dc
import dashboard_live as live
import dashboard_theme as th
import pandas as pd


def _contrast(a, b):
    def luminance(colour):
        parts = [v / 255 for v in dc.rgb(colour)]
        r, g, b_ = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b_

    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_ramp_hits_its_stops_and_has_no_jump_at_a_limit():
    assert all(dc.ramp(v) == c for v, c in dc.RAMP)
    assert dc.ramp(-5) == dc.RAMP[0][1] and dc.ramp(999) == dc.RAMP[-1][1]
    for limit in (30, 60, 90, 120, 250):
        below, above = dc.rgb(dc.ramp(limit - 0.5)), dc.rgb(dc.ramp(limit + 0.5))
        assert max(abs(x - y) for x, y in zip(below, above)) < 8


def test_numbers_on_the_ramp_and_text_on_the_haze_stay_readable():
    for v in range(0, 331, 5):
        ink = "#ffffff" if v > dc.DARK_FROM else "#1a2029"
        assert _contrast(ink, dc.ramp(v)) >= 3.5
    for pm in range(0, 401, 20):
        assert _contrast("#453b40", th.ground_haze(pm)) >= 4.5


def test_calendar_leaves_missing_days_empty_and_counts_days_over_the_limit():
    d = pd.DataFrame({"date": ["2026-11-01", "2026-11-03"], "median_pm25": [40.0, 80.0]})
    out = live.calendar_html(d, "median_pm25", "India")
    assert "02 Nov: no data" in out and "1 of 2 days over 60" in out
    # 1 Nov 2026 is a Sunday, so it closes the first week and the 3rd opens the next column
    assert "grid-area:8/2;" in out and "grid-area:3/3;" in out
    assert live.calendar_html(None, "median_pm25", "India") == ""


def test_worst_cities_are_sorted_and_escaped():
    d = pd.DataFrame(
        {
            "city": ["Low", "<b>High"],
            "state": ["S", "S"],
            "stations": [2, 3],
            "pm25": [50.0, 150.0],
            "worst": [60.0, 400.0],
        }
    )
    out = live.worst_cities_html(d)
    assert out.index("&lt;b&gt;High") < out.index("Low") and "<b>High" not in out
    assert "width:50.0%" in out  # a worst station past the end of the scale stops at the edge
    assert "not available" in live.worst_cities_html(None)


def test_trust_counts_every_station_and_escapes_names():
    status = pd.DataFrame(
        {
            "name": ["A <i>", "B", "C", "D"],
            "level": ["flag", "watch", "ok", "none"],
            "reason": ["drifting (x)", "", "", ""],
        }
    )
    out = live.trust_html(status, None)
    assert "Of 4 stations, 1 agree" in out and "1 are flagged" in out and "A &lt;i&gt;" in out and "A <i>" not in out
    assert out.count(" title=") == 4 and "stuck" not in out
    assert live.trust_html(None, None) == ""


def test_stuck_sensor_breaks_the_line_over_missing_hours():
    hours = pd.date_range("2026-09-24 12:00", "2026-09-26 12:00", freq="h")
    d = pd.concat(
        pd.DataFrame({"hour_start_ist": hours.astype(str), "station": s, "pm25_measured": 20.0})
        for s in ("JNU, Delhi - DPCC", "Other", "Third")
    )
    d = d[~((d["station"] == "JNU, Delhi - DPCC") & (d["hour_start_ist"] == "2026-09-25 15:00:00"))]
    out = live.stuck_sensor_html(d)
    sensor = out[out.index("<path", out.index('class="net"')) :]
    assert sensor[: sensor.index("/>")].count("M") == 2
    assert live.stuck_sensor_html(d[d["station"] == "Other"]) == ""
