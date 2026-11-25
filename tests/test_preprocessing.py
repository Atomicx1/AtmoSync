"""
Unit Tests for AtmoSync Micro-Climate Preprocessing & UHI Delta Pipeline
Author: Vikram Raj (Team Lead)
Branch: member-vikram-lead
Ref: ITS/DA/1721
"""

import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = str(ROOT_DIR / "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import RAW_DATA_FILE
from preprocessing import load_and_clean_telemetry


@pytest.fixture
def sample_raw_telemetry(tmp_path):
    """Creates a multi-hour, 3-zone raw telemetry CSV with a missing value and a statistical heat spike."""
    base_cols = list(pd.read_csv(RAW_DATA_FILE, nrows=1).columns)

    def make_row(ts, zone, temp, hum, press, solar):
        row = {col: 0.0 for col in base_cols}
        row.update(
            {
                "timestamp": ts,
                "zone_id": zone,
                "temperature_c": temp,
                "humidity_pct": hum,
                "pressure_hpa": press,
                "solar_irradiance_wm2": solar,
            }
        )
        return row

    rows = []
    # 12 baseline hours so z-score heat anomaly detection has a stable distribution
    for h in range(12):
        ts = f"2026-11-10 {h:02d}:00:00"
        rows.append(make_row(ts, "Zone_Urban_Core", 26.0, 50.0, 1012.0, 300.0))
        rows.append(make_row(ts, "Zone_Suburban_East", 24.5, 54.0, 1012.3, 290.0))
        rows.append(make_row(ts, "Zone_Rural_Boundary", 23.0, 60.0, 1012.8, 280.0))

    # Hour 14: Urban Core is +4.5 C hotter than Rural Boundary; Suburban has NaN temp to test interpolation
    rows.extend(
        [
            make_row("2026-11-10 14:00:00", "Zone_Urban_Core", 34.5, 40.0, 1011.2, 780.0),
            make_row("2026-11-10 14:00:00", "Zone_Suburban_East", np.nan, 48.0, 1012.0, 760.0),
            make_row("2026-11-10 14:00:00", "Zone_Rural_Boundary", 30.0, 55.0, 1013.1, 750.0),
            # Hour 15: Extreme heat spike (48.0 C) in Urban Core to verify z-score anomaly flagging
            make_row("2026-11-10 15:00:00", "Zone_Urban_Core", 48.0, 25.0, 1009.0, 860.0),
            make_row("2026-11-10 15:00:00", "Zone_Suburban_East", 31.0, 47.0, 1011.9, 770.0),
            make_row("2026-11-10 15:00:00", "Zone_Rural_Boundary", 29.5, 56.0, 1013.4, 740.0),
        ]
    )

    raw_csv = tmp_path / "raw_test.csv"
    out_csv = tmp_path / "processed_test.csv"
    pd.DataFrame(rows, columns=base_cols).to_csv(raw_csv, index=False)
    return str(raw_csv), str(out_csv)


def test_load_and_clean_telemetry_computes_uhi_and_cleans_nulls(sample_raw_telemetry):
    raw_csv, out_csv = sample_raw_telemetry
    df = load_and_clean_telemetry(input_path=raw_csv, output_path=out_csv)

    assert not df.empty
    assert Path(out_csv).exists()
    assert df["temperature_c"].isna().sum() == 0
    assert "uhi_delta_c" in df.columns
    assert "is_heat_anomaly" in df.columns

    # Verify UHI delta at 14:00:00 for Urban Core (34.5 - 30.0 = 4.5)
    t1_urban = df[
        (df["timestamp"].astype(str).str.contains("14:00:00"))
        & (df["zone_id"] == "Zone_Urban_Core")
    ].iloc[0]
    assert pytest.approx(t1_urban["uhi_delta_c"], abs=0.05) == 4.5

    # Verify heat anomaly flagged on the 48.0 C spike
    t2_urban = df[
        (df["timestamp"].astype(str).str.contains("15:00:00"))
        & (df["zone_id"] == "Zone_Urban_Core")
    ].iloc[0]
    assert bool(t2_urban["is_heat_anomaly"]) is True


def test_load_and_clean_telemetry_missing_file():
    with pytest.raises(FileNotFoundError):
        load_and_clean_telemetry(input_path="missing_raw_telemetry.csv")
