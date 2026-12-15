"""离线回放：仓库根目录执行 python -m unittest discover -s streamlit/zhiweijian。"""
import io
import json
import unittest
from datetime import date, datetime, timezone
from http.client import IncompleteRead
from pathlib import Path
from unittest.mock import patch

import numpy as np
from streamlit.testing.v1 import AppTest

import disaster_history as history
import viz_academic as viz


LUDING = ("2022-09-05", "2022-09-05")
JISHISHAN = ("2023-12-18", "2023-12-18")
GEO = ["地质灾害"]


class HistoryTests(unittest.TestCase):
    def test_reverse_windows_negate_province_counts(self):
        for first, second, sign in ((LUDING, JISHISHAN, 1), (JISHISHAN, LUDING, -1)):
            events = history.history_events(first, second, GEO)
            self.assertEqual({e["id"] for e in events}, {"hw-042", "hw-043"})
            self.assertEqual(viz._province_differences(events, first, second),
                             {"四川": sign, "甘肃": -sign})

    def test_overlapping_windows_count_each_event_once_per_window(self):
        period = (LUDING[0], JISHISHAN[1])
        with patch.object(history, "usgs_history", return_value=[]) as fetch:
            events = history.history_events(period, JISHISHAN, GEO, merge_usgs=True)
            fetch.assert_called_once()
        self.assertEqual([e["id"] for e in events], ["hw-042", "hw-043"])
        self.assertEqual(viz._province_differences(events, period, JISHISHAN),
                         {"四川": 1, "甘肃": 0})
        self.assertEqual(viz._province_differences(events, period, period),
                         {"四川": 0, "甘肃": 0})

    def test_empty_category_and_empty_window_do_not_reload_all_data(self):
        with patch.object(history, "usgs_history") as fetch:
            for cats in ([], ["气象灾害"]):
                self.assertEqual(history.history_events(LUDING, JISHISHAN, cats, True), [])
            fetch.assert_not_called()
        with patch.object(viz, "load_events") as reload, patch.object(viz, "load_provinces") as boundaries:
            viz.render_academic_figures([], LUDING)
            reload.assert_not_called()
            boundaries.assert_not_called()
        empty = ("2022-09-06", "2022-09-06")
        events = history.history_events(empty, JISHISHAN, GEO)
        self.assertEqual(viz._province_differences(events, empty, JISHISHAN), {"甘肃": -1})

    def test_usgs_replay_respects_utc_day_region_threshold_and_source(self):
        # 回放仓库快照中的汶川震例；其余为构造的边界输入，不修改归档。
        day = ("2008-05-12", "2008-05-12")
        path = Path(__file__).with_name("data_archive") / "usgs_archive_2000_2026.jsonl"
        with path.open(encoding="utf-8") as stream:
            event = next(json.loads(line) for line in stream if '"usp000g650"' in line)
        self.assertEqual(history.filter_events([event], *day), [event])
        instant = datetime.fromisoformat(event["date"]).replace(tzinfo=timezone.utc)
        stamp = int(instant.timestamp() * 1000)

        def feature(key, ms, mag=5, lon=event["lon"]):
            return {"id": key, "properties": {"time": ms, "mag": mag},
                    "geometry": {"coordinates": [lon, event["lat"]]}}

        main = feature(event["id"], stamp, event["magnitude"])
        end = int(datetime(2008, 5, 13, tzinfo=timezone.utc).timestamp() * 1000)
        features = [main, main, feature("last", end - 1), feature("late", end),
                    feature("outside", stamp, lon=141), feature("small", stamp, mag=4.9), None]
        with patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps({"features": features}).encode())) as get:
            rows = history.history_events(day, categories=GEO, merge_usgs=True)
        self.assertIn("endtime=2008-05-12T23:59:59.999Z", get.call_args.args[0])
        self.assertEqual([r["id"] for r in rows], ["usgs-usp000g650", "usgs-last"])
        self.assertEqual((rows[0]["lon"], rows[0]["lat"]), (103.322, 31.002))
        self.assertTrue(rows[0]["source_url"].endswith("/usp000g650"))

    def test_sparse_windows_render_without_invalid_density_or_colour_bins(self):
        stats = viz._fig3(history.history_events(LUDING))
        self.addCleanup(viz.plt.close, stats)
        self.assertEqual(len(stats.axes[2].collections), 1)
        # 2019 年五个省各 1 条，对比编纂集中的 2008 空窗。测试几何仅用于触发色阶计算。
        window = ("2019-01-01", "2019-12-31")
        empty = ("2008-01-01", "2008-12-31")
        events = history.history_events(window, empty)
        self.assertEqual(list(viz._province_differences(events, window, empty).values()), [1] * 5)
        geom = viz._prep_geometry({"main": [{"name": "四川省", "rings": [
            np.array([(102, 29), (103, 29), (103, 30), (102, 29)])
        ]}]})
        delta = viz._fig2(events, geom, window, empty)
        self.addCleanup(viz.plt.close, delta)
        self.assertEqual(delta.axes[1].get_xlim(), (-1, 1))

    def test_small_negative_difference_is_blue_even_with_quantile_colours(self):
        counts = {"四川": -1, "甘肃": 1, "陕西": 0, "北京": -2, "广东": 2, "湖南": 3}
        ring = np.array([(102, 29), (103, 29), (103, 30), (102, 29)])
        geom = viz._prep_geometry({"main": [{"name": name, "rings": [ring]} for name in counts]})
        events = [{"province": name, "date": day}
                  for name, count in counts.items()
                  for day, n in ((LUDING[0], max(0, count) + 1), (JISHISHAN[0], max(0, -count) + 1))
                  for _ in range(n)]
        delta = viz._fig2(events, geom, LUDING, JISHISHAN)
        self.addCleanup(viz.plt.close, delta)
        for patch_, count in zip(delta.axes[0].patches, counts.values()):
            red, _, blue, _ = patch_.get_facecolor()
            if count == 0:
                self.assertAlmostEqual(red, blue, delta=0.02)
            else:
                self.assertGreater((red - blue) * count, 0.1)

    def test_interface_keeps_main_metrics_and_sources_when_second_request_fails(self):
        with patch("data_online.usgs_dataset", return_value={"fetched_at": None}), \
                patch.object(viz, "render_academic_figures") as render, \
                patch("urllib.request.urlopen") as get:
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=20).run()
            app.sidebar.radio[0].set_value("📊 灾害数据可视化").run()
            app.toggle[0].set_value(True).run()
            for field, day in zip(app.date_input, LUDING + JISHISHAN):
                field.set_value(date.fromisoformat(day))
            app.multiselect[0].set_value(GEO)
            get.side_effect = [io.BytesIO(b'{"features":[]}'), IncompleteRead(b"{")]
            app.toggle[1].set_value(True).run()
            self.assertFalse(app.exception)
            self.assertEqual(get.call_count, 2)
            self.assertIn("仅统计编纂事件", app.warning[0].value)
            self.assertEqual([m.value for m in app.metric], ["1", "1", "1"])
            self.assertEqual(list(app.dataframe[0].value["事件"]), ["泸定6.8级地震"])
            self.assertEqual([e["id"] for e in render.call_args.args[0]], ["hw-042", "hw-043"])
