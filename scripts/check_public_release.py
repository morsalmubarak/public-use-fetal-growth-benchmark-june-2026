"""Validate the lightweight public GitHub/Streamlit release.

This check is designed for CI and does not require raw NCHS ZIP files. It
verifies that the public dashboard files, manuscript files, provenance files,
and release manifest are present and free of stale informal wording.
"""

from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = [
    "README.md",
    "CITATION.cff",
    "LICENSE",
    "Makefile",
    "requirements.txt",
    "streamlit_app.py",
    ".streamlit/config.toml",
    "manuscript/main.tex",
    "manuscript/supplement.tex",
    "manuscript/references.bib",
    "docs/auditor_quick_start.md",
    "docs/github_pages_deployment.md",
    "docs/github_streamlit_deployment.md",
    "docs/index.html",
    "docs/public_research_portfolio.md",
    "docs/public_urls.json",
    "docs/manuscript/main.tex",
    "docs/manuscript/supplement.tex",
    "docs/manuscript/references.bib",
    "docs/data_source_notice.md",
    "docs/provenance/complete_analysis_audit_trail.md",
    "docs/provenance/expanded_data_authenticity_audit.md",
    "docs/provenance/author_contribution_evidence_template.md",
    "docs/provenance/deployment_receipts_template.md",
    "docs/provenance/final_release_verification_report.md",
    "docs/provenance/public_audit_protocol.md",
    "docs/provenance/public_data_manifest.csv",
    "docs/provenance/public_release_audit_receipts.md",
    "docs/provenance/public_release_manifest_20260603.csv",
    "docs/provenance/release_package_assembly_protocol.md",
    "scripts/bca_equations.py",
    "scripts/generate_release_manifest.py",
    "scripts/generate_final_verification_report.py",
    "scripts/run_public_release_audit.py",
    "scripts/verify_manuscript_claims.py",
]

REQUIRED_APP_DATA = [
    "app_data/bca_proxy_parameters.csv",
    "app_data/count_flow.csv",
    "app_data/denominator_concordance.csv",
    "app_data/descriptive_race_ethnicity_rates.csv",
    "app_data/growth_zone_rate_ratios.csv",
    "app_data/model_comparison.csv",
    "app_data/temporal_decision_curve.csv",
    "app_data/temporal_validation.csv",
    "app_data/cause_excess_decomposition.csv",
    "app_data/disparity_kitagawa_summary.csv",
    "app_data/covid_shift_tests.csv",
    "app_data/standards_adjudication.csv",
    "app_data/robustness_multiverse_summary.csv",
    "app_data/risk_calculator_coefficients.csv",
]

REQUIRED_APP_ASSETS = [
    "app_assets/fetal_mortality_surface.png",
    "app_assets/growth_zone_rate_ratios.png",
    "app_assets/infant_mortality_surface.png",
    "app_assets/live_birth_density.png",
]

FORBIDDEN_TEXT = [
    "Sa" + "diq",
    "up" + "loaded " + "Mich" + "aelson",
    "up" + "loaded " + "Gra" + "ntz",
    "att" + "ached " + "Mich" + "aelson",
    "att" + "ached " + "Gra" + "ntz",
    "Michaelson" + "/" + "BCA",
    "Michaelson" + "'s BCA",
    "Michaelson" + "2025",
    "supplied by " + "collaborator",
    "I " + "designed",
    "Independent " + "Technical Contribution",
    "guaran" + "teed",
    "without " + "a doubt",
    "Top " + "40",
    "Reg" + "eneron",
    "S" + "TS",
]

TEXT_SUFFIXES = {
    ".bib",
    ".cff",
    ".csv",
    ".html",
    ".md",
    ".py",
    ".tex",
    ".toml",
    ".txt",
}


def check_required(paths: list[str]) -> list[str]:
    errors = []
    for rel in paths:
        if not (ROOT / rel).exists():
            errors.append(f"missing required file: {rel}")
    return errors


def iter_text_files() -> list[Path]:
    roots = [
        ROOT / "app_data",
        ROOT / "docs",
        ROOT / "manuscript",
        ROOT / "scripts",
        ROOT / ".streamlit",
    ]
    files = [ROOT / "README.md", ROOT / "CITATION.cff", ROOT / "streamlit_app.py"]
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.is_file() and path.suffix in TEXT_SUFFIXES:
                files.append(path)
    excluded_parts = {"source_pdfs", "project_guidance", "extracted_codebooks"}
    return sorted(
        {
            path
            for path in files
            if path.exists()
            and path.relative_to(ROOT).as_posix() != "scripts/check_public_release.py"
            and not any(part in excluded_parts for part in path.relative_to(ROOT).parts)
        }
    )


def check_forbidden_text() -> list[str]:
    errors = []
    for path in iter_text_files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for phrase in FORBIDDEN_TEXT:
            if phrase in text:
                rel = path.relative_to(ROOT).as_posix()
                errors.append(f"forbidden text {phrase!r} in {rel}")
    return errors


def check_manifest() -> list[str]:
    errors = []
    path = ROOT / "docs" / "provenance" / "public_release_manifest_20260603.csv"
    if not path.exists():
        return ["missing release manifest"]
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        errors.append("release manifest has no rows")
        return errors
    rels = {row["relative_path"] for row in rows}
    for rel in ["streamlit_app.py", "CITATION.cff", "README.md"]:
        if rel not in rels:
            errors.append(f"release manifest missing {rel}")
    if "docs/provenance/public_release_manifest_20260603.csv" in rels:
        errors.append("release manifest should not hash itself")
    if "docs/provenance/final_release_verification_report.md" in rels:
        errors.append("release manifest should not hash final verification report")
    return errors


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_manifest_hashes() -> list[str]:
    errors = []
    path = ROOT / "docs" / "provenance" / "public_release_manifest_20260603.csv"
    if not path.exists():
        return ["missing release manifest"]
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        rel = row["relative_path"]
        target = ROOT / rel
        if not target.exists():
            errors.append(f"release manifest target missing: {rel}")
            continue
        actual_bytes = str(target.stat().st_size)
        if actual_bytes != row["bytes"]:
            errors.append(f"release manifest byte mismatch for {rel}")
        actual_hash = sha256(target)
        if actual_hash != row["sha256"]:
            errors.append(f"release manifest SHA-256 mismatch for {rel}")
    return errors


def main() -> int:
    errors = []
    errors.extend(check_required(REQUIRED_FILES))
    errors.extend(check_required(REQUIRED_APP_DATA))
    errors.extend(check_required(REQUIRED_APP_ASSETS))
    errors.extend(check_manifest())
    errors.extend(check_manifest_hashes())
    errors.extend(check_forbidden_text())
    if errors:
        print("Public release check failed:")
        for error in errors:
            print(f"- {error}")
        return 1
    print("Public release check passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
