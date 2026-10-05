import json
import time
import re
from pathlib import Path


def _is_packet(path: Path) -> bool:
    if path.suffix.lower() != ".json" or ".processed" in path.stem.lower() or ".processing" in path.stem.lower():
        return False
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict):
        return False
    identity = payload.get("repository_identity")
    external = payload.get('external_signal')
    external_valid = (isinstance(external,dict) and set(external)=={'identity','evidence_digest'}
                      and all(isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) for v in external.values())
                      and bool(payload.get('autonomous_opportunity')) and not identity)
    return (payload.get("status") in {"PENDING_CODEX_REVIEW", "FAILED_RETRYABLE"}
            and (external_valid or isinstance(identity, dict) and identity.get("github_repository_id") is not None))


def recover_stale_processing(root: str | Path, max_age_seconds: int = 900) -> list[Path]:
    root = Path(root)
    recovered = []
    now = time.time()
    for path in root.glob("*.processing.json"):
        canonical = path.with_name(path.name[:-len('.processing.json')] + '.json')
        if '.processed' in canonical.stem.lower() or '.processing' in canonical.stem.lower():
            continue
        if now - path.stat().st_mtime < max_age_seconds:
            continue
        target = canonical
        if not target.exists():
            path.rename(target)
            recovered.append(target)
    return recovered


def list_active_pending_packets(root: str | Path, *, recover: bool = True) -> list[Path]:
    root = Path(root)
    if recover:
        recover_stale_processing(root)
    return sorted(path for path in root.glob("*.json")
                  if _is_packet(path) and not path.with_name(path.stem + ".processed.json").exists())


def active_pending_count(root: str | Path) -> int:
    return len(list_active_pending_packets(root, recover=False))


def claim_packet(path: str | Path) -> Path:
    path = Path(path)
    if not _is_packet(path):
        raise ValueError("only an active canonical review packet can be claimed")
    target = path.with_name(path.stem + ".processing.json")
    if target.exists() or path.with_name(path.stem + ".processed.json").exists():
        raise ValueError("packet is already claimed or processed")
    path.rename(target)
    return target


def complete_packet(path: str | Path) -> Path:
    path = Path(path)
    if path.name.endswith(".processed.json"):
        if not path.is_file():
            raise FileNotFoundError(path)
        return path
    if not path.name.endswith(".processing.json"):
        raise ValueError("completion requires a claimed packet")
    target = path.with_name(path.name[:-len(".processing.json")] + ".processed.json")
    if target.exists():
        if path.exists():
            if path.read_bytes() != target.read_bytes():
                raise ValueError("conflicting processed evidence; both files retained")
            path.unlink()
    else:
        path.rename(target)
    return target


def retry_packet(path: str | Path) -> Path:
    path = Path(path)
    if not path.name.endswith(".processing.json") or ".processed" in path.stem.lower():
        raise ValueError("retry requires a canonical claimed packet")
    target = path.with_name(path.name.replace(".processing.json", ".json"))
    if not target.exists():
        path.rename(target)
    elif path.exists() and path.read_bytes() != target.read_bytes():
        raise ValueError('conflicting retry evidence; both files retained')
    return target
