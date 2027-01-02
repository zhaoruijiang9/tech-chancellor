import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any

from .models import RepositoryRecord

REVIEW_REASONS = ("USER_REQUESTED", "FIRST_REVIEW", "MATERIAL_EVIDENCE_CHANGED", "WATCH_DUE")


def _clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip().lower()


def material_evidence_projection(record: RepositoryRecord, capability_sections: list[str] | None = None,
                                 major_release_capability_change: str = "",
                                 lifecycle_state: str = "ACTIVE") -> dict[str, Any]:
    return {"description": _clean(record.description),
            "topics": sorted({_clean(topic) for topic in record.topics if _clean(topic)}),
            "capability_readme_sections": sorted({_clean(section) for section in (capability_sections or []) if _clean(section)}),
            "major_release_capability_change": _clean(major_release_capability_change),
            "lifecycle_state": _clean(lifecycle_state) or "active"}


def fingerprint(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class ReviewEligibility:
    reason: str | None
    observation_changed: bool
    material_changed: bool


def review_eligibility(current: RepositoryRecord, previous: RepositoryRecord | None,
                       *, user_requested: bool = False, material_changed: bool = False,
                       watch_due: bool = False) -> ReviewEligibility:
    current_material = current.material_evidence_fingerprint or fingerprint(material_evidence_projection(current))
    if previous is None or not previous.previous_decision:
        return ReviewEligibility("USER_REQUESTED" if user_requested else "FIRST_REVIEW", True, True)
    previous_material = previous.material_evidence_fingerprint or fingerprint(material_evidence_projection(previous))
    material_changed = material_changed or current_material != previous_material
    observation_changed = (current.description != previous.description or sorted(current.topics) != sorted(previous.topics)
                           or current.stars != previous.stars or current.pushed_at != previous.pushed_at
                           or current.release_state != previous.release_state)
    reason = "USER_REQUESTED" if user_requested else "MATERIAL_EVIDENCE_CHANGED" if material_changed else "WATCH_DUE" if watch_due else None
    return ReviewEligibility(reason, observation_changed, material_changed)


def should_enqueue(reason: str | None, existing_reason: str | None = None) -> bool:
    return reason in REVIEW_REASONS and existing_reason != reason


def allocate_review_slots(evaluations: list[Any], limit: int = 3) -> list[Any]:
    eligible = [item for item in evaluations if getattr(item, "review_reason", "") in REVIEW_REASONS
                and getattr(item, "semantic_review", None)]
    return select_source_diverse(eligible, limit, lambda item: (
        0 if item.review_reason == "USER_REQUESTED" else 1,
        -int(getattr(item, "total", 0)),
        -int(getattr(item.candidate, "current_need", 0)),
        getattr(item.candidate, "name", "")))


def select_source_diverse(items: list[Any], limit: int, rank_key) -> list[Any]:
    """Reserve at most one extra source representation after the best ranked item."""
    ordered = sorted(items, key=rank_key)
    selected = ordered[:max(0, limit)]
    if limit < 2 or not selected:
        return selected

    def sources(item):
        provenance = getattr(item, "source_provenance", [])
        return {entry.get("source_id", entry.get("source_type", "GITHUB_RADAR")) for entry in provenance} or {"GITHUB_RADAR"}

    represented = set().union(*(sources(item) for item in selected))
    for item in ordered:
        if (item not in selected and not sources(item).intersection(represented)
                and item.priority == "HIGH_PRIORITY" and item.total >= 35
                and item.candidate.security_risk < 4 and getattr(item, "intent_relevant", True)):
            selected[-1] = item
            break
    return sorted(selected, key=rank_key)


def discovery_lane(item) -> str:
    # A cross-source mention keeps its frontier path; popularity is additional
    # evidence, not permission to replace that path.
    lanes = {p.get('discovery_lane') for p in getattr(item, 'source_provenance', [])}
    return 'FRONTIER' if 'FRONTIER' in lanes else 'MATURE' if 'MATURE' in lanes else 'UNSPECIFIED'


def discovery_rank(item):
    relevance = item.total - item.score_components.get('MATURITY', 0) - item.score_components.get('NOVELTY', 0)
    frontier = discovery_lane(item) == 'FRONTIER'
    signals = item.source_provenance
    # Frontier queries are sorted by recent update; retain their sample order
    # without turning lifetime stars into a second, hidden search filter.
    recency_rank = min((p.get('source_rank', 1000) for p in signals
                       if p.get('discovery_lane') == 'FRONTIER'), default=1000)
    return (not item.intent_relevant, -relevance,
            recency_rank if frontier else 1000,
            0 if frontier else -max((p.get('weekly_stars_claim') or 0 for p in signals), default=0),
            0 if frontier else -item.candidate.stars,
            item.candidate.name, item.candidate.github_repository_id)


def select_discovery_samples(items, limit, *, rank_key=discovery_rank):
    """Mix available evidence paths, then use the remaining shared capacity.

    No fixed percentage or star threshold; an absent lane consumes no slot.
    Relevance and task input constraints still apply before sampling.
    """
    if limit <= 0:
        return []
    relevant = [x for x in items if x.intent_relevant]
    selected = []
    for lane in ('FRONTIER', 'MATURE'):
        pool = sorted([x for x in relevant if discovery_lane(x) == lane], key=rank_key)
        if pool and len(selected) < limit:
            selected.append(pool[0])
    selected += select_source_diverse([x for x in items if x not in selected],
                                     limit-len(selected), rank_key)
    return selected
