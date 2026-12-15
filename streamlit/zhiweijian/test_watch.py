"""Offline contract checks for the event desk, official indexes and shared routes."""
import csv
import gzip
import io
import ssl
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from streamlit.testing.v1 import AppTest

import data_online
import live_ui
import public_http
from public_routes import EVENT_IDS, entry_route
from reader import EXTRAS, public_data, route_jump
import watch_feeds as feeds
from watch_sources import FEEDS, REPORTS, UPDATES, editorial_rows, search_links
from watch_ui import report_csv, source_status

NEWS = '<li><a href="./202612/t20261215_742858.shtml">甘肃会宁地震救援进展<span>2026-12-15 21:15</span></a></li>'
LOCAL = '<li><a href="info/1026/30731.htm" title="会宁地震应急通报">当地情况<span>12-15</span></a></li>'
INDEX = '<a href="../../zfxxgkpt/fdzdgknr/202409/t20240921_501979.shtml">江西新余火灾事故调查报告<span>2024-09-21</span></a>'


class IndexTests(unittest.TestCase):
    def test_current_column_patterns_and_date_precision(self):
        one, = feeds.parse_index("mem", NEWS + NEWS)
        self.assertIn(one.url, {row[-1] for row in UPDATES})
        self.assertEqual(one.published, "2026-12-15 21:15")
        self.assertEqual(one.title, "甘肃会宁地震救援进展")
        self.assertTrue(feeds.matches_quake(one))
        local, = feeds.parse_index("gs", LOCAL)
        self.assertEqual(local.published, "12-15")
        self.assertEqual(local.title, "会宁地震应急通报")
        self.assertEqual(local.url, next(row[-1] for row in UPDATES if row[3] == "甘肃省地震局"))
        report, = feeds.parse_index("reports", INDEX)
        self.assertEqual(report.url, REPORTS[0][-1])
        self.assertEqual(report.published, "2024-09-21")

    def test_only_canonical_original_links_are_displayed(self):
        for bad in ("https://example.org/202612/t20261215_742858.shtml",
                    "//www.mem.gov.cn.example.org/xw/202612/t20261215_742858.shtml",
                    "javascript:void(0)", "/xw/202612/t20261215_742858.shtml?share=private",
                    "http://www.mem.gov.cn/xw/202612/t20261215_742858.shtml",
                    "https://www.mem.gov.cn@other.invalid/xw/202612/t20261215_742858.shtml"):
            with self.subTest(link=bad), self.assertRaises(ValueError):
                feeds.parse_index("mem", NEWS.replace("./202612/t20261215_742858.shtml", bad))
        with self.assertRaises(ValueError):
            feeds.parse_index("mem", NEWS.replace("12-15", "13-40"))
        with self.assertRaises(ValueError):
            feeds.parse_index("mem", "<h1>网站维护</h1>")

    def test_search_does_not_label_other_places_as_huining(self):
        self.assertFalse(feeds.matches_quake(feeds.Article("渭南地震动态", "", "12-15")))
        self.assertFalse(feeds.matches_quake(feeds.Article("会宁地震旧闻", "", "2020-12-15")))
        self.assertTrue(feeds.matches_quake(feeds.Article("甘肃、宁夏地震救助", "", "12-15")))
        rows = [*REPORTS, *REPORTS]
        self.assertEqual(list(feeds.matching_reports(rows, "长沙 4.29")), [REPORTS[2]])
        self.assertEqual(list(feeds.matching_reports(rows, "渭南")), [])
        self.assertEqual(len(list(feeds.matching_reports(rows, ""))), 4)

    def test_titles_and_local_reports_can_point_to_one_source(self):
        rows, details = editorial_rows()
        self.assertEqual(len(rows), len(details))
        self.assertEqual(sorted(rows, key=lambda r: r[0], reverse=True), rows)
        headlines = [("2026-12-15", "会宁地震救援进展", rows[0][2])]
        merged = list(feeds.matching_reports(headlines + rows, "会宁 地震", details))
        self.assertEqual(len(merged), len(rows))
        self.assertEqual(merged[0], headlines[0])
        self.assertEqual([r[1] for r in feeds.matching_reports(rows, "谢家岔村 板房", details)],
                         ["甘肃会宁地震 · 谢家岔村开始搭建活动板房"])
        self.assertTrue(list(feeds.matching_reports(rows, "西吉 红庄村", details)))
        self.assertFalse(list(feeds.matching_reports(rows, "渭南", details)))

    def test_outage_keeps_last_success_without_inventing_a_check_time(self):
        channel = feeds.Channel("mem")
        with patch.object(feeds, "download_index", side_effect=[NEWS, TimeoutError(), NEWS]) as get:
            snap = channel.read()
            self.assertFalse(snap.failed)
            self.assertTrue(snap.fetched)
            self.assertEqual(channel.read(True), snap)
            get.assert_called_once()
            channel.checked -= 610
            failed = channel.read()
            self.assertTrue(failed.failed)
            self.assertEqual((failed.rows, failed.fetched), (snap.rows, snap.fetched))
            self.assertIn("保留", source_status("mem", failed))
            channel.checked -= 35
            self.assertFalse(channel.read().failed)

    def test_sources_degrade_independently_and_before_first_success(self):
        def mock_download(key):
            if key == "gs":
                raise ConnectionResetError()
            return NEWS
        channels = {k: feeds.Channel(k) for k in ("gs", "mem")}
        with patch.object(feeds, "CHANNELS", channels), patch.object(feeds, "download_index", mock_download):
            snapshots = feeds.read_channels(["mem", "gs", "private"])
            self.assertEqual(len(snapshots["mem"].rows), 1)
            self.assertEqual(snapshots["gs"], feeds.Snapshot(failed=True))
            self.assertNotIn("private", snapshots)

    def test_gzip_limits_and_https_transport(self):
        self.assertEqual(public_http.decode_public(gzip.compress(NEWS.encode()), 512), NEWS)
        with self.assertRaises(ValueError):
            public_http.decode_public(gzip.compress(b"x" * 2048), 128)
        with patch("public_http.subprocess.run") as run, patch("public_http.shutil.which", return_value="curl"):
            with self.assertRaises(KeyError):
                public_http.system_text("https://example.org")
            run.assert_not_called()
            run.return_value.stdout = gzip.compress(b'{"ok":true}')
            with patch("urllib.request.urlopen", side_effect=ssl.SSLEOFError()):
                self.assertEqual(data_online._http_json(data_online.USGS_FEED), {"ok": True})
            cmd = run.call_args.args[0]
            self.assertIn("=https", cmd)
            self.assertNotIn("-k", cmd)
            self.assertEqual(cmd[-1], data_online.USGS_FEED)

    def test_no_fallback_after_http_error_or_certificate_failure(self):
        for error in [urllib.error.HTTPError(FEEDS["mem"][1], 403, "denied", {}, None),
                      urllib.error.URLError(ssl.SSLCertVerificationError("certificate"))]:
            if isinstance(error, urllib.error.HTTPError):
                self.addCleanup(error.close)
            with patch("urllib.request.build_opener") as opener, patch.object(feeds, "system_text") as get:
                opener.return_value.open.side_effect = error
                self.assertTrue(feeds.Channel("mem").read().failed)
                get.assert_not_called()

    def test_csv_sanitizes_formula_like_titles(self):
        raw = report_csv([("2024-01-01", "=1+1", REPORTS[0][2])])
        record = next(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(record["报告题名"], "'=1+1")

    def test_only_expected_search_links_and_encoded_query(self):
        key = "渭南 & 地震?x=<a>"
        for url in search_links(key).values():
            parts = urlsplit(url)
            self.assertEqual((parts.scheme, parts.netloc), ("https", "www.bing.com"))
            self.assertTrue(parse_qs(parts.query)["q"][0].startswith(key))
            self.assertNotIn("<", url)
        self.assertFalse(search_links("  "))
        query = live_ui.report_query({"id": "us7000u61t", "time_ms": 1797196400000,
                                      "date": "2026-12-13 21:13:20 UTC"})
        self.assertEqual(query, "甘肃会宁 地震 2026年12月14日")


class RoutesAndMediaTests(unittest.TestCase):
    def test_addresses_identify_one_public_position_only(self):
        self.assertEqual(len(EVENT_IDS), len(set(EVENT_IDS)))
        self.assertIn("0720-1700-metro", EVENT_IDS)
        self.assertIn("0720-1700-rain", EVENT_IDS)
        for item in EVENT_IDS:
            self.assertRegex(item, r"^\d{4}-\d{4}-[a-z]+$")
            location = entry_route({"case": "zhengzhou-2021", "node": item})
            self.assertEqual(location["reader_location"]["node"], item)
        self.assertEqual(entry_route({"case": "luding-2022", "compare": "zhouqu-2010"})
                         ["next_module"], "双案对照")
        for args in [{"case": "luding-2022", "compare": "luding-2022"},
                     {"case": "zhouqu-2010", "node": EVENT_IDS[0]},
                     {"case": "zhengzhou-2021", "node": "99"},
                     {"case": "zhengzhou-2021", "section": "javascript:alert()"},
                     {"case": "zhengzhou-2021", "workspace": "review"},
                     {"case": ["private"]}, {"workspace": "file"}, {"story": "other"}]:
            self.assertFalse(entry_route(args), args)

    def test_reader_only_uses_public_material_and_loads_extra_images_on_demand(self):
        home = public_data()
        self.assertFalse(home["photos"]["extra"])
        self.assertNotIn("private", home)
        for key in EXTRAS:
            with self.subTest(key=key):
                photo = public_data(start=key, image_key=key)["photos"]
                self.assertRegex(photo["extra"], r"^data:image/(?:jpeg|png);base64,")
                self.assertEqual(photo["imageKey"], key)
        self.assertEqual(len(EXTRAS) + 1, len(home["dossiers"]))
        self.assertEqual(route_jump("watch", [])["watch_entry"], "会宁地震")
        self.assertEqual(route_jump({"query": "渭南 地震", "view": "search"}, [])["watch_prefill"], "渭南 地震")
        self.assertFalse(route_jump({"key": "../", "section": "photos", "view": "home"}, []))
        self.assertTrue((Path(__file__).parent / "art/huining-usgs-v5.jpg").is_file())

    def test_deep_link_and_fallback_to_curated_reports(self):
        def unavailable(keys, refresh=False):
            return {name: feeds.Snapshot(failed=True) for name in keys}
        with patch("watch_ui.read_channels", unavailable):
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=15)
            app.query_params["story"] = "reports"
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["module"], "事件跟踪")
            self.assertEqual(app.radio(key="watch_view").value, "调查报告")
            self.assertTrue(any("4 条报告出处" in b.label for b in app.get("download_button")))
            app.text_input(key="report_terms").input("郑州").run()
            self.assertTrue(any("1 条报告出处" in b.label for b in app.get("download_button")))
            app.button(key="reports_now").click().run()
            self.assertFalse(app.exception)
            app.radio(key="watch_view").set_value("会宁地震").run()
            self.assertFalse(app.exception)
            self.assertTrue(app.button(key="watch_now"))
            app.sidebar.radio[0].set_value("研究首页").run()
            self.assertEqual(app.session_state["module"], "研究首页")

    def test_untrusted_titles_are_text(self):
        from watch_ui import _entries
        html = _entries([("12-15", "<script>bad()</script>", UPDATES[0][-1])])
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
