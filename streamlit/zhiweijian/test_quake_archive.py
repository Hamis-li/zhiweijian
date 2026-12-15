"""Offline regressions for the regional USGS archive and its two desktop views."""
import csv
import io
import json
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import data_online
import live_ui
import quake_archive as archive


class ArchiveDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = archive.load_archive()

    def test_bundled_snapshot_and_time_precision(self):
        self.assertEqual(self.data["count"], 15407)
        self.assertEqual(self.data["quality"], dict(total=15407, invalid=0, duplicate=0))
        self.assertEqual(self.data["archive"]["first"], "2000-01-01")
        self.assertEqual(self.data["archive"]["last"], "2026-10-26")
        self.assertIsNone(self.data["fetched_at"])
        self.assertIsNone(self.data["generated_at"])
        self.assertFalse(self.data["typhoon_tracks"])
        self.assertTrue(all(70 <= e["lon"] <= 140 and 15 <= e["lat"] <= 55 and e["magnitude"] >= 4.5
                            for e in self.data["earthquakes"]))

    def test_quarantine_invalid_lines_without_losing_neighbours(self):
        with archive.ARCHIVE.open("rb") as stream:
            a, b = next(stream), next(stream)
        record = json.loads(a)
        invalid = [{"date": "2001-02-30 09:45"}, {"date": "2002-01-01T11:26Z"}, {"id": "../x"},
                   {"source": "unknown"}, {"lon": 0}, {"lat": 55.1}, {"magnitude": 4.4},
                   {"lat": True}, {"magnitude": float("nan")}]
        bad = [b"not JSON", b"\xff"] + [json.dumps({**record, **edit}) for edit in invalid]
        parsed = archive._parse([a, *bad, b, a])
        self.assertEqual(parsed["count"], 2)
        self.assertEqual(parsed["quality"]["invalid"], len(bad))
        self.assertEqual(parsed["quality"]["duplicate"], 1)
        with self.assertRaises(ValueError):
            archive._parse(bad)

    def test_luding_bounds_time_and_both_exports(self):
        scope = {"min_mag": 4.5, "bounds_wsen": (101, 29, 103, 31), "hours": None,
                 "year": 2022, "query": ""}
        matches = live_ui._select(self.data, scope)
        self.assertEqual(len(matches), 11)
        self.assertEqual(matches[0]["id"], "us7000i59t")
        self.assertEqual(matches[0]["date"], "2022-09-05 04:52 UTC")
        self.assertEqual(live_ui._beijing(matches[0]), "2022-09-05 12:52")
        self.assertEqual(live_ui._select(self.data, {**scope, "query": "泸定 Kangding"}), matches[:1])
        rows = list(csv.DictReader(io.StringIO(live_ui._csv(matches, self.data).decode("utf-8-sig"))))
        self.assertEqual(rows[0]["发震时间（UTC）"], "2022-09-05 04:52 UTC")
        self.assertEqual(rows[0]["北京时间（UTC+8）"], "2022-09-05 12:52")
        self.assertEqual(rows[0]["时间精度"], "分钟")
        self.assertEqual(rows[0]["震源深度（千米）"], "")
        self.assertEqual(rows[0]["来源"], "USGS 历史样本")
        geo = json.loads(live_ui._geojson(matches, self.data, scope))
        self.assertNotIn(data_online.USGS_FEED, str(geo))
        self.assertEqual(geo["metadata"]["archive"]["timezone"], "UTC")
        self.assertEqual(geo["metadata"]["filters"]["year"], 2022)
        self.assertEqual([e["id"] for e in geo["features"]], [r["事件编号"] for r in rows])
        self.assertEqual(geo["features"][0]["geometry"]["coordinates"], [102.236, 29.679])


class ArchiveViewTests(unittest.TestCase):
    def setUp(self):
        for method in ("_http_json", "_http_text"):
            block = patch.object(data_online, method, side_effect=AssertionError("历史模式不应发起在线请求"))
            network = block.start()
            self.addCleanup(block.stop)
            self.addCleanup(network.assert_not_called)

    def page(self, name):
        app = AppTest.from_string(f"from live_ui import {name}; {name}()", default_timeout=20)
        app.session_state["quake_archive_mode"] = True
        app.run()
        self.assertFalse(app.exception)
        return app

    def test_both_views_filter_regional_examples_and_do_not_fetch_tracks(self):
        for name, prefix in [("tab_map", "map"), ("tab_search_viz", "catalog")]:
            with self.subTest(name=name):
                app = self.page(name)
                self.assertEqual(app.selectbox(key=prefix + "_event").value, "us7000i59t")
                self.assertTrue(any("15,407 条" in c.value and "2026-10-26" in c.value for c in app.caption))
                self.assertTrue(any("北京时间" in c.value and "12:52" in c.value for c in app.caption))
                self.assertTrue(any(b.label == "下载地震点位" for b in app.download_button))
                if prefix == "map":
                    self.assertFalse(any(t.key == "m_ty" for t in app.toggle))
                    self.assertTrue(any("离线震中点位图" in c.value for c in app.caption))
                app.selectbox(key=prefix + "_hist_place").select("甘肃积石山附近").run()
                self.assertFalse(app.exception)
                self.assertEqual(app.selectbox(key=prefix + "_event").value, "us7000ljvg")
                app.text_input(key=prefix + "_hist_query").set_value("不存在的编号").run()
                self.assertFalse(app.exception)
                self.assertFalse(any(b.label == "下载地震点位" for b in app.download_button))

    def test_bounded_pages_keep_export_of_full_selected_range(self):
        import streamlit as st
        app = self.page("tab_search_viz")
        with patch.object(st, "download_button", wraps=st.download_button) as buttons:
            app.selectbox(key="catalog_hist_place").select("样本全范围").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value, "15407")
            self.assertEqual(len(app.dataframe[0].value), live_ui.PAGE_SIZE)
            self.assertEqual(len(app.selectbox(key="catalog_event").options), live_ui.PAGE_SIZE)
            export = next(c.args[1] for c in buttons.call_args_list if c.args[0] == "下载地震表格")
        app.number_input(key="catalog_page").set_value(31).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 407)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(export().decode("utf-8-sig"))))), 15407)

    def test_missing_local_file_does_not_silently_switch_to_network(self):
        with patch.object(archive, "load_archive", side_effect=FileNotFoundError()):
            app = self.page("tab_map")
            self.assertIn("本地 USGS 历史样本暂时无法读取", app.warning[0].value)
            self.assertFalse(app.download_button)
