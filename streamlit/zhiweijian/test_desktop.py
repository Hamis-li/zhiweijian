"""Release checks for the portable reader and the unpacked GitHub preview."""
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

import desktop
from reader import BASE, EXTRAS
from watch_sources import REPORTS, UPDATES


def payload(text):
    start = '<script type="application/json" id="publicData">'
    return json.loads(text.split(start, 1)[1].split("</script>", 1)[0])


class DesktopTests(unittest.TestCase):
    def test_zip_preview_is_current_and_relative(self):
        text = (BASE / "desktop.html").read_text(encoding="utf8")
        self.assertTrue(text == desktop.render_desktop(linked=True),
                        "Rebuild the GitHub preview with python desktop.py --linked")
        data = payload(text)
        visuals = data["photos"]
        files = [data["cover"], data["plates"], visuals["morning"], visuals["street"],
                 *visuals["collection"].values(), "art/huining-usgs-v5.jpg"]
        files += re.findall(r'<(?:script src|link rel="stylesheet" href)="([^"]+)"', text)
        self.assertEqual(set(visuals["collection"]), set(EXTRAS))
        for name in files:
            path = (BASE / name).resolve()
            self.assertTrue(path.is_file() and BASE.resolve() in path.parents, name)
        self.assertNotIn("data:image/", text)

    def test_portable_is_self_contained_and_has_no_user_inputs(self):
        desktop.portable_reader.cache_clear()
        with patch("watch_ui.read_channels", side_effect=AssertionError("No external queries")):
            text = desktop.portable_reader().decode("utf8")
        self.assertFalse(re.search(r'<script src=|<link rel="stylesheet"|(?:<iframe\b|<form\b)', text))
        self.assertTrue("connect-src 'none'" in text and "no-referrer" in text)
        self.assertNotIn(str(Path.home()), text)
        data = payload(text)
        self.assertTrue(data["standalone"])
        self.assertEqual(len(data["stories"]), len(UPDATES))
        self.assertEqual(len(data["reports"]), len(REPORTS))
        self.assertEqual(set(data), {"app", "cover", "plates", "dossiers", "report", "records",
                                    "photos", "view", "dark", "start", "location", "eventIds",
                                    "extractor", "gallery", "standalone", "stories", "reports", "notes",
                                    "catalogue", "topicCss"})
        self.assertGreaterEqual(len(data["catalogue"]["reports"]), 40)
        self.assertNotIn("live", data["catalogue"])
        self.assertEqual(data["location"], {})
        self.assertIsNone(data["start"])
        for image in data["photos"]["collection"].values():
            self.assertTrue(image.startswith("data:image/"))
        self.assertTrue('class="w-map"' in text and '<img src="data:image/jpeg;base64,' in text)
        self.assertEqual(text.count('class="w-card"'), len(UPDATES))

    def test_embedded_data_stays_text(self):
        title = "</script><div>example</div>"
        with patch("desktop.REPORTS", [("2024-03-01", title, "https://example.org/")]):
            text = desktop.render_desktop(linked=True)
        self.assertNotIn(title, text)
        self.assertEqual(payload(text)["reports"][0][1], title)
        with self.assertRaises(ValueError):
            desktop._script("comment </ScRipt>")

    def test_published_material_only_even_when_a_session_has_imports(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_file(str(BASE / "app.py"), default_timeout=15)
        marker = "private-review-placeholder-Mh29d8"
        app.session_state["watch_query"] = marker
        app.session_state["review_note"] = marker
        app.run()
        self.assertFalse(app.exception)
        self.assertIn("下载离线演示", [b.label for b in app.get("download_button")])
        self.assertNotIn(marker.encode(), desktop.portable_reader())


if __name__ == "__main__":
    unittest.main()
