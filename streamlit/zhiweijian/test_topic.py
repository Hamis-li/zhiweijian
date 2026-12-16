"""Offline checks for the public case builder. No tests depend on a live news service."""
import json
import subprocess
import unittest
from datetime import date
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from streamlit.testing.v1 import AppTest

import topic_online as news
from public_http import INDEX_LIMIT
from public_routes import entry_route
from reader import BASE, route_jump
from topic_catalog import catalog
from topic_ui import prepare

CCTV = "https://news.cctv.com/2020/03/07/ARTIdemo123.shtml"
VIDEO = "https://tv.cctv.com/2020/03/08/VIDEdemo456.shtml"
PHOTO = "https://www.chinanews.com.cn/tp/hd2011/2020/03-08/123456.shtml"
STAMP = "2020-03-08 20:30"


def item(**overrides):
    return dict({"url": PHOTO, "title": ["<em>泉州</em>欣佳酒店", "坍塌后的救援现场"],
                 "pubtime": STAMP + ":32", "primary_channel": "tp",
                 "content_without_tag": "<em>现场</em>" * 100}, **overrides)


def doc(*records):
    return "<script>var docArr = " + json.dumps(records) + "; ignored();</script>"


def cctv(url):
    return (f'<span lanmu1="{url}"><a id="web_content_0"><em>酒店</em>坍塌救援</a></span>'
            '<p class="bre">救援人员正在<em>现场</em>进行搜救工作</p>'
            f'<span class="tim">发布时间 {STAMP}</span>')


class TopicSources(unittest.TestCase):
    def test_search_contract(self):
        self.assertEqual(news.public_name("　长沙  ４·２９ 自建房　"), "长沙 4·29 自建房")
        for raw in [None, {}, " ", "火", "2020", "https://example.org/", "www.example.org",
                    "test@example.org", "事故 123456789", "公告 138-0000-0000", "密码", "火灾" * 46]:
            with self.subTest(raw=raw):
                self.assertFalse(news.public_name(raw))
                with self.assertRaises(ValueError):
                    news.search_url("web", raw)
        for key in news.DESKS:
            parts = urlsplit(news.search_url(key, "泉州 酒店 坍塌"))
            fields = parse_qs(parts.query)
            self.assertEqual(parts.scheme, "https")
            if key in ("web", "video"):
                self.assertEqual(parts.hostname, "search.cctv.com")
                self.assertEqual(fields["qtext"], ["泉州 酒店 坍塌"])
            else:
                self.assertEqual(parts.hostname, "sou.chinanews.com.cn")
                self.assertEqual(fields["q"], ["泉州 酒店 坍塌"])
                self.assertEqual(fields["sortType"], ["time" if key == "recent" else "_score"])
                self.assertEqual(fields["channel"], ["tp" if key == "photo" else "all"])

    def test_news_results(self):
        rows = news.parse_china(doc(item(), item(url=PHOTO.replace("https:", "http:")), None,
                                    item(pubtime="2024-02-31"), item(url="https://example.org/x.shtml")))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["date"], STAMP)
        self.assertEqual(rows[0]["kind"], "图集")
        self.assertEqual(rows[0]["title"], "泉州欣佳酒店 坍塌后的救援现场")
        self.assertLessEqual(len(rows[0]["note"]), 78)
        self.assertNotIn("<em>", rows[0]["note"])
        rows = news.parse_china(doc(item(primary_channel="sp", url=PHOTO.replace("/tp/", "/shipin/"),
                                        pubtime="", createtime=STAMP)))
        self.assertEqual((rows[0]["kind"], rows[0]["basis"]), ("视频", "索引时间"))

    def test_newsroom_links_dates_and_uploads(self):
        rows = news.parse_web(cctv(CCTV) + cctv(CCTV) + cctv(VIDEO))
        self.assertEqual([r["url"] for r in rows], [CCTV, VIDEO])
        self.assertEqual(rows[0]["title"], "酒店坍塌救援")
        self.assertEqual(rows[0]["date"], STAMP)
        self.assertEqual(rows[1]["kind"], "视频")
        clips = news.parse_video(json.dumps({"list": [None, {}, {"urllink": CCTV},
            {"urllink": VIDEO, "all_title": "酒店坍塌现场救援", "uploadtime": STAMP}]}))
        self.assertEqual([(r["url"], r["basis"]) for r in clips], [(VIDEO, "上传时间")])

    def test_changed_markup_differs_from_no_hits(self):
        self.assertEqual(news.parse_web("没有找到相关结果"), [])
        self.assertEqual(news.parse_video('{"list":[],"total":0}'), [])
        self.assertEqual(news.parse_china("var totalNum=0; var docArr=[];"), [])
        for parser, value in [(news.parse_web, "unknown"), (news.parse_china, "var docArr=call()"),
                              (news.parse_china, doc()), (news.parse_video, '{"list":[]}'),
                              (news.parse_video, "not json"), (news.parse_china, "var docArr={}")]:
            with self.assertRaises(ValueError):
                parser(value)

    def test_only_detail_pages(self):
        for url in [CCTV.replace("cctv.com", "cctv.com.example.org"), CCTV+"?key=x",
                    CCTV.replace("https://", "https://reader@"), CCTV.replace("https:", "file:"),
                    "https://news.cctv.com/", "https://news.cctv.com:8080/2020/04/11/ARTIx.shtml",
                    "https://[", None, VIDEO + "#part"]:
            self.assertFalse(news._url(url, "cctv"))
        for url in [PHOTO.replace("www.", "private."), PHOTO.replace("tp", ".."), PHOTO + "?next=1"]:
            self.assertFalse(news._url(url, "china"))

    def test_network_boundaries(self):
        with patch.object(subprocess, "run") as run:
            run.return_value.stdout = b"body\n200"
            self.assertEqual(news._system_search("curl", news.search_url("photo", "泉州 酒店")), "body")
            argv = run.call_args.args[0]
            self.assertIn("--max-filesize", argv)
            self.assertIn(str(INDEX_LIMIT), argv)
            self.assertNotIn("--location", argv)
            self.assertNotIn("--insecure", argv)
            self.assertFalse(any("search.do" in x for x in argv))
            self.assertIn(b"sou.chinanews.com.cn", run.call_args.kwargs["input"])
            run.return_value.stdout = b"body\n302"
            with self.assertRaises(ValueError):
                news._system_search("curl", "https://example.org/")

    def test_channel_and_query_isolation(self):
        data = news.parse_web(cctv(CCTV))

        def mixed(desk, _):
            if desk == "web":
                return data, STAMP
            if desk == "photo":
                return [], STAMP
            raise TimeoutError()

        with patch.object(news, "_fetch_one", side_effect=mixed):
            earlier = news.search_public("酒店 坍塌")
        self.assertFalse(earlier["sources"]["photo"]["failed"])
        self.assertEqual(earlier["sources"]["web"]["rows"], data)
        self.assertTrue(earlier["sources"]["video"]["failed"])
        with patch.object(news, "_fetch_one", side_effect=ValueError()):
            old = news.search_public("酒店 坍塌", earlier)["sources"]["web"]
            self.assertTrue(old["failed"])
            self.assertEqual((old["rows"], old["fetched"]), (data, STAMP))
            other = news.search_public("涿州 洪水", earlier)["sources"]["web"]
            self.assertFalse(other["rows"] or other["fetched"])
        with patch.object(news, "_fetch_one", return_value=([], STAMP)):
            self.assertFalse(news.search_public("酒店 坍塌", earlier)["sources"]["web"]["rows"])


