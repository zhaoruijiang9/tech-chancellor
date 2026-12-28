import json
import tempfile
import unittest
from pathlib import Path

from pti.opportunity_intelligence import _digest
from pti.opportunity_review import _cached_interpretation


class OpportunityCacheTests(unittest.TestCase):
    def test_interrupted_empty_cache_is_discarded(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "review.json"
            cache.write_text("", encoding="utf-8")
            self.assertIsNone(_cached_interpretation(cache, "key"))
            self.assertFalse(cache.exists())

    def test_valid_cache_is_returned(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "review.json"
            value = {"packet_digest": "key", "interpretation": {"recommendation": "WATCH"}}
            value["interpretation_digest"] = _digest(value["interpretation"])
            cache.write_text(json.dumps(value), encoding="utf-8")
            self.assertEqual(_cached_interpretation(cache, "key")["interpretation"]["recommendation"], "WATCH")

    def test_tampered_cache_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory) / "review.json"
            value = {"packet_digest": "key", "interpretation": {"recommendation": "WATCH"}}
            value["interpretation_digest"] = _digest({"recommendation": "NO_ACTION"})
            cache.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaises(ValueError):
                _cached_interpretation(cache, "key")


if __name__ == "__main__":
    unittest.main()
