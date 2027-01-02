"""Local demand signals change discovery priorities, never review or execution permissions."""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
from tempfile import NamedTemporaryFile
from threading import RLock

from .conversation_signals import DAYS, codex_signals, instant, public_tag
from .need_topics import TOPICS, PROJECTS
from .protected_roots import check_target, configured_roots

_POLICY = "recent-needs.local.json"
_SNAPSHOT = "recent-needs.json"
_EXTERNAL = "chatgpt-topics.local.json"
_ERRORS = (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError, RuntimeError)
_LOCK = RLock()


def _path(root, filename):
    path = root / "state" / filename
    if check_target(root, path) != path or path.is_symlink():
        raise ValueError("NEEDS_PATH_INVALID")
    return path


def _read(root, filename, limit=65536):
    path = _path(root, filename)
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > limit or path.stat().st_nlink != 1:
        raise ValueError("NEEDS_FILE_INVALID")
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict) or type(value.get("version")) is not int or value["version"] != 1:
        raise ValueError("NEEDS_FORMAT_INVALID")
    return value


def _save(root, filename, value):
    path = _path(root, filename)
    encoded = json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8")
    if len(encoded) > 65536:
        raise ValueError("NEEDS_FILE_TOO_LARGE")
    with NamedTemporaryFile(dir=path.parent, prefix=".needs-", delete=False) as file:
        temp = Path(file.name)
        file.write(encoded)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _known(key):
    return isinstance(key, str) and (key in TOPICS or (key.startswith("tag.") and public_tag(key[4:])))


def _title(key):
    return TOPICS[key].title if key in TOPICS else key[4:] + " 相关工具"


def _policy(root):
    data = _read(root, _POLICY, 8192)
    if not data:
        return {}
    if "preferred" in data:
        preferred = data["preferred"]
        if (not isinstance(preferred, dict) or set(preferred) != {"id", "at"}
                or preferred["id"] not in TOPICS):
            raise ValueError("NEEDS_PREFERENCE_INVALID")
        instant(preferred["at"])
    if (set(data) - {"preferred"} != {"version", "enabled", "ignored", "chatgpt_topics"}
            or type(data["enabled"]) is not bool or type(data["chatgpt_topics"]) is not bool
            or not isinstance(data["ignored"], list) or len(data["ignored"]) > 100
            or not all(_known(key) for key in data["ignored"])):
        raise ValueError("NEEDS_POLICY_INVALID")
    return data


def _public_tags(root):
    """Only tags already seen in multiple public repository records can become local topics."""
    path = _path(root, "intelligence.db")
    if not path.is_file():
        return set()
    counts = Counter()
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            rows = db.execute("SELECT topics FROM repositories WHERE length(topics)<4096 ORDER BY last_seen DESC LIMIT 4000")
            for row in rows:
                try:
                    topics = json.loads(row[0])
                    if isinstance(topics, list):
                        counts.update({tag for tag in topics if public_tag(tag)})
                except (ValueError, TypeError, RecursionError):
                    continue
    except sqlite3.Error:
        return set()
    return {tag for tag, count in counts.items() if count >= 2}


def _external(root, now):
    """Optional one-time aggregate from a conversation connector. Accept no free text."""
    data = _read(root, _EXTERNAL)
    if not data:
        return [], None
    if set(data) != {"version", "checked_at", "signals"} or not isinstance(data["signals"], list):
        raise ValueError("NEEDS_EXTERNAL_INVALID")
    checked = instant(data["checked_at"])
    if checked > now or len(data["signals"]) > 512:
        raise ValueError("NEEDS_EXTERNAL_INVALID")
    rows = []
    for item in data["signals"]:
        if (not isinstance(item, dict) or set(item) != {"topic", "day", "requests", "direct"}
                or item["topic"] not in TOPICS or type(item["direct"]) is not bool
                or type(item["requests"]) is not int or not 1 <= item["requests"] <= 8):
            raise ValueError("NEEDS_EXTERNAL_INVALID")
        day = date.fromisoformat(item["day"])
        if now.date() - timedelta(days=DAYS-1) <= day <= checked.date():
            stamp = datetime.combine(day, datetime.min.time(), timezone.utc)
            rows.extend([(stamp, item["topic"], "direct" if item["direct"] else "mention")] * item["requests"])
    return rows, checked.isoformat()


def _aggregate(signals):
    """Store day buckets only. A later opt-out clears older positive evidence."""
    grouped = defaultdict(dict)
    stopped = set()
    for when, key, action in sorted(signals, key=lambda row: row[0]):
        if action == "stop":
            grouped.pop(key, None)
            stopped.add(key)
            continue
        if key in stopped and action != "direct":
            continue
        stopped.discard(key)
        day = when.date().isoformat()
        row = grouped[key].setdefault(day, [0, False])
        row[0] = min(8, row[0] + 1)
        row[1] |= action == "direct"
    # Cap extension tags independently of the built-in vocabulary.
    keys = sorted(grouped, key=lambda k: (k not in TOPICS, -len(grouped[k]), k))[:48]
    return {k: grouped[k] for k in keys}


