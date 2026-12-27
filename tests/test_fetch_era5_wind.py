import logging
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fetch_era5_wind  # noqa: E402


@pytest.fixture
def logger():
    log = logging.getLogger("test_fetch_era5_wind")
    log.addHandler(logging.NullHandler())
    return log


def make_dataset(u10, v10, expver=None):
    lat = [28.5, 29.0]
    lon = [77.0, 77.5]
    time = pd.to_datetime(["2026-09-10T00:00", "2026-09-10T03:00"])

    if expver is None:
        data = {
            "u10": (["time", "latitude", "longitude"], np.full((2, 2, 2), u10)),
            "v10": (["time", "latitude", "longitude"], np.full((2, 2, 2), v10)),
        }
        coords = {"time": time, "latitude": lat, "longitude": lon}
    else:
        data = {
            "u10": (["time", "expver", "latitude", "longitude"], np.full((2, len(expver), 2, 2), u10)),
            "v10": (["time", "expver", "latitude", "longitude"], np.full((2, len(expver), 2, 2), v10)),
        }
        coords = {"time": time, "expver": expver, "latitude": lat, "longitude": lon}

    return xr.Dataset(data, coords=coords)


def test_dataset_to_dataframe_computes_speed_and_direction(logger):
    # Wind blowing due south: u=0, v=-5 m/s -- i.e. FROM the north.
    ds = make_dataset(u10=0.0, v10=-5.0)
    df = fetch_era5_wind.dataset_to_dataframe(ds, logger)

    assert not df.empty
    assert (df["wind_speed_ms"].round(1) == 5.0).all()
    assert (df["wind_from_deg"].round(0) == 0.0).all()  # from the north


def test_dataset_to_dataframe_wind_from_east(logger):
    # u=-5 (blowing westward), v=0 -- wind is FROM the east (90 deg).
    ds = make_dataset(u10=-5.0, v10=0.0)
    df = fetch_era5_wind.dataset_to_dataframe(ds, logger)
    assert (df["wind_from_deg"].round(0) == 90.0).all()


def test_dataset_to_dataframe_collapses_expver_dimension(logger):
    # ERA5T responses can carry an expver dimension (preliminary vs final), where
    # only ONE expver slice has real data at a given point/time (the other is NaN)
    # -- must collapse to that single real value in a flat per-point result, not
    # leave duplicate rows per expver or average a real value against a NaN.
    ds = make_dataset(u10=3.0, v10=4.0, expver=["0001", "0005"])
    ds["u10"].values[:, 1, :, :] = np.nan  # expver=0005 (index 1) has no data
    ds["v10"].values[:, 1, :, :] = np.nan

    df = fetch_era5_wind.dataset_to_dataframe(ds, logger)
    assert "expver" not in df.columns
    # 2 times x 2 lat x 2 lon = 8 rows, NOT doubled by the 2 expver values
    assert len(df) == 8
    assert (df["u10_ms"] == 3.0).all()
    assert (df["v10_ms"] == 4.0).all()


def test_dataset_to_dataframe_handles_real_cds_layout(logger):
    # Mirrors the real CDS NetCDF found on the first live run: time coordinate is
    # `valid_time` (not `time`), and `expver` is a plain per-timestep coordinate,
    # not a dimension. Previously every row was written with no timestamp.
    times = pd.to_datetime(["2026-10-05T00:00", "2026-10-05T03:00"])
    ds = xr.Dataset(
        {
            "u10": (["valid_time", "latitude", "longitude"], np.full((2, 2, 2), 1.0)),
            "v10": (["valid_time", "latitude", "longitude"], np.full((2, 2, 2), 2.0)),
        },
        coords={
            "valid_time": times,
            "expver": ("valid_time", ["0001", "0001"]),
            "latitude": [28.5, 28.75],
            "longitude": [77.0, 77.25],
        },
    )
    df = fetch_era5_wind.dataset_to_dataframe(ds, logger)
    assert "time" in df.columns
    assert df["time"].notna().all()
    assert df["time"].nunique() == 2
    assert len(df) == 8
    assert set(df["expver"]) == {"0001"}


def test_dataset_to_dataframe_raises_without_time_coordinate(logger):
    ds = xr.Dataset(
        {"u10": (["latitude", "longitude"], np.ones((2, 2))), "v10": (["latitude", "longitude"], np.ones((2, 2)))},
        coords={"latitude": [28.5, 28.75], "longitude": [77.0, 77.25]},
    )
    with pytest.raises(ValueError, match="time coordinate"):
        fetch_era5_wind.dataset_to_dataframe(ds, logger)


def test_dataset_to_dataframe_keeps_only_expected_columns(logger):
    ds = make_dataset(u10=1.0, v10=1.0)
    df = fetch_era5_wind.dataset_to_dataframe(ds, logger)
    expected = {"time", "latitude", "longitude", "u10_ms", "v10_ms", "wind_speed_ms", "wind_from_deg"}
    assert set(df.columns) == expected


def test_write_date_file_is_idempotent_and_named_by_observation_date(tmp_path, logger, monkeypatch):
    from datetime import datetime

    monkeypatch.setattr(fetch_era5_wind, "RAW_DATA_DIR", tmp_path)
    df = pd.DataFrame({"latitude": [28.5, 28.75], "u10_ms": [1.0, 2.0]})

    path1 = fetch_era5_wind.write_date_file(df, datetime(2026, 10, 5), logger)
    path2 = fetch_era5_wind.write_date_file(df, datetime(2026, 10, 5), logger)

    assert path1 == path2 == tmp_path / "era5_wind_2026-10-05.csv"
    assert len(pd.read_csv(path1)) == 2  # overwritten, not appended


