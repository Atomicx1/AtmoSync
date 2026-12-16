# AtmoSync (Ref: ITS/DA/1721)
**Urban Micro-Climate Telemetry, UHI Delta Analytics & Thermal Arbitrage Platform**

AtmoSync ingests multi-zone urban and rural environmental telemetry, quantifies hourly Urban Heat Island (UHI) intensity, detects cross-zone cooling load-shifting opportunities, computes inter-zone thermal lag correlations, and forecasts 24-hour peak heat risk windows.

## End-to-End Architecture
1. **Telemetry Ingestion (src/ingestion.py)**: Generates and validates 1,440 hourly environmental records across 4 zones (Zone_Urban_Core, Zone_Suburban_East, Zone_Tech_Corridor, Zone_Rural_Boundary).
2. **Data Cleaning & UHI Engine (src/preprocessing.py)**: Performs linear interpolation for missing readings, computes hourly uhi_delta_c relative to Zone_Rural_Boundary, and flags statistical heat anomalies.
3. **Thermal Arbitrage Engine (src/analytics/arbitrage.py)**: Evaluates cross-zone temperature spreads and outputs cooling load-shifting dispatch windows (reports/arbitrage_recommendations.csv).
4. **Cross-Zone Correlation & Lag (src/analytics/correlation.py)**: Computes pairwise Pearson temperature/humidity correlations and 1-3h thermal lag propagation (reports/zone_correlations.csv).
5. **Peak Heat Risk Forecasting (src/analytics/forecasting.py)**: Estimates next-24h peak heat hours and risk tiers (Low, Moderate, High, Critical) into reports/zone_risk_summary.csv.
6. **Interactive Dashboard (app.py)**: Multi-tab Streamlit application with live KPIs, time-series charts, spatial map, and downloadable CSV reports.

## Quick Start
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run_pipeline.py
streamlit run app.py
