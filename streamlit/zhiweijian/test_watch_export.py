"""Feed-specific compatibility and exports for desktop event follow-up."""
import csv
import gzip
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from public_http import decode_public
from watch_export import FOLLOW, sources, source_csv, watchlist
from watch_feeds import Article, Snapshot, parse_index
from watch_sources import AERIAL, UPDATES

REGIONAL = ('<meta http-equiv="Content-Type" content="text/html; charset=gb2312">'
            '<a href="/news/2026/12-15/398898.shtml"><img src="/preview.png">'
            '<p>会宁地震安置点航拍</p></a>')


class LocalNewsTests(unittest.TestCase):
    def test_publisher_declared_charset_only_for_regional_column(self):
        encoded = REGIONAL.encode("gb18030")
        for raw in (encoded, gzip.compress(encoded)):
            self.assertEqual(decode_public(raw, 1000, key="news"), REGIONAL)
            with self.assertRaises(UnicodeDecodeError):
                decode_public(raw, 1000, key="mem")
        current = REGIONAL.replace("gb2312", "utf-8")
        self.assertEqual(decode_public(current.encode(), 1000, key="news"), current)
        with self.assertRaises(ValueError):
            decode_public(gzip.compress(encoded), 100, key="news")

    def test_order_deduplication_and_foreign_links(self):
        old = REGIONAL.replace("12-15", "12-14")
        bad = REGIONAL.replace("/news/", "https://other.invalid/news/")
        routes = parse_index("news", old + REGIONAL + REGIONAL + bad)
        self.assertEqual(len(routes), 2)
        self.assertEqual(routes[0], Article("会宁地震安置点航拍", AERIAL, "2026-12-15"))
        for text in (REGIONAL.replace("12-15", "15-15"), REGIONAL.replace(".shtml", ".shtml?user=12"),
                     REGIONAL.replace("/news/", "/part/"), bad):
            with self.assertRaises(ValueError):
                parse_index("news", text)

    def test_handover_csv_preserves_date_basis_and_previous_success(self):
        snapshots = {k: Snapshot(failed=True) for k in FOLLOW}
        self.assertEqual(len(watchlist(snapshots)), len(UPDATES))
        snapshots["news"] = Snapshot(parse_index("news", REGIONAL), "2026-12-16 04:00", failed=True)
        rows = watchlist(snapshots)
        self.assertEqual(len(rows), len(UPDATES))
        labels = sources(snapshots)
        row = next(csv.DictReader(io.StringIO(source_csv(rows, labels).decode("utf-8-sig"))))
        self.assertEqual(row["来源状态"], "保留上次结果")
        self.assertEqual(row["原文链接"], AERIAL)
        self.assertEqual(row["日期依据"], "链接日期")
        self.assertEqual(row["摘编所据发布时间（北京时间）"], "2026-12-15 22:18")
        self.assertEqual(row["最近成功读取时间（北京时间）"], "2026-12-16 04:00")
        self.assertIn(b"'=1+1", source_csv([("12-15", "=1+1", AERIAL)], labels))

    def test_failed_sources_do_not_prevent_news_or_download(self):
        def only_news(keys, refresh=False):
            return {k: Snapshot(parse_index("news", REGIONAL), "2026-12-16 04:00") if k == "news"
                    else Snapshot(failed=True) for k in keys}
        with patch("watch_ui.read_channels", only_news):
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=15)
            app.query_params["story"] = "updates"
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.radio(key="watch_view").value, "通报与报道")
            self.assertTrue(any("会宁地震跟踪出处" in b.label for b in app.get("download_button")))
            app.radio(key="watch_view").set_value("查其他事件").run()
            app.text_input(key="watch_query").input("航拍").run()
            self.assertFalse(app.exception)
            self.assertTrue(any("检索结果出处" in b.label for b in app.get("download_button")))
