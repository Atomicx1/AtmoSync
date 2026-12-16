"""
Unit Tests for AtmoSync Cross-Zone Correlation & Thermal Lag Module
Author: Vikram Raj (Team Lead)
Ref: ITS/DA/1721
"""

import pandas as pd
import pytest
from src.analytics.correlation import compute_zone_correlations


@pytest.fixture
def sample_processed_csv(tmp_path):
    timestamps = pd.date_range("2026-11-01 00:00:00", periods=48, freq="h")
    records = []
    for i, ts in enumerate(timestamps):
        base_temp = 26.0 + 4.0 * ((i % 24) / 23.0)
        records.extend(
            [
                {
                    "timestamp": ts,
                    "zone_id": "Zone_Urban_Core",
                    "temperature_c": round(base_temp + 3.2, 2),
                    "humidity_pct": round(52.0 - (i % 12), 2),
                    "uhi_delta_c": 3.2,
                    "is_heat_anomaly": False,
                },
                {
                    "timestamp": ts,
                    "zone_id": "Zone_Rural_Boundary",
                    "temperature_c": round(base_temp, 2),
                    "humidity_pct": round(64.0 - (i % 12), 2),
                    "uhi_delta_c": 0.0,
                    "is_heat_anomaly": False,
                },
            ]
        )
    csv_file = tmp_path / "processed_sample.csv"
    pd.DataFrame(records).to_csv(csv_file, index=False)
    return str(csv_file)


def test_compute_zone_correlations_schema_and_bounds(sample_processed_csv, tmp_path):
    report_path = str(tmp_path / "zone_correlations.csv")
    df = compute_zone_correlations(input_path=sample_processed_csv, output_path=report_path)

    expected_cols = {
        "source_zone",
        "target_zone",
        "temp_pearson_corr",
        "humidity_pearson_corr",
        "temp_humidity_cross_corr",
        "optimal_thermal_lag_hrs",
        "lagged_temp_corr",
    }
    assert expected_cols.issubset(set(df.columns))
    assert len(df) == 2
    assert df["temp_pearson_corr"].between(-1.0, 1.0).all()
    assert df["optimal_thermal_lag_hrs"].between(0, 3).all()
