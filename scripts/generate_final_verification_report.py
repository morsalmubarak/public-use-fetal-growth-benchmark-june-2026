#!/usr/bin/env python3
"""Write a formal final verification report for the public release package."""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import sys
import zipfile
from datetime import date
from pathlib import Path

sys.dont_write_bytecode = True


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "provenance" / "final_release_verification_report.md"
PACKAGE_RECEIPT = ROOT / "deliverables" / "final_package_hashes_20260604.csv"

PACKAGE_FILES = [
    "deliverables/overleaf_bca_fetal_growth_final_20260603.zip",
    "deliverables/bca_fetal_growth_submission_package_final_20260603.zip",
    "deliverables/bca_fetal_growth_submission_package.zip",
    "deliverables/github_public_release_20260603.zip",
]


def load_release_checker():
    path = ROOT / "scripts" / "check_public_release.py"
    spec = importlib.util.spec_from_file_location("check_public_release", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load public release checker.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def public_release_status() -> tuple[str, list[str]]:
    checker = load_release_checker()
    errors: list[str] = []
    errors.extend(checker.check_required(checker.REQUIRED_FILES))
    errors.extend(checker.check_required(checker.REQUIRED_APP_DATA))
    errors.extend(checker.check_required(checker.REQUIRED_APP_ASSETS))
    errors.extend(checker.check_manifest())
    errors.extend(checker.check_manifest_hashes())
    errors.extend(checker.check_forbidden_text())
    errors = [
        error
        for error in errors
        if error != "missing required file: docs/provenance/final_release_verification_report.md"
    ]
    return ("pass" if not errors else "fail", errors)


def data_package_status() -> tuple[int, dict[str, int]]:
    manifest = ROOT / "docs" / "provenance" / "public_data_manifest.csv"
    rows = read_csv(manifest)
    group_counts: dict[str, int] = {}
    missing_required = 0
    for row in rows:
        group_counts[row["group"]] = group_counts.get(row["group"], 0) + 1
        if row["required"] == "yes" and not (ROOT / row["local_path"]).exists():
            missing_required += 1
    return missing_required, group_counts


def zip_integrity_receipt() -> str:
    path = ROOT / "docs" / "provenance" / "zip_integrity_check.txt"
    if not path.exists():
        return "not available"
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return next((line for line in reversed(lines) if line.startswith("SUMMARY ")), "summary not found")


def zip_status(path: Path) -> str:
    if not path.exists():
        return "not present"
    try:
        with zipfile.ZipFile(path) as zf:
            bad = zf.testzip()
    except zipfile.BadZipFile:
        return "invalid zip"
    return "pass" if bad is None else f"first bad member: {bad}"


def package_rows() -> list[dict[str, str]]:
    rows = []
    for rel in PACKAGE_FILES:
        path = ROOT / rel
        if path.exists():
            rows.append(
                {
                    "package": rel,
                    "bytes": str(path.stat().st_size),
                    "sha256": sha256(path),
                    "zip_test": zip_status(path),
                }
            )
        else:
            rows.append(
                {
                    "package": rel,
                    "bytes": "",
                    "sha256": "",
                    "zip_test": "not present",
                }
            )
    return rows


def write_package_receipt() -> bool:
    rows = [row for row in package_rows() if row["zip_test"] != "not present"]
    if not rows:
        return False
    PACKAGE_RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    with PACKAGE_RECEIPT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["package", "bytes", "sha256", "zip_test"],
        )
        writer.writeheader()
        writer.writerows(rows)
    return True


def release_manifest_summary() -> tuple[int, list[str]]:
    manifest = ROOT / "docs" / "provenance" / "public_release_manifest_20260603.csv"
    rows = read_csv(manifest)
    rels = {row["relative_path"] for row in rows}
    required = [
        "README.md",
        "streamlit_app.py",
        "manuscript/main.tex",
        "manuscript/supplement.tex",
        "docs/index.html",
        "docs/provenance/public_audit_protocol.md",
        "docs/provenance/deployment_receipts_template.md",
        "docs/provenance/author_contribution_evidence_template.md",
        "scripts/generate_final_verification_report.py",
    ]
    missing = [rel for rel in required if rel not in rels]
    return len(rows), missing


def headline_metrics() -> list[dict[str, str]]:
    path = ROOT / "app_data" / "growth_zone_rate_ratios.csv"
    rows = read_csv(path)
    selected = []
    for row in rows:
        if row["growth_zone"] in {"Below empirical p10", "Above empirical p90"}:
            selected.append(
                {
                    "outcome": row["outcome"],
                    "zone": row["growth_zone"],
                    "rate_per_1000": f"{float(row['rate_per_1000']):.3f}",
                    "rate_ratio": f"{float(row['rate_ratio_vs_p10_p90']):.3f}",
                }
            )
    return selected


