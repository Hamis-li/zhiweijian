"""Regression checks independent of an installed PDF reader or network access."""
from datetime import datetime
import unittest

from zhengzhou_report import REPORT


class ZhengzhouReportTests(unittest.TestCase):
    def test_chronology_and_lanes(self):
        events = REPORT["events"]
        times = [datetime.strptime(row["time"], "%Y-%m-%d %H:%M") for row in events]
        self.assertEqual(times, sorted(times))
        self.assertEqual({t.date().isoformat() for t in times},
                         {"2021-07-19", "2021-07-20", "2021-07-21"})
        self.assertEqual({row["lane"] for row in events},
                         {"预警与响应", "雨情与汛情", "地铁五号线", "京广北隧道", "山丘区"})
        for row in events:
            self.assertIs(type(row["approximate"]), bool)

    def test_references_remain_printed_page_numbers(self):
        self.assertEqual(
            REPORT["source"],
            "https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/202201/P020220121639049697767.pdf",
        )
        for item in REPORT["events"] + REPORT["chapters"]:
            with self.subTest(title=item["title"]):
                self.assertIs(type(item["page"]), int)
                self.assertIn(item["page"], range(1, 45))
                self.assertTrue(item["title"].strip())
                self.assertTrue(item["text"].strip())

        # Printed pages. Only a link to the PDF reader adds the two front pages.
        times_by_page = {}
        for row in REPORT["events"]:
            times_by_page.setdefault(row["page"], []).append(row["time"][8:])
        self.assertEqual(times_by_page, {
            3: ["20 17:00"],
            8: ["19 20:00", "19 23:30", "20 10:30", "20 16:01", "20 16:30", "21 04:00"],
            9: ["20 06:00"],
            10: ["20 08:00", "20 08:30", "20 18:58"],
            12: ["20 15:09", "20 16:00", "20 18:04"],
            13: ["20 17:00", "20 17:46", "20 17:47", "20 19:48"],
            14: ["20 15:00", "20 15:38", "20 16:16", "20 17:30"],
            15: ["21 00:40"],
            16: ["20 13:30"],
        })

    def test_approximate_events_are_labeled_separately_from_observations(self):
        events = REPORT["events"]
        approximate = {(r["time"], r["lane"]) for r in events if r["approximate"]}
        self.assertEqual(approximate, {
            ("2021-07-20 08:00", "预警与响应"),
            ("2021-07-20 15:00", "京广北隧道"),
            ("2021-07-20 17:00", "地铁五号线"),
        })
        for end, lane, interval, value in (
            ("13:30", "山丘区", "13时15分至13时30分", "2.4米"),
            ("17:00", "雨情与汛情", "16时至17时", "201.9毫米"),
        ):
            matches = [r for r in events if r["lane"] == lane and r["time"] == "2021-07-20 " + end]
            self.assertEqual(len(matches), 1)
            self.assertIn(interval, matches[0]["text"])
            self.assertIn(value, matches[0]["text"])
            self.assertFalse(matches[0]["approximate"])

    def test_chapter_evidence_and_reporting_dates(self):
        chapters = {row["page"]: row["text"] for row in REPORT["chapters"]}
        for page, details in (
            (6, ["主城区", "129人", "251人", "156人"]),
            (9, ["指挥中心", "常庄水库"]),
            (11, ["7月29日", "97人", "9月30日", "380人", "139人"]),
            (13, ["0.24米", "验算", "0.5米"]),
            (16, ["危险区", "200多人"]),
            (43, ["预警", "启动标准"]),
        ):
            with self.subTest(page=page):
                for detail in details:
                    self.assertIn(detail, chapters[page])


if __name__ == "__main__":
    unittest.main()
