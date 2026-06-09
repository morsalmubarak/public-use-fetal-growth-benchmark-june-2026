#!/usr/bin/env python3
"""Run the lightweight public-release audit.

This script is intended for GitHub Actions, Streamlit release checks, and local
pre-publication validation. It does not require raw NCHS ZIP files.
"""

from __future__ import annotations

import csv
import py_compile
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

import check_public_release  # noqa: E402
import verify_manuscript_claims  # noqa: E402


ROOT = Path(__file__).resolve().parents[1]

PYTHON_FILES = [
    "streamlit_app.py",
    "src/dashboard_utils.py",
    "scripts/bca_equations.py",
    "scripts/check_public_release.py",
    "scripts/generate_final_verification_report.py",
    "scripts/generate_release_manifest.py",
    "scripts/run_expanded_public_data_analysis.py",
    "scripts/run_public_release_audit.py",
    "scripts/run_wonder_analysis.py",
    "scripts/verify_manuscript_claims.py",
]

REQUIRED_STATIC_LINKS = [
    "docs/manuscript/main.tex",
    "docs/manuscript/supplement.tex",
    "docs/provenance/public_audit_protocol.md",
    "docs/provenance/complete_analysis_audit_trail.md",
    "docs/provenance/source_to_result_map.csv",
    "docs/provenance/public_data_manifest.csv",
    "docs/provenance/public_release_manifest_20260603.csv",
    "docs/provenance/final_release_verification_report.md",
    "docs/provenance/deployment_receipts_template.md",
]

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FORBIDDEN_RELEASE_PARTS = {
    "__pycache__",
    ".venv",
    "extracted_codebooks",
    "project_guidance",
    "source_pdfs",
}
FORBIDDEN_RELEASE_SUFFIXES = {
    ".part",
    ".pyc",
    ".zip",
}


def compile_python_files() -> list[str]:
    errors = []
    with tempfile.TemporaryDirectory(prefix="public_release_compile_") as tmp:
        tmp_root = Path(tmp)
        page_files = sorted((ROOT / "pages").glob("*.py"))
        for rel in [*PYTHON_FILES, *(f"pages/{p.name}" for p in page_files)]:
            path = ROOT / rel
            if not path.exists():
                errors.append(f"missing Python file: {rel}")
                continue
            cfile = tmp_root / (rel.replace("/", "__") + ".pyc")
            try:
                py_compile.compile(str(path), cfile=str(cfile), doraise=True)
            except py_compile.PyCompileError as exc:
                errors.append(f"Python compile failed for {rel}: {exc.msg}")
    return errors


def validate_dashboard_csvs() -> list[str]:
    errors = []
    root = ROOT / "app_data"
    files = sorted(root.glob("*.csv"))
    if len(files) < 8:
        errors.append(f"expected at least 8 dashboard CSV files, found {len(files)}")
    for path in files:
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.reader(handle))
        rel = path.relative_to(ROOT).as_posix()
        if len(rows) < 2:
            errors.append(f"dashboard CSV has no data rows: {rel}")
        if rows and not any(cell.strip() for cell in rows[0]):
            errors.append(f"dashboard CSV has an empty header: {rel}")
    return errors


def validate_dashboard_assets() -> list[str]:
    errors = []
    root = ROOT / "app_assets"
    files = sorted(root.glob("*.png"))
    if len(files) < 4:
        errors.append(f"expected at least 4 dashboard PNG assets, found {len(files)}")
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        with path.open("rb") as handle:
            signature = handle.read(len(PNG_SIGNATURE))
        if signature != PNG_SIGNATURE:
            errors.append(f"asset is not a valid PNG by signature: {rel}")
        if path.stat().st_size < 1024:
            errors.append(f"asset is unexpectedly small: {rel}")
    return errors


def validate_static_page_links() -> list[str]:
    errors = []
    index = ROOT / "docs" / "index.html"
    if not index.exists():
        return ["missing static audit page: docs/index.html"]
    text = index.read_text(encoding="utf-8", errors="ignore")
    for rel in REQUIRED_STATIC_LINKS:
        target = ROOT / rel
        page_href = rel.removeprefix("docs/")
        if not target.exists():
            errors.append(f"static-page linked target missing: {rel}")
        if page_href not in text:
            errors.append(f"static page does not link to {page_href}")
    return errors


def validate_forbidden_public_artifacts() -> list[str]:
    """Reject artifacts that should not appear in lightweight public releases.

    The full local analysis workspace may legitimately contain raw public-use
    ZIPs under data/raw and final ZIP archives under deliverables. Those are not
    part of the lightweight public repository. Therefore this check is enforced
    only when the current root is a release-like folder without data/raw.
    """

    if (ROOT / "data" / "raw").exists():
        return []

    errors = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        rel_text = rel.as_posix()
        if any(part in FORBIDDEN_RELEASE_PARTS for part in rel.parts):
            errors.append(f"forbidden release path component in {rel_text}")
            continue
        if path.suffix in FORBIDDEN_RELEASE_SUFFIXES:
            errors.append(f"forbidden release file suffix in {rel_text}")
            continue
        if rel.parts[:2] == ("data", "raw"):
            errors.append(f"raw data file present in public release: {rel_text}")
    return errors


def main() -> int:
    errors: list[str] = []
    errors.extend(compile_python_files())
    errors.extend(check_public_release.check_required(check_public_release.REQUIRED_FILES))
    errors.extend(check_public_release.check_required(check_public_release.REQUIRED_APP_DATA))
    errors.extend(check_public_release.check_required(check_public_release.REQUIRED_APP_ASSETS))
    errors.extend(check_public_release.check_manifest())
    errors.extend(check_public_release.check_manifest_hashes())
    errors.extend(check_public_release.check_forbidden_text())
    errors.extend(verify_manuscript_claims.collect_errors())
    errors.extend(validate_dashboard_csvs())
    errors.extend(validate_dashboard_assets())
    errors.extend(validate_static_page_links())
    errors.extend(validate_forbidden_public_artifacts())

    if errors:
        print("Public release audit failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("Public release audit passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
