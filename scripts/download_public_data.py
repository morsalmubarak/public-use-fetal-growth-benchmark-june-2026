#!/usr/bin/env python3
"""Download direct public data files listed in the project manifest.

CDC WONDER rows are intentionally skipped because they require accepting
NCHS data-use restrictions in the browser and configuring an interactive query.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import os
import subprocess
import sys
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "docs" / "provenance" / "public_data_manifest.csv"
STATUS = ROOT / "docs" / "provenance" / "download_status.csv"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        default=str(MANIFEST),
        help="CSV manifest path.",
    )
    parser.add_argument(
        "--groups",
        default="all",
        help="Comma-separated manifest groups to download. Use 'all' for every direct group.",
    )
    parser.add_argument(
        "--include-large",
        action="store_true",
        help="Download large files such as NCHS natality and linked death ZIPs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned actions without downloading.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download files that already exist.",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=None,
        help="Stop after this many eligible files. Useful for smoke tests.",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="Number of concurrent downloads. Use 1 for serial downloads.",
    )
    return parser.parse_args()


def load_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def selected(row: dict[str, str], groups: set[str], include_large: bool) -> bool:
    if row["download_method"] != "direct":
        return False
    if "all" not in groups and row["group"] not in groups:
        return False
    if row["large_file"].lower() == "yes" and not include_large:
        return False
    return True


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, destination: Path, force: bool) -> tuple[str, str]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and not force:
        return "exists", "skipped"

    if force and destination.exists():
        destination.unlink()

    tmp = destination.with_suffix(destination.suffix + ".part")
    cmd = [
        "curl",
        "-L",
        "--fail",
        "--silent",
        "--show-error",
        "--retry",
        "5",
        "--retry-delay",
        "2",
        "--connect-timeout",
        "30",
        "-C",
        "-",
        "-o",
        str(tmp),
        url,
    ]
    result = subprocess.run(cmd, cwd=ROOT)
    if result.returncode != 0:
        return "error", f"curl exited {result.returncode}"
    tmp.replace(destination)
    return "downloaded", "ok"


def write_status(rows: list[dict[str, str]]) -> None:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "timestamp_utc",
        "dataset",
        "subset",
        "year",
        "group",
        "local_path",
        "status",
        "detail",
        "bytes",
        "sha256",
        "url",
    ]
    with STATUS.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def handle_row(
    row: dict[str, str],
    index: int,
    total: int,
    timestamp: str,
    dry_run: bool,
    force: bool,
) -> dict[str, str]:
    destination = ROOT / row["local_path"]
    print(f"[{index}/{total}] {row['dataset']} {row['year']} -> {row['local_path']}", flush=True)

    if dry_run:
        status = "dry-run"
        detail = "not downloaded"
        file_size = ""
        digest = ""
    else:
        status, detail = download(row["url"], destination, force)
        if destination.exists():
            file_size = str(destination.stat().st_size)
            digest = sha256(destination)
        else:
            file_size = ""
            digest = ""
        print(f"[{index}/{total}] {status}: {row['local_path']}", flush=True)

    return {
        "timestamp_utc": timestamp,
        "dataset": row["dataset"],
        "subset": row["subset"],
        "year": row["year"],
        "group": row["group"],
        "local_path": row["local_path"],
        "status": status,
        "detail": detail,
        "bytes": file_size,
        "sha256": digest,
        "url": row["url"],
    }


def main() -> int:
    args = parse_args()
    manifest_path = Path(args.manifest)
    groups = {g.strip() for g in args.groups.split(",") if g.strip()}
    rows = load_manifest(manifest_path)
    eligible = [r for r in rows if selected(r, groups, args.include_large)]
    if args.max_files is not None:
        eligible = eligible[: args.max_files]

    print(f"Manifest: {manifest_path}", flush=True)
    print(f"Eligible direct files: {len(eligible)}", flush=True)
    if not args.include_large:
        print("Large files are excluded. Add --include-large to fetch NCHS ZIPs.", flush=True)

    timestamp = datetime.now(timezone.utc).isoformat()

    jobs = max(1, args.jobs)
    status_rows: list[dict[str, str]] = []
    if jobs == 1 or args.dry_run:
        for i, row in enumerate(eligible, start=1):
            status_rows.append(handle_row(row, i, len(eligible), timestamp, args.dry_run, args.force))
    else:
        print(f"Concurrent download jobs: {jobs}", flush=True)
        with ThreadPoolExecutor(max_workers=jobs) as executor:
            futures = [
                executor.submit(handle_row, row, i, len(eligible), timestamp, args.dry_run, args.force)
                for i, row in enumerate(eligible, start=1)
            ]
            for future in as_completed(futures):
                status_rows.append(future.result())

    if not args.dry_run:
        write_status(status_rows)
        print(f"Wrote {STATUS}", flush=True)

    manual_count = sum(1 for r in rows if r["download_method"] != "direct")
    print(f"Manual rows not downloaded: {manual_count}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
