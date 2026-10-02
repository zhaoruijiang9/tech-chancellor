import json
from pathlib import Path
import tempfile
import unittest
from pti.cli import validate_output_root


class CliSafetyTests(unittest.TestCase):
    def test_configured_root_is_never_an_output_target(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'state').mkdir()
            protected = root / 'sensitive-project'
            (root / 'state/protected_roots.local.json').write_text(json.dumps({'version':1,'protected_roots':[str(protected)]}))
            self.assertFalse(validate_output_root(protected, root).allowed)

    def test_discovery_has_no_execution_surface(self):
        from pti.cli import ALLOWED_PHASE_1_ACTIONS
        self.assertEqual(ALLOWED_PHASE_1_ACTIONS, {'discover', 'score', 'route', 'report'})
