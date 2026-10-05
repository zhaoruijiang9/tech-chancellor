"""Small read-model notes for concrete validation plans and bounded watches."""
import json
from datetime import datetime, timezone
from pathlib import Path

from .protected_roots import check_target


def load_flow(root):
    root = Path(root).absolute()
    path = root / 'state/capability-flow.local.json'
    if check_target(root, path) != path:
        raise ValueError('FLOW_NOTES_LINK_REJECTED')
    if not path.exists():
        return {}
    if path.stat().st_size > 100000:
        raise ValueError('FLOW_NOTES_TOO_LARGE')
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('FLOW_NOTES_OBJECT_REQUIRED')
    return value


def watch_view(condition, now=None):
    """No concrete condition means searchable history, not an active watch."""
    if not isinstance(condition, dict):
        return None
    if not all(isinstance(condition.get(k), str) and condition[k].strip()
               for k in ('missing_evidence', 'reassessment_trigger', 'review_after')):
        return None
    try:
        deadline = datetime.fromisoformat(condition['review_after'].replace('Z', '+00:00'))
        if deadline.utcoffset() is None:
            return None
    except ValueError:
        return None
    return {**condition, 'active': (now or datetime.now(timezone.utc)) < deadline,
            'expiry_action': 'ARCHIVE_UNLESS_NEW_EVIDENCE'}


def apply_watch(item, condition):
    watch = watch_view(condition)
    active = bool(watch and watch['active'])
    return {**item, 'watch_condition': watch,
            'human_category': 'WATCHLIST' if active else 'ARCHIVED',
            'human_category_label': '继续观察' if active else '已归档',
            'classification_reason': item.get('classification_reason', '') + ('' if active else '没有明确的后续观察条件，保留为历史参考。'),
            'human_action_required': False,
            'next_step': (watch['reassessment_trigger'] + '；复查期限：' + watch['review_after'])
                         if active else '按具体任务检索历史；没有待执行的观察计划。'}
