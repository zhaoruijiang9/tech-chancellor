import unittest
from pathlib import Path


class DashboardAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = Path(__file__).parents[1] / "src" / "pti" / "dashboard_assets"
        cls.html = (cls.assets / "index.html").read_text(encoding="utf-8")
        cls.script = "\n".join((cls.assets / asset).read_text(encoding="utf-8")
                               for asset in ("app.js", "search.js", "views.js", "evidence.js"))
        cls.styles = (cls.assets / "app.css").read_text(encoding="utf-8")
    def test_body_view_state_does_not_shadow_clickable_view_targets(self):
        self.assertIn("document.body.dataset.currentView = state.view", self.script)
        self.assertNotIn("document.body.dataset.view = state.view", self.script)
        self.assertIn('body[data-current-view="home"]', self.styles)

    def test_navigation_uses_native_hash_routes_separate_from_dynamic_content(self):
        self.assertIn('href="#capabilities"', self.html)
        self.assertIn('href="#capability/', self.script)
        self.assertIn('href="#document/', self.script)
        self.assertIn("window.addEventListener('hashchange'", self.script)
        self.assertIn("app.addEventListener('click'", self.script)
        self.assertNotIn("document.addEventListener('click'", self.script)
if __name__ == "__main__":
    unittest.main()
