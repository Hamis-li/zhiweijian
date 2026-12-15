"""城市天气离线回放。所有地名、时次与数值均为构造样本。"""
import csv
import io
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import data_online
import weather_ui as weather


COORD = (31.23, 121.47, "上海")
SAMPLE = {
    "available": True, "source": "Open-Meteo (online)", "time": "2026-11-01T10:00",
    "temperature_2m": 16, "wind_speed_10m": 2.5, "wind_direction_10m": 45,
    "precipitation": 0, "relative_humidity_2m": 65,
}


def _app():
    return AppTest.from_string("from weather_ui import tab_weather; tab_weather()", default_timeout=20)


def _export(report):
    return next(csv.DictReader(io.StringIO(weather._csv(report).decode("utf-8-sig"))))


class WeatherTests(unittest.TestCase):
    def test_values_preserve_units_zero_and_timestamp_without_mixed_axes(self):
        with patch.object(data_online, "geocode_online", return_value=COORD) as geo, \
                patch.object(data_online, "fetch_weather", return_value=SAMPLE) as fetch, \
                patch("urllib.request.urlopen") as other:
            app = _app()
            app.session_state["dark_mode"] = True
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual([m.value for m in app.metric], ["16 °C", "2.5 m/s", "0 mm", "65 %"])
            self.assertIn("上海", app.info[0].value)
            self.assertIn("当地时间 2026-11-01 10:00", app.info[0].value)
            self.assertNotIn("10:00:00", app.info[0].value)
            self.assertFalse(app.get("vega_lite_chart"))
            self.assertEqual(len(app.get("download_button")), 1)
            html = "".join(e.proto.body for e in app.get("html"))
            for text in ("wx-panel wx-night", "东北风", "45°", "北纬 31.230°", "东经 121.470°", "降水累计时长"):
                self.assertIn(text, html)
            geo.assert_called_once_with("北京")
            fetch.assert_called_once_with(*COORD)
            other.assert_not_called()

    def test_invalid_city_or_dropped_response_removes_previous_download(self):
        with patch.object(data_online, "geocode_online", side_effect=[COORD, None, COORD]) as geo, \
                patch.object(data_online, "fetch_weather", side_effect=[SAMPLE, {"available": False}]) as fetch:
            app = _app().run()
            self.assertTrue(app.get("download_button"))
            app.text_input[0].set_value("   ").run()
            self.assertFalse(app.get("download_button"))
            self.assertFalse(app.metric)
            app.text_input[0].set_value("南京").run()
            self.assertIn("未能定位", app.warning[0].value)
            self.assertFalse(app.get("download_button"))
            app.button(key="weather_retry_location").click().run()
            self.assertIn("天气获取失败", app.warning[0].value)
            self.assertFalse(app.metric)
            self.assertFalse(app.get("download_button"))
            self.assertEqual(geo.call_count, 3)
            self.assertEqual(fetch.call_count, 2)

    def test_bad_times_and_missing_values_cannot_become_a_report(self):
        for stamp in (None, 0, "2026-11-01", "2026-02-30T08:00", "2026-11-01T26:60"):
            self.assertIsNone(weather._report(COORD, dict(SAMPLE, time=stamp)))
        self.assertIsNone(weather._report(COORD, None))
        self.assertIsNone(weather._report(COORD, {"available": True, "time": SAMPLE["time"]}))

    def test_out_of_range_fields_not_clamped_or_converted_to_zeros(self):
        invalid = dict(SAMPLE, wind_speed_10m=-2, precipitation=float("nan"), relative_humidity_2m=101)
        report = weather._report(COORD, invalid)
        data = _export(report)
        self.assertEqual(data["2 米气温（°C）"], "16")
        for column in ("降水量（mm）", "10 米风速（m/s）", "2 米相对湿度（%）", "10 米风向（°）"):
            self.assertEqual(data[column], "")
        with patch.object(data_online, "geocode_online", return_value=COORD), \
                patch.object(data_online, "fetch_weather", return_value=invalid):
            app = _app().run()
            self.assertEqual([m.value for m in app.metric], ["16 °C", "缺测", "缺测", "缺测"])

    def test_direction_wrap_calm_and_missing(self):
        for angle, label in ((0, "北风"), (360, "北风"), (270, "西风"), (22.5, "东北风")):
            report = weather._report(COORD, dict(SAMPLE, wind_direction_10m=angle))
            self.assertIn(label, weather._bearing(report)[0])
        for angle in (-1, 361, True, "北", None, float("inf")):
            report = weather._report(COORD, dict(SAMPLE, wind_direction_10m=angle))
            self.assertIsNone(report["direction"])
            self.assertEqual(weather._bearing(report)[0], "暂无风向")
        calm = weather._report(COORD, dict(SAMPLE, wind_speed_10m=0, wind_direction_10m=0))
        self.assertEqual(weather._bearing(calm)[0], "风速为零")
        self.assertEqual(_export(calm)["10 米风向（°）"], "")

    def test_export_preserves_provenance_and_neutralizes_formula_names(self):
        place = (-33.92, -70.64, "  =1+1")
        report = weather._report(place, dict(SAMPLE, temperature_2m=-4.7, time="2026-06-08T07:15-04:00"))
        self.assertIn("南纬", weather._coordinate(*place[:2]))
        self.assertIn("西经", weather._coordinate(*place[:2]))
        data = _export(report)
        self.assertEqual(data["匹配城市"], "'=1+1")
        self.assertEqual(data["2 米气温（°C）"], "-4.7")
        self.assertEqual(data["降水量（mm）"], "0")
        self.assertEqual(data["地点当地时间"], "2026-06-08T07:15-04:00")
        self.assertEqual(data["来源"], SAMPLE["source"])
        self.assertEqual(data["降水累计时长"], "未提供")
        self.assertEqual(data["查询纬度（°）"], "-33.92")

    def test_cached_pair_does_not_query_again_when_theme_changes(self):
        for lookup in (data_online._geocode, data_online._current_weather):
            lookup.clear()
            self.addCleanup(lookup.clear)
        with patch.object(data_online, "_http_json", side_effect=[
            {"results": [{"latitude": COORD[0], "longitude": COORD[1], "name": COORD[2]}]},
            {"current": SAMPLE, "current_units": {"wind_speed_10m": "m/s"}},
        ]) as network:
            app = _app().run()
            app.session_state["dark_mode"] = True
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.metric), 4)
            self.assertEqual(network.call_count, 2)