def test_warn_if_partial_day_flags_incomplete_days_only(logger, caplog):
    from datetime import datetime

    full = pd.DataFrame({"time": pd.to_datetime([f"2026-10-05T{h:02d}:00" for h in range(0, 24, 3)])})
    partial = full.iloc[:5]
    with caplog.at_level(logging.WARNING, logger="test_fetch_era5_wind"):
        assert fetch_era5_wind.warn_if_partial_day(full, datetime(2026, 10, 5), logger) is False
        assert caplog.text == ""
        assert fetch_era5_wind.warn_if_partial_day(partial, datetime(2026, 10, 5), logger) is True
    assert "PARTIAL DAY 2026-10-05: 5 of 8" in caplog.text


# ---------------------------------------------------------------- boundary layer, temperature, 925 hPa


def _single_level_ds():
    times = pd.to_datetime(["2026-10-05T00:00", "2026-10-05T03:00"])
    shape = (2, 2, 2)
    return xr.Dataset(
        {
            "u10": (["valid_time", "latitude", "longitude"], np.full(shape, 1.0)),
            "v10": (["valid_time", "latitude", "longitude"], np.full(shape, 2.0)),
            "blh": (["valid_time", "latitude", "longitude"], np.full(shape, 850.0)),
            "t2m": (["valid_time", "latitude", "longitude"], np.full(shape, 300.0)),
        },
        coords={
            "valid_time": times,
            "expver": ("valid_time", ["0005", "0005"]),
            "latitude": [28.5, 28.75],
            "longitude": [77.0, 77.25],
        },
    )


def _pressure_ds(value_u=8.0, drop_point=False):
    times = pd.to_datetime(["2026-10-05T00:00", "2026-10-05T03:00"])
    shape = (2, 1, 2, 2)
    ds = xr.Dataset(
        {
            "u": (["valid_time", "pressure_level", "latitude", "longitude"], np.full(shape, value_u)),
            "v": (["valid_time", "pressure_level", "latitude", "longitude"], np.full(shape, 6.0)),
        },
        coords={"valid_time": times, "pressure_level": [925], "latitude": [28.5, 28.75], "longitude": [77.0, 77.25]},
    )
    return ds.isel(longitude=[0]) if drop_point else ds


def test_single_level_parsing_keeps_boundary_layer_height_and_temperature(logger):
    df = fetch_era5_wind.dataset_to_dataframe(_single_level_ds(), logger)
    assert {"blh_m", "t2m_k", "u10_ms", "v10_ms", "wind_speed_ms", "wind_from_deg", "expver"} <= set(df.columns)
    assert (df["blh_m"] == 850.0).all() and (df["t2m_k"] == 300.0).all()
    assert df["time"].nunique() == 2


def test_pressure_level_parsing_names_the_level_and_drops_the_dimension(logger):
    df = fetch_era5_wind.dataset_to_dataframe(_pressure_ds(), logger)
    assert {"u925_ms", "v925_ms"} <= set(df.columns)
    assert "pressure_level" not in df.columns and "wind_speed_ms" not in df.columns
    assert (df["u925_ms"] == 8.0).all() and len(df) == 8


def test_merge_levels_attaches_925hpa_wind_to_every_single_level_row(logger):
    single = fetch_era5_wind.dataset_to_dataframe(_single_level_ds(), logger)
    pressure = fetch_era5_wind.dataset_to_dataframe(_pressure_ds(), logger)
    merged = fetch_era5_wind.merge_levels(single, pressure, logger)
    assert len(merged) == len(single) == 8
    assert merged[["u925_ms", "v925_ms", "blh_m", "u10_ms"]].notna().all().all()


def test_merge_levels_refuses_to_write_holes_into_the_transport_wind(logger):
    single = fetch_era5_wind.dataset_to_dataframe(_single_level_ds(), logger)
    pressure = fetch_era5_wind.dataset_to_dataframe(_pressure_ds(drop_point=True), logger)  # grids disagree
    with pytest.raises(ValueError, match="925 hPa wind"):
        fetch_era5_wind.merge_levels(single, pressure, logger)


def test_a_run_stuck_waiting_for_cds_ends_itself(tmp_path):
    # The real main(), with a CDS client that never answers, as on 25-26 Dec 2026.
    code = f"""
import sys, time
from pathlib import Path
sys.path.insert(0, {str(Path(fetch_era5_wind.__file__).parent)!r})
import fetch_era5_wind as f
f.LOG_DIR = f.RAW_DATA_DIR = Path({str(tmp_path)!r})
f.stop_after.__defaults__ = (f.os._exit, 0.1)
class Stuck:
    def retrieve(self, *a): time.sleep(600)
f.build_client = Stuck
sys.argv = ["fetch", "--date", "2026-12-20", "--max-hours", "0.0003"]
f.main()
"""
    began = time.time()
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 1
    assert time.time() - began < 50
    assert "still waiting for CDS" in next(tmp_path.glob("*.log")).read_text(encoding="utf-8")
