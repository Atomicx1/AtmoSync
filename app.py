"""
AtmoSync Interactive Micro-Climate & Urban Heat Island (UHI) Dashboard
Author: Vikram Raj (Team Lead)
Ref: ITS/DA/1721
"""

import os
import subprocess
import sys
from pathlib import Path
import pandas as pd
import streamlit as st

# Ensure src/ is importable when running `streamlit run app.py`
ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = str(ROOT_DIR / "src")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from config import PROCESSED_DATA_FILE, RAW_DATA_FILE, MICROCLIMATE_ZONES
from preprocessing import load_and_clean_telemetry
from analytics.arbitrage import compute_thermal_arbitrage, ARBITRAGE_REPORT_FILE
from analytics.correlation import compute_zone_correlations, CORRELATION_REPORT_FILE
from analytics.forecasting import forecast_zone_heat_risk, RISK_SUMMARY_REPORT_FILE


st.set_page_config(
    page_title="AtmoSync | Micro-Climate & UHI Telemetry",
    page_icon="🌡️",
    layout="wide",
)


@st.cache_data
def load_pipeline_data():
    """Loads processed telemetry and all analytical reports, generating missing artifacts automatically."""
    if not os.path.exists(RAW_DATA_FILE):
        subprocess.run([sys.executable, str(ROOT_DIR / "src" / "ingestion.py")], check=True)
    if not os.path.exists(PROCESSED_DATA_FILE):
        load_and_clean_telemetry()
    if not os.path.exists(ARBITRAGE_REPORT_FILE):
        compute_thermal_arbitrage()
    if not os.path.exists(CORRELATION_REPORT_FILE):
        compute_zone_correlations()
    if not os.path.exists(RISK_SUMMARY_REPORT_FILE):
        forecast_zone_heat_risk()

    telemetry_df = pd.read_csv(PROCESSED_DATA_FILE)
    telemetry_df["timestamp"] = pd.to_datetime(telemetry_df["timestamp"])
    telemetry_df["zone_name"] = telemetry_df["zone_id"].map(
        lambda z: MICROCLIMATE_ZONES.get(z, {}).get("name", z)
    )

    arbitrage_df = pd.read_csv(ARBITRAGE_REPORT_FILE)
    if not arbitrage_df.empty:
        arbitrage_df["timestamp"] = pd.to_datetime(arbitrage_df["timestamp"])

    correlation_df = pd.read_csv(CORRELATION_REPORT_FILE)
    risk_df = pd.read_csv(RISK_SUMMARY_REPORT_FILE)

    return telemetry_df, arbitrage_df, correlation_df, risk_df


telemetry_df, arbitrage_df, correlation_df, risk_df = load_pipeline_data()

# --- Sidebar Controls ---
st.sidebar.title("AtmoSync Controls")
st.sidebar.caption("Ref: ITS/DA/1721 | Lead: Vikram Raj")

all_zones = sorted(telemetry_df["zone_id"].unique())
selected_zones = st.sidebar.multiselect(
    "Filter Micro-Climate Zones",
    options=all_zones,
    default=all_zones,
    format_func=lambda z: f"{z} ({MICROCLIMATE_ZONES.get(z, {}).get('name', z)})",
)

uhi_threshold = st.sidebar.slider(
    "UHI Arbitrage Threshold (deg C)",
    min_value=1.0,
    max_value=5.0,
    value=2.5,
    step=0.1,
)

if st.sidebar.button("Refresh Telemetry Pipeline"):
    st.cache_data.clear()
    st.rerun()

filtered_df = telemetry_df[telemetry_df["zone_id"].isin(selected_zones)].copy()
live_arbitrage_df = compute_thermal_arbitrage(uhi_threshold_c=uhi_threshold)
if selected_zones and not live_arbitrage_df.empty:
    live_arbitrage_df = live_arbitrage_df[live_arbitrage_df["zone_id"].isin(selected_zones)]

# --- Header & KPI Metrics ---
st.title("AtmoSync: Urban Heat Island & Micro-Climate Telemetry")
st.markdown(
    "End-to-end spatial telemetry monitoring, Urban Heat Island (UHI) delta analytics, "
    "cross-zone thermal lag correlation, and 24-hour peak heat risk forecasting."
)

col1, col2, col3, col4 = st.columns(4)
with col1:
    peak_temp = filtered_df["temperature_c"].max() if not filtered_df.empty else 0.0
    st.metric("Peak Recorded Temp", f"{peak_temp:.1f} °C")
with col2:
    max_uhi = filtered_df["uhi_delta_c"].max() if not filtered_df.empty else 0.0
    st.metric("Max UHI Delta vs Rural", f"+{max_uhi:.2f} °C")
