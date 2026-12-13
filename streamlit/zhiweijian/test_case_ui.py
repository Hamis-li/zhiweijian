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
        with patch("data_online.usgs_dataset", return_value={"fetched_at": None}):
            self.app.run()
        self.app.sidebar.radio[0].set_value("📚 灾害案例库")
        self.run_page()

    def run_page(self):
        self.app.run()
        self.assertFalse(self.app.exception, [e.message for e in self.app.exception])

    def field(self, kind, name):
        return next(element for element in getattr(self.app, kind) if element.label == name)

    def mode(self, name):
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
        self.app.checkbox[0].check()
        self.click("确认关联")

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
        self.mode("时间线")
        self.app.text_input[0].input("泸定 引文样本2")
        self.run_page()
        result = self.app.dataframe[0].value
        self.assertEqual(result["编号"].tolist(), ["hw-042"])
        self.assertEqual(result["审核材料数"].tolist(), [2])
        self.mode("导入与审核")
        self.click("撤回关联，退回待审")
        self.mode("时间线")
        self.app.checkbox[0].check()
        self.run_page()
        self.assertEqual(self.app.dataframe[0].value["审核材料数"].tolist(), [1])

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
        self.mode("时间线")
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
        self.mode("时间线")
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
        self.mode("时间线")
        self.app.checkbox[0].check()
        self.run_page()
        self.assertEqual(self.app.dataframe[0].value["编号"].tolist(), ["hw-042"])
