import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile

from pti.activation_worker import safe_readme_from_archive
from pti.execution_adapter import extract_reviewed_source


def archive(entries=(), root='repo'):
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w') as z:
        z.writestr(root + '/README.md', 'Untrusted ordinary content')
        z.writestr(root + '/docs/base.md', 'Target contents must never be read')
        for name, target in entries:
            info = zipfile.ZipInfo(root + '/' + name)
            info.create_system = 3
            info.external_attr = 0o120777 << 16
            z.writestr(info, target)
    return output.getvalue()


class SourceArchiveReviewTests(unittest.TestCase):
    def inspect(self, payload):
        from pti.source_archive_review import inspect_source_archive
        return inspect_source_archive(payload)

    def test_metadata_only_never_reads_target_or_resolves_host_path(self):
        payload = archive([('AGENTS.md', b'docs/base.md')])
        reads = []
        original = zipfile.ZipFile.read

        def tracked(z, member, *args, **kwargs):
            reads.append(member.filename if isinstance(member, zipfile.ZipInfo) else member)
            return original(z, member, *args, **kwargs)

        with patch.object(zipfile.ZipFile, 'read', tracked), \
                patch.object(Path, 'resolve', side_effect=AssertionError('No host resolution')):
            result = self.inspect(payload)
        self.assertEqual(reads, ['repo/AGENTS.md'])
        self.assertEqual(result['metadata_policy_result'], 'PASS')
        self.assertEqual(result['materialization_result'], 'REJECT_SYMLINK')
        self.assertEqual(result['archive_sha256'], hashlib.sha256(payload).hexdigest())
        link = result['symlinks'][0]
        self.assertEqual(link['normalized_relationship'], 'repo/docs/base.md')
        self.assertEqual(bytes.fromhex(link['target_bytes_hex']), b'docs/base.md')
        self.assertFalse(result['target_content_read'])
        self.assertFalse(result['host_path_resolved'])

    def test_parent_segments_rejected_even_when_lexically_inside_archive(self):
        result = self.inspect(archive([('docs/link', '../README.md')]))
        link = result['symlinks'][0]
        self.assertEqual(link['normalized_relationship'], 'repo/README.md')
        self.assertEqual(link['rejection_reason'], 'SYMLINK_TARGET_TRAVERSAL')
        self.assertEqual(result['metadata_policy_result'], 'REJECTED')

    def test_absolute_traversal_escape_and_ambiguous_targets_rejected(self):
        for target, reason in [('/etc/passwd', 'SYMLINK_TARGET_ABSOLUTE'),
                               ('C:/private', 'SYMLINK_TARGET_ABSOLUTE'),
                               ('../../outside', 'SYMLINK_TARGET_ROOT_ESCAPE'),
                               ('docs\\base.md', 'SYMLINK_TARGET_AMBIGUOUS'),
                               ('docs/./base.md', 'SYMLINK_TARGET_AMBIGUOUS'),
                               ('missing', 'SYMLINK_TARGET_NOT_IN_ARCHIVE'),
                               (b'\xff', 'SYMLINK_TARGET_ENCODING'),
                               ('docs/base.md\x00', 'SYMLINK_TARGET_AMBIGUOUS')]:
            with self.subTest(target=target):
                result = self.inspect(archive([('link', target)]))
                self.assertEqual(result['symlinks'][0]['rejection_reason'], reason)

    def test_chains_cycles_and_symlink_parent_not_followed(self):
        for links in [[('a', 'b'), ('b', 'a')],
                      [('a', 'b'), ('b', 'docs/base.md')],
                      [('a', 'docs'), ('b', 'a/base.md')]]:
            result = self.inspect(archive(links))
            self.assertEqual(result['symlinks'][0 if links[0][1] == 'b' else 1]['rejection_reason'],
                             'SYMLINK_TARGET_INDIRECT')

    def test_runtime_entry_points_still_reject_safe_metadata_and_write_nothing(self):
        payload = archive([('AGENTS.md', 'docs/base.md')])
        self.assertEqual(self.inspect(payload)['metadata_policy_result'], 'PASS')
        with self.assertRaisesRegex(ValueError, 'ARCHIVE_SYMLINK'):
            safe_readme_from_archive(payload)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source'
            with self.assertRaisesRegex(ValueError, 'ARCHIVE_SYMLINK'):
                extract_reviewed_source(payload, source)
            self.assertFalse(source.exists())

    def test_duplicate_case_collision_multiple_roots_and_unsafe_member_rejected(self):
        for name in ['repo/readme.md', 'other/file', 'repo/../outside', 'repo/C:/file']:
            output = io.BytesIO(archive())
            with zipfile.ZipFile(output, 'a') as z:
                z.writestr(name, 'data')
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.inspect(output.getvalue())

    def test_limits_apply_before_reading_symlink_bytes(self):
        with patch.object(zipfile.ZipFile, 'read', side_effect=AssertionError('Unbounded read')):
            with self.assertRaisesRegex(ValueError, 'SYMLINK_METADATA_SIZE_LIMIT'):
                self.inspect(archive([('link', 'x' * 4097)]))

    def test_zip_filename_truncation_cannot_hide_ambiguous_bytes(self):
        payload = archive().replace(b'repo/docs/base.md', b'repo/doc\x00base.md!')
        with self.assertRaisesRegex(ValueError, 'ARCHIVE_PATH_TRAVERSAL_OR_AMBIGUOUS'):
            self.inspect(payload)

    def test_no_symlinks_metadata_does_not_authorize_execution(self):
        result = self.inspect(archive())
        self.assertEqual(result['symlinks'], [])
        self.assertEqual(result['materialization_result'], 'REQUIRES_EXISTING_SOURCE_REVIEW')
        self.assertEqual(result, self.inspect(archive()))


if __name__ == '__main__':
    unittest.main()
