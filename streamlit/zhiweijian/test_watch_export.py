"""Feed-specific compatibility and exports for desktop event follow-up."""
import csv
import gzip
import io
import re
from base64 import b64encode
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from public_http import decode_public
from watch_brief import render_brief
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
        self.assertEqual(row["摘编类别"], "图集")
        self.assertIn("柳家岔村", row["摘编题名"])
        self.assertIn("航拍", row["本站摘编"])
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
            self.assertIn("下载跟踪简报", [b.label for b in app.get("download_button")])
            app.radio(key="watch_view").set_value("查其他事件").run()
            app.text_input(key="watch_query").input("航拍").run()
            self.assertFalse(app.exception)
            self.assertTrue(any("检索结果出处" in b.label for b in app.get("download_button")))


class FollowBriefTests(unittest.TestCase):
    def test_offline_digest_has_no_implied_success_or_outgoing_requests(self):
        when = datetime(2026, 12, 15, 21, 30, tzinfo=timezone.utc)
        text = render_brief({}, when).decode()
        self.assertIn("生成于 2026-12-16 05:30", text)
        self.assertEqual(text.count("本次未读到"), len(FOLLOW))
        self.assertEqual(text.count("<article "), len(UPDATES))
        self.assertNotIn("读取成功", text)
        self.assertNotRegex(text, r"<(?:script src|iframe|img|form|link)\b")
        self.assertIn("connect-src 'none'", text)
        script = text.split("<script>", 1)[1].split("</script>", 1)[0]
        digest = b64encode(sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", text)
        self.assertEqual(text.count('data-group="photo"'), sum(r[1] == "图集" for r in UPDATES))
        self.assertEqual(text.count('data-group="video"'), sum(r[1] == "视频" for r in UPDATES))

    def test_export_includes_both_titles_without_duplicating_a_url(self):
        feed = REGIONAL.replace("会宁地震安置点航拍", "会宁地震安置点保障情况")
        snap = Snapshot(parse_index("news", feed), "2026-12-16 06:00", failed=True)
        text = render_brief({"news": snap}).decode()
        self.assertEqual(text.count(AERIAL), 1)
        self.assertIn("栏目标题　会宁地震安置点保障情况", text)
        self.assertIn("从空中看柳家岔村安置点", text)
        self.assertIn("航拍", text)
        self.assertIn("保留上次结果　2026-12-16 06:00", text)
        self.assertIn("发布 2026-12-15 22:18", text)

    def test_new_titles_are_text_and_link_sets_match(self):
        title = "甘肃会宁地震</script><img src=x>"
        fresh = Article(title, AERIAL.replace("398898", "123456"), "2026-12-15")
        unrelated = Article("渭南地震动态", AERIAL.replace("398898", "345678"), "12-15")
        snap = {"news": Snapshot((fresh, unrelated), "2026-12-16 07:07")}
        text = render_brief(snap).decode()
        self.assertNotIn(title, text)
        self.assertIn("&lt;/script&gt;&lt;img src=x&gt;", text)
        self.assertNotIn(unrelated.url, text)
        links = re.findall(r'<h3><a href="([^"]+)"', text)
        data = source_csv(watchlist(snap), sources(snap)).decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(data)))
        self.assertCountEqual(links, [row["原文链接"] for row in rows])
        self.assertFalse(rows[0]["摘编类别"])
        self.assertFalse(rows[0]["本站摘编"])
