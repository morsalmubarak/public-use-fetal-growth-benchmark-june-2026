#!/usr/bin/env python3
"""Copy headline analysis summary metrics into app_data for the dashboard."""

from __future__ import annotations

import csv
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "outputs" / "expanded_analysis_summary.md"
OUT = ROOT / "app_data" / "analysis_summary.csv"


def normalize_metric_value(value: str) -> str:
    """Store dashboard summary metrics as plain numbers without separators."""
    text = value.strip()
    if re.fullmatch(r"-?\d[\d,]*(?:\.\d+)?", text):
        return text.replace(",", "")
    return text


def parse_summary(path: Path) -> dict[str, str]:
    if not path.exists():
        raise FileNotFoundError(f"Missing analysis summary: {path}")
    row: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^- ([^:]+): (.+)$", line.strip())
        if match:
            row[match.group(1).strip()] = normalize_metric_value(match.group(2).strip())
    if not row:
        raise ValueError(f"No metrics parsed from {path}")
    return row


def main() -> None:
    row = parse_summary(SUMMARY)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row.keys()))
        writer.writeheader()
        writer.writerow(row)
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(row)} metrics)")


if __name__ == "__main__":
    main()
