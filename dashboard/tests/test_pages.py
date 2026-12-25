"""Buttons that open another page. Run from the repo root: python -m unittest discover dashboard/tests"""
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent.parent / "app.py"
ROAD = "NH 183 Mundakayam–Kumily"


class ButtonsKeepTheRoute(unittest.TestCase):
    def open_nh183(self, page=None):
        at = AppTest.from_file(str(APP), default_timeout=60).run()
        at.selectbox(key="route_id").select("NH183").run()
        if page:
            next(b for b in at.button if b.label == page).click().run()
        return at

    def press(self, at, words):
        next(b for b in at.button if words in b.label).click().run()
        self.assertFalse(at.exception)
        return at

    def assert_nh183(self, at, title):
        self.assertEqual(at.title[0].value, title)
        self.assertEqual(at.selectbox(key="route_id").value, "NH183")
        self.assertIn(f"**{ROAD}**", [m.value for m in at.markdown])
        self.assertTrue(any("Not validated" in m.value for m in at.markdown))

    def test_see_the_worst_10(self):
        self.assert_nh183(self.press(self.open_nh183(), "See the worst 10"), "Worst 10 spots")

    def test_show_on_map_from_overview(self):
        self.assert_nh183(self.press(self.open_nh183(), "Show on map"), "Sight-distance map")

    def test_show_on_map_from_worst_10(self):
        at = self.open_nh183("See the worst 10")
        self.assert_nh183(self.press(at, "on the map"), "Sight-distance map")


if __name__ == "__main__":
    unittest.main()
