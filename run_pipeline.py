"""
AtmoSync End-to-End Telemetry Pipeline & Verification Runner
Author: Vikram Raj (Team Lead)
Branch: member-vikram-lead
Ref: ITS/DA/1721
"""

import subprocess
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent


def run_step(label: str, cmd: list[str]) -> None:
    print(f"\n=== [{label}] ===")
    start = time.perf_counter()
    subprocess.run(cmd, cwd=ROOT_DIR, check=True)
    elapsed = time.perf_counter() - start
    print(f"Completed in {elapsed:.2f}s")


def main() -> None:
    py = sys.executable
    steps = [
        ("1/4 Telemetry Ingestion", [py, "src/ingestion.py"]),
        ("2/4 Preprocessing & UHI Delta Calculation", [py, "src/preprocessing.py"]),
        ("3/4 Thermal Arbitrage Analytics", [py, "src/analytics/arbitrage.py"]),
        ("4/4 Unit Test Verification", [py, "-m", "pytest", "tests/", "-v"]),
    ]

    total_start = time.perf_counter()
    for label, cmd in steps:
        run_step(label, cmd)

    total_elapsed = time.perf_counter() - total_start
    print(f"\nAll AtmoSync pipeline stages passed in {total_elapsed:.2f}s.")
    print("Launch dashboard with: streamlit run app.py")


if __name__ == "__main__":
    main()