with col3:
    st.metric("Arbitrage Dispatch Windows", f"{len(live_arbitrage_df)}")
with col4:
    avg_saving = (
        live_arbitrage_df["est_cooling_saving_pct"].mean()
        if not live_arbitrage_df.empty
        else 0.0
    )
    st.metric("Avg Est. HVAC Saving", f"{avg_saving:.1f}%")

st.divider()

tab_telemetry, tab_arbitrage, tab_correlation, tab_forecast = st.tabs(
    [
        "Live Telemetry & Spatial Map",
        "Thermal Arbitrage Dispatch",
        "Cross-Zone Correlations & Lag",
        "24h Peak Heat Risk Forecast",
    ]
)

with tab_telemetry:
    left_chart, right_chart = st.columns(2)
    with left_chart:
        st.subheader("Hourly Temperature Profile by Zone (°C)")
        if not filtered_df.empty:
            temp_pivot = filtered_df.pivot(
                index="timestamp", columns="zone_id", values="temperature_c"
            )
            st.line_chart(temp_pivot, height=340)
        else:
            st.info("Select at least one zone in the sidebar to view temperature trends.")

    with right_chart:
        st.subheader("Urban Heat Island (UHI) Delta Over Rural Baseline (°C)")
        if not filtered_df.empty:
            uhi_pivot = filtered_df.pivot(
                index="timestamp", columns="zone_id", values="uhi_delta_c"
            )
            st.area_chart(uhi_pivot, height=340)
        else:
            st.info("Select at least one zone in the sidebar to view UHI deltas.")

    st.divider()
    map_col, summary_col = st.columns([1, 1.3])
    with map_col:
        st.subheader("Monitored Sensor Zone Coordinates")
        map_rows = [
            {
                "zone_id": z_id,
                "lat": MICROCLIMATE_ZONES[z_id]["lat"],
                "lon": MICROCLIMATE_ZONES[z_id]["lon"],
            }
            for z_id in selected_zones
            if z_id in MICROCLIMATE_ZONES
        ]
        if map_rows:
            st.map(pd.DataFrame(map_rows), zoom=11)

    with summary_col:
        st.subheader("Zone Telemetry Summary")
        if not filtered_df.empty:
            summary_df = (
                filtered_df.groupby(["zone_id", "zone_name"], as_index=False)
                .agg(
                    Avg_Temp_C=("temperature_c", "mean"),
                    Max_Temp_C=("temperature_c", "max"),
                    Avg_Humidity_Pct=("humidity_pct", "mean"),
                    Avg_UHI_Delta_C=("uhi_delta_c", "mean"),
                    Heat_Anomalies=("is_heat_anomaly", "sum"),
                )
                .round(2)
            )
            st.dataframe(summary_df, use_container_width=True, hide_index=True)

with tab_arbitrage:
    st.subheader("Thermal Arbitrage & Cooling Load-Shifting Recommendations")
    if not live_arbitrage_df.empty:
        st.dataframe(live_arbitrage_df, use_container_width=True, hide_index=True)
        st.download_button(
            label="Download Arbitrage Dispatch Report (CSV)",
            data=live_arbitrage_df.to_csv(index=False).encode("utf-8"),
            file_name="atmo_sync_arbitrage_dispatch.csv",
            mime="text/csv",
        )
    else:
        st.success(
            f"No zones exceeded the +{uhi_threshold:.1f} °C UHI threshold for the selected filters."
        )

with tab_correlation:
    st.subheader("Pairwise Zone Temperature & Humidity Correlations + Thermal Lag")
    filtered_corr = correlation_df[
        correlation_df["source_zone"].isin(selected_zones)
        & correlation_df["target_zone"].isin(selected_zones)
    ]
    st.dataframe(filtered_corr, use_container_width=True, hide_index=True)
    if not filtered_corr.empty:
        st.download_button(
            label="Download Cross-Zone Correlation Report (CSV)",
            data=filtered_corr.to_csv(index=False).encode("utf-8"),
            file_name="atmo_sync_zone_correlations.csv",
            mime="text/csv",
        )

with tab_forecast:
    st.subheader("Next-24h Diurnal Peak Heat Forecast & Risk Classification")
    filtered_risk = risk_df[risk_df["zone_id"].isin(selected_zones)]
    st.dataframe(filtered_risk, use_container_width=True, hide_index=True)
    if not filtered_risk.empty:
        st.bar_chart(
            filtered_risk.set_index("zone_id")[["predicted_peak_temp_c", "predicted_peak_uhi_delta_c"]],
            height=300,
        )
        st.download_button(
            label="Download Zone Heat Risk Summary (CSV)",
            data=filtered_risk.to_csv(index=False).encode("utf-8"),
            file_name="atmo_sync_zone_risk_summary.csv",
            mime="text/csv",
        )
