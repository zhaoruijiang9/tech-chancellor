"""Source-cited opportunities, independent of gaps and operational ownership."""
import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from .gap_engine import gap_projection
from .protected_roots import check_target

OPPORTUNITY_FIELDS = {'source', 'observed_at', 'workflow', 'what_is_new', 'why_people_care',
                      'what_it_enables', 'personal_delta', 'try_cost', 'risk',
                      'recommendation', 'output_kind', 'trial_plan', 'evidence'}
OPTIONAL_FIELDS = {'renewal','attention','capability_type'}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':')).encode()).hexdigest()


def personal_snapshot(root):
    """Read current capability/implementation/workflow and method evidence."""
    root = Path(root).absolute()
    if check_target(root, root / 'state/intelligence.db') != root / 'state/intelligence.db':
        raise ValueError('OPPORTUNITY_PROFILE_LINK_REJECTED')
    profile = gap_projection(root)['profile']
    # Pure index observation is telemetry, not changed incumbent capability.
    # Keep the original logs/profile intact and retain actual material use.
    for capability in profile.get('capabilities', []):
        for implementation in capability.get('implementations', []):
            implementation['usage_evidence'] = [entry for entry in implementation.get('usage_evidence', [])
                if entry.get('consumer') != 'RADAR_DISCOVERY' or entry.get('material_use')]
    methods = []
    db = root / 'state/intelligence.db'
    if db.is_file():
        with closing(sqlite3.connect('file:' + db.as_posix() + '?mode=ro', uri=True)) as c:
            c.row_factory = sqlite3.Row
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='methods'").fetchone():
                from .capability_intelligence import CapabilityStore
                for row in c.execute('SELECT method_id,source_id,name,description FROM methods ORDER BY method_id'):
                    methods.append({**dict(row), 'adoption_state': CapabilityStore._method_state(c, row['method_id'])})
    return {'capabilities': profile, 'methods': methods,
            'scope': 'PERSISTED_PERSONAL_PROFILE; unrecorded tools/workflows remain UNKNOWN'}


def _directory(root):
    root = Path(root).absolute()
    path = root / 'state/opportunities'
    if check_target(root, path) != path or root.resolve() != root:
        raise ValueError('OPPORTUNITY_LINK_OR_ROOT_REJECTED')
    return path


def read_intake(root, path):
    root = Path(root).absolute()
    original = Path(path) if Path(path).is_absolute() else root / path
    path = check_target(root, original)
    if (path != original.absolute() or not path.is_relative_to(root / 'state/opportunity-intake')
            or not path.is_file() or path.stat().st_size > 50000):
        raise ValueError('BOUNDED_OPPORTUNITY_INTAKE_REQUIRED')
    return json.loads(path.read_text(encoding='utf-8'))


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 8000


def _public_url(value):
    if not isinstance(value, str):
        return False
    parts = urlsplit(value)
    return parts.scheme == 'https' and bool(parts.hostname) and not parts.username and not parts.password


