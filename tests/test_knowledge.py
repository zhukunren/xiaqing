import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from bs4 import BeautifulSoup

from backend import insights
from knowledge.dwzq_catalog import SOURCES, TOPICS
from knowledge.store import merge_catalog, publish_catalog
from scripts.sync_dwzq_knowledge import extract_topic, fetch

ROOT = Path(__file__).resolve().parents[1]


class OfficialKnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog, cls.rules = insights.read_index()
        cls.sources = {source["id"]: source for source in cls.catalog["sources"]}

    def test_snapshots_and_sections_match_originals(self):
        self.assertEqual(len(SOURCES), 12)
        self.assertEqual(len(TOPICS), 22)
        for key, definition in SOURCES.items():
            with self.subTest(source=key):
                source = self.sources[key]
                raw = (ROOT / "knowledge/originals" / source["original"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), source["sha256"])
                self.assertEqual(source["published"], definition.get("published"))
                self.assertIsNone(source["effective"])
                for topic in TOPICS:
                    if topic["source"] == key:
                        soup = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
                        extracted = extract_topic(soup, definition, topic)
                        self.assertEqual(extracted["clauses"], self.rules[topic["id"]]["clauses"])
                        self.assertNotIn("暂无数据", extracted["clauses"][0]["text"])
                        self.assertEqual(self.rules[topic["id"]]["fetched_at"], source["fetched_at"])

    def test_exchange_sources_keep_individual_acquisition_times_and_hashes(self):
        for source in self.catalog["sources"]:
            if source["exchange"] != "东吴证券":
                for rule in self.rules.values():
                    if rule["source"] == source["id"]:
                        self.assertEqual(rule["fetched_at"], source["fetched_at"])
                raw = (ROOT / "knowledge/originals" / source["original"]).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), source["sha256"])

    def test_customer_questions_find_relevant_official_material(self):
        queries = {
            "沪港通怎么开通": "dw-hk-opening",
            "融资融券开户预约": "dw-margin-appointment",
            "找回客户号": "dw-personal-data",
            "国债逆回购": "dw-repo-renaming",
            "北交所风险警示": "dw-bse-appropriateness",
            "股票期权个人开通": "dw-options-personal",
            "软件下载": "dw-trading-download",
            "登录不了": "dw-backup-trading",
            "客户经理代客理财": "dw-manager-account-safety",
        }
        for query, expected in queries.items():
            with self.subTest(query=query):
                self.assertEqual(insights.rank(self.rules, query)[0]["id"], expected)
        company = insights.rank(self.rules, "", "东吴证券")
        self.assertEqual(len(company), 22)
        self.assertTrue(all(rule["exchange"] == "东吴证券" for rule in company))
        self.assertTrue(all(rule["exchange"] == "上交所" for rule in insights.rank(self.rules, "", "上交所")))
        self.assertTrue(all(rule["exchange"] == "上交所" for rule in insights.rank(self.rules, "上交所")))
        self.assertEqual(insights.rank(self.rules, "科创板权限开通资产门槛")[0]["id"], "star-access")

    def test_refresh_preserves_other_collections_and_is_idempotent(self):
        new_sources = [source for source in self.catalog["sources"] if source["id"] in SOURCES]
        new_entries = [entry for entry in self.catalog["entries"] if entry["source"] in SOURCES]
        stamp = self.catalog["fetched_at"]
        refreshed = merge_catalog(self.catalog, new_sources, new_entries, stamp)
        self.assertEqual(refreshed, self.catalog)
        exchanges = [source for source in self.catalog["sources"] if source["id"] not in SOURCES]
        exchange_entries = [entry for entry in self.catalog["entries"] if entry["source"] not in SOURCES]
        exchange_refresh = merge_catalog(self.catalog, exchanges, exchange_entries, stamp)
        self.assertEqual([e for e in exchange_refresh["entries"] if e["source"] in SOURCES], new_entries)
        self.assertEqual([s for s in exchange_refresh["sources"] if s["id"] in SOURCES], new_sources)

    def test_invalid_collection_cannot_replace_the_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            index = folder / "index.json"
            index.write_text(json.dumps(self.catalog, ensure_ascii=False))
            before = index.read_bytes()
            with self.assertRaises(ValueError):
                publish_catalog(folder, [{"id": "unrelated"}], [{"id": "star-access", "source": "unrelated"}], "new")
            self.assertEqual(index.read_bytes(), before)
        soup = BeautifulSoup("<div class='section'>正文已被移除</div>", "html.parser")
        with self.assertRaises(ValueError):
            extract_topic(soup, SOURCES["dw-margin"], next(t for t in TOPICS if t["id"] == "dw-margin-appointment"))

    def test_collector_rejects_external_domains_and_redirects(self):
        session = Mock()
        for url in ["http://www.dwzq.com.cn/", "https://example.com/", "https://www.dwzq.com.cn.example.com/"]:
            with self.assertRaises(ValueError):
                fetch(session, url)
        session.get.assert_not_called()
        session.get.return_value = Mock(status_code=302, headers={"Location": "https://example.com/"})
        with self.assertRaises(ValueError):
            fetch(session, "https://www.dwzq.com.cn/")
        self.assertFalse(session.get.call_args.kwargs["allow_redirects"])


if __name__ == "__main__":
    unittest.main()
