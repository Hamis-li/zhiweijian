"""离线校验地震目录的时段、事件来源、下载和历史气旋的隔离。"""
import csv
import gzip
import io
import json
import ssl
import unittest
from unittest.mock import patch
import urllib.error

from streamlit.testing.v1 import AppTest

import data_online as source
import live_ui as ui


END = 1_760_000_000_123
HOUR = 3_600_000
TRACK = """66666 2601  003 0001 2601 0 6               TEST                20260512
26011318 002 2 077 1794 1004     000
26011400 002 2 079 1799 1006     000
26011406 002 2 082 1802 1006     000"""


def event(ref="abc", position=(130, 25, 43), **attrs):
    return {"id": ref, "geometry": {"type": "Point", "coordinates": list(position)},
            "properties": {"type": "earthquake", "mag": 5.2, "magType": "mb", "time": END,
                           "status": "reviewed", "url": source.USGS_EVENT + ref,
                           "place": "样例地点", "net": "xx", **attrs}}


def feed(*items):
    return {"type": "FeatureCollection", "metadata": {"generated": END, "count": len(items)},
            "features": list(items)}


def filters(**overrides):
    return {"query": "", "bounds_wsen": None, "hours": None, "min_mag": -2, **overrides}


class LiveCatalogTests(unittest.TestCase):
    def test_count_mismatch_and_empty_or_corrupt_responses_do_not_poison_cache(self):
        source._usgs_week.clear()
        self.addCleanup(source._usgs_week.clear)
        partial = feed(event("survivor"))
        partial["metadata"]["count"] = 5
        with patch.object(source, "_http_json", side_effect=[
            partial, feed(), feed(event("good"), event("bad", mag=None)), feed(event("again"))
        ]) as get:
            page = source.usgs_dataset()
            self.assertEqual([e["id"] for e in page["earthquakes"]], ["survivor"])
            self.assertEqual(page["quality"]["reported"], 5)
            self.assertEqual(page["quality"]["total"], 1)
            output = next(csv.DictReader(io.StringIO(ui._csv(page["earthquakes"], page).decode("utf-8-sig"))))
            self.assertEqual((output["周报标注条数"], output["实际接收条数"]), ("5", "1"))
            self.assertEqual(source.usgs_dataset()["count"], 0)
            self.assertEqual(source.usgs_dataset()["quality"]["invalid"], 1)
            for _ in range(2):
                self.assertEqual(source.usgs_dataset()["earthquakes"][0]["id"], "again")
            self.assertEqual(get.call_count, 4)

    def test_short_retry_only_after_reset_or_unexpected_tls_eof(self):
        for error in (ConnectionResetError(), ssl.SSLEOFError(),
                      urllib.error.URLError(ssl.SSLError("EOF occurred in violation of protocol"))):
            with self.subTest(error=error), patch("urllib.request.urlopen",
                    side_effect=[error, io.BytesIO(b'{"ok":true}')]) as get:
                self.assertEqual(source._http_json(source.USGS_FEED), {"ok": True})
                self.assertEqual(get.call_count, 2)
                self.assertLessEqual(get.call_args.kwargs["timeout"], 2)
                self.assertNotIn("context", get.call_args.kwargs)
        with patch("urllib.request.urlopen", side_effect=ConnectionResetError()) as get:
            self.assertIsNone(source._http_text(source.JMA_BEST_TRACK))
            self.assertEqual(get.call_count, 2)
        for error in (TimeoutError(), urllib.error.URLError(TimeoutError()),
                      ssl.SSLCertVerificationError("certificate failed")):
            with self.subTest(error=error), patch("urllib.request.urlopen", side_effect=error) as get:
                self.assertIsNone(source._http_json(source.USGS_FEED))
                get.assert_called_once()

    def test_real_fields_and_latest_revision_only(self):
        raw = feed(event(time=END-500, updated=END-2), event(updated=END, mag=6.1),
                   event("b", type="quarry blast"), event("c"), event("c", status="deleted"),
                   event("d", mag=None), event("e", mag=True), event("f", position=(10, False)),
                   event("g", position=(120, 29)), event("h", time=10**1000), None)
        catalog = source._read_week(raw, END+300)
        self.assertEqual([e["id"] for e in catalog["earthquakes"]], ["abc", "g"])
        one, other = catalog["earthquakes"]
        self.assertEqual(one["time_ms"], END)
        self.assertEqual(one["updated_ms"], END)
        self.assertEqual(one["source_url"], source.USGS_EVENT + "abc")
        self.assertEqual((one["magnitude"], one["depth_km"], one["mag_type"]), (6.1, 43, "mb"))
        self.assertIsNone(other["depth_km"])
        self.assertEqual(catalog["quality"], dict(total=11, other=1, invalid=5, deleted=2, duplicate=1))
        self.assertFalse({"cause", "layers", "evidence_type", "level", "transferable"} & one.keys())

    def test_bad_response_is_not_an_empty_report(self):
        for bad in (None, {}, feed(None), feed(event(type=None)), {"metadata": {"status": 503}, "features": []},
                    {"metadata": {"count": 1}, "features": []}):
            with self.subTest(value=bad), self.assertRaises(ConnectionError):
                source._read_week(bad, END)
        self.assertEqual(source._read_week(feed(), END)["earthquakes"], [])

    def test_gzip(self):
        response = io.BytesIO(gzip.compress(json.dumps(feed()).encode()))
        response.headers = {"Content-Encoding": "gzip"}
        with patch("urllib.request.urlopen", return_value=response):
            self.assertEqual(source._http_json(source.USGS_FEED), feed())

    def test_time_histogram_keeps_empty_buckets_and_utc_boundaries(self):
        data = source._read_week(feed(event("a", time=END-HOUR), event("b", time=END)), END+HOUR)
        for hours, n in ((None, 8), (72, 13), (24, 13), (1, 13)):
            counts, _ = ui._time_counts(data["earthquakes"], data, hours)
            self.assertEqual(len(counts), n)
            self.assertEqual(sum(counts.values()), 2)
            self.assertEqual(list(counts.values())[-1], 1 if hours in (1, 24) else 2)
        counts, _ = ui._time_counts(data["earthquakes"], data, 1)
        self.assertEqual(list(counts.values()), [1] + [0] * 11 + [1])

    def test_worksheet_starts_blank_even_when_earthquakes_are_available(self):
        rows = list(csv.reader(io.StringIO(ui._worksheet().decode("utf-8-sig"))))
        self.assertIn("甲的出处与时间", rows[0])
        self.assertEqual(sum(row[0] == "材料线索" for row in rows), 6)
        self.assertTrue(all(all(not field for field in row[2:]) for row in rows[1:]))

    def test_bounds_clock_and_keyword_intersection(self):
        dataset = source._read_week(feed(event("a", (175, 10), time=END-HOUR),
                                         event("b", (-175, 20)), event("c", (-179, 20), time=END-HOUR-1),
                                         event("d", (0, 15)), event("e", (175, 20.1)),
                                         event("f", (175, 15), time=END+1)), END+HOUR)
        selected = filters(hours=1, bounds_wsen=(175, 10, -175, 20), query=" XX  地点 ")
        self.assertEqual([e["id"] for e in ui._select(dataset, selected)], ["b", "a"])
        self.assertEqual([e["id"] for e in ui._select(dataset, filters(bounds_wsen=(-1, 10, 1, 20)))], ["d"])
        self.assertFalse(ui._select(dataset, {**selected, "min_mag": 7}))

    def test_downloaded_coordinates_and_links_match_the_selected_records(self):
        dataset = source._read_week(feed(event("t", (101.123456, -8.34, -1), place="=TEST", url="https://example.org/"),
                                         event("b", mag=2.3)), END)
        scope = filters(min_mag=5)
        rows = ui._select(dataset, scope)
        records = list(csv.DictReader(io.StringIO(ui._csv(rows, dataset).decode("utf-8-sig"))))
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["事件编号"], "t")
        self.assertEqual(records[0]["地点原文"], "'=TEST")
        self.assertEqual(records[0]["事件页"], "")
        self.assertEqual(records[0]["纬度"], "-8.34")
        payload = json.loads(ui._geojson(rows, dataset, scope))
        self.assertEqual(payload["metadata"]["filters"], scope)
        self.assertEqual(payload["metadata"]["generated_ms"], END)
        feature, = payload["features"]
        self.assertEqual(feature["geometry"]["coordinates"], [101.123456, -8.34])
        self.assertEqual(feature["properties"]["depth_km"], -1)
        self.assertNotIn("example.org", json.dumps(payload))

    def test_jma_time_units_and_line_integrity(self):
        track, = source._parse_jma(TRACK)
        self.assertEqual(track["revision"], "2026-05-12")
        self.assertEqual(track["points"][0], ["2026-01-13 18:00 UTC", 7.7, 179.4])
        self.assertAlmostEqual(track["points"][2][2], -179.8)
        self.assertEqual([len(s) for s in ui._segments(track["points"])], [2, 1])
        for bad in (TRACK.replace("003", "005"), TRACK.replace("079", "910"),
                    TRACK.replace("26011400", "26011318"), TRACK.replace("TEST", "<script>"),
                    TRACK.replace("003", "2" * 5200), TRACK.replace("26011318", "94011318")):
            self.assertFalse(source._parse_jma(bad))

    def test_pacific_projection_does_not_split_or_modify_source_positions(self):
        track, = source._parse_jma(TRACK)
        events = [{"lon": 179.9}, {"lon": -179.9}]
        for storm in (None, track):
            center = ui._view_center(events, storm)
            east, west = [ui._display_lon(row["lon"], center) for row in events]
            self.assertAlmostEqual(west - east, .2)
        drawing = ui._map([], track, False, None)
        self.assertEqual(track["points"][-1][-1], -179.8)
        paths = [child.locations for child in drawing._children.values() if hasattr(child, "locations")]
        self.assertEqual(paths, [[[7.7, 179.4], [7.9, 179.9], [8.2, 180.2]]])

    def test_no_unverified_track_or_risk_fallback(self):
        with patch("data_online.fetch_typhoon_tracks_online", return_value=[{"source_url": ""}]):
            data = source.build_dataset(include_usgs=False)
        self.assertFalse(data["typhoon_tracks"])
        self.assertIsNone(data["typhoon_source"])
        self.assertNotIn("risk_spots", data)

    def test_native_popup_uses_matching_source_without_external_ui_libraries(self):
        data = source._read_week(feed(event(place="<em>untrusted</em>"), event("newer", time=END+1)), END+1)
        drawing = ui._map(data["earthquakes"], None, False, "abc")
        markup = drawing.get_root().render()
        self.assertIn(".bindPopup(", markup)
        self.assertIn(source.USGS_EVENT + "abc", markup)
        self.assertLess(markup.index(source.USGS_EVENT + "newer"), markup.index(source.USGS_EVENT + "abc"))
        self.assertIn("tile.openstreetmap.org", markup)
        for text in ["untrusted", "jquery", "bootstrap", "awesome-markers", "$("]:
            self.assertNotIn(text, markup.lower())