def _rank(buckets, today, ignored):
    active = []
    for key, days in buckets.items():
        if not _known(key) or key in ignored or not isinstance(days, dict):
            continue
        hits = []
        for value, row in days.items():
            age = (today - date.fromisoformat(value)).days
            if (0 <= age < DAYS and isinstance(row, list) and len(row) == 2
                    and type(row[0]) is int and 1 <= row[0] <= 8 and type(row[1]) is bool):
                hits.append((age, *row))
        if not hits:
            continue
        count = sum(n for _, n, _ in hits)
        direct = any(flag for _, _, flag in hits)
        if (not direct and count < 2) or (key not in TOPICS and len(hits) < 2):
            continue
        score = sum((3 if strong else 1) * (1 - age / DAYS) * min(n, 3) for age, n, strong in hits)
        last = today - timedelta(days=min(age for age, _, _ in hits))
        active.append({"id": key, "title": _title(key), "requests": count, "days": len(hits),
                       "last_seen": last.isoformat(), "direct": direct, "search": key in TOPICS,
                       "score": round(score, 3)})
    active.sort(key=lambda v: (v["score"], v["last_seen"], v["id"]), reverse=True)
    # Keep a first, explicit request visible even when six older recurring
    # tasks already fill the panel. Mentions alone cannot take this place.
    fresh = [item for item in active if item["direct"] and item["days"] == 1
             and (today - date.fromisoformat(item["last_seen"])).days < 3]
    selected = active[:6]
    if fresh:
        newest = max(fresh, key=lambda x: x["last_seen"])
        if newest not in selected:
            selected[-1] = newest
    return [{k: v for k, v in item.items() if k != "score"} for item in selected]


def _now(now):
    return instant(now) if isinstance(now, str) else now or datetime.now(timezone.utc)


def needs_summary(root, now=None):
    """Dashboard and ranking share this projection. This function never reads conversations."""
    root = Path(root).absolute()
    try:
        policy = _policy(root)
        if not policy:
            return {"status": "DISABLED", "active": []}
        if not policy["enabled"]:
            return {"status": "PAUSED", "active": []}
        snapshot = _read(root, _SNAPSHOT)
        if not snapshot:
            return {"status": "WAITING", "active": []}
        stamp = _now(now)
        checked = instant(snapshot["checked_at"])
        if checked > stamp or stamp - checked >= timedelta(days=DAYS):
            return {"status": "STALE", "active": []}
        if snapshot.get("chatgpt_enabled") != policy["chatgpt_topics"]:
            return {"status": "WAITING", "active": []}
        coverage = snapshot["codex"]
        external = snapshot.get("chatgpt_at")
        if coverage["status"] not in ("OK", "PARTIAL", "UNAVAILABLE") or type(coverage["sessions"]) is not int:
            raise ValueError("NEEDS_COVERAGE_INVALID")
        active = _rank(snapshot["counts"], stamp.date(), policy["ignored"])
        preferred = policy.get("preferred")
        if preferred:
            requested = instant(preferred["at"])
            for item in active:
                if item["id"] == preferred["id"] and timedelta(0) <= stamp - requested < timedelta(days=DAYS):
                    item["prefer_at"] = requested.isoformat()
        return {"status": "ACTIVE", "checked_at": checked.isoformat(), "window_days": DAYS,
                "codex": {"status": coverage["status"], "sessions": coverage["sessions"]},
                "chatgpt_at": instant(external).isoformat() if external else None,
                "active": active,
                "ignored": [{"id": key, "title": _title(key)} for key in policy["ignored"]]}
    except _ERRORS:
        return {"status": "UNAVAILABLE", "active": []}


def refresh_needs(root, now=None):
    """Called by local commands or an explicit refresh, never by passive HTTP reads."""
    root = Path(root).absolute()
    with _LOCK:
        try:
            policy = _policy(root)
            if not policy or not policy["enabled"]:
                return needs_summary(root, now)
            stamp = _now(now)
            tags = _public_tags(root)
            base = Path.home() / ".codex/sessions"
            signals, coverage = codex_signals(base, stamp, configured_roots(root), tags)
            external, checked = _external(root, stamp) if policy["chatgpt_topics"] else ([], None)
            snapshot = {"version": 1, "checked_at": stamp.isoformat(), "codex": coverage,
                        "chatgpt_enabled": policy["chatgpt_topics"], "chatgpt_at": checked,
                        "counts": _aggregate([*signals, *external])}
            if _policy(root) == policy:
                _save(root, _SNAPSHOT, snapshot)
            return needs_summary(root, stamp)
        except _ERRORS:
            return {"status": "UNAVAILABLE", "active": []}