class TopicWorkspace(unittest.TestCase):
    def test_catalogue_dates_and_documents(self):
        library = catalog()
        ids = [e["id"] for e in library["events"]]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertGreaterEqual(len(ids), 70)
        self.assertGreaterEqual(len(library["reports"]), 40)
        for event in library["events"]:
            date.fromisoformat(event["date"])
            self.assertTrue(news.public_name(event["name"]), event["id"])
        for row in library["reports"] + [r for e in library["events"] for r in e["rows"]]:
            date.fromisoformat(row["date"][:10])
            self.assertTrue(row["url"].startswith("https://"))
            self.assertTrue(row["publisher"] and row["title"])
        self.assertTrue(any(r["url"].endswith(".pdf") for r in library["reports"]))

    def test_submit_and_repeat(self):
        terms = "涿州 洪水"
        req = dict(name="涿州洪水", online=True, terms=terms)
        with patch("topic_ui.search_public", return_value={"terms": terms, "sources": {}}) as read:
            self.assertEqual(prepare(None), {})
            self.assertIn("error", prepare(dict(req, name="")))
            prepare(dict(req, online=False))
            prepare(dict(req, local=True))
            prepare(dict(req, terms="test@example.org"))
            read.assert_not_called()
            initial = prepare(req, now=100)
            self.assertIn("error", prepare(req, initial, now=129))
            read.assert_called_once_with(terms, None)
            prepare(req, initial, now=130)
            self.assertEqual(read.call_count, 2)
            prepare(dict(req, name="2023年涿州洪水"), initial, now=133)
            read.assert_called_with(terms, None)

    def test_builder_route_never_auto_searches_from_the_url(self):
        link = entry_route({"story": "build", "q": "涿州洪水"})
        self.assertEqual(link, {"next_module": "事件跟踪", "watch_entry": "生成专题"})
        jump = route_jump({"view": "topic", "name": "涿州洪水", "terms": "涿州 洪水", "online": True,
                           "private": "discard"}, [])
        self.assertNotIn("private", jump["topic_request"])
        app = AppTest.from_file(str(BASE / "app.py"), default_timeout=15)
        app.query_params["story"] = "build"
        with patch("topic_ui.search_public") as read:
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["watch_view"], "生成专题")
            app.session_state["topic_request"] = dict(name="泉州欣佳酒店坍塌", local=True)
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["topic_snapshot"]["name"], "泉州欣佳酒店坍塌")
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
