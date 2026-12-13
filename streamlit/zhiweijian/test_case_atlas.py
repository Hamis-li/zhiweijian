"""Offline tests for case-level geography and the linked timeline."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

import case_atlas as atlas
from case_review import collect_events, search
from disaster_history import load_events


def _base():
    # Deliberately synthetic coordinates. This fixture never goes to an online service.
    rings = [[[[0, 0], [1, 0], [0, 1], [0, 0]]]]
    return {"甘肃": rings, "云南": rings}, [], lambda x, y: (x, y), "测试底图"


class AtlasTests(unittest.TestCase):
    def test_aliases_are_exact_and_do_not_guess(self):
        self.assertEqual(len(set(atlas._NAMES.values())), 34)
        for label, expected in [(" 内蒙古自治区 ", "内蒙古"), ("北京市", "北京"),
                                ("四川省", "四川"), ("广西壮族自治区", "广西"),
                                ("四川、甘肃", atlas._UNKNOWN), ("吉林市", atlas._UNKNOWN),
                                ("河北区", atlas._UNKNOWN), ("北京市附近", atlas._UNKNOWN)]:
            self.assertEqual(atlas._area({"province": label}), expected)

    @patch("viz_academic.load_provinces")
    def test_projected_borders_and_incomplete_pack(self, load):
        import numpy as np

        ring = np.array([[1, 1], [1, 5], [5, 1], [1, 1]], dtype=float)
        main = [{"name": name, "rings": [ring]} for name in set(atlas._NAMES.values())]
        load.return_value = {"projected": True, "main": main, "border": [ring], "island": [ring],
                             "attrib": "测试", "fwd": None}
        # Bypass the Streamlit resource cache so fixtures cannot affect real renders.
        read = atlas._basemap.__wrapped__
        base = read()
        load.assert_called_once_with()
        features = atlas._features(*atlas._group(load_events()), base, [])
        self.assertEqual(len(features), 35)  # 34 faces plus outline, no invented projection.
        lines = features[-1]["feature"]["geometry"]
        self.assertEqual(lines["type"], "MultiLineString")
        self.assertEqual(len(lines["coordinates"]), 2)
        load.return_value["border"] = []
        self.assertIsNone(read())
        load.return_value["border"] = [ring]
        main.pop()
        self.assertIsNone(read())
        load.side_effect = OSError
        self.assertIsNone(read())

    def test_invalid_points_do_not_create_markers_or_lose_records(self):
        rows = [{"province": "云南省", "lon": x, "lat": y} for x, y in
                [(None, 21), (103, False), (True, 22), (0, 92), (181, 2), (float("nan"), 7),
                 ("102", 27), (100, float("inf"))]]
        areas, points = atlas._group(rows)
        self.assertFalse(points)
        self.assertEqual(areas["云南"], rows)
        self.assertEqual(atlas._stats("云南", rows)["有坐标"], 0)

    def test_points_and_area_counts_preserve_distinct_sources(self):
        rows = search(collect_events(load_events(), {}), "舟曲")
        self.assertEqual([e["id"] for e in rows], ["hw-045", "hw-068"])
        rows.append({"province": "甘肃省", "name": "内部内容", "sources": [{"note": "审核备注"}]})
        areas, points = atlas._group(rows)
        features = atlas._features(areas, points, _base(), [])
        gansu = next(f for f in features if f["地区"] == "甘肃" and f["范围"] == "省级汇总")
        self.assertEqual((gansu["记录数"], gansu["有坐标"], gansu["审核材料数"]), (3, 2, 1))
        self.assertTrue(all(f["feature"]["type"] == "Feature" for f in features))
        data = json.dumps(atlas._map_spec(features), ensure_ascii=False, allow_nan=False)
        for text in ("内部内容", "审核备注", rows[0]["name"], rows[0]["source_url"]):
            self.assertNotIn(text, data)

    def test_same_coordinate_groups_but_does_not_collapse_records(self):
        rows = [{"province": province, "lon": 102, "lat": 24, "sources": sources}
                for province, sources in (("云南", [{}, {}]), ("云南省", []), ("甘肃", [{}]))]
        areas, points = atlas._group(rows)
        self.assertEqual(len(points), 2)
        markers = [f for f in atlas._features(areas, points, _base(), ["云南"])
                   if f["feature"]["geometry"]["type"] == "Point"]
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0]["feature"]["geometry"]["coordinates"], [102, -24])
        self.assertEqual((markers[0]["记录数"], markers[0]["审核材料数"]), (2, 2))

    def test_map_click_toggles_only_present_areas(self):
        state = {atlas._PICK: ["云南"]}
        with patch.object(atlas.st, "session_state", state):
            for area, expected in (("甘肃", ["云南", "甘肃"]), ("安徽", ["云南", "甘肃"]),
                                   ("云南", ["甘肃"]), ("甘肃", [])):
                state["key"] = SimpleNamespace(selection={"area": [{"地区": area}]})
                atlas._picked("key", ["云南", "甘肃"])
                self.assertEqual(state[atlas._PICK], expected)

    @patch("case_atlas._basemap", return_value=None)
    def test_no_basemap_keeps_timeline_and_filters(self, base):
        app = AppTest.from_string("""
from case_review import collect_events
from case_ui import _timeline
from disaster_history import load_events
_timeline(collect_events(load_events(), {}))
""", default_timeout=20).run()
        self.assertFalse(app.exception)
        base.assert_not_called()
        app.toggle[0].set_value(True).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("底图暂不可用" in e.value for e in app.info))
        app.multiselect[0].select("甘肃").run()
        self.assertFalse(app.exception)
        self.assertEqual(set(app.dataframe[-1].value["地区"]), {"甘肃"})
        app.text_input[0].input("舟曲").run()
        self.assertEqual(app.dataframe[-1].value["编号"].tolist(), ["hw-045", "hw-068"])
        app.text_input[0].input("四川").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.multiselect[0].value)
        self.assertIn("四川", app.dataframe[-1].value["地区"].tolist())

    @patch("case_atlas._basemap", return_value=_base())
    def test_missing_location_review_and_unknown_area(self, base):
        app = AppTest.from_string("""
import streamlit as st
from case_atlas import render_atlas
rows = [{"id": 1, "province": "云南", "lon": 102, "lat": 24},
        {"id": 2, "province": "云南省"}, {"id": 3, "province": "示例地区"}]
st.session_state["ids"] = [e["id"] for e in render_atlas(rows)]
""", default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["ids"], [1, 2, 3])
        self.assertTrue(app.get("vega_lite_chart"))
        base.assert_called_once_with()
        app.checkbox[0].check().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["ids"], [2, 3])
        self.assertEqual(app.dataframe[0].value["有坐标"].sum(), 0)
        app.multiselect[0].select(atlas._UNKNOWN).run()
        self.assertEqual(app.session_state["ids"], [3])

    @patch("case_atlas._basemap")
    def test_no_known_regions_skip_external_map_source(self, base):
        app = AppTest.from_string("""
from case_atlas import render_atlas
assert render_atlas([]) == []
row = {"province": "青禾社区", "sources": []}
assert render_atlas([row]) == [row]
""").run()
        self.assertFalse(app.exception)
        base.assert_not_called()
