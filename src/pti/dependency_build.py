"""npm provenance and bounded build acquisition for the existing Worker contract."""

import base64
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .secure_execution import SandboxRejected


def npm_provenance(source: Path, mode: str = 'LOCKED') -> dict:
    manifest_path, lock_path = source / 'package.json', source / 'package-lock.json'
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if not isinstance(manifest, dict) or not isinstance(manifest.get('scripts', {}), dict):
            raise ValueError('invalid manifest')
    except (OSError, ValueError) as error:
        raise SandboxRejected('NPM_MANIFEST_REQUIRED') from error
    if mode != 'LOCKED' or not lock_path.is_file():
        raise SandboxRejected('DEPENDENCY_RESOLUTION_REVIEW_REQUIRED_NO_LOCK')
    try:
        lock = json.loads(lock_path.read_text(encoding='utf-8'))
        packages = lock['packages']
        if lock['lockfileVersion'] not in (2, 3) or not isinstance(packages, dict) or len(packages) > 1000:
            raise ValueError('unsupported lock')
        root = packages['']
        if not isinstance(root, dict):
            raise ValueError('invalid lock root')
        for kind in ('dependencies', 'devDependencies', 'optionalDependencies'):
            if root.get(kind, {}) != manifest.get(kind, {}):
                raise ValueError('manifest mismatch')
        dependencies = []
        for name, item in packages.items():
            if not name:
                continue
            if not isinstance(item, dict):
                raise ValueError('invalid dependency')
            resolved = urlsplit(item.get('resolved', ''))
            integrity = item.get('integrity', '')
            if (not re.fullmatch(r'node_modules/(?:[A-Za-z0-9_.@+-]+/)*[A-Za-z0-9_.@+-]+', name)
                    or item.get('link') or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?', item.get('version', ''))
                    or resolved.scheme != 'https' or resolved.hostname != 'registry.npmjs.org'
                    or resolved.username or resolved.password or resolved.port not in (None, 443)
                    or not integrity.startswith('sha512-')
                    or len(base64.b64decode(integrity[7:], validate=True)) != 64):
                raise ValueError('dependency provenance incomplete')
            dependencies.append({'path': name, 'version': item['version'], 'resolved': item['resolved'],
                                 'integrity': integrity, 'lifecycle_declared': bool(item.get('hasInstallScript'))})
    except (KeyError, TypeError, ValueError) as error:
        raise SandboxRejected('NPM_LOCK_PROVENANCE_REVIEW_REQUIRED') from error
    scripts = manifest.get('scripts', {})
    lifecycle = {key: value for key, value in scripts.items()
                 if key in {'preinstall', 'install', 'postinstall', 'prepare', 'prepublish'}}
    return {'ecosystem': 'NPM', 'mode': 'LOCKED', 'lock_verified': True,
            'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            'lock_sha256': hashlib.sha256(lock_path.read_bytes()).hexdigest(),
            'dependencies': dependencies, 'lifecycle_scripts': lifecycle,
            'lifecycle_classification': 'DISABLED_PENDING_REVIEW' if lifecycle or any(
                x['lifecycle_declared'] for x in dependencies) else 'NONE_DECLARED',
            'install_command': ['npm', 'ci', '--ignore-scripts', '--no-audit', '--no-fund'],
            'integrity_scope': 'lockfile SRI checked by npm ci; not a malware-free guarantee'}
