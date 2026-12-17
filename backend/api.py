"""
AtmoSync FastAPI REST Backend & Telemetry Command Center Server
Author: Vikram Raj (Team Lead)
Ref: ITS/DA/1721
"""

import os
import shutil
import sys
from pathlib import Path
from typing import Optional
import pandas as pd
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    RUNTIME_DIR = Path(sys.executable).parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parents[1]
    RUNTIME_DIR = BUNDLE_DIR

SRC_DIR = str(BUNDLE_DIR / "src")
FRONTEND_DIR = BUNDLE_DIR / "frontend"

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import PROCESSED_DATA_FILE, RAW_DATA_FILE, MICROCLIMATE_ZONES
import ingestion
from preprocessing import load_and_clean_telemetry
from analytics.arbitrage import compute_thermal_arbitrage, ARBITRAGE_REPORT_FILE
from analytics.correlation import compute_zone_correlations, CORRELATION_REPORT_FILE
from analytics.forecasting import forecast_zone_heat_risk, RISK_SUMMARY_REPORT_FILE

app = FastAPI(
    title="AtmoSync Telemetry API",
    description="Urban Micro-Climate Telemetry, UHI Delta & Thermal Arbitrage Engine (ITS/DA/1721)",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _seed_bundled_file(rel_path: str, target_path: str) -> None:
    bundled = BUNDLE_DIR / rel_path
    if not os.path.exists(target_path) and bundled.exists():
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        shutil.copy2(bundled, target_path)


def ensure_artifacts() -> None:
    """Ensures raw, processed, and analytical CSV artifacts exist before serving."""
    _seed_bundled_file("data/raw/raw_microclimate_zones.csv", RAW_DATA_FILE)
    _seed_bundled_file("data/processed/processed_microclimate_zones.csv", PROCESSED_DATA_FILE)
    _seed_bundled_file("reports/arbitrage_recommendations.csv", ARBITRAGE_REPORT_FILE)
    _seed_bundled_file("reports/zone_correlations.csv", CORRELATION_REPORT_FILE)
    _seed_bundled_file("reports/zone_risk_summary.csv", RISK_SUMMARY_REPORT_FILE)

    if not os.path.exists(RAW_DATA_FILE):
        getattr(ingestion, 'generate_microclimate_telemetry', getattr(ingestion, 'main', lambda: None))()
    if not os.path.exists(PROCESSED_DATA_FILE):
        load_and_clean_telemetry()
    if not os.path.exists(ARBITRAGE_REPORT_FILE):
        compute_thermal_arbitrage()
    if not os.path.exists(CORRELATION_REPORT_FILE):
        compute_zone_correlations()
    if not os.path.exists(RISK_SUMMARY_REPORT_FILE):
        forecast_zone_heat_risk()


@app.get("/")
def serve_dashboard():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/overview")
def get_overview(
    zones: Optional[str] = Query(default=None, description="Comma-separated zone IDs"),
    uhi_threshold: float = Query(default=2.5, ge=0.5, le=6.0),
):
    ensure_artifacts()
    df = pd.read_csv(PROCESSED_DATA_FILE)
    selected = [z.strip() for z in zones.split(",") if z.strip()] if zones else sorted(df["zone_id"].unique())
    filtered = df[df["zone_id"].isin(selected)].copy()

    arb_df = compute_thermal_arbitrage(uhi_threshold_c=uhi_threshold)
    if not arb_df.empty:
        arb_df = arb_df[arb_df["zone_id"].isin(selected)].copy()
        arb_df["timestamp"] = arb_df["timestamp"].astype(str)

    corr_df = pd.read_csv(CORRELATION_REPORT_FILE)
    corr_df = corr_df[
        corr_df["source_zone"].isin(selected) & corr_df["target_zone"].isin(selected)
    ]

    risk_df = pd.read_csv(RISK_SUMMARY_REPORT_FILE)
    risk_df = risk_df[risk_df["zone_id"].isin(selected)]

    series_by_zone = {}
    for z_id, z_df in filtered.groupby("zone_id"):
        z_sorted = z_df.sort_values("timestamp")
        series_by_zone[z_id] = {
            "name": MICROCLIMATE_ZONES.get(z_id, {}).get("name", z_id),
            "timestamps": z_sorted["timestamp"].astype(str).tolist(),
            "temperature_c": z_sorted["temperature_c"].round(2).tolist(),
            "humidity_pct": z_sorted["humidity_pct"].round(2).tolist(),
            "uhi_delta_c": z_sorted["uhi_delta_c"].round(2).tolist(),
        }

    zone_cards = []
    for z_id in selected:
        z_sub = filtered[filtered["zone_id"] == z_id]
        meta = MICROCLIMATE_ZONES.get(z_id, {})
        if z_sub.empty:
            continue
        zone_cards.append(
            {
                "zone_id": z_id,
                "name": meta.get("name", z_id),
                "description": meta.get("description", ""),
                "lat": meta.get("lat", 28.6139),
                "lon": meta.get("lon", 77.2090),
                "avg_temp_c": round(float(z_sub["temperature_c"].mean()), 2),
                "max_temp_c": round(float(z_sub["temperature_c"].max()), 2),
                "avg_humidity_pct": round(float(z_sub["humidity_pct"].mean()), 2),
                "avg_uhi_delta_c": round(float(z_sub["uhi_delta_c"].mean()), 2),
                "max_uhi_delta_c": round(float(z_sub["uhi_delta_c"].max()), 2),
                "anomalies": int(z_sub["is_heat_anomaly"].sum()),
            }
        )

    kpis = {
        "peak_temp_c": round(float(filtered["temperature_c"].max()), 2) if not filtered.empty else 0.0,
        "max_uhi_delta_c": round(float(filtered["uhi_delta_c"].max()), 2) if not filtered.empty else 0.0,
        "arbitrage_windows": int(len(arb_df)),
        "avg_cooling_saving_pct": round(float(arb_df["est_cooling_saving_pct"].mean()), 2)
        if not arb_df.empty
        else 0.0,
        "total_records": int(len(filtered)),
    }

    return JSONResponse(
        {
            "kpis": kpis,
            "zones": zone_cards,
            "series": series_by_zone,
            "arbitrage": arb_df.head(150).to_dict(orient="records"),
            "correlations": corr_df.to_dict(orient="records"),
            "forecast": risk_df.to_dict(orient="records"),
        }
    )


@app.post("/api/recompute")
def recompute_pipeline():
    """Re-runs preprocessing, arbitrage, correlation, and forecast modules on demand."""
    load_and_clean_telemetry()
    compute_thermal_arbitrage()
    compute_zone_correlations()
    forecast_zone_heat_risk()
    return {"status": "ok", "message": "All analytical reports refreshed."}


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


