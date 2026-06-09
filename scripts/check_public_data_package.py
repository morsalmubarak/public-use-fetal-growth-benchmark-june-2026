#!/usr/bin/env python3
"""Report which manifest files are present locally."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_CANDIDATES = [
    ROOT / "docs" / "provenance" / "public_data_manifest.csv",
    ROOT / "provenance" / "public_data_manifest.csv",
]


def main() -> int:
    manifest = next((path for path in MANIFEST_CANDIDATES if path.exists()), None)
    if manifest is None:
        print("Could not find public_data_manifest.csv in docs/provenance or provenance.")
        return 2

    with manifest.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    counts = Counter()
    missing_required = []

    for row in rows:
        method = row["download_method"]
        path = ROOT / row["local_path"]
        if method == "manual_wonder":
            if path.exists():
                counts[(row["group"], "present")] += 1
            else:
                counts[(row["group"], "manual_missing")] += 1
                if row["required"] == "yes":
                    missing_required.append(row)
            continue

        if path.exists():
            counts[(row["group"], "present")] += 1
        else:
            counts[(row["group"], "missing")] += 1
            if row["required"] == "yes":
                missing_required.append(row)

    print("Data package status")
    for (group, status), count in sorted(counts.items()):
        print(f"{group:35s} {status:15s} {count}")

    print()
    print(f"Required items missing: {len(missing_required)}")
    for row in missing_required[:50]:
        print(f"- {row['group']}: {row['dataset']} {row['year']} -> {row['local_path']}")
    if len(missing_required) > 50:
        print(f"... and {len(missing_required) - 50} more")

    return 1 if missing_required else 0


if __name__ == "__main__":
    raise SystemExit(main())
