"""Read-only retention inventory for runtime evidence directories."""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path

# (name, relative path, retention days, kind)
POLICIES = (
    ("activation_work", "state/activation_work", 14, "DIRECTORY"),
    ("secure_execution_runs", "state/secure_execution/runs", 7, "DIRECTORY"),
    ("quarantine", "quarantine", 30, "ANY"),
    ("reports", "reports", 30, "FILE"),
)

EXCLUDED_NAMES = {"latest.json", "prefilter_latest.json", "prefilter_latest.md"}


def _bytes(path: Path) -> int:
    try:
        if path.is_symlink():
            return 0
        if path.is_file():
            return path.stat().st_size
        total = 0
        for base, dirs, names in os.walk(path, followlinks=False):
            dirs[:] = [name for name in dirs if not (Path(base) / name).is_symlink()]
            for name in names:
                item = Path(base) / name
                if not item.is_symlink():
                    total += item.stat().st_size
        return total
    except OSError:
        return 0


def _entry(path: Path, now: float, days: int) -> dict:
    try:
        modified = path.lstat().st_mtime
    except OSError:
        modified = now
    age_days = max(0.0, (now - modified) / 86400)
    return {"name": path.name, "age_days": round(age_days, 1), "bytes": _bytes(path),
            "candidate": age_days >= days}


def inventory(root: str | Path, now: float | None = None) -> dict:
    """Report retention candidates; deliberately never deletes anything."""
    root = Path(root).resolve()
    now = time.time() if now is None else float(now)
    categories = []
    total_candidates = 0
    total_bytes = 0
    for name, relative, days, kind in POLICIES:
        base = root / relative
        category = {"name": name, "path": relative, "retention_days": days,
                    "present": base.is_dir(), "entries": 0, "candidate_entries": 0,
                    "candidate_bytes": 0, "total_bytes": 0, "candidates": []}
        if category["present"]:
            children = []
            try:
                for child in sorted(base.iterdir(), key=lambda item: item.name):
                    if child.name in EXCLUDED_NAMES:
                        continue
                    if kind == "FILE" and not child.is_file():
                        continue
                    if kind == "DIRECTORY" and not child.is_dir():
                        continue
                    children.append(_entry(child, now, days))
            except OSError:
                children = []
            category["entries"] = len(children)
            candidates = [item for item in children if item["candidate"]]
            category["candidate_entries"] = len(candidates)
            category["candidate_bytes"] = sum(item["bytes"] for item in candidates)
            category["total_bytes"] = sum(item["bytes"] for item in children)
            category["candidates"] = sorted(candidates, key=lambda item: -item["bytes"])[:20]
            total_candidates += len(candidates)
            total_bytes += category["candidate_bytes"]
        categories.append(category)
    return {
        "status": "DRY_RUN",
        "root": str(root),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "categories": categories,
        "candidate_entries": total_candidates,
        "candidate_bytes": total_bytes,
        "apply_supported": False,
        "note": "Read-only retention inventory; no files were deleted.",
    }
