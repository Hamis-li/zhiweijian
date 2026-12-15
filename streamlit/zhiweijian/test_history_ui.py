"""历史统计的离线界面、记录口径和导出回归。"""
from datetime import date
import unittest
from unittest.mock import patch

import numpy as np
from streamlit.testing.v1 import AppTest

import disaster_history as history
import history_ui as ui
import viz_academic as viz


def _app():
    return AppTest.from_string("from history_ui import tab_academic; tab_academic()", default_timeout=20)


def _set_windows(app, first, second):
    app.toggle[0].set_value(True).run()
    for widget, day in zip(app.date_input, first + second):
        widget.set_value(date.fromisoformat(day))
    return app.run()


class TimelineTests(unittest.TestCase):
    def test_preserves_empty_buckets_on_all_scales_and_leap_day(self):
        for start, end, size, step in (
            ("2009-01-01", "2011-12-31", 3, "年"),
            ("2023-11-15", "2024-02-03", 4, "月"),
            ("2024-02-28", "2024-03-01", 3, "日"),
        ):
            with self.subTest(step):
                rows = [{"date": d, "category": "气象灾害"} for d in (start, end)]
                unit, data = ui._timeline(rows, (date.fromisoformat(start), date.fromisoformat(end)))
                self.assertEqual(step, unit)
                self.assertEqual(data["记录数"].tolist(), [1] + [0] * (size-2) + [1])
                self.assertTrue(data.iloc[0]["统计范围"].startswith(start))
                self.assertTrue(data.iloc[-1]["统计范围"].endswith(end))
                self.assertIn("并列", ui._summary(rows, unit, data))
                if step == "日":
                    self.assertEqual(data["时间"].tolist()[1], "2024-02-29")

    def test_overlapping_and_unequal_windows_explicit_direction(self):
        main = date(2024, 2, 28), date(2024, 2, 29)
        second = date(2024, 2, 29), date(2024, 2, 29)
        text = ui._comparison_note([], [{}, {}], main, second)
        self.assertIn("-2 条", text)
        self.assertIn("时长不同", text)
        self.assertIn("各计一次", text)
        self.assertIn("为 0 条", ui._comparison_note([{}], [{}], main, main))

    def test_default_works_without_boundaries_or_network(self):
        with patch("urllib.request.urlopen") as http, patch.object(viz, "load_provinces") as load:
            app = _app().run()
            self.assertFalse(app.exception)
            self.assertEqual(int(app.metric[0].value), len(history.load_events()))
            self.assertIn("不能据此推算", " ".join(x.value for x in app.caption))
            self.assertEqual(len(app.dataframe[0].value), len(history.load_events()))
            self.assertTrue(len(app.get("vega_lite_chart")))
            app.multiselect[0].set_value([]).run()
            self.assertFalse(app.metric)
            self.assertFalse(app.dataframe)
            self.assertFalse(app.get("download_button"))
            http.assert_not_called()
            load.assert_not_called()

    def test_comparison_sources_available_with_empty_main_and_bad_dates_guarded(self):
        with patch.object(viz, "load_provinces") as load, patch.object(history, "usgs_history") as fetch:
            app = _set_windows(_app().run(), ("2008-01-01", "2008-01-31"), ("2022-09-05",)*2)
            self.assertFalse(app.exception)
            self.assertEqual([m.value for m in app.metric], ["0", "0", "0"])
            self.assertIn("-1 条", " ".join(t.value for t in app.markdown))
            self.assertFalse(app.dataframe)
            app.radio[0].set_value("对比时段").run()
            self.assertEqual(list(app.dataframe[0].value["事件"]), ["泸定6.8级地震"])
            self.assertEqual(len(app.get("download_button")), 1)
            app.date_input[0].set_value(date(2008, 2, 1)).run()
            self.assertTrue(app.warning)
            self.assertFalse(app.get("download_button"))
            load.assert_not_called()
            fetch.assert_not_called()

    def test_maps_unavailable_does_not_block_statistics(self):
        with patch.object(viz, "load_provinces", return_value=None) as load:
            app = _app()
            app.session_state["history_figures"] = True
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("省界", app.warning[0].value)
            self.assertEqual(len(app.get("download_button")), 1)
            app.radio[0].set_value("年度与等级").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("download_button")), 2)
            load.assert_called_once()

    def test_region_filters_both_windows_and_unlabelled_usgs_is_opt_in(self):
        quake = dict(history.load_events()[0], id="usgs-demo", province="", category="地质灾害",
                     date="2022-09-05", source="USGS地震目录")
        with patch.object(history, "usgs_history", return_value=[quake]) as fetch:
            app = _set_windows(_app().run(), ("2022-09-05",)*2, ("2023-12-18",)*2)
            app.multiselect[1].set_value(["四川"]).run()
            self.assertTrue(app.toggle[1].disabled)
            self.assertEqual(list(app.dataframe[0].value["标注地区"]), ["四川"])
            app.radio[0].set_value("对比时段").run()
            self.assertFalse(app.dataframe)
            fetch.assert_not_called()
            app.toggle[0].set_value(False).run()
            app.multiselect[1].set_value(["未注明"]).run()
            self.assertFalse(app.toggle[1].disabled)
            app.toggle[1].set_value(True).run()
            self.assertFalse(app.exception)
            self.assertEqual([m.value for m in app.metric], ["1", "0", "1"])
            self.assertEqual(list(app.dataframe[0].value["记录编号"]), ["usgs-demo"])
            self.assertEqual(quake["province"], "")
            app.run()
            self.assertFalse(app.exception)
            fetch.assert_called_once()


