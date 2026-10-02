import json
from importlib.resources import files
from pathlib import Path
from typing import Any

from .storage import Database


RUNTIME_DIRECTORIES = (
    "state",
    "inbox",
    "chancellor_pending",
    "reports",
    "library/generated",
    "quarantine",
    "user_artifacts",
    "managed_capabilities",
)


def initialize_project(root: str | Path, config_path: str | Path, profile_path: str | Path) -> dict[str, Any]:
    """Create the local runtime shape and verify the shipped JSON inputs."""
    root = Path(root).resolve()
    from .protected_roots import check_writable
    check_writable(root)
    check_writable(root, root)
    config_path = Path(config_path).resolve()
    profile_path = Path(profile_path).resolve()
    check_writable(profile_path, root)
    # Shipped defaults contain knowledge/configuration only, never personal state.
    defaults = files('pti').joinpath('data/defaults')
    for item in defaults.iterdir():
        target = root / 'config' / item.name
        if not target.exists():
            check_writable(target, root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item.read_text(encoding='utf-8'), encoding='utf-8')
    template = root / "config/local_capability_profile.example.json"
    if not profile_path.exists() and template.is_file():
        profile_path.parent.mkdir(parents=True, exist_ok=True)
        profile_path.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
    if not config_path.is_file():
        raise FileNotFoundError(f"discovery config not found: {config_path}")
    if not profile_path.is_file():
        raise FileNotFoundError(f"capability profile not found: {profile_path}")
    json.loads(config_path.read_text(encoding="utf-8"))
    json.loads(profile_path.read_text(encoding="utf-8"))
    created = []
    for relative in RUNTIME_DIRECTORIES:
        directory = root / relative
        if not directory.exists():
            directory.mkdir(parents=True, exist_ok=True)
            created.append(relative)
    db_path = root / "state" / "intelligence.db"
    Database(db_path).initialize()
    return {
        "status": "INITIALIZED",
        "root": str(root),
        "database": str(db_path),
        "created_directories": created,
        "config": str(config_path),
        "capability_profile": str(profile_path),
    }
