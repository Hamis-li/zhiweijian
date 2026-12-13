"""离线回归测试。仓库根目录执行 python -m unittest discover -s streamlit/zhiweijian"""
from pathlib import Path
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import data_online


def feature(event_id, mag, coordinates=(104, 35)):
    return {
        "id": event_id,
        "properties": {"mag": mag, "time": 1720000000000, "place": "test"},
        "geometry": {"coordinates": coordinates},
    }


class OnlineTests(unittest.TestCase):
    def setUp(self):
        for fetch in (data_online._usgs_week, data_online.fetch_typhoon_tracks_online):
            fetch.clear()
            self.addCleanup(fetch.clear)
        usgs = patch.object(data_online, "_http_json")
        typhoon = patch.object(data_online, "_http_text", return_value="")
        self.usgs = usgs.start()
        self.typhoon = typhoon.start()
        self.addCleanup(usgs.stop)
        self.addCleanup(typhoon.stop)

    def app(self):
        return AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=20).run()

    def test_search_and_map_share_one_week(self):
        self.usgs.return_value = {"features": [
            feature("small", 3), feature("one", 5), feature("two", 5), feature("two", 5),
        ]}
        app = self.app()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "2")
        self.assertEqual(len(set(app.selectbox[-1].options)), 2)
        app.slider[0].set_value(3.0).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "3")
        self.typhoon.assert_not_called()
        app.radio[0].set_value("🗺 在线态势地图").run()
        self.assertFalse(app.exception)
        self.usgs.assert_called_once()
        self.typhoon.assert_called_once()

    def test_missing_feed_can_retry_and_map_can_render_without_points(self):
        self.usgs.side_effect = [None, {"features": []}]
        app = self.app()
        self.assertFalse(app.exception)
        self.assertIn("USGS", app.warning[0].value)
        self.assertFalse(app.metric)
        app.radio[0].set_value("🗺 在线态势地图").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        app.toggle(key="m_ty").set_value(False).run()
        self.assertFalse(app.exception)
        self.assertEqual(self.usgs.call_count, 2)

    def test_bad_features_do_not_hide_valid_events_or_fabricate_zeroes(self):
        self.usgs.return_value = {"features": [
            None, {"geometry": None}, feature("short", 5, [104]),
            feature("bad", 5, [200, 45]), feature("unknown", None),
            feature("inf", float("inf")), feature("zero", 0),
        ]}
        events = data_online.fetch_usgs(min_mag=0)
        self.assertEqual([e["id"] for e in events], ["zero"])
