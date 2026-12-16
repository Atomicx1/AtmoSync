"""
AtmoSync Cross-Zone Thermal Lag & Correlation Analytics Engine
Author: Vikram Raj (Team Lead)
Ref: ITS/DA/1721
"""

import os
import sys
from pathlib import Path
import pandas as pd

SRC_DIR = str(Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import PROCESSED_DATA_FILE, CORRELATION_REPORT_PATH, MAX_THERMAL_LAG_HOURS

CORRELATION_REPORT_FILE = CORRELATION_REPORT_PATH


def compute_zone_correlations(
    input_path: str = PROCESSED_DATA_FILE,
    output_path: str = CORRELATION_REPORT_PATH,
    max_lag_hours: int = MAX_THERMAL_LAG_HOURS,
) -> pd.DataFrame:
    """Computes pairwise Pearson temperature/humidity correlations and optimal thermal lag across zones."""
    df = pd.read_csv(input_path)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values(["timestamp", "zone_id"]).reset_index(drop=True)

    temp_pivot = df.pivot(index="timestamp", columns="zone_id", values="temperature_c")
    hum_pivot = df.pivot(index="timestamp", columns="zone_id", values="humidity_pct")
    zones = sorted(temp_pivot.columns.tolist())

    rows = []
    for source_zone in zones:
        for target_zone in zones:
            if source_zone == target_zone:
                continue

            temp_corr = temp_pivot[source_zone].corr(temp_pivot[target_zone])
            hum_corr = hum_pivot[source_zone].corr(hum_pivot[target_zone])
            temp_hum_inverse_corr = temp_pivot[source_zone].corr(hum_pivot[target_zone])

            best_lag = 0
            best_lag_corr = temp_corr
            for lag in range(1, max_lag_hours + 1):
                shifted_corr = temp_pivot[source_zone].corr(temp_pivot[target_zone].shift(-lag))
                if pd.notna(shifted_corr) and shifted_corr > best_lag_corr:
                    best_lag_corr = shifted_corr
                    best_lag = lag

            rows.append(
                {
                    "source_zone": source_zone,
                    "target_zone": target_zone,
                    "temp_pearson_corr": round(float(temp_corr), 4),
                    "humidity_pearson_corr": round(float(hum_corr), 4),
                    "temp_humidity_cross_corr": round(float(temp_hum_inverse_corr), 4),
                    "optimal_thermal_lag_hrs": int(best_lag),
                    "lagged_temp_corr": round(float(best_lag_corr), 4),
                }
            )

    result_df = pd.DataFrame(rows).sort_values(
        by=["temp_pearson_corr", "lagged_temp_corr"], ascending=False
    ).reset_index(drop=True)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    result_df.to_csv(output_path, index=False)
    return result_df


if __name__ == "__main__":
    corr_df = compute_zone_correlations()
    print(f"Generated {len(corr_df)} cross-zone correlation pairs -> {CORRELATION_REPORT_PATH}")
