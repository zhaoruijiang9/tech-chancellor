"""Direct inspection baseline for the selected public corpus, not an installer."""
import json
import tempfile
from pathlib import Path


def inspect(corpus, selected, target, managed=None):
    if len(set(selected)) != len(selected):
        return {'blocked': 'duplicate-id'}
    if any(id not in corpus for id in selected):
        return {'blocked': 'unknown-id'}
    operations = []
    for id in selected:
        destination = target/id/'SKILL.md'
        if destination.exists():
            if id not in (managed or {}):
                return {'blocked': 'unmanaged-collision'}
            if destination.read_bytes() != managed[id]:
                return {'blocked': 'managed-drift'}
        else:
            operations.append({'kind': 'install', 'skillId': id})
    return {'operations': operations}


def main():
    root = Path(__file__).resolve().parents[2]
    base = root/'state/acquisition-batch-20261014/agentic-awesome-skills'
    ids = ['systematic-debugging', 'test-driven-development', 'verification-before-completion']
    corpus = {id: (base/'skills'/id/'SKILL.md').read_bytes() for id in ids}
    with tempfile.TemporaryDirectory(dir=base, prefix='direct-baseline-') as directory:
        target = Path(directory)/'skills'
        result = {'clean': inspect(corpus, ids, target),
                  'unknown': inspect(corpus, ['systematic-debuggin'], target),
                  'duplicate': inspect(corpus, [ids[0], ids[0]], target)}
        destination = target/ids[0]/'SKILL.md'
        destination.parent.mkdir(parents=True)
        destination.write_bytes(b'# Local custom skill\nDo not overwrite without review.\n')
        collision = destination.read_bytes()
        result['collision'] = inspect(corpus, ids, target)
        result['collision_preserved'] = destination.read_bytes() == collision
        destination.write_bytes(corpus[ids[0]] + b'\nLocal revision to preserve.\n')
        drift = destination.read_bytes()
        result['drift'] = inspect(corpus, ids, target, {ids[0]: corpus[ids[0]]})
        result['drift_preserved'] = destination.read_bytes() == drift
    result['scope'] = 'Exact IDs and existing-file/diff checks; no semantic ranking or apply'
    (base/'baseline.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
