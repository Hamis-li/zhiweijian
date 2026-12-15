"""Offline checks for stable catalogue links, dated evidence and attribution."""
import unittest
from datetime import date
from urllib.parse import urlsplit

from disaster_history import load_events
from dossiers import DOSSIERS


class DossierTests(unittest.TestCase):
    def test_public_keys_keep_their_catalogue_links(self):
        dossiers = {item["key"]: item for item in DOSSIERS}
        self.assertEqual(len(dossiers), len(DOSSIERS))
        for key, expected in {
            "zhengzhou-2021": ["hw-007"],
            "zhouqu-2010": ["hw-045", "hw-068"],
            "doksuri-2023": ["hw-013", "hw-008"],
            "luding-2022": ["hw-042"],
            "jishishan-2023": ["hw-043"],
            "mangkhut-2018": ["hw-010", "hw-069"],
        }.items():
            with self.subTest(key=key):
                self.assertEqual(dossiers[key]["event_ids"], expected)

    def test_timeline_covers_each_linked_record_and_allows_same_day_events(self):
        catalogue = {row["id"]: row for row in load_events()}
        for item in DOSSIERS:
            with self.subTest(key=item["key"]):
                self.assertRegex(item["key"], r"^[a-z][a-z0-9-]*$")
                self.assertTrue(item["title"].strip())
                self.assertTrue(item["standfirst"].strip())
                self.assertTrue(item["question"].endswith("？"))
                days = [date.fromisoformat(step["date"]) for step in item["timeline"]]
                self.assertEqual(days, sorted(days))
                self.assertTrue(item["event_ids"])
                self.assertEqual(len(item["event_ids"]), len(set(item["event_ids"])))
                for event_id in item["event_ids"]:
                    self.assertIn(date.fromisoformat(catalogue[event_id]["date"]), days)

    def test_all_evidence_has_a_local_reference_and_a_publication_date(self):
        for item in DOSSIERS:
            with self.subTest(key=item["key"]):
                sources = item["sources"]
                self.assertTrue(item["findings"])
                used = set()
                for entry in item["timeline"] + item["findings"]:
                    self.assertTrue(entry["text"].strip())
                    ref = entry["source"]
                    self.assertIs(type(ref), int)
                    self.assertIn(ref, range(len(sources)))
                    used.add(ref)
                    published = date.fromisoformat(sources[ref]["date"])
                    if "date" in entry:
                        self.assertLessEqual(date.fromisoformat(entry["date"]), published)
                    else:
                        self.assertTrue(entry["title"].strip())
                self.assertEqual(used, set(range(len(sources))))

    def test_direct_public_source_links(self):
        for item in DOSSIERS:
            with self.subTest(key=item["key"]):
                sources = item["sources"]
                self.assertEqual(len({s["url"] for s in sources}), len(sources))
                for source in sources:
                    self.assertTrue(source["publisher"].strip())
                    self.assertTrue(source["title"].strip())
                    link = urlsplit(source["url"])
                    self.assertEqual(link.scheme, "https")
                    self.assertTrue(link.hostname)
                    self.assertIsNone(link.username)
                    self.assertTrue(link.path.strip("/"))
                    self.assertNotRegex(source["url"], r"\s")

    def test_observations_stay_with_the_original_article(self):
        # In-range numeric citations can still silently break after reordering sources.
        for key, observation, article in (
            ("zhengzhou-2021", "201.9毫米", "P020220121639049697767.pdf"),
            ("zhouqu-2010", "0.44平方公里", "t20100811_5054130.html"),
            ("doksuri-2023", "236.3毫米", "t20230801_3211428.html"),
            ("luding-2022", "431户", "t20220914_422322.shtml"),
            ("jishishan-2023", "喷砂孔", "iem.cn/index/zxgl/info?id=2965"),
            ("mangkhut-2018", "2.35米", "mws201809.htm"),
        ):
            with self.subTest(key=key, observation=observation):
                item = next(row for row in DOSSIERS if row["key"] == key)
                entries = item["timeline"] + item["findings"]
                matches = [row for row in entries if observation in row["text"]]
                self.assertTrue(matches)
                for row in matches:
                    url = item["sources"][row["source"]]["url"]
                    self.assertTrue(url.endswith(article), url)


if __name__ == "__main__":
    unittest.main()
