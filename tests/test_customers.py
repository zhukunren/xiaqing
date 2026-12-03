import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from backend import database as db, insights
from backend.app import app, calls, customer, details, editable, export_record


class ExampleCustomerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        root = Path(self.directory.name)
        for name, value in {"DATA": root, "AUDIO": root / "audio", "DB": root / "workbench.sqlite3"}.items():
            override = patch.object(db, name, value)
            override.start()
            self.addCleanup(override.stop)
        db.initialize()
        app.state.catalog, app.state.rules = insights.read_index()

    def test_master_data_does_not_come_from_transcript(self):
        call = details("sample")
        record = call["customer"]
        self.assertEqual(call["profile"]["experience"], "三年")
        self.assertEqual(record["investment_experience"], "2年8个月")
        self.assertEqual(record["assets_yuan"], 532000)
        self.assertEqual(record["branch"], "石路营业部")
        self.assertRegex(record["customer_number"], r"^0120000[0-9]{5}$")
        self.assertTrue(record["is_demo"])
        permissions = {p["name"]: p["enabled"] for p in record["permissions"]}
        self.assertEqual(len(permissions), 8)
        self.assertFalse(permissions["科创板"])
        self.assertTrue(permissions["创业板"])

    def test_customer_history_is_complete_and_read_only(self):
        records = customer("sample")["calls"]
        self.assertEqual([c["id"] for c in records],
                         ["sample", "sample-history-repo", "sample-history-connect"])
        for record in records:
            call = details(record["id"])
            self.assertEqual(call["customer"]["customer_number"], "012000012345")
            self.assertTrue(call["segments"])
            with self.assertRaises(HTTPException) as failure:
                editable(record["id"])
            self.assertEqual(failure.exception.status_code, 409)
        self.assertEqual([c["audio"] for c in records], [1, 0, 0])

    def test_restart_does_not_duplicate_examples_or_modify_user_records(self):
        call_id = db.new_call("原有客户", "13900001111", "manual")
        db.append_segment(call_id, 1000, "customer", "我想了解交易时间。", "manual")
        db.save_review(call_id, "已处理原有客户咨询", "done", 0)
        before = db.call_row(call_id)
        db.initialize()
        db.initialize()
        self.assertEqual(len(db.summaries("sample")), 3)
        self.assertEqual(len(db.summaries()), 4)
        self.assertEqual(db.call_row(call_id), before)
        for record in db.sample_customer_data()["phone_records"]:
            self.assertEqual(len(db.segments_for(record["id"])), len(record["segments"]))

    def test_new_customer_does_not_receive_demo_master_data_or_history(self):
        call_id = db.new_call("另一个客户", "13800000618", "manual")
        call = details(call_id)
        self.assertIsNone(call["customer"])
        self.assertEqual([r["id"] for r in call["phone_records"]], [call_id])
        records = {c["id"]: c for c in calls()}
        self.assertIsNone(records[call_id]["customer"])
        self.assertTrue(records["sample"]["customer"]["is_demo"])

    def test_export_uses_master_data_and_marks_it_as_demo(self):
        content = export_record("sample").body.decode("utf-8")
        self.assertIn("【客户资料 · 示例】", content)
        self.assertIn("客户号　012000012345", content)
        self.assertIn("所属营业部　石路营业部", content)
        self.assertIn("投资经验　2年8个月", content)
        self.assertIn("532,000.00 元", content)
        permissions = next(line for line in content.splitlines() if line.startswith("已开通权限"))
        self.assertIn("创业板", permissions)
        self.assertNotIn("科创板", permissions)
        self.assertIn("我已经炒股三年了", content)


if __name__ == "__main__":
    unittest.main()
