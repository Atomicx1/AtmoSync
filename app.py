"""
AtmoSync Interactive Micro-Climate & Urban Heat Island (UHI) Dashboard
Author: Vikram Raj (Team Lead)
Branch: member-vikram-lead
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


st.set_page_config(
    page_title="AtmoSync | Micro-Climate & UHI Telemetry",
    page_icon="🌡️",
    layout="wide",
)


@st.cache_data
def load_pipeline_data():
    """Loads processed telemetry and arbitrage dispatch recommendations, running pipeline if missing."""
    if not os.path.exists(RAW_DATA_FILE):
        subprocess.run([sys.executable, str(ROOT_DIR / "src" / "ingestion.py")], check=True)
    if not os.path.exists(PROCESSED_DATA_FILE):
        load_and_clean_telemetry()
    if not os.path.exists(ARBITRAGE_REPORT_FILE):
        compute_thermal_arbitrage()

    telemetry_df = pd.read_csv(PROCESSED_DATA_FILE)
    telemetry_df["timestamp"] = pd.to_datetime(telemetry_df["timestamp"])
    telemetry_df["zone_name"] = telemetry_df["zone_id"].map(
        lambda z: MICROCLIMATE_ZONES.get(z, {}).get("name", z)
    )

    arbitrage_df = pd.read_csv(ARBITRAGE_REPORT_FILE)
    if not arbitrage_df.empty:
        arbitrage_df["timestamp"] = pd.to_datetime(arbitrage_df["timestamp"])

    return telemetry_df, arbitrage_df


telemetry_df, arbitrage_df = load_pipeline_data()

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
    "Real-time spatial telemetry comparison, Urban Heat Island (UHI) delta tracking, "
    "and cross-zone thermal arbitrage dispatch across 4 monitored zones."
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

# --- Row 1: Temperature Trend & UHI Delta Comparison ---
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

# --- Row 2: Spatial Zone Map & Zone Summary Table ---
map_col, summary_col = st.columns([1, 1.3])

with map_col:
    st.subheader("Monitored Sensor Zone Coordinates")
    map_rows = []
    for z_id in selected_zones:
        meta = MICROCLIMATE_ZONES.get(z_id, {})
        if "lat" in meta and "lon" in meta:
            map_rows.append({"zone_id": z_id, "lat": meta["lat"], "lon": meta["lon"]})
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
        st.dataframe(summary_df, width="stretch", hide_index=True)

st.divider()

# --- Row 3: Thermal Arbitrage Dispatch Recommendations ---
st.subheader("Thermal Arbitrage & Cooling Load-Shifting Recommendations")
if not live_arbitrage_df.empty:
    st.dataframe(live_arbitrage_df, width="stretch", hide_index=True)
    csv_bytes = live_arbitrage_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Arbitrage Dispatch Report (CSV)",
        data=csv_bytes,
        file_name="atmo_sync_arbitrage_dispatch.csv",
        mime="text/csv",
    )
else:
    st.success(
        f"No zones exceeded the +{uhi_threshold:.1f} °C UHI threshold for the selected filters."
    )