class FigureTests(unittest.TestCase):
    def test_inset_avoids_southeast_coast_and_scale_labels_follow_endpoints(self):
        # 用自造几何模拟右下角的沿海点与附图，不读底图文件或联网。
        coast = np.array([(0, 0), (0, 1000), (1000, 1000), (1000, 135), (0, 0)])
        main = [{"name": "示例", "rings_xy": [coast]}]
        geom = dict(main=main, sea=main, border=[], island=[], projected=False, km_to_draw=1)
        fig, ax = viz.plt.subplots()
        self.addCleanup(viz.plt.close, fig)
        viz._map_extent(ax, main)
        viz._add_scs_inset(ax, geom)
        viz._add_scale_bar(ax, geom, length_km=250)
        fig.canvas.draw()
        self.assertLess(ax.transData.transform((1000, 135))[0], ax.child_axes[0].bbox.x0)
        self.assertEqual([t.get_text() for t in ax.texts], ["0", "250 km"])
        self.assertEqual([t.get_position()[0] for t in ax.texts], list(ax.lines[0].get_xdata()))

    def test_map_panels_share_scale_and_integer_ticks(self):
        ring = np.array([(102, 29), (103, 29), (103, 30), (102, 29)])
        geom = viz._prep_geometry({"main": [{"name": "四川省", "rings": [ring]}]})
        events = [{"province": "四川", "category": c} for c in ("气象灾害", "地质灾害")]
        fig = viz._fig1(events, geom, "气象灾害")
        self.addCleanup(viz.plt.close, fig)
        self.assertNotEqual(fig.axes[0].patches[0].get_facecolor(), fig.axes[1].patches[0].get_facecolor())
        self.assertEqual(list(fig.axes[2].get_xticks()), [0, 1, 2])
        self.assertNotIn("次数", fig.axes[2].get_xlabel())

    def test_yearly_panel_preserves_empty_year_and_download_closes_figures(self):
        rows = history.history_events(("2024-01-01", "2024-12-31"))
        period = ("2024-01-01", "2026-12-31")
        fig = viz._fig3(rows, period)
        self.addCleanup(viz.plt.close, fig)
        self.assertEqual([t.get_text() for t in fig.axes[0].get_xticklabels()], ["2024", "2025", "2026"])
        active = viz.plt.get_fignums()
        png = viz._figure_bytes(viz._fig3, rows, period)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(viz.plt.get_fignums(), active)
