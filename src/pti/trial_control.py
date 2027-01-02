"""Local controls for the scheduled trial and activation paths."""

from __future__ import annotations

import json
from pathlib import Path

from .protected_roots import check_target


def trial_policy(root: str | Path) -> dict:
    """A missing file preserves existing installations. Invalid rules never allow execution."""
    root = Path(root).absolute()
    path = root / "state/trial-control.local.json"
    safe = {"mode": "CHECK_ONLY", "start_docker_when_needed": False, "reason": "INVALID_TRIAL_CONTROL"}
    try:
        if check_target(root, path) != path or path.is_symlink():
            return safe
        try:
            size = path.stat().st_size
        except FileNotFoundError:
            return {"mode": "AUTO", "start_docker_when_needed": False}
        if not path.is_file() or size > 2048:
            return safe
        controls = json.loads(path.read_text(encoding="utf-8-sig"))
        if (not isinstance(controls, dict) or set(controls) != {"version", "mode", "start_docker_when_needed"}
                or type(controls["version"]) is not int or controls["version"] != 1
                or controls["mode"] not in ("AUTO", "CHECK_ONLY")
                or type(controls["start_docker_when_needed"]) is not bool):
            return safe
        return {"mode": controls["mode"],
                "start_docker_when_needed": controls["mode"] == "AUTO" and controls["start_docker_when_needed"]}
    except (OSError, ValueError, RecursionError, RuntimeError):
        return safe


def paused_report(policy: dict) -> dict:
    return {"status": "PAUSED", "reason": policy.get("reason", "CHECK_ONLY"),
            "trials_run": 0, "items": [], "skipped": [], "model_calls": 0,
            "candidate_execution": False, "infrastructure_failure": False}