class LivePageTests(unittest.TestCase):
    def setUp(self):
        for fn in (source._usgs_week, source.fetch_typhoon_tracks_online):
            fn.clear()
            self.addCleanup(fn.clear)
        self.data = feed(event("one", mag=6.2, time=END-HOUR-1), event("two", status="automatic"))
        for name, value in (("_http_json", self.data), ("_http_text", TRACK)):
            fake = patch.object(source, name, return_value=value)
            fake.start()
            self.addCleanup(fake.stop)

    def test_catalog_selects_by_time_without_teaching_data(self):
        app = AppTest.from_string("from live_ui import tab_search_viz; tab_search_viz()", default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "2")
        self.assertEqual(app.selectbox(key="catalog_event").value, "two")
        self.assertEqual(app.dataframe[0].value["事件编号"].tolist(), ["two", "one"])
        app.selectbox(key="catalog_period").select("近 1 小时").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[0].value, "1")
        self.assertEqual(app.dataframe[0].value["事件编号"].tolist(), ["two"])
        for mode in ("震级区间", "震中坐标"):
            app.radio[0].set_value(mode).run()
            self.assertFalse(app.exception)
        app.selectbox(key="catalog_place").select("自定义经纬度").run()
        app.number_input(key="catalog_west").set_value(135).run()
        self.assertTrue(app.warning)
        self.assertFalse(app.metric)
        self.assertFalse(app.get("download_button"))

    def test_receipt_mismatch_is_visible_before_filtering_and_recovers(self):
        partial = feed(event("available"))
        partial["metadata"]["count"] = 3
        source._http_json.side_effect = [partial, self.data]
        app = AppTest.from_string("from live_ui import tab_search_viz; tab_search_viz()", default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertIn("标注 3 条，实际收到 1 条", app.warning[0].value)
        self.assertEqual(app.metric[0].value, "1")
        app.button(key="partial_week_retry").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertEqual(app.metric[0].value, "2")

    def test_map_layers_have_independent_sources(self):
        app = AppTest.from_string("from live_ui import tab_map; tab_map()", default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="map_track").value["id"], "2601")
        self.assertEqual(app.selectbox(key="map_event").value, "two")
        app.toggle(key="m_eq").set_value(False).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="map_event").value, "one")
        app.toggle(key="m_rs").set_value(False).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.selectbox), 1)
        self.assertEqual(len(app.get("download_button")), 1)

    def test_unavailable_storm_archive_retries_without_clearing_the_earthquakes(self):
        source._http_text.side_effect = [None, TRACK]
        app = AppTest.from_string("from live_ui import tab_map; tab_map()", default_timeout=20).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="map_event").value, "two")
        self.assertEqual(len(app.get("download_button")), 2)
        app.button(key="track_retry").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="map_track").value["id"], "2601")
        self.assertEqual(source._http_text.call_count, 2)
        source._http_json.assert_called_once()
