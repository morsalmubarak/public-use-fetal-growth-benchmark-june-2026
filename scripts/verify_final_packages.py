#!/usr/bin/env python3
"""Verify final deliverable ZIP archives against the external hash receipt."""

from __future__ import annotations

import csv
import hashlib
import sys
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / "deliverables" / "final_package_hashes_20260604.csv"

FORBIDDEN_MEMBER_PARTS = {
    "__pycache__",
    "data/raw",
    "docs/source_pdfs",
    "docs/provenance/extracted_codebooks",
    "docs/project_guidance",
    "source_pdfs",
    "extracted_codebooks",
    "project_guidance",
}

FORBIDDEN_MEMBER_SUFFIXES = {
    ".part",
    ".pyc",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_receipt() -> list[dict[str, str]]:
    if not RECEIPT.exists():
        raise FileNotFoundError(f"missing package hash receipt: {RECEIPT}")
    with RECEIPT.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def member_errors(package: Path) -> list[str]:
    errors = []
    try:
        with zipfile.ZipFile(package) as zf:
            bad = zf.testzip()
            if bad is not None:
                errors.append(f"{package.relative_to(ROOT)} has first bad member: {bad}")
            for member in zf.namelist():
                normalized = member.strip("/")
                parts = set(normalized.split("/"))
                for forbidden in FORBIDDEN_MEMBER_PARTS:
                    if forbidden in normalized or forbidden in parts:
                        errors.append(
                            f"{package.relative_to(ROOT)} contains forbidden member path: {member}"
                        )
                        break
                if Path(normalized).suffix in FORBIDDEN_MEMBER_SUFFIXES:
                    errors.append(
                        f"{package.relative_to(ROOT)} contains forbidden member suffix: {member}"
                    )
    except zipfile.BadZipFile:
        errors.append(f"{package.relative_to(ROOT)} is not a valid ZIP archive")
    return errors


def verify_row(row: dict[str, str]) -> list[str]:
    errors = []
    rel = row["package"]
    path = ROOT / rel
    if not path.exists():
        return [f"package listed in receipt is missing: {rel}"]
    actual_bytes = str(path.stat().st_size)
    if actual_bytes != row["bytes"]:
        errors.append(f"byte mismatch for {rel}: receipt {row['bytes']}, actual {actual_bytes}")
    actual_hash = sha256(path)
    if actual_hash != row["sha256"]:
        errors.append(f"SHA-256 mismatch for {rel}")
    errors.extend(member_errors(path))
    if row.get("zip_test") != "pass":
        errors.append(f"receipt zip_test is not pass for {rel}")
    return errors


def main() -> int:
    rows = read_receipt()
    errors: list[str] = []
    if not rows:
        errors.append("package hash receipt has no rows")
    for row in rows:
        errors.extend(verify_row(row))

    if errors:
        print("Final package verification failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"Final package verification passed for {len(rows)} archives.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