def _validate(data):
    if (not isinstance(data, dict) or not OPPORTUNITY_FIELDS <= set(data)
            or set(data) - OPPORTUNITY_FIELDS - OPTIONAL_FIELDS):
        raise ValueError('OPPORTUNITY_FIELDS_REQUIRED')
    if 'capability_type' in data and (not isinstance(data['capability_type'],str)
            or data['capability_type'] not in {'ADDITIVE','REPLACEMENT','UNKNOWN'}):
        raise ValueError('CAPABILITY_TYPE_REQUIRED')
    if 'attention' in data and type(data['attention']) is not bool:
        raise ValueError('OPPORTUNITY_ATTENTION_BOOLEAN_REQUIRED')
    if any(not _text(data[key]) for key in ('observed_at', 'workflow', 'what_is_new',
            'why_people_care', 'what_it_enables', 'try_cost', 'trial_plan')):
        raise ValueError('OPPORTUNITY_EXPLANATION_REQUIRED')
    try:
        stamp = datetime.fromisoformat(data['observed_at'].replace('Z', '+00:00'))
        if stamp.utcoffset() is None:
            raise ValueError('timezone required')
    except ValueError as error:
        raise ValueError('OBSERVATION_TIME_REQUIRED') from error
    source = data['source']
    if (not isinstance(source, dict) or set(source) != {'type', 'name', 'url', 'revision'}
            or not all(_text(source[key]) for key in ('type', 'name', 'revision'))
            or not _public_url(source['url'])):
        raise ValueError('SOURCE_IDENTITY_REQUIRED')
    delta = data['personal_delta']
    if (not isinstance(delta, dict) or set(delta) != {'baseline', 'expected_improvement', 'overlap', 'uncertainties'}
            or not all(_text(value) for value in delta.values())):
        raise ValueError('PERSONAL_COMPARISON_REQUIRED')
    risk = data['risk']
    if (not isinstance(risk, dict) or set(risk) != {'tier', 'permissions', 'containment'}
            or type(risk['tier']) is not int or risk['tier'] not in (1, 2, 3, 4)
            or not _text(risk['permissions']) or not _text(risk['containment'])):
        raise ValueError('ACTUAL_PERMISSION_REVIEW_REQUIRED')
    if not isinstance(data['recommendation'], str) or data['recommendation'] not in {'TRIAL_RECOMMENDED', 'WATCH', 'REFERENCE_ONLY', 'NO_ACTION'}:
        raise ValueError('ADVISORY_RECOMMENDATION_REQUIRED')
    if not isinstance(data['output_kind'], str) or data['output_kind'] not in {'IMPLEMENTATION', 'METHOD', 'CAPABILITY', 'WORKFLOW_IMPROVEMENT', 'NO_ACTION'}:
        raise ValueError('OPPORTUNITY_OUTPUT_REQUIRED')
    evidence = data['evidence']
    if (not isinstance(evidence, list) or not 1 <= len(evidence) <= 20 or any(
            not isinstance(item, dict) or set(item) != {'url', 'kind', 'claim'}
            or not _public_url(item['url']) or not _text(item['kind']) or not _text(item['claim'])
            for item in evidence)):
        raise ValueError('SOURCE_CITED_EVIDENCE_REQUIRED')
    if len(json.dumps(data, ensure_ascii=False).encode()) > 50000:
        raise ValueError('OPPORTUNITY_INTAKE_TOO_LARGE')
    if 'renewal' in data:
        from .capability_renewal import validate_renewal
        validate_renewal(data['renewal'])


def record_opportunity(root, data, *, return_created=False):
    """Append an advisory observation. No DB, queue, activation or use writes."""
    _validate(data)
    source = data['source']
    path = _directory(root)
    snapshot = personal_snapshot(root)
    if 'renewal' in data:
        from .capability_renewal import incumbent_view
        incumbent_view(snapshot, data['renewal']['incumbent'])
    parts = urlsplit(source['url'])
    identity = parts.netloc.lower() + parts.path.rstrip('/') + ('?' + parts.query if parts.query else '')
    if parts.hostname.lower() == 'github.com':
        identity = identity.lower()
    key = _digest([identity, re.sub(r'\s+', ' ', data['workflow']).strip().lower()])[:24]
    result = {**data, 'opportunity_id': 'opportunity:' + key, 'gap_id': None,
              'personal_snapshot': snapshot, 'profile_digest': _digest(snapshot),
              'review_basis': 'SOURCE_EVIDENCE_AND_CONSUMER_COMPARISON; runtime benefit UNPROVEN',
              'adoption_effect': 'NONE', 'usage_effect': 'NONE', 'runnable': False}
    result['evidence_digest'] = _digest(result)
    path.mkdir(parents=True, exist_ok=True)
    target = path / (result['evidence_digest'] + '.json')
    if check_target(root, target) != target:
        raise ValueError('OPPORTUNITY_EVIDENCE_LINK_REJECTED')
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    created = True
    try:
        with target.open('x', encoding='utf-8') as handle:
            handle.write(text)
    except FileExistsError:
        created = False
        # Object order may change across process restarts. The evidence digest
        # already binds canonical JSON; preserve the first identical record.
        if _digest(json.loads(target.read_text(encoding='utf-8'))) != _digest(result):
            raise ValueError('OPPORTUNITY_EVIDENCE_CONFLICT')
    return (result, created) if return_created else result


def review_action(item):
    """A recommendation to compare a method is never a code trial."""
    if item['recommendation'] != 'TRIAL_RECOMMENDED':
        return item['recommendation']
    if item['risk']['tier'] >= 3:
        return 'HUMAN_REVIEW'
    if item.get('output_kind') == 'METHOD':
        return 'METHOD_TRIAL_RECOMMENDED'
    return 'TRIAL_RECOMMENDED'


