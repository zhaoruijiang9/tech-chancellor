"""Read-only queue inventory and bounded, persisted review retries."""
import json
import time
from pathlib import Path
from .models import utc_now
from .protected_roots import check_target

MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 60


def get_packet_state(db, name):
    with db._connect() as connection:
        row = connection.execute('SELECT * FROM stage_b_packet_state WHERE packet_name=?', (name,)).fetchone()
    return dict(row) if row else None


def record_attempt(db, name, packet):
    with db._connect() as connection:
        connection.execute('''INSERT INTO stage_b_packet_state
            (packet_name,repository_id,scan_run_id,attempt_count,state,updated_at)
            VALUES (?,?,?,1,'PROCESSING',?) ON CONFLICT(packet_name) DO UPDATE SET
            attempt_count=attempt_count+1,state='PROCESSING',updated_at=excluded.updated_at''',
            (name, None if packet.get('external_signal') else int(packet['repository_identity']['github_repository_id']),
             packet.get('scan_run_id'), utc_now()))


def set_packet_state(db, name, state, *, error=None, projection_complete=None):
    with db._connect() as connection:
        row = connection.execute('SELECT attempt_count FROM stage_b_packet_state WHERE packet_name=?', (name,)).fetchone()
        attempts = row[0] if row else 0
        if state == 'RETRYABLE_FAILURE' and attempts >= MAX_ATTEMPTS:
            state = 'TERMINAL_FAILURE'
        next_attempt = time.time() + RETRY_DELAY_SECONDS * 2 ** max(0, attempts - 1) if state == 'RETRYABLE_FAILURE' else 0
        connection.execute('''UPDATE stage_b_packet_state SET state=?,last_error=?,next_attempt_at=?,
            projection_complete=COALESCE(?,projection_complete),updated_at=? WHERE packet_name=?''',
            (state, error, next_attempt, None if projection_complete is None else int(projection_complete), utc_now(), name))
    return state


def recorded_decision(db, name, packet):
    with db._connect() as connection:
        row = connection.execute('''SELECT * FROM chancellor_decision_history
            WHERE github_repository_id=? AND packet_name=? AND scan_run_id IS ? ORDER BY id DESC LIMIT 1''',
            (int(packet['repository_identity']['github_repository_id']), name, packet.get('scan_run_id'))).fetchone()
        latest = connection.execute('SELECT max(id) FROM chancellor_decision_history WHERE github_repository_id=?',
                                    (int(packet['repository_identity']['github_repository_id']),)).fetchone()[0]
    return (json.loads(row['decision_json']), row['id'] == latest) if row else (None, False)


def inventory(root, connection):
    tables = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    states = {r['packet_name']: dict(r) for r in connection.execute('SELECT * FROM stage_b_packet_state')} if 'stage_b_packet_state' in tables else {}
    records = []
    root = Path(root).resolve()
    pending = root / 'chancellor_pending'
    if check_target(root, pending) != pending:
        return [{'packet': None, 'classification': 'ORPHANED_STATE', 'reason': 'PACKET_LINK_REJECTED'}]
    for path in sorted(pending.glob('*.json')):
        if '.processed' in path.stem.lower():
            continue
        processing = path.stem.lower().endswith('.processing')
        name = path.stem[:-len('.processing')] + '.json' if processing else path.name
        state = states.get(name, {})
        marker = path.with_name(name[:-5] + '.processed.json')
        host_request = state.get('state') == 'AWAITING_HOST_REVIEW' and not processing
        try:
            if check_target(root, path) != path:
                raise ValueError('packet link rejected')
            packet = json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(packet, dict):
                raise ValueError('packet must be an object')
            external = packet.get('external_signal')
            if external:
                from .frontier_signals import load_packet_signal
                signal = load_packet_signal(Path(root),packet)
                repo,canonical_name = None,signal['source']['name']
            else:
                identity = packet.get('repository_identity', {})
                repo = int(identity['github_repository_id'])
                canonical_name = identity.get('canonical_owner_repo', '')
            status = packet.get('status')
            modified = path.stat().st_mtime
        except (OSError, ValueError, KeyError, TypeError):
            records.append({'packet': name, 'classification': 'ORPHANED_STATE', 'reason': 'INVALID_PACKET',
                            'broken_handoff': host_request and not marker.exists()})
            continue
        known = True if external else connection.execute('SELECT 1 FROM repositories WHERE github_repository_id=?', (repo,)).fetchone() if 'repositories' in tables else None
        if marker.exists() or state.get('state') == 'COMPLETE':
            classification = 'STALE_DUPLICATE'
        elif not known or (state and (state['repository_id'] != repo or state['scan_run_id'] != packet.get('scan_run_id'))):
            classification = 'ORPHANED_STATE'
        elif status == 'HUMAN_GATE':
            classification = 'HUMAN_GATE'
        elif (state.get('state') == 'TERMINAL_FAILURE' or status == 'TERMINAL_FAILURE'
              or state.get('attempt_count', 0) >= MAX_ATTEMPTS and state.get('state') != 'PROJECTED'):
            classification = 'TERMINAL_FAILURE'
        elif state.get('state') == 'RETRYABLE_FAILURE':
            classification = 'RETRYABLE_FAILURE'
        elif status in {'PENDING_CODEX_REVIEW', 'FAILED_RETRYABLE'}:
            classification = 'VALID_WAITING'
        else:
            classification = 'HISTORICAL_ARTIFACT'
        records.append({'packet': name, 'repository_id': repo, 'repository': canonical_name,
                        'classification': classification, 'attempt_count': state.get('attempt_count', 0),
                        'awaiting_host': state.get('state') == 'AWAITING_HOST_REVIEW' and classification == 'VALID_WAITING',
                        'broken_handoff': host_request and classification == 'ORPHANED_STATE',
                        'last_error': state.get('last_error'), 'next_attempt_at': state.get('next_attempt_at', 0),
                        'eligible_now': classification in {'VALID_WAITING', 'RETRYABLE_FAILURE'} and not processing
                            and state.get('next_attempt_at', 0) <= time.time(),
                        'processing': processing, 'source_scan': packet.get('scan_run_id'),
                        'created_at': packet.get('created_at'), 'file_updated_at': modified,
                        'next_consumer': 'STAGE_B'})
    # A handoff can outlive its packet. Do not present it as an empty inbox.
    seen = {row['packet'] for row in records}
    for name, state in states.items():
        if state.get('state') != 'AWAITING_HOST_REVIEW' or name in seen:
            continue
        if (Path(name).name == name and name.endswith('.json') and ':' not in name
                and (pending / (name[:-5] + '.processed.json')).exists()):
            continue
        records.append({'packet': name, 'classification': 'ORPHANED_STATE',
                        'reason': 'MISSING_PACKET', 'broken_handoff': True})
    return records
