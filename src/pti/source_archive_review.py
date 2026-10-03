"""Inspect ZIP link payloads as data. Never extract, follow, or resolve links.

PASS describes metadata only. The existing executable source reader continues
to reject every symlink, including links whose metadata passes this policy.
"""

import hashlib
import io
import stat
import zipfile


MAX_ARCHIVE_BYTES = 12 * 1024 * 1024
MAX_EXPANDED_BYTES = 40 * 1024 * 1024
MAX_ENTRIES = 3000
MAX_LINK_BYTES = 4096
POLICY = 'METADATA_ONLY_NO_PARENT_SEGMENTS_V1'


def _ambiguous(parts):
    return any(not p or p in {'.', '..'} or p.endswith((' ', '.'))
               or any(ord(c) < 32 or ord(c) == 127 or c in ':\\<>"|?*' for c in p)
               for p in parts)


def _relationship(path, target):
    """Pure archive-name arithmetic; parent segments remain policy violations."""
    if target.startswith('/') or (len(target) >= 2 and target[1] == ':'):
        return None, 'SYMLINK_TARGET_ABSOLUTE'
    parts = target.split('/')
    if _ambiguous([p for p in parts if p != '..']):
        return None, 'SYMLINK_TARGET_AMBIGUOUS'
    stack = path.split('/')[:-1]
    for part in parts:
        if part == '..':
            if len(stack) <= 1:
                return None, 'SYMLINK_TARGET_ROOT_ESCAPE'
            stack.pop()
        else:
            stack.append(part)
    return '/'.join(stack), 'SYMLINK_TARGET_TRAVERSAL' if '..' in parts else None


def inspect_source_archive(payload: bytes, *, allow_root_confined_parents: bool = False) -> dict:
    """Return provenance and a bounded manifest without reading any regular file.

    Link targets must identify an unambiguous archive entry or implied directory.
    The opt-in policy permits lexical parent segments confined to that archive;
    neither policy follows or materializes links.
    Target entries are checked by name/type only, including link ancestors. No
    host paths or target file contents are consulted. Malformed archives fail.
    """
    if len(payload) > MAX_ARCHIVE_BYTES:
        raise ValueError('ARCHIVE_SIZE_LIMIT')
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            members = archive.infolist()
            if not members or len(members) > MAX_ENTRIES or sum(x.file_size for x in members) > MAX_EXPANDED_BYTES:
                raise ValueError('ARCHIVE_EXPANSION_LIMIT')
            names, folded, roots, directories, link_names = {}, set(), set(), set(), set()
            for member in members:
                if member.orig_filename != member.filename:
                    raise ValueError('ARCHIVE_PATH_TRAVERSAL_OR_AMBIGUOUS')
                name = member.filename[:-1] if member.is_dir() else member.filename
                parts = name.split('/')
                if _ambiguous(parts):
                    raise ValueError('ARCHIVE_PATH_TRAVERSAL_OR_AMBIGUOUS')
                if name.casefold() in folded:
                    raise ValueError('ARCHIVE_DUPLICATE_OR_CASE_COLLISION')
                folded.add(name.casefold())
                names[name] = member
                roots.add(parts[0])
                mode = stat.S_IFMT(member.external_attr >> 16)
                if mode not in {0, stat.S_IFREG, stat.S_IFDIR, stat.S_IFLNK}:
                    raise ValueError('ARCHIVE_SPECIAL_FILE')
                if mode == stat.S_IFLNK:
                    if member.file_size > MAX_LINK_BYTES:
                        raise ValueError('SYMLINK_METADATA_SIZE_LIMIT')
                    link_names.add(name)
                if member.is_dir():
                    directories.add(name)
                directories.update('/'.join(parts[:i]) for i in range(1, len(parts)))
            if len(roots) != 1:
                raise ValueError('ARCHIVE_ROOT_NOT_UNIQUE')
            # A file cannot also be an implied directory. Such names would have
            # filesystem-dependent semantics, even without following a link.
            if any(name in directories and not member.is_dir() and name not in link_names
                   for name, member in names.items()):
                raise ValueError('ARCHIVE_FILE_DIRECTORY_COLLISION')
            if any('/'.join(name.split('/')[:i]) in link_names
                   for name in names for i in range(1, len(name.split('/')))):
                raise ValueError('ARCHIVE_ENTRY_THROUGH_SYMLINK')
            links = []
            for name in sorted(link_names):
                raw = archive.read(names[name])  # Symlink payload, never its target.
                try:
                    target = raw.decode('utf-8', errors='strict')
                    relationship, reason = _relationship(name, target)
                    if allow_root_confined_parents and reason == 'SYMLINK_TARGET_TRAVERSAL':
                        reason = None  # Lexical relationship already stayed within the archive root.
                except UnicodeError:
                    target, relationship, reason = None, None, 'SYMLINK_TARGET_ENCODING'
                if not reason:
                    parts = relationship.split('/')
                    if any('/'.join(parts[:i]) in link_names for i in range(1, len(parts) + 1)):
                        reason = 'SYMLINK_TARGET_INDIRECT'
                    elif relationship not in names and relationship not in directories:
                        reason = 'SYMLINK_TARGET_NOT_IN_ARCHIVE'
                links.append({'entry_path': name, 'target_bytes_hex': raw.hex(), 'target_string': target,
                              'target_sha256': hashlib.sha256(raw).hexdigest(),
                              'normalized_relationship': relationship, 'rejection_reason': reason})
    except (zipfile.BadZipFile, RuntimeError, OSError) as error:
        raise ValueError('SOURCE_ARCHIVE_METADATA_INVALID') from error
    return {'policy': 'METADATA_ONLY_ROOT_CONFINED_V2' if allow_root_confined_parents else POLICY,
            'archive_sha256': hashlib.sha256(payload).hexdigest(),
            'archive_bytes': len(payload), 'archive_root': next(iter(roots)), 'entry_count': len(members),
            'symlinks': links, 'metadata_policy_result': 'REJECTED' if any(x['rejection_reason'] for x in links) else 'PASS',
            'materialization_result': 'REJECT_SYMLINK' if links else 'REQUIRES_EXISTING_SOURCE_REVIEW',
            'target_content_read': False, 'host_path_resolved': False, 'links_materialized': False}