class WeatherInterfaceTests(unittest.TestCase):
    def setUp(self):
        for fn in (data_online._geocode, data_online._current_weather):
            fn.clear()
            self.addCleanup(fn.clear)
        network = patch.object(data_online, "_http_json")
        self.network = network.start()
        self.addCleanup(network.stop)

    def test_current_metadata_comes_from_same_response_and_not_a_fixed_window(self):
        self.network.return_value = {
            "current": dict(SAMPLE, interval=900),
            "current_units": {"interval": "seconds", "time": "iso8601", "wind_direction_10m": "°"},
            "latitude": 31.25, "longitude": 121.5, "timezone": "Asia/Shanghai", "utc_offset_seconds": 28800,
        }
        report = weather._report(COORD, data_online.fetch_weather(*COORD))
        self.assertEqual(weather._offset_label(report), " UTC+08:00")
        self.assertEqual(report["grid"], (31.25, 121.5))
        self.assertEqual((report["lat"], report["lon"]), COORD[:2])
        self.assertEqual(report["direction"], 45)
        export = _export(report)
        self.assertEqual(export["时区"], "Asia/Shanghai")
        self.assertEqual(export["UTC 偏移（秒）"], "28800")
        self.assertEqual(export["网格中心纬度（°）"], "31.25")
        self.assertEqual(export["降水累计时长"], "15 分钟")
        self.assertEqual(weather._duration(3600), "1 小时")
        self.assertEqual(weather._duration(45), "45 秒")
        self.network.assert_called_once()

    def test_location_validation_and_no_invalid_weather_request(self):
        for bad in (None, float("nan"), True, 91):
            self.assertFalse(data_online.fetch_weather(bad, 105)["available"])
        self.network.assert_not_called()
        self.network.side_effect = [
            {"results": [{"latitude": True, "longitude": 110}]},
            {"results": [{"latitude": 0.0, "longitude": 0.0, "name": "原点"}]},
        ]
        self.assertIsNone(data_online.geocode_online("原点"))
        self.assertEqual(data_online.geocode_online("原点"), (0.0, 0.0, "原点"))
        self.assertEqual(self.network.call_count, 2)

    def test_inconsistent_optional_units_hide_only_affected_fields(self):
        self.network.return_value = {
            "current": dict(SAMPLE, interval=15), "latitude": 88.7, "longitude": 199,
            "current_units": {"interval": "minutes", "wind_direction_10m": "rad"},
            "timezone": "<b>invalid</b>", "utc_offset_seconds": True,
        }
        result = data_online.fetch_weather(*COORD)
        self.assertTrue(result["available"])
        self.assertEqual(result["precipitation"], 0)
        for key in ("interval", "wind_direction_10m", "timezone", "utc_offset_seconds",
                    "grid_latitude", "grid_longitude"):
            self.assertIsNone(result[key])

    def test_missing_measurement_keeps_valid_neighbours_and_can_retry(self):
        self.network.side_effect = [
            {"results": [{"name": "上海", "latitude": COORD[0], "longitude": COORD[1]}]},
            {"current": dict(SAMPLE, interval=1800, precipitation=None)},
            {"current": dict(SAMPLE, interval=1800)},
        ]
        app = _app().run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["16 °C", "2.5 m/s", "缺测", "65 %"])
        self.assertIn("30 分钟", app.metric[2].label)
        self.assertEqual(self.network.call_count, 2)
        app.button(key="weather_retry_partial").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[2].value, "0 mm")
        app.run()
        self.assertEqual(self.network.call_count, 3)

    def test_unit_mismatch_keeps_neighbours_in_view_and_csv_and_can_retry(self):
        self.network.side_effect = [
            {"results": [{"name": "上海", "latitude": COORD[0], "longitude": COORD[1]}]},
            {"current": SAMPLE, "current_units": {"wind_speed_10m": "km/h"}},
            {"current": SAMPLE, "current_units": {"wind_speed_10m": "m/s"}},
        ]
        with patch.object(weather, "_csv", wraps=weather._csv) as export:
            app = _app().run()
            self.assertFalse(app.exception)
            self.assertEqual([m.value for m in app.metric], ["16 °C", "缺测", "0 mm", "65 %"])
            self.assertTrue(any("单位" in c.value and "风速" in c.value for c in app.caption))
            row = _export(export.call_args.args[0])
            self.assertEqual(row["10 米风速（m/s）"], "")
            self.assertEqual(row["10 米风向（°）"], "")
            self.assertEqual(row["单位不符的项目"], "10 米风速")
            self.assertEqual(row["降水量（mm）"], "0")
        app.button(key="weather_retry_partial").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[1].value, "2.5 m/s")
        self.assertEqual(self.network.call_count, 3)

    def test_only_incompatible_measurements_and_bad_optional_units_are_not_cached(self):
        self.network.side_effect = [
            {"current": {"time": SAMPLE["time"], "temperature_2m": 65},
             "current_units": {"temperature_2m": "°F"}},
            {"current": SAMPLE, "current_units": {"wind_direction_10m": "rad"}},
            {"current": SAMPLE},
        ]
        self.assertFalse(data_online.fetch_weather(*COORD)["available"])
        self.assertIsNone(data_online.fetch_weather(*COORD)["wind_direction_10m"])
        self.assertEqual(data_online.fetch_weather(*COORD)["wind_direction_10m"], 45)
        self.assertEqual(self.network.call_count, 3)

    def test_invalid_timestamps_not_cached_and_offset_can_have_minutes(self):
        self.network.side_effect = [
            {"current": dict(SAMPLE, time="2026-11-01")},
            {"current": SAMPLE, "current_units": {"time": "unixtime"}},
            {"current": SAMPLE, "utc_offset_seconds": -12600},
        ]
        self.assertFalse(data_online.fetch_weather(*COORD)["available"])
        self.assertFalse(data_online.fetch_weather(*COORD)["available"])
        result = data_online.fetch_weather(*COORD)
        self.assertEqual(weather._offset_label(weather._report(COORD, result)), " UTC-03:30")
        self.assertEqual(self.network.call_count, 3)

    def test_invalid_metadata_does_not_pin_an_incomplete_report(self):
        self.network.side_effect = [
            {"current": dict(SAMPLE, interval=-1)},
            {"current": dict(SAMPLE, interval=900)},
        ]
        first = data_online.fetch_weather(*COORD)
        self.assertTrue(first["partial"])
        self.assertEqual(first["precipitation"], 0)
        self.assertIsNone(first["interval"])
        self.assertEqual(data_online.fetch_weather(*COORD)["interval"], 900)
        self.assertEqual(self.network.call_count, 2)
