import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import dashboard_theme as th


def test_haze_thickens_with_pm_and_distance():
    assert th.haze(0, 3) == 0
    assert th.haze(30, 2) < th.haze(90, 2) < th.haze(300, 2) < 1
    assert th.haze(90, 1) < th.haze(90, 3)


def test_category_follows_the_cpcb_breaks():
    assert [th.category(v)[1] for v in (30, 31, 90, 91, 250, 251)] == [
        "Good",
        "Satisfactory",
        "Moderate",
        "Poor",
        "Very poor",
        "Severe",
    ]


def test_panorama_covers_india_and_marks_a_missing_city():
    _, pano = th.panorama_html(pd.DataFrame({"city": ["Mumbai", "Delhi"], "pm25": [71.0, 97.0]}), 57)
    assert all(c[0] in pano for c in th.CITIES) and "Mumbai: PM2.5 71" in pano
    assert pano.count("no current reading") == 2 * (len(th.CITIES) - 2)  # title and aria-label


def test_header_renders_without_any_data():
    page = th.header_html("", "Built today.", [], None, None, None)
    assert "not available" in page and "no data" in page


def test_season_strip_leaves_missing_days_empty():
    d = pd.DataFrame({"date": ["2026-11-01", "2026-11-03"], "median_pm25": [40.0, 80.0]})
    out = th.season_strip_html(None, d)
    assert "02 Nov: no data" in out and "1 of 2 days over 60" in out


def _snap(n, at="13-12-2026 11:00:00"):
    return pd.DataFrame(
        {
            "city": ["Delhi"] * 2 + ["Mumbai"] + ["X"] * (n - 3),
            "last_update": at,
            "pm25_ugm3": [100.0, 140.0, 80.0] + [50.0] * (n - 3),
        }
    )


def test_header_prefers_a_fresh_snapshot_and_says_when_it_was_taken():
    nat = pd.DataFrame({"date": ["2026-12-09"], "median_pm25": [57.0]})
    full = pd.DataFrame({"city": ["Delhi", "Mumbai"], "pm25": [97.0, 71.0]})
    page = th.header_html("", "", [], None, nat, full, _snap(120))
    assert "24 hours to 13 Dec 2026, 11:00" in page and 'r-num">50<' in page and "to 09 Dec" in page
    assert "Delhi: PM2.5 120" in page and "Mumbai, Mumbai" not in page
    assert "Gateway of India, Mumbai: no current reading" in page  # one station is not a city average


def test_header_falls_back_when_the_snapshot_is_thin_or_older_than_the_full_day():
    nat = pd.DataFrame({"date": ["2026-12-09"], "median_pm25": [57.0]})
    full = pd.DataFrame({"city": ["Delhi"], "pm25": [97.0]})
    for snap in (None, _snap(20), _snap(120, "08-12-2026 11:00:00")):
        page = th.header_html("", "", [], None, nat, full, snap)
        assert "median station, 09 Dec 2026" in page and "Delhi: PM2.5 97" in page and "s-note" not in page


def test_snapshot_drops_stations_that_stopped_updating():
    d = pd.concat([_snap(120), _snap(120, "12-12-2026 11:00:00").assign(pm25_ugm3=400.0)])
    assert th.snapshot_levels(d)[0] == 50.0
