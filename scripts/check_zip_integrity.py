#!/usr/bin/env python3
"""Check every raw ZIP archive, including Deflate64-compressed NCHS files."""

from __future__ import annotations

from pathlib import Path

try:
    import zipfile64.zipfile as zipfile
    BACKEND = "zipfile64"
except Exception:  # pragma: no cover - fallback for non-Deflate64 archives.
    import zipfile  # type: ignore[no-redef]
    BACKEND = "zipfile"


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "provenance" / "zip_integrity_check.txt"


def main() -> int:
    ok = 0
    fail = 0
    lines = [f"BACKEND {BACKEND}"]
    for path in sorted((ROOT / "data" / "raw").rglob("*.zip")):
        rel = path.relative_to(ROOT)
        try:
            with zipfile.ZipFile(path) as zf:
                bad = zf.testzip()
            if bad:
                lines.append(f"FAIL {rel} bad_member={bad}")
                fail += 1
            else:
                lines.append(f"OK {rel}")
                ok += 1
        except Exception as exc:
            lines.append(f"FAIL {rel} error={exc}")
            fail += 1
    lines.append(f"SUMMARY ok={ok} fail={fail}")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())