def temporal_metrics() -> list[dict[str, str]]:
    path = ROOT / "app_data" / "temporal_validation.csv"
    rows = read_csv(path)
    wanted = {"GA + log residual", "GA + BCA residual", "GA + BW surface"}
    selected = []
    for row in rows:
        if row["validation_design"] == "Primary all-year expected-size curves" and row["model"] in wanted:
            selected.append(
                {
                    "outcome": row["outcome"],
                    "model": row["model"],
                    "validation_years": row["validation_years"],
                    "weighted_auc": f"{float(row['validation_weighted_auc']):.3f}",
                    "brier": f"{float(row['validation_brier']):.8f}",
                }
            )
    return selected


def markdown_table(rows: list[dict[str, str]], columns: list[str]) -> list[str]:
    if not rows:
        return ["No rows available."]
    lines = [
        "|" + "|".join(columns) + "|",
        "|" + "|".join("---" for _ in columns) + "|",
    ]
    for row in rows:
        lines.append("|" + "|".join(str(row.get(col, "")) for col in columns) + "|")
    return lines


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)

    release_status, release_errors = public_release_status()
    missing_required, group_counts = data_package_status()
    manifest_rows, manifest_missing = release_manifest_summary()

    if missing_required:
        source_availability_note = (
            "Large raw public-use files are not all present in this local folder; "
            "this is expected for lightweight public-release folders when raw ZIP "
            "files are excluded and documented through the source manifest."
        )
    else:
        source_availability_note = "All required source files listed in the manifest are present in this local folder."

    lines: list[str] = [
        "# Final Release Verification Report",
        "",
        f"Prepared: {date.today().isoformat()}",
        "",
        "## Purpose",
        "",
        "This report records the local verification status of the manuscript,",
        "supplement, audit trail, public dashboard files, release manifests,",
        "and data-package availability. It is a",
        "deterministic packaging receipt, not a substitute for public repository",
        "or dashboard deployment receipts.",
        "",
        "## Verification Summary",
        "",
        f"- Public release validator: {release_status}.",
        f"- Public release manifest rows: {manifest_rows}.",
        "- Public release manifest SHA-256 verification: included in validator.",
        "- Final verification report hash policy: not listed in the release manifest to avoid circular hashing.",
        f"- Required source files missing from current local folder: {missing_required}.",
        f"- Source-file availability note: {source_availability_note}",
        f"- Raw ZIP integrity receipt: {zip_integrity_receipt()}.",
        f"- Required release-manifest entries missing: {len(manifest_missing)}.",
        "",
    ]

    if release_errors:
        lines.extend(["### Public Release Validator Errors", ""])
        lines.extend(f"- {error}" for error in release_errors)
        lines.append("")

    if manifest_missing:
        lines.extend(["### Missing Manifest Entries", ""])
        lines.extend(f"- {rel}" for rel in manifest_missing)
        lines.append("")

    lines.extend(
        [
            "## Local Data Manifest Group Counts",
            "",
            "|source_group|manifest_rows|",
            "|---|---|",
        ]
    )
    for group, count in sorted(group_counts.items()):
        lines.append(f"|{group}|{count}|")
    lines.append("")

    lines.extend(
        [
            "## Headline Growth-Zone Metrics",
            "",
            "These values are read from `app_data/growth_zone_rate_ratios.csv`.",
            "",
        ]
    )
    lines.extend(markdown_table(headline_metrics(), ["outcome", "zone", "rate_per_1000", "rate_ratio"]))
    lines.append("")

    lines.extend(
        [
            "## Temporal Validation Metrics",
            "",
            "These values are read from `app_data/temporal_validation.csv`.",
            "",
        ]
    )
    lines.extend(markdown_table(temporal_metrics(), ["outcome", "model", "validation_years", "weighted_auc", "brier"]))
    lines.append("")

    package_receipt_written = write_package_receipt()
    package_receipt_note = (
        "`deliverables/final_package_hashes_20260604.csv`"
        if package_receipt_written
        else "not written because no final ZIP archives were present"
    )
    lines.extend(
        [
            "## Deliverable Package Hashes",
            "",
            "Final ZIP archive hashes are recorded outside the ZIP archives to",
            "avoid self-referential hashes. Current package-hash receipt:",
            f"{package_receipt_note}.",
            "The receipt can be verified from the full project root with",
            "`python3 scripts/verify_final_packages.py`.",
            "",
        ]
    )

    lines.extend(
        [
            "## External Evidence Still To Complete",
            "",
            "- Public repository URL, commit SHA, and release tag.",
            "- Static audit-page URL and link-check receipt.",
            "- Dashboard URL and deployed commit receipt.",
            "- Optional archive DOI or persistent repository identifier.",
            "- Evidence-based author-contribution review, if required by an",
            "  external reviewer or competition-style submission.",
            "",
            "These fields should be completed in",
            "`docs/provenance/deployment_receipts_template.md` and",
            "`docs/provenance/author_contribution_evidence_template.md` only",
            "after the corresponding public facts exist.",
            "",
        ]
    )

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)}")
    if package_receipt_written:
        print(f"Wrote {PACKAGE_RECEIPT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
