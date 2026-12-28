"""Append-only runner heartbeats for long background operations."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path


def beat(root: str | Path, stage: str, **fields) -> None:
    """Append one flushed heartbeat; never fail the business operation."""
    path = Path(root) / "state" / "background-runner.jsonl"
    record = {
        "at": datetime.now(timezone.utc).isoformat(),
        "stage": str(stage)[:80],
        "reason_code": "HEARTBEAT",
        "pid": os.getpid(),
    }
    for key, value in fields.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            record[str(key)[:60]] = value
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        return


def latest(root: str | Path) -> dict | None:
    """Return the last heartbeat without reading the whole journal."""
    path = Path(root) / "state" / "background-runner.jsonl"
    try:
        with path.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            handle.seek(max(0, size - 16384))
            text = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    for line in reversed(text.splitlines()):
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict) and record.get("reason_code") == "HEARTBEAT":
            return record
    return None
