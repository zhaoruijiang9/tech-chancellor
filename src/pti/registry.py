"""Versioned knowledge registry, validated completely before any persistence."""
import json
import re
from importlib.resources import files
from pathlib import Path

RELATIONS = {'DEPENDS_ON', 'REPLACES', 'OVERLAPS', 'COMPLEMENTS', 'CONFLICTS_WITH'}
DELTAS = {'NEW_CAPABILITY', 'OVERLAP', 'REPLACEMENT', 'COMPLEMENT', 'NO_MEANINGFUL_DELTA'}


def _keys(value, required):
    if not isinstance(value, dict) or set(value) != set(required):
        raise ValueError('registry object contains missing or unsupported fields')


def _definitions(rows, fields):
    if not isinstance(rows, list):
        raise ValueError('registry definitions must be lists')
    ids = set()
    for row in rows:
        _keys(row, fields)
        if any(not isinstance(row[key], str) or not row[key].strip() for key in fields):
            raise ValueError('registry definition fields must be nonempty strings')
        if not re.fullmatch(r'[A-Z][A-Z0-9_]*', row['id']) or row['id'] in ids:
            raise ValueError('invalid or duplicate definition ID')
        ids.add(row['id'])
    return ids


def validate_registry(data):
    _keys(data, {'version', 'capabilities', 'methods', 'sources', 'relations'})
    if type(data['version']) is not int or data['version'] != 1:
        raise ValueError('unsupported registry version')
    caps = _definitions(data['capabilities'], {'id', 'name', 'description', 'sensitivity'})
    methods = _definitions(data['methods'], {'id', 'name', 'description'})
    if caps & methods:
        raise ValueError('definition IDs must be unique across entity types')
    def reject_paths(value):
        if isinstance(value, str) and re.search(r'(?:[A-Za-z]:[\\/]|/(?:home|Users|mnt)/)', value):
            raise ValueError('machine paths are not registry knowledge')
        if isinstance(value, dict):
            for child in value.values(): reject_paths(child)
        if isinstance(value, list):
            for child in value: reject_paths(child)
    reject_paths(data)
    if any(c['sensitivity'] not in {'PUBLIC', 'FINANCIAL', 'PRIVATE_CONTEXT'} for c in data['capabilities']):
        raise ValueError('unknown capability sensitivity')
    if not isinstance(data['sources'], list) or not isinstance(data['relations'], list):
        raise ValueError('registry sources and relations must be lists')
    sources = set()
    for row in data['sources']:
        _keys(row, {'repository', 'capabilities', 'methods'})
        identity = row['repository']
        if (not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*', identity)
                or identity.lower() in sources):
            raise ValueError('invalid or duplicate source identity')
        sources.add(identity.lower())
        if not isinstance(row['capabilities'], list) or not isinstance(row['methods'], list):
            raise ValueError('source references must be lists')
        seen = set()
        for item in row['capabilities']:
            _keys(item, {'capability_id', 'delta'})
            if (not isinstance(item['capability_id'], str) or not isinstance(item['delta'], str)
                    or item['capability_id'] not in caps or item['delta'] not in DELTAS or item['capability_id'] in seen):
                raise ValueError('invalid or duplicate capability reference')
            seen.add(item['capability_id'])
        if any(not isinstance(m, str) or m not in methods for m in row['methods']) or len(set(row['methods'])) != len(row['methods']):
            raise ValueError('invalid or duplicate method reference')
    seen = set()
    for row in data['relations']:
        _keys(row, {'from', 'relation', 'to', 'evidence'})
        if any(not isinstance(value, str) for value in row.values()):
            raise ValueError('relation fields must be strings')
        key = (row['from'], row['relation'], row['to'])
        if (row['from'] not in caps or row['to'] not in caps or row['relation'] not in RELATIONS
                or not isinstance(row['evidence'], str) or not row['evidence'].strip() or key in seen):
            raise ValueError('invalid or duplicate capability relation')
        seen.add(key)
    return data


def load_registry(path=None):
    source = Path(path) if path is not None else files('pti').joinpath('data/capability_registry.v1.json')
    return validate_registry(json.loads(source.read_text(encoding='utf-8')))
