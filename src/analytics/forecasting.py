"""
AtmoSync Diurnal Peak Heat Forecasting & Zone Risk Classification Engine
Author: Vikram Raj (Team Lead)
Ref: ITS/DA/1721
"""

import os
import sys
from pathlib import Path
import numpy as np
import pandas as pd

SRC_DIR = str(Path(__file__).resolve().parents[1])
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import (
    PROCESSED_DATA_FILE,
    RISK_SUMMARY_REPORT_PATH,
    HIGH_RISK_UHI_THRESHOLD_C,
    CRITICAL_RISK_TEMP_C,
)

RISK_SUMMARY_REPORT_FILE = RISK_SUMMARY_REPORT_PATH


def classify_heat_risk(predicted_temp_c: float, predicted_uhi_delta_c: float) -> str:
    """Assigns operational heat risk tier based on predicted temperature and UHI intensity."""
    if predicted_temp_c >= CRITICAL_RISK_TEMP_C or predicted_uhi_delta_c >= 4.0:
        return "Critical"
    if predicted_uhi_delta_c >= HIGH_RISK_UHI_THRESHOLD_C or predicted_temp_c >= 31.5:
        return "High"
    if predicted_uhi_delta_c >= 1.5 or predicted_temp_c >= 28.5:
        return "Moderate"
    return "Low"


def forecast_zone_heat_risk(
    input_path: str = PROCESSED_DATA_FILE,
    output_path: str = RISK_SUMMARY_REPORT_PATH,
) -> pd.DataFrame:
    """Forecasts next-24h peak thermal windows per zone using diurnal profile + recent drift."""
    df = pd.read_csv(input_path)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values(["zone_id", "timestamp"]).reset_index(drop=True)
    df["hour_of_day"] = df["timestamp"].dt.hour

    summary_rows = []
    for zone_id, zone_df in df.groupby("zone_id"):
        hourly_profile = (
            zone_df.groupby("hour_of_day", as_index=False)
            .agg(
                mean_temp_c=("temperature_c", "mean"),
                mean_humidity_pct=("humidity_pct", "mean"),
                mean_uhi_delta_c=("uhi_delta_c", "mean"),
            )
            .sort_values("hour_of_day")
        )

        # Estimate recent 24h drift vs historical mean to adjust forecast baseline
        recent_slice = zone_df.tail(24)
        temp_drift = float(recent_slice["temperature_c"].mean() - zone_df["temperature_c"].mean())
        uhi_drift = float(recent_slice["uhi_delta_c"].mean() - zone_df["uhi_delta_c"].mean())

        hourly_profile["predicted_temp_c"] = hourly_profile["mean_temp_c"] + (0.5 * temp_drift)
        hourly_profile["predicted_uhi_delta_c"] = hourly_profile["mean_uhi_delta_c"] + (0.5 * uhi_drift)

        peak_row = hourly_profile.loc[hourly_profile["predicted_temp_c"].idxmax()]
        pred_temp = round(float(peak_row["predicted_temp_c"]), 2)
        pred_uhi = round(float(peak_row["predicted_uhi_delta_c"]), 2)
        pred_hum = round(float(peak_row["mean_humidity_pct"]), 2)
        peak_hr = int(peak_row["hour_of_day"])

        high_risk_hours = int(
            (
                (hourly_profile["predicted_uhi_delta_c"] >= HIGH_RISK_UHI_THRESHOLD_C)
                | (hourly_profile["predicted_temp_c"] >= CRITICAL_RISK_TEMP_C)
            ).sum()
        )

        summary_rows.append(
            {
                "zone_id": zone_id,
                "peak_hour_24h": f"{peak_hr:02d}:00",
                "predicted_peak_temp_c": pred_temp,
                "predicted_peak_uhi_delta_c": pred_uhi,
                "expected_humidity_pct": pred_hum,
                "high_risk_hours_per_day": high_risk_hours,
                "risk_level": classify_heat_risk(pred_temp, pred_uhi),
            }
        )

    risk_df = pd.DataFrame(summary_rows).sort_values(
        by=["predicted_peak_uhi_delta_c", "predicted_peak_temp_c"], ascending=False
    ).reset_index(drop=True)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    risk_df.to_csv(output_path, index=False)
    return risk_df


if __name__ == "__main__":
    summary = forecast_zone_heat_risk()
    print(f"Generated zone risk forecast for {len(summary)} zones -> {RISK_SUMMARY_REPORT_PATH}")
