"""Generate SHA-256 receipts for the public release package.

This manifest is intended for repository-level auditability. It hashes the
lightweight files that should be published to GitHub and used by Streamlit. It
does not hash raw public-use ZIP files.
"""

from __future__ import annotations

import csv
import hashlib
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "provenance" / "public_release_manifest_20260603.csv"

INCLUDE_DIRS = [
    ".github",
    "app_assets",
    "app_data",
    "docs/assets",
    "manuscript",
    "pages",
    "scripts",
    "src",
]

INCLUDE_FILES = [
    ".gitignore",
    "CITATION.cff",
    "LICENSE",
    "PUBLICATION_CHECKLIST.md",
    "README.md",
    "RELEASE_NOTES_2026-06-03.md",
    "Makefile",
    "requirements.txt",
    "streamlit_app.py",
    ".streamlit/config.toml",
    "docs/DATA_PACKAGE.md",
    "docs/WONDER_EXPORTS.md",
    "docs/analysis_plan.md",
    "docs/strobe_record_checklist.md",
    "docs/cover_letter.md",
    "docs/journal_targeting.md",
    "docs/extended_data_acquisition.md",
    "docs/external_validation_plan.md",
    "docs/auditor_quick_start.md",
    "docs/data_dictionary_template.csv",
    "docs/data_source_notice.md",
    "docs/github_pages_deployment.md",
    "docs/github_streamlit_deployment.md",
    "docs/hadlock_formulas.md",
    "docs/index.html",
    "docs/public_research_portfolio.md",
    "docs/public_urls.json",
    "docs/manuscript/README.md",
    "docs/manuscript/main.tex",
    "docs/manuscript/references.bib",
    "docs/manuscript/supplement.tex",
    "docs/provenance/complete_analysis_audit_trail.md",
    "docs/provenance/complete_analysis_audit_trail.tex",
    "docs/provenance/author_contribution_evidence_template.md",
    "docs/provenance/deployment_receipts_template.md",
    "docs/provenance/expanded_analysis_hashes_sha256.txt",
    "docs/provenance/expanded_data_authenticity_audit.md",
    "docs/provenance/public_audit_protocol.md",
    "docs/provenance/public_data_manifest.csv",
    "docs/provenance/public_release_audit_receipts.md",
    "docs/provenance/release_package_assembly_protocol.md",
    "docs/provenance/source_to_result_map.csv",
    "docs/provenance/work_history_evidence_policy.md",
    "docs/provenance/zip_integrity_check.txt",
    "scripts/generate_final_verification_report.py",
    "scripts/run_public_release_audit.py",
    "scripts/verify_manuscript_claims.py",
]

EXCLUDE_PARTS = {
    "__pycache__",
    ".DS_Store",
    ".venv",
    "extracted_codebooks",
    "source_pdfs",
}

EXCLUDE_SUFFIXES = {
    ".pyc",
    ".zip",
    ".part",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def include_path(path: Path) -> bool:
    rel = path.relative_to(ROOT)
    if any(part in EXCLUDE_PARTS for part in rel.parts):
        return False
    if path.suffix in EXCLUDE_SUFFIXES:
        return False
    return path.is_file()


def iter_release_files() -> list[Path]:
    paths: set[Path] = set()
    for name in INCLUDE_FILES:
        path = ROOT / name
        if include_path(path):
            paths.add(path)
    for dirname in INCLUDE_DIRS:
        root = ROOT / dirname
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if include_path(path):
                paths.add(path)
    return sorted(paths, key=lambda p: str(p.relative_to(ROOT)))


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in iter_release_files():
        rel = path.relative_to(ROOT).as_posix()
        rows.append(
            {
                "release_date": date.today().isoformat(),
                "relative_path": rel,
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
        )
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["release_date", "relative_path", "bytes", "sha256"],
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {OUT}")
    print(f"Release files hashed: {len(rows)}")


if __name__ == "__main__":
    main()
