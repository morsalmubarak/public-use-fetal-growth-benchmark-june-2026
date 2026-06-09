"""Shared helpers for the public Streamlit audit dashboard."""

from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app_data"
ASSETS = ROOT / "app_assets"
DOCS = ROOT / "docs"


def load_csv(name: str) -> pd.DataFrame:
    path = DATA / name
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def parse_count(value: object) -> int:
    """Parse integer counts that may include thousands separators."""
    if value is None:
        raise ValueError("missing count value")
    text = str(value).strip().replace(",", "")
    if not text:
        raise ValueError("empty count value")
    return int(float(text))


def load_headline_metrics() -> dict[str, str]:
    summary_path = DATA / "analysis_summary.csv"
    if summary_path.exists():
        with summary_path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        if rows:
            row = rows[0]
            return {
                "Raw natality records": f"{parse_count(row['natality_records']):,}",
                "Cohort denominator records": f"{parse_count(row['cohort_denominator_records']):,}",
                "Cohort infant-death records": f"{parse_count(row['cohort_death_records']):,}",
                "Fetal-death source records": f"{parse_count(row['fetal_death_records']):,}",
            }

    return {
        "Raw natality records": "33,589,282",
        "Cohort denominator records": "29,950,846",
        "Cohort infant-death records": "143,079",
        "Fetal-death source records": "498,185",
    }


def run_release_audit() -> tuple[bool, str]:
    script = ROOT / "scripts" / "run_public_release_audit.py"
    if not script.exists():
        return False, "Audit script missing."
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    output = (result.stdout or "") + (result.stderr or "")
    return result.returncode == 0, output.strip() or "No audit output."


def public_links() -> dict[str, str]:
    config_path = DOCS / "public_urls.json"
    if not config_path.exists():
        return {}
    import json

    try:
        return json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