def update_needs(root, action, key=None):
    """A local HTTP request cannot opt a new installation into conversation access."""
    root = Path(root).absolute()
    with _LOCK:
        policy = _policy(root)
        if not policy:
            raise ValueError("NEEDS_NOT_CONFIGURED")
        if action in ("pause", "resume", "refresh") and key is None:
            if action != "refresh":
                policy["enabled"] = action == "resume"
        elif action in ("prefer", "unprefer") and policy["enabled"] and isinstance(key, str) and key in TOPICS:
            from .need_search import search_progress
            summary = search_progress(root, needs_summary(root))
            current = next((x for x in summary["active"] if x["id"] == key), None)
            if not current or not summary.get("can_search"):
                raise ValueError("NEEDS_UNKNOWN_DIRECTION")
            if action == "prefer":
                policy["preferred"] = {"id": key, "at": _now(None).isoformat()}
            elif current.get("preferred"):
                policy.pop("preferred", None)
            else:
                raise ValueError("NEEDS_NOT_PREFERRED")
        elif action in ("ignore", "restore") and _known(key) and policy["enabled"]:
            current = needs_summary(root)
            field = "active" if action == "ignore" else "ignored"
            if key not in {item["id"] for item in current.get(field, [])}:
                raise ValueError("NEEDS_UNKNOWN_DIRECTION")
            if action == "ignore":
                if len(policy["ignored"]) >= 100:
                    raise ValueError("NEEDS_IGNORE_LIMIT")
                policy["ignored"].append(key)
                if policy.get("preferred", {}).get("id") == key:
                    policy.pop("preferred")
            else:
                policy["ignored"].remove(key)
        else:
            raise ValueError("NEEDS_ACTION_INVALID")
        if action != "refresh":
            _save(root, _POLICY, policy)
        return refresh_needs(root) if action in ("refresh", "resume") else needs_summary(root)


def public_query(active, index=0):
    """Choose a constant query. No private strings or learned tags go into search."""
    choices = [TOPICS[x["id"]] for x in active if x.get("id") in TOPICS]
    if not choices:
        return None
    item = choices[index % len(choices)]
    return item.domain, item.query + " fork:false archived:false", "updated", "FRONTIER", "pushed"


def include_direction(selected, active, index):
    """Use at most one spare slot. Keep both original lanes and account for skipped cursors."""
    focus = public_query(active, index)
    if len(selected) < 3 or not focus or any(row[1] == focus[1] for row in selected):
        return selected, selected
    counts = Counter(row[3] for row in selected)
    slot = next((i for i in reversed(range(len(selected))) if counts[selected[i][3]] > 1), None)
    if slot is None:
        return selected, selected
    normal = selected[:slot] + selected[slot+1:]
    return normal + [focus], normal


def related(key, text):
    if key in PROJECTS:
        return bool(PROJECTS[key].search(text))
    if not _known(key):
        return False
    return bool(re.search(r"(?<![a-z0-9-])" + re.escape(key[4:]) + r"(?![a-z0-9-])", text, re.I))


def relevance(active, text):
    if not active:
        return 0
    text = text[:3000]
    return next((max(1, 3 - index // 2) for index, item in enumerate(active) if related(item["id"], text)), 0)


def need_rank(active, tags=None):
    """Reorder inside each lane, preserving eligibility, scores and every review gate."""
    from .review_queue import discovery_rank
    if not active:
        return discovery_rank
    tags = tags or {}

    def rank(item):
        score = discovery_rank(item)
        candidate = item.candidate
        text = " ".join((candidate.name, candidate.description or "", str(tags.get(candidate.github_repository_id, ""))))
        return score[0], -relevance(active, text), *score[1:]

    return rank


def display_needs(summary, cards, *, root=None):
    """Link to local cards with their existing outcome, including earlier decisions to wait."""
    if root is not None:
        from .need_search import search_progress
        summary = search_progress(root, summary)

    def rank(card):
        outcome = (card.get("brief") or {}).get("outcome")
        return {"tools": 0, "methods": 1, "ideas": 2, "pending": 3}.get(outcome, 4)

    ordered = sorted(cards, key=rank)
    active = []
    for item in summary.get("active", []):
        matches = []
        for card in ordered:
            brief = card.get("brief") or {}
            repo = card.get("repository")
            reason = card.get("history_reason")
            if isinstance(reason, dict):
                reason = reason.get("reason")
            if (not repo or not brief.get("title") or brief.get("outcome") not in
                    {"tools", "methods", "ideas", "pending", "held"}
                    or reason == "DUPLICATE_SUPERSEDED"):
                continue
            text = " ".join(str(x or "") for x in (repo, brief.get("title"), brief.get("detail")))
            if rank(card) == 4:
                text = brief["title"]
            if related(item["id"], text) and repo not in matches:
                matches.append(repo)
            if len(matches) == 4:
                break
        active.append({**item, "matches": matches})
    return {**summary, "active": active}
