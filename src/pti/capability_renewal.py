"""Small advisory incumbent/challenger comparisons, not lifecycle mutations."""
from datetime import datetime


def validate_renewal(value):
    from .opportunity_intelligence import _text
    if (not isinstance(value, dict)
            or not {'incumbent', 'change', 'dimensions', 'migration_cost', 'signals'} <= set(value)
            or set(value) - {'incumbent', 'change', 'dimensions', 'migration_cost', 'signals', 'pace'}
            or ('pace' in value and (not isinstance(value['pace'], str)
                                     or value['pace'] not in {'FAST', 'STABLE'}))):
        raise ValueError('RENEWAL_COMPARISON_REQUIRED')
    incumbent = value['incumbent']
    if (not isinstance(incumbent, dict) or set(incumbent) != {'kind', 'id', 'name', 'evidence'}
            or not isinstance(incumbent.get('kind'), str)
            or incumbent['kind'] not in {'CAPABILITY', 'IMPLEMENTATION', 'METHOD', 'WORKFLOW'}
            or not _text(incumbent.get('name')) or not _text(incumbent.get('evidence'))
            or (incumbent['kind'] == 'WORKFLOW' and incumbent['id'] is not None)
            or (incumbent['kind'] != 'WORKFLOW' and not _text(incumbent['id']))):
        raise ValueError('EVIDENCED_INCUMBENT_REQUIRED')
    dimensions = value['dimensions']
    if (not _text(value['change']) or not _text(value['migration_cost'])
            or not isinstance(dimensions, dict) or not 1 <= len(dimensions) <= 15
            or not all(_text(k) and _text(v) for k, v in dimensions.items())):
        raise ValueError('QUALITATIVE_RENEWAL_DELTA_REQUIRED')
    signals = value['signals']
    if (not isinstance(signals, list) or len(signals) > 10 or any(
            not isinstance(s, dict) or set(s) != {'kind', 'evidence'}
            or not _text(s['kind']) or not _text(s['evidence']) for s in signals)):
        raise ValueError('EVIDENCED_RENEWAL_SIGNAL_REQUIRED')


def incumbent_view(snapshot, incumbent):
    """Resolve persisted subjects; a described external workflow is not ownership."""
    if incumbent['kind'] == 'WORKFLOW':
        return {**incumbent, 'ownership': 'DESCRIBED_WORKFLOW_NOT_REGISTERED',
                'selected_primary': 'EXPLICIT_REVIEW_BASELINE'}
    capabilities = snapshot['capabilities']['capabilities']
    if incumbent['kind'] == 'CAPABILITY':
        candidates = capabilities
        key = 'capability_id'
    elif incumbent['kind'] == 'IMPLEMENTATION':
        candidates = [i for c in capabilities for i in c['implementations']]
        key = 'implementation_id'
    else:
        candidates, key = snapshot['methods'], 'method_id'
    match = next((x for x in candidates if x[key] == incumbent['id']), None)
    if match is None:
        raise ValueError('INCUMBENT_NOT_IN_CURRENT_PROFILE')
    return {**incumbent, 'current_evidence': match, 'selected_primary': 'UNKNOWN_UNLESS_CONSUMER_SELECTED'}


def reassessment(pace, reviewed_at, signals, now):
    """Triage evidence, never label software obsolete from age or popularity."""
    reasons = [s['kind'] for s in signals if s.get('kind') not in {'NEWER', 'POPULARITY'}
               and s.get('evidence') and s['evidence'] != 'UNKNOWN']
    age = None
    if reviewed_at:
        try:
            age = (datetime.fromisoformat(now.replace('Z', '+00:00')) -
                   datetime.fromisoformat(reviewed_at.replace('Z', '+00:00'))).total_seconds() / 86400
        except (ValueError, TypeError):
            reasons.append('REVIEW_TIME_UNKNOWN')
    # Fast-domain default is a review budget trigger, not an obsolescence rule.
    if pace == 'FAST' and (age is None or age >= 90):
        reasons.append('FAST_DOMAIN_COMPARISON_REASSESSMENT_DUE')
    return {'reassess': bool(reasons), 'reasons': list(dict.fromkeys(reasons)),
            'suggested_action': 'REASSESS_CHALLENGERS' if reasons else 'KEEP_CURRENT',
            'obsolete': False, 'automatic_upgrade': False, 'automatic_retirement': False}


def validate_comparison(value, outcome, status=None):
    """An observed trial supports advice, never automatic replacement or use."""
    from .opportunity_intelligence import _text
    fields = {'incumbent', 'challenger', 'decision', 'net_value', 'migration_cost', 'rollback', 'evidence'}
    if (not isinstance(value, dict) or set(value) != fields
            or not all(_text(v) for v in value.values())
            or value['decision'] not in {'KEEP_CURRENT', 'TRIAL_CHALLENGER', 'UPGRADE', 'REPLACE',
                                         'COEXIST', 'RETIRE_RECOMMENDED', 'WATCH', 'NO_ACTION'}):
        raise ValueError('QUALITATIVE_RENEWAL_DECISION_REQUIRED')
    if value['decision'] in {'UPGRADE', 'REPLACE', 'RETIRE_RECOMMENDED'} and (
            status == 'TRIAL_FAILED' or outcome not in {'USEFUL_DELTA', 'SIGNIFICANT_DELTA'}
            or value['rollback'] == 'UNKNOWN'):
        raise ValueError('RENEWAL_GAIN_AND_ROLLBACK_EVIDENCE_REQUIRED')
