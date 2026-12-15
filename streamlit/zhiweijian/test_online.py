"""离线回归测试。仓库根目录执行 python -m unittest discover -s streamlit/zhiweijian"""
from pathlib import Path
import unittest
from unittest.mock import patch

import streamlit as st
from streamlit.testing.v1 import AppTest

import data_online


def feature(event_id, mag, coordinates=(104, 35)):
    return {
        "type": "Feature", "id": event_id,
        "properties": {"mag": mag, "time": 1720000000000, "place": "test", "type": "earthquake"},
        "geometry": {"type": "Point", "coordinates": list(coordinates)},
    }


class OnlineTests(unittest.TestCase):
    def setUp(self):
        for fetch in (data_online._usgs_week, data_online.fetch_typhoon_tracks_online,
                      data_online._geocode, data_online._current_weather):
            fetch.clear()
            self.addCleanup(fetch.clear)
        usgs = patch.object(data_online, "_http_json")
        typhoon = patch.object(data_online, "_http_text", return_value="")
        self.usgs = usgs.start()
        self.typhoon = typhoon.start()
        self.addCleanup(usgs.stop)
        self.addCleanup(typhoon.stop)

    def home(self):
        return AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=20).run()

    def app(self):
        app = self.home()
        self.assertFalse(app.exception)
        self.assertEqual(app.sidebar.radio[0].value, "研究首页")
        return app.sidebar.radio[0].set_value("🔍 在线搜索·可视化").run()

    def test_library_starts_and_searches_without_external_services_or_map_imports(self):
        # A full sys.modules snapshot would unload native extensions imported by st.dataframe.
        original_import = __import__

        def without_maps(name, *args, **kwargs):
            if name in ("folium", "streamlit_folium"):
                raise ImportError("地图依赖不能阻止案例库启动")
            return original_import(name, *args, **kwargs)

        with patch("builtins.__import__", without_maps), \
                patch("urllib.request.urlopen") as urlopen, \
                patch.object(st, "fragment", wraps=st.fragment) as timer:
            app = self.home()
            self.assertFalse(app.exception)
            self.assertEqual(app.sidebar.radio[0].value, "研究首页")
            self.assertEqual(app.sidebar.radio[0].options, [
                "研究首页", "事件跟踪", "案例检索", "双案对照", "历史统计", "地震目录", "态势地图",
                "城市天气", "材料工作台", "方法与说明",
            ])
            app.sidebar.radio[0].set_value("📚 灾害案例库").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.sidebar.radio[0].value, "📚 灾害案例库")
            app.text_input[0].set_value("舟曲 泥石流").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value["编号"].tolist(), ["hw-045", "hw-068"])
            urlopen.assert_not_called()
            timer.assert_not_called()
            self.usgs.assert_not_called()
            self.typhoon.assert_not_called()

    def test_desktop_sidebar_failure_back_and_retry(self):
        self.usgs.side_effect = [None, {"features": [feature("retry", 5)]}]
        app = self.app()
        self.assertFalse(app.exception)
        self.assertEqual(app.sidebar.radio[0].value, "🔍 在线搜索·可视化")
        self.assertIn("USGS", app.warning[0].value)
        self.assertTrue(app.sidebar.toggle(key="auto_refresh").value)
        self.usgs.assert_called_once()
        app.button(key="back_to_cases").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertEqual(app.sidebar.radio[0].value, "📚 灾害案例库")
        self.assertFalse(any(s.key == "auto_refresh" for s in app.sidebar.toggle))
        self.assertTrue(app.dataframe)
        self.usgs.assert_called_once()
        app.sidebar.radio[0].set_value("🔍 在线搜索·可视化").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.sidebar.radio[0].value, "🔍 在线搜索·可视化")
        self.assertEqual(app.metric[0].value, "1")
        self.assertEqual(self.usgs.call_count, 2)

    def test_search_and_map_share_one_week(self):
        self.usgs.return_value = {"features": [
            feature("small", 3), feature("one", 5), feature("two", 5), feature("two", 5),
        ]}
        app = self.app()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "2")
        self.assertEqual(len(set(app.selectbox(key="catalog_event").options)), 2)
        app.slider(key="catalog_mag").set_value(3.0).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "3")
        self.typhoon.assert_not_called()
        app.sidebar.radio[0].set_value("🗺 在线态势地图").run()
        self.assertFalse(app.exception)
        self.usgs.assert_called_once()
        self.typhoon.assert_called_once()

    def test_missing_feed_can_retry_and_map_can_render_without_points(self):
        self.usgs.side_effect = [None, {"features": []}, {"features": []}]
        app = self.app()
        self.assertFalse(app.exception)
        self.assertIn("USGS", app.warning[0].value)
        self.assertFalse(app.metric)
        app.sidebar.radio[0].set_value("🗺 在线态势地图").run()
        self.assertFalse(app.exception)
        self.assertIn("空目录", app.warning[0].value)
        app.toggle(key="m_ty").set_value(False).run()
        self.assertFalse(app.exception)
        self.assertEqual(self.usgs.call_count, 3)

    def test_search_retry_and_whitespace_preserve_available_events(self):
        self.usgs.side_effect = [None, {"features": [feature("ok", 5)]}]
        app = self.app()
        app.button(key="search_retry").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertEqual(app.metric[0].value, "1")
        app.text_input(key="catalog_query").set_value("     ").run()
        self.assertEqual(app.metric[0].value, "1")
        self.assertEqual(self.usgs.call_count, 2)
        self.typhoon.assert_not_called()

    def test_refresh_timer_only_runs_for_active_online_view(self):
        self.usgs.return_value = {"features": [feature("valid", 5)]}
        with patch.object(st, "fragment", wraps=st.fragment) as timer:
            app = self.app()
            timer.assert_called_once_with(run_every=60)
            timer.reset_mock()
            app.select_slider[0].set_value(120).run()
            timer.assert_called_once_with(run_every=120)
            timer.reset_mock()
            app.toggle(key="auto_refresh").set_value(False).run()
            timer.assert_not_called()
            app.toggle(key="auto_refresh").set_value(True).run()
            timer.reset_mock()
            data_online._usgs_week.clear()
            app.sidebar.radio[0].set_value("🧭 应急方案模块").run()
            self.assertFalse(app.exception)
            timer.assert_not_called()
        self.usgs.assert_called_once()
        self.typhoon.assert_not_called()

    def test_bad_features_do_not_hide_valid_events_or_fabricate_zeroes(self):
        self.usgs.return_value = {"features": [
            None, {"geometry": None}, feature("short", 5, [104]),
            feature("bad", 5, [200, 45]), feature("unknown", None),
            feature("inf", float("inf")), feature("zero", 0),
        ]}
        events = data_online.fetch_usgs(min_mag=0)
        self.assertEqual([e["id"] for e in events], ["zero"])

    def test_map_only_requests_visible_layers_even_after_cache_expiry(self):
        self.usgs.return_value = {"features": []}
        app = self.app()
        app.sidebar.radio[0].set_value("🗺 在线态势地图").run()
        app.toggle(key="m_ty").set_value(False)
        app.toggle(key="m_eq").set_value(False)
        app.toggle(key="m_rs").set_value(False)
        data_online._usgs_week.clear()
        data_online.fetch_typhoon_tracks_online.clear()
        self.usgs.reset_mock()
        self.typhoon.reset_mock()
        app.run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.usgs.assert_not_called()
        app.toggle(key="m_rs").set_value(True).run()
        self.assertFalse(app.exception)
        self.usgs.assert_called_once()
        self.typhoon.assert_not_called()

    def test_map_retries_usgs_and_ignores_invalid_track_coordinates(self):
        self.usgs.side_effect = [None, None, {"features": [feature("ok", 6)]}]
        self.typhoon.return_value = "\n".join(
            f"0 1 2 3 Storm 5 6 7 8 9 {lat} {lon} 12 13"
            for lat, lon in [("nan", 110), (23, "inf"), (120, 100), (22, 113), (23, 112)]
        )
        app = self.app()
        app.sidebar.radio[0].set_value("🗺 在线态势地图").run()
        self.assertFalse(app.exception)
        self.assertIn("USGS", app.warning[0].value)
        app.button(key="map_retry").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertEqual(len(data_online.fetch_typhoon_tracks_online()[0]["points"]), 2)
        self.assertEqual(self.usgs.call_count, 3)
        self.typhoon.assert_called_once()

    def test_inconsistent_weather_units_are_not_displayed_or_cached(self):
        current = {"time": "2026-11-01T10:00", "temperature_2m": 16,
                   "wind_speed_10m": 2.5, "precipitation": 0, "relative_humidity_2m": 65}
        for key, wrong in [("temperature_2m", "°F"), ("wind_speed_10m", "km/h"),
                           ("precipitation", "inch"), ("relative_humidity_2m", "fraction")]:
            with self.subTest(key=key):
                self.usgs.return_value = {"current": current, "current_units": {key: wrong}}
                result = data_online.fetch_weather(31.23, 121.47)
                self.assertTrue(result["available"])
                self.assertIsNone(result[key])
                self.assertTrue(result["unit_mismatches"])
                for other, *_ in data_online.WEATHER_FIELDS:
                    if other != key:
                        self.assertEqual(result[other], current[other])
        self.usgs.return_value = {"current": current, "current_units": {"wind_speed_10m": "m/s"}}
        self.assertTrue(data_online.fetch_weather(31.23, 121.47)["available"])
        self.assertEqual(self.usgs.call_count, 5)

    def test_weather_retries_without_falling_back_to_another_city(self):
        self.usgs.return_value = {"features": []}
        app = self.app()
        self.usgs.reset_mock()
        self.usgs.side_effect = [
            {}, {"results": [{"latitude": 31.23, "longitude": 121.47, "name": "上海"}]},
            {"current": None},
            {"current": {"time": "2026-11-01T10:00", "temperature_2m": 16,
                         "wind_speed_10m": 2.5, "precipitation": 0, "relative_humidity_2m": 65}},
        ]
        app.sidebar.radio[0].set_value("⚡ 实时天气仪表盘").run()
        self.assertFalse(app.exception)
        self.assertIn("未能定位", app.warning[0].value)
        self.assertFalse(app.metric)
        app.text_input[0].set_value("  ").run()
        self.usgs.assert_called_once()
        app.text_input[0].set_value("上海").run()
        self.assertIn("天气获取失败", app.warning[0].value)
        app.button(key="weather_retry").click().run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["16 °C", "2.5 m/s", "0 mm", "65 %"])
        self.assertIn("上海", app.info[0].value)
        self.assertIn("wind_speed_unit=ms", self.usgs.call_args.args[0])
        self.assertIn("latitude=31.23", self.usgs.call_args.args[0])
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(self.usgs.call_count, 4)
