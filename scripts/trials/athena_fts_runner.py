"""Athena-only trial glue. Runs inside PTI's existing offline container."""
import json
import os
import re
import sys
import time
from pathlib import Path


def direct_search(documents, task):
    """Text-search baseline: matching lines with two lines of context; no index.

    All matches are retained for manual selection, rather than limiting a
    competent reader to the first few filenames. Keyword reformulation is
    available to both routes in the declared input.
    """
    query = task.get('keywords', task['query'])
    terms = re.findall(r'[\w-]+', query.casefold())
    hits = []
    for path, text in sorted(documents.items()):
        lines = text.splitlines()
        if task['mode'] == 'exact':
            matches = [i for i, line in enumerate(lines) if query.casefold() in line.casefold()]
        else:
            matches = [i for i, line in enumerate(lines) if any(t in line.casefold() for t in terms)]
        if not matches:
            continue
        selected = sorted({j for i in matches for j in range(max(0, i-2), min(len(lines), i+3))})
        hits.append({'file_path': path, 'snippet': '\n'.join(f'{i+1}: {lines[i]}' for i in selected)})
    return hits


def main():
    payload = json.loads(Path('/input/payload.txt').read_text(encoding='utf-8'))
    workspace = Path('/tmp/athena-trial')
    workspace.mkdir()
    for relative, content in payload['documents'].items():
        path = workspace / relative
        if not path.is_relative_to(workspace) or '..' in Path(relative).parts:
            raise ValueError('CORPUS_PATH_OUTSIDE_WORKSPACE')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
    os.environ['ATHENA_ROOT'] = str(workspace)
    sys.path.insert(0, '/candidate/src')
    from athena.tools.fts_search import ExocortexFTS
    engine = ExocortexFTS(workspace / '.athena/trial.db')
    build = engine.build()
    results = []
    for task in payload['queries']:
        started = time.monotonic()
        call = {'keyword': engine.search, 'exact': engine.search_exact,
                'prefix': engine.search_prefix}[task['mode']]
        hits = call(task['query'], limit=5)
        retry = call(task['keywords'], limit=5) if task.get('keywords') and not hits else None
        candidate_seconds = round(time.monotonic() - started, 6)
        baseline_started = time.monotonic()
        baseline = direct_search(payload['documents'], task)
        results.append({'id': task['id'], 'hits': hits, 'keyword_retry': retry,
                        'elapsed_seconds': candidate_seconds, 'baseline': baseline,
                        'baseline_seconds': round(time.monotonic()-baseline_started, 6)})
    reopened = ExocortexFTS(engine.db_path)
    persisted = reopened.search(payload['persistence_query'], limit=5)
    (workspace / payload['delete_document']).unlink()
    rebuild = engine.build()
    after_delete = engine.search_exact(payload['deleted_phrase'], limit=5)
    output = {'build': build, 'queries': results, 'persisted': persisted,
              'rebuild': rebuild, 'after_delete': after_delete,
              'scope': 'OFFLINE_FTS_COMPONENT_ONLY; no lifecycle, IDE, cloud or vector claims'}
    text = json.dumps(output, ensure_ascii=False)
    if len(text.encode()) > 65536:
        raise ValueError('TRIAL_OUTPUT_LIMIT')
    Path('/output/result.json').write_text(text, encoding='utf-8')


if __name__ == '__main__':
    main()
