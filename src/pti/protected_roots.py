"""Machine-local protected roots; configuration never grants access."""
import json
from pathlib import Path


def configured_roots(policy_root: str | Path) -> list[Path]:
    config = Path(policy_root) / 'state/protected_roots.local.json'
    if not config.exists():
        return []
    data = json.loads(config.read_text(encoding='utf-8'))
    if (not isinstance(data, dict) or set(data) != {'version', 'protected_roots'}
            or data['version'] != 1 or not isinstance(data['protected_roots'], list)):
        raise ValueError('invalid protected roots configuration')
    roots = []
    for value in data['protected_roots']:
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError('protected roots must be absolute paths')
        roots.append(Path(value).resolve())
    return roots


def check_target(policy_root: str | Path, target: str | Path) -> Path:
    candidate = Path(target).resolve()
    for protected in configured_roots(policy_root):
        if candidate == protected or protected in candidate.parents or candidate in protected.parents:
            raise ValueError('target overlaps a configured protected root')
    return candidate


def check_writable(target: str | Path, policy_root: str | Path | None = None) -> Path:
    return check_target(policy_root or Path(__file__).resolve().parents[2], target)
