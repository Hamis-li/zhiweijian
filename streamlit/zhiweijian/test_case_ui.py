"""Offline checks for the Streamlit review workflow and the event timeline."""
import json
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from streamlit.testing.v1 import AppTest


class CasePageTests(unittest.TestCase):
    def setUp(self):
        self.app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=18)
        self.upload = patch("streamlit.file_uploader", return_value=None)
        self.uploader = self.upload.start()
        self.addCleanup(self.upload.stop)
        self.app.run()
        self.open_search()

    def run_page(self):
        self.app.run()
        self.assertFalse(self.app.exception, [e.message for e in self.app.exception])

    def field(self, kind, name):
        return next(element for element in getattr(self.app, kind) if element.label == name)

    def open_search(self):
        self.app.sidebar.radio[0].set_value("📚 灾害案例库")
        self.run_page()

    def mode(self, name):
        if self.app.session_state["module"] != "材料工作台":
            self.app.sidebar.radio[0].set_value("材料工作台")
            self.run_page()
        if self.field("radio", "案例工具").value != name:
            self.field("radio", "案例工具").set_value(name)
            self.run_page()

    def click(self, name):
        self.field("button", name).click()
        self.run_page()

    def upload_two(self):
        self.mode("导入与审核")
        rows = [{"title": f"测试材料 {n}", "source_id": str(n), "source_url": "https://example.org/a",
                 "evidence": [{"dimension": "事件概况", "claim": "测试结论", "quote": f"引文样本{n}"}]}
                for n in (1, 2)]
        raw = json.dumps({"schema": "zhiweijian.cases.v1", "cases": rows}).encode()
        self.uploader.return_value = SimpleNamespace(size=len(raw), getvalue=lambda: raw)
        self.run_page()
        self.click("加入待审列表")

    def approve(self):
        self.field("text_input", "审核说明").input("测试已核对")
        self.field("checkbox", "我已核对来源和事件归属，确认在本次会话中关联").check()
        self.click("确认关联")

    def test_search_shows_sources_and_counts_each_dossier_only_once(self):
        from disaster_history import load_events
        items = load_events()
        self.assertIn(f"编纂记录 {len(items)} 条", self.app.caption[0].value)
        self.assertFalse(any(r.label == "案例工具" for r in self.app.radio))
        self.app.text_input[0].input("舟曲")
        self.run_page()
        rows = self.app.dataframe[0].value
        self.assertEqual(rows["编号"].tolist(), ["hw-045", "hw-068"])
        self.assertEqual(rows["编纂来源"].nunique(), 2)
        self.assertIn("匹配 2 条记录", self.app.caption[1].value)
        self.assertIn("可研读 1 个专题", self.app.caption[1].value)
        self.field("selectbox", "核对事件和材料").select("hw-068")
        self.run_page()
        self.assertEqual(self.app.session_state["case_results"]["selection"]["rows"], [1])
        self.assertEqual(self.app.get("link_button")[0].url,
                         next(e["source_url"] for e in items if e["id"] == "hw-068"))
        self.assertIn("查看另一出处 hw-045", [b.label for b in self.app.get("link_button")])
        from reader import public_data
        with patch("reader.public_data", wraps=public_data) as data:
            self.click("研读专题")
            self.assertEqual(self.app.session_state["module"], "研究首页")
            self.assertEqual(data.call_args.args[2], "zhouqu-2010")

    @patch("case_atlas._basemap", return_value=None)
    def test_reader_target_overrides_stale_filters_and_map_once(self, _base):
        self.field("toggle", "查看案例地图").set_value(True)
        self.run_page()
        self.app.multiselect[0].select("甘肃")
        self.field("selectbox", "地区").select("甘肃")
        self.field("selectbox", "灾害类别").select("地质灾害")
        self.app.text_input[0].input("舟曲")
        self.app.date_input[1].set_value(date(2011, 1, 1))
        self.run_page()
        self.assertEqual(self.app.dataframe[-1].value["编号"].tolist(), ["hw-045", "hw-068"])
        self.app.checkbox[0].check()
        self.app.session_state["research_id"] = "hw-007"
        self.run_page()
        self.assertNotIn("research_id", self.app.session_state)
        self.assertEqual(self.field("selectbox", "核对事件和材料").value, "hw-007")
        self.assertEqual(self.app.dataframe[0].value["编号"].tolist(), ["hw-007"])
        self.assertFalse(self.field("toggle", "查看案例地图").value)
        self.assertFalse(self.app.checkbox[0].value)
        self.assertIsNone(self.field("selectbox", "地区").value)
        self.assertIsNone(self.field("selectbox", "灾害类别").value)
        self.assertTrue(all(s.value is None for s in self.app.date_input))
        self.assertNotIn("case_atlas_regions", self.app.session_state)
        self.app.text_input[0].input("hw-042")
        self.run_page()
        self.assertEqual(self.field("selectbox", "核对事件和材料").value, "hw-042")
        self.click("重置")
        self.assertEqual(self.app.text_input[0].value, "")
        self.assertGreater(len(self.app.dataframe[0].value), 1)

    def test_open_related_record_outside_current_filter(self):
        self.app.text_input[0].input("hw-045")
        self.run_page()
        self.assertEqual(self.app.dataframe[0].value["编号"].tolist(), ["hw-045"])
        self.click("核对记录 hw-068")
        self.assertEqual(self.app.dataframe[0].value["编号"].tolist(), ["hw-068"])
        self.assertEqual(self.field("selectbox", "核对事件和材料").value, "hw-068")
        self.assertEqual(self.app.text_input[0].value, "hw-068")

    def test_grid_selection_uses_stable_ids(self):
        from case_ui import _pick_result
        state = SimpleNamespace(case_results={"selection": {"rows": [1]}})
        with patch("case_ui.st.session_state", state):
            _pick_result(["hw-045", "hw-068"])
        self.assertEqual(state.case_record, "hw-068")

    def test_workspace_opens_review_and_keeps_pending_out_of_search(self):
        self.upload_two()
        self.assertEqual(self.field("radio", "案例工具").value, "导入与审核")
        self.assertNotIn("时间线", self.field("radio", "案例工具").options)
        self.assertFalse(self.app.dataframe)
        self.open_search()
        self.app.text_input[0].input("引文样本")
        self.run_page()
        self.assertFalse(self.app.dataframe)
        self.assertFalse(any(b.label == "研读专题" for b in self.app.button))
        self.assertEqual(len(self.app.session_state["case_library"]), 2)
        self.click("重置")
        self.assertTrue(self.app.dataframe)

    def test_manual_review_search_and_revoke(self):
        self.upload_two()
        self.field("selectbox", "关联到哪条事件记录").select("hw-042")
        self.run_page()
        self.click("确认关联")
        self.assertTrue(self.app.warning)
        self.assertFalse(any("target" in e for e in self.app.session_state["case_library"].values()))
        self.approve()
        self.field("selectbox", "关联到哪条事件记录").select("hw-042")
        self.run_page()
        self.assertTrue(any("相同来源" in w.value for w in self.app.warning))
        self.approve()
        self.open_search()
        self.app.text_input[0].input("泸定 引文样本2")
        self.run_page()
        result = self.app.dataframe[0].value
        self.assertEqual(result["编号"].tolist(), ["hw-042"])
        self.assertEqual(result["审核材料数"].tolist(), [2])
        self.mode("导入与审核")
        self.click("撤回关联，退回待审")
        self.open_search()
        self.app.checkbox[0].check()
        self.run_page()
        self.assertEqual(self.app.dataframe[0].value["审核材料数"].tolist(), [1])

    def test_demo_and_reimport_limit_receipt_to_latest_batch(self):
        from case_ui import _download
        self.mode("导入与审核")
        with patch("case_ui._download", wraps=_download) as downloaded:
            self.click("加入两篇虚构练习材料")
            self.assertEqual(len(self.app.session_state["case_library"]), 2)
            self.assertEqual([e["state"] for e in downloaded.call_args.args[1]["entries"]],
                             ["pending", "pending"])
            self.field("checkbox", "包含当前会话的全部材料").check()
            self.run_page()
            self.upload_two()
            self.assertEqual(len(self.app.session_state["case_library"]), 4)
            self.assertEqual(len(downloaded.call_args.args[1]["entries"]), 2)
            self.field("checkbox", "包含当前会话的全部材料").check()
            self.run_page()
            self.assertEqual(len(downloaded.call_args.args[1]["entries"]), 4)

    def test_new_event_does_not_reuse_a_previous_target(self):
        self.upload_two()
        def create(name):
            self.field("selectbox", "关联到哪条事件记录").select("new")
            self.run_page()
            self.field("text_input", "新案例名称").input(name)
            self.field("text_input", "省份或地区").input("测试地区")
            self.field("date_input", "事件发生日期").set_value(date(2020, 1, 8))
            self.field("selectbox", "新案例类别").select("其他")
            self.approve()

        create("模拟案例甲")
        library = self.app.session_state["case_library"]
        ref = next(iter(library.values()))["target"]["id"]
        self.field("selectbox", "关联到哪条事件记录").select(ref)
        self.run_page()
        self.approve()
        self.click("撤回关联，退回待审")
        create("模拟案例乙")
        self.open_search()
        self.app.checkbox[0].check()
        self.run_page()
        self.assertCountEqual(self.app.dataframe[0].value["事件"], ["模拟案例甲", "模拟案例乙"])

    def test_candidates_keep_distinct_sources_and_require_review(self):
        self.mode("导入与审核")
        row = {"title": "舟曲泥石流复盘", "source_id": "demo", "source_url": "",
               "evidence": [{"dimension": "事件概况", "claim": "测试结论",
                             "quote": "2010年8月8日，甘肃省舟曲县发生特大山洪泥石流。"}]}
        raw = json.dumps({"schema": "zhiweijian.cases.v1", "cases": [row]}).encode()
        self.uploader.return_value = SimpleNamespace(size=len(raw), getvalue=lambda: raw)
        self.run_page()
        self.click("加入待审列表")
        self.assertIsNone(self.field("selectbox", "关联到哪条事件记录").value)
        self.click("选择候选 hw-045")
        self.assertEqual(self.field("selectbox", "关联到哪条事件记录").value, "hw-045")
        self.click("选择候选 hw-068")
        self.click("确认关联")
        self.assertFalse(any("target" in e for e in self.app.session_state["case_library"].values()))
        self.approve()
        self.open_search()
        self.app.checkbox[0].check()
        self.run_page()
        self.assertEqual(self.app.dataframe[0].value["编号"].tolist(), ["hw-068"])

    def test_dates_and_replay(self):
        self.app.date_input[0].set_value(date(2022, 9, 6))
        self.app.date_input[1].set_value(date(2022, 9, 5))
        self.run_page()
        self.assertIn("开始日期", self.app.warning[0].value)
        self.assertFalse(self.app.dataframe)
        self.mode("回放核对")
        self.click("运行全部回放")
        self.assertEqual(self.app.metric[0].value, "4 / 4")

    def test_review_version_requires_explicit_confirmation_and_defaults_to_pending(self):
        from case_versions import encode_version
        self.upload_two()
        self.field("selectbox", "关联到哪条事件记录").select("hw-042")
        self.run_page()
        self.approve()
        version = encode_version(self.app.session_state["case_library"])
        self.app.session_state["case_library"] = {}
        with patch("case_vault._vault", return_value=SimpleNamespace(preview=version)) as widget:
            self.mode("保存与恢复")
            self.assertEqual(self.app.session_state["case_library"], {})
            self.assertEqual(self.app.dataframe[0].value["恢复后"].tolist(), ["待审", "待审"])
            self.assertTrue(self.field("button", "确认恢复").disabled)
            widget.return_value = SimpleNamespace(preview=None)
            self.click("取消预览")
            self.assertEqual(self.app.session_state["case_library"], {})
            self.assertNotIn("case_preview", self.app.session_state)
            self.app.session_state["case_preview"] = version
            self.run_page()
            self.field("checkbox", "我已核对变更，确认恢复这些材料和所选审核状态").check()
            self.run_page()
            self.field("checkbox", "仅取材料，全部作为待审导入").uncheck()
            self.run_page()
            self.assertTrue(self.field("button", "确认恢复").disabled)
            self.field("checkbox", "我已核对变更，确认恢复这些材料和所选审核状态").check()
            self.run_page()
            self.click("确认恢复")
            self.assertNotIn("case_preview", self.app.session_state)
            self.assertEqual(sum("target" in e for e in self.app.session_state["case_library"].values()), 1)
        self.open_search()
        self.app.checkbox[0].check()
        self.run_page()
        self.assertEqual(self.app.dataframe[0].value["编号"].tolist(), ["hw-042"])
