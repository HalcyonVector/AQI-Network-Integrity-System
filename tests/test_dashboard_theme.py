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
    assert [th.category(v)[1] for v in (30, 31, 90, 91, 250, 251)] == ["Good", "Satisfactory", "Moderate", "Poor", "Very poor", "Severe"]


def test_panorama_covers_india_and_marks_a_missing_city():
    _, pano = th.panorama_html(pd.DataFrame({"city": ["Mumbai", "Delhi"], "pm25": [71.0, 97.0]}), 57)
    assert all(c[0] in pano for c in th.CITIES) and "Mumbai: PM2.5 71" in pano
    assert pano.count("no reading for the latest day") == 2 * (len(th.CITIES) - 2)  # title and aria-label


def test_header_renders_without_any_data():
    page = th.header_html("", "Built today.", [], None, None, None)
    assert "not available" in page and "no data" in page


def test_season_strip_leaves_missing_days_empty():
    d = pd.DataFrame({"date": ["2026-11-01", "2026-11-03"], "median_pm25": [40.0, 80.0]})
    out = th.season_strip_html(None, d)
    assert "02 Nov: no data" in out and "1 of 2 days over 60" in out