def list_opportunities(root, limit=3, include_no_action=False):
    """Deduplicate sources/workflows; retain observations, bound visible advice."""
    result = opportunity_inventory(root, include_no_action=include_no_action)
    return {**result, 'items': result['items'][:max(0, min(int(limit), 500))]}


def opportunity_inventory(root, *, include_no_action):
    """Read all validated workflows for local joins, before display limits."""
    path = _directory(root)
    latest, errors = {}, []
    if not path.exists():
        return {'status': 'OK', 'items': [], 'errors': []}
    current = _digest(personal_snapshot(root))
    for file in sorted(path.glob('*.json')):
        try:
            if check_target(root, file) != file or file.stat().st_size > 200000:
                raise ValueError('OPPORTUNITY_RECORD_PATH_OR_SIZE')
            value = json.loads(file.read_text(encoding='utf-8'))
            if not isinstance(value, dict):
                raise ValueError('OPPORTUNITY_RECORD_OBJECT_REQUIRED')
            _validate({key: value[key] for key in OPPORTUNITY_FIELDS | (set(value) & OPTIONAL_FIELDS)})
            if (not isinstance(value.get('opportunity_id'), str)
                    or not re.fullmatch(r'opportunity:[0-9a-f]{24}', value['opportunity_id'])
                    or not isinstance(value.get('profile_digest'), str)
                    or not re.fullmatch(r'[0-9a-f]{64}', value['profile_digest'])
                    or not isinstance(value.get('personal_snapshot'), dict)
                    or _digest(value['personal_snapshot']) != value['profile_digest']):
                raise ValueError('OPPORTUNITY_PROFILE_OR_ID_REQUIRED')
            if (value.get('adoption_effect') != 'NONE' or value.get('usage_effect') != 'NONE'
                    or value.get('runnable') is not False
                    or not _public_url(value.get('source', {}).get('url'))):
                raise ValueError('OPPORTUNITY_ADVISORY_RECORD_REQUIRED')
            digest = value['evidence_digest']
            if file.stem != digest or _digest({k: v for k, v in value.items() if k != 'evidence_digest'}) != digest:
                raise ValueError('OPPORTUNITY_RECORD_DIGEST')
            key = value['opportunity_id']
            order = lambda item: (datetime.fromisoformat(item['observed_at'].replace('Z', '+00:00')),
                                  item['profile_digest'] == current, item['evidence_digest'])
            if key not in latest or order(value) > order(latest[key]):
                latest[key] = value
        except (ValueError, KeyError, OSError) as error:
            errors.append({'file': file.name, 'reason': str(error)})
    rows = []
    from .capability_flow import load_flow, watch_view
    flow_notes = load_flow(root)
    from .capability_trial import opportunity_trial_history
    trials = opportunity_trial_history(root)
    errors.extend(trials['errors'])
    for item in latest.values():
        watch = watch_view((flow_notes.get(item['opportunity_id']) or {}).get('watch'))
        archived = item['recommendation'] in {'WATCH', 'REFERENCE_ONLY'} and not (watch and watch['active'])
        if (item['recommendation'] == 'NO_ACTION' or item.get('attention') is False) and not include_no_action:
            continue
        if archived and not include_no_action:
            continue
        stale = item['profile_digest'] != current
        # Updating a comparison must never make an unapproved permission request
        # look like a normal suggestion. Preserve staleness as a separate flag.
        proposed = review_action(item)
        action = ('NO_ACTION' if archived or item['recommendation'] == 'NO_ACTION' else
                  'WATCH' if item['recommendation'] == 'WATCH' and watch and watch['active'] else
                  'RECOMPARE' if stale and proposed != 'HUMAN_REVIEW' else proposed)
        method = item['output_kind'] == 'METHOD'
        matching = [] if method else [t for t in trials['items'] if t.get('opportunity_id') == item['opportunity_id']
                    and t.get('source_pin') == item['source']['revision']]
        observation = next((t for t in matching if t.get('opportunity_digest')==item['evidence_digest']),
                           matching[0] if matching else None)
        from .autonomous_trial import automatic_trial_progress
        progress = None if method else automatic_trial_progress(root,item)
        if action == 'TRIAL_RECOMMENDED' and not observation and progress:
            if progress.get('status') == 'RUNTIME_UNAVAILABLE':
                action = 'RUNTIME_UNAVAILABLE'
            elif progress.get('status') in {'NOT_AUTO_PREPARABLE','PREPARATION_UNAVAILABLE'}:
                action = progress['status']
            elif progress.get('status') in {'STARTED','EXECUTION_INCOMPLETE','COMPLETED'}:
                action = 'REVIEW_TRIAL_RESULT'
        # A verified candidate-specific/manual trial is equally real. Origin
        # controls execution authority, not whether measured value ends pending.
        if (action != 'HUMAN_REVIEW' and observation and observation.get('status') == 'SANDBOX_EVALUATED'
                and item['recommendation'] == 'TRIAL_RECOMMENDED'):
            if observation['outcome'] in {'USEFUL_DELTA','SIGNIFICANT_DELTA'}:
                action = 'ACTIVATION_RECOMMENDED'
                from .storage import Database
                database_path=Path(root)/'state/intelligence.db'
                if database_path.exists() and check_target(root,database_path)==database_path.absolute():
                    database=Database(database_path)
                    repository=database.get_repository_by_name(item['source']['name'])
                    activation=database.get_activation(repository.github_repository_id) if repository else None
                    if (activation and activation.get('pinned_version')==item['source']['revision']
                            and activation.get('activation_state') in {'TRIAL_ENABLED','USED'}):
                        action='AVAILABLE'
            elif observation['outcome'] in {'NO_DELTA','NEGATIVE','MARGINAL'}:
                different_review=observation.get('opportunity_digest')!=item['evidence_digest']
                action, archived = ('RECOMPARE', False) if observation.get('untested_paths') or different_review else ('NO_ACTION', True)
            else:
                action = 'WATCH' if watch and watch['active'] else 'REVIEW_TRIAL_RESULT'
        renewal_review = None
        from .capability_flow import history_reason
        historical_reason = history_reason(item,observation)
        reconsiderable = bool((archived or item['recommendation'] == 'NO_ACTION')
                              and historical_reason['reconsiderable'])
        if reconsiderable and action == 'NO_ACTION':
            action = 'RECOMPARE'
        if 'renewal' in item:
            from .capability_renewal import reassessment
            renewal = item['renewal']
            renewal_review = reassessment(renewal.get('pace'), item['observed_at'],
                                          renewal['signals'], datetime.now(timezone.utc).isoformat())
        rows.append({**item, 'comparison_stale': stale, 'next_action': action,
                     'history_reason':historical_reason,'reconsiderable':reconsiderable,
                     'watch_condition': watch, 'history_only': archived or item['recommendation'] == 'NO_ACTION',
                     'trial_observation':observation, 'automatic_trial':progress, 'renewal_reassessment':renewal_review})
    rows.sort(key=lambda item: (item['next_action'] not in {'TRIAL_RECOMMENDED', 'METHOD_TRIAL_RECOMMENDED'},
                               item['recommendation'] == 'NO_ACTION', item['opportunity_id']))
    return {'status': 'PARTIAL' if errors else 'OK', 'items': rows,
            'errors': errors, 'opportunity_count': len(latest)}


def load_opportunity(root, digest):
    """Load an exact immutable reviewed observation, including historical versions."""
    if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('EXACT_OPPORTUNITY_DIGEST_REQUIRED')
    path = _directory(root) / (digest + '.json')
    if check_target(root, path) != path or not path.is_file() or path.stat().st_size > 200000:
        raise ValueError('OPPORTUNITY_EVIDENCE_UNAVAILABLE')
    value = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(value, dict):
        raise ValueError('OPPORTUNITY_RECORD_OBJECT_REQUIRED')
    _validate({k: value[k] for k in OPPORTUNITY_FIELDS | (set(value) & OPTIONAL_FIELDS)})
    if (value.get('evidence_digest') != digest
            or _digest({k:v for k,v in value.items() if k != 'evidence_digest'}) != digest
            or _digest(value.get('personal_snapshot')) != value.get('profile_digest')
            or value.get('runnable') is not False or value.get('gap_id') is not None
            or value.get('adoption_effect') != 'NONE' or value.get('usage_effect') != 'NONE'):
        raise ValueError('OPPORTUNITY_EVIDENCE_INTEGRITY_REQUIRED')
    return value
