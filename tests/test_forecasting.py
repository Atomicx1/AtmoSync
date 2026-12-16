"""
Unit Tests for AtmoSync Peak Heat Forecasting & Risk Classification
Author: Vikram Raj (Team Lead)
Ref: ITS/DA/1721
"""

import pandas as pd
import pytest
from src.analytics.forecasting import classify_heat_risk, forecast_zone_heat_risk


def test_classify_heat_risk_tiers():
    assert classify_heat_risk(35.0, 2.0) == "Critical"
    assert classify_heat_risk(30.0, 4.2) == "Critical"
    assert classify_heat_risk(32.0, 2.2) == "High"
    assert classify_heat_risk(29.0, 1.8) == "Moderate"
    assert classify_heat_risk(25.0, 0.3) == "Low"


def test_forecast_zone_heat_risk_output(tmp_path):
    timestamps = pd.date_range("2026-11-01 00:00:00", periods=48, freq="h")
    rows = []
    for i, ts in enumerate(timestamps):
        hr = ts.hour
        hot_temp = 27.0 + (7.5 if 13 <= hr <= 16 else 1.0)
        rows.append(
            {
                "timestamp": ts,
                "zone_id": "Zone_Urban_Core",
                "temperature_c": hot_temp,
                "humidity_pct": 48.0,
                "uhi_delta_c": 4.1 if 13 <= hr <= 16 else 1.2,
                "is_heat_anomaly": False,
            }
        )
        rows.append(
            {
                "timestamp": ts,
                "zone_id": "Zone_Rural_Boundary",
                "temperature_c": 24.5,
                "humidity_pct": 66.0,
                "uhi_delta_c": 0.0,
                "is_heat_anomaly": False,
            }
        )

    in_csv = tmp_path / "processed.csv"
    out_csv = tmp_path / "zone_risk_summary.csv"
    pd.DataFrame(rows).to_csv(in_csv, index=False)

    df = forecast_zone_heat_risk(input_path=str(in_csv), output_path=str(out_csv))
    assert len(df) == 2
    urban_row = df[df["zone_id"] == "Zone_Urban_Core"].iloc[0]
    assert urban_row["risk_level"] == "Critical"
    assert urban_row["high_risk_hours_per_day"] >= 4
