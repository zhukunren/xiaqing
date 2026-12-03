import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pymupdf
from fastapi import UploadFile
from PIL import Image

from backend import database as db, insights, other_knowledge as other
from backend.app import app, current_knowledge, original, rule_details, rules, status


class UserKnowledgeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        folder = Path(self.directory.name)
        for key, value in {"DATA": folder, "AUDIO": folder / "audio", "DB": folder / "test.sqlite3"}.items():
            override = patch.object(db, key, value)
            override.start()
            self.addCleanup(override.stop)
        db.initialize()
        other.initialize()
        app.state.catalog, app.state.rules = insights.read_index()
        self.result = dict(title="客户服务资料", summary="客户号查询说明", topics=[dict(
            title="如何找回客户号", tags=["客户号"], text="客户可以进入个人信息页面找回客户号。", locator="正文第1段")])

    def upload(self, name="guide.txt", content="客户可以进入个人信息页面找回客户号。".encode()):
        stream = tempfile.SpooledTemporaryFile(max_size=other.MAX_BYTES)
        stream.write(content)
        stream.seek(0)
        self.addCleanup(stream.close)
        return UploadFile(filename=name, file=stream)

    async def test_upload_parse_and_search_without_changing_official_index(self):
        before = (db.ROOT / "knowledge/index.json").read_bytes()
        job = await other.create_import("", "", self.upload())
        self.assertEqual(job["status"], "queued")
        self.assertEqual(len(current_knowledge()[1]), 44)
        with patch.object(other, "parse_with_codex", AsyncMock(return_value=self.result)) as parse:
            await other.process_job(other.get_job(job["id"]))
            self.assertIn("找回客户号", parse.call_args.args[1])
        done = other.public_job(other.get_job(job["id"]))
        self.assertEqual(done["status"], "ready")
        self.assertEqual(done["topics"], 1)
        self.assertEqual(len(current_knowledge()[1]), 45)
        self.assertEqual(status()["sources"], 19)
        self.assertEqual(rules(q="找回客户号", exchange="其他")[0]["id"], done["first_entry_id"])
        entry = rule_details(done["first_entry_id"])
        self.assertEqual(entry["doc"]["exchange"], "其他")
        self.assertIsNone(entry["doc"]["url"])
        self.assertIsNone(entry["doc"]["published"])
        download = original(entry["source"])
        self.assertTrue(Path(download.path).is_file())
        self.assertEqual((db.ROOT / "knowledge/index.json").read_bytes(), before)

    async def test_duplicate_upload_returns_same_job_and_no_duplicate_knowledge(self):
        first = await other.create_import("", "", self.upload())
        second = await other.create_import("", "", self.upload())
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(other.list_jobs()), 1)
        with patch.object(other, "parse_with_codex", AsyncMock(return_value=self.result)):
            await other.process_job(other.get_job(first["id"]))
        third = await other.create_import("", "", self.upload())
        self.assertEqual(first["id"], third["id"])
        self.assertEqual(len(other.knowledge()[1]), 1)

    async def test_failure_retry_and_restart_recovery(self):
        job = await other.create_import("", "", self.upload())
        with patch.object(other, "parse_with_codex", AsyncMock(side_effect=other.ImportProblem("模型连接失败"))):
            await other.process_job(other.get_job(job["id"]))
        self.assertEqual(other.get_job(job["id"])["status"], "failed")
        self.assertEqual(other.knowledge(), ([], {}))
        self.assertEqual(other.retry(job["id"])["status"], "queued")
        other.update(job["id"], status="parsing", phase="Codex 正在解析")
        other.initialize()
        self.assertEqual(other.get_job(job["id"])["status"], "queued")
        with patch.object(other, "parse_with_codex", AsyncMock(return_value=self.result)):
            await other.process_job(other.get_job(job["id"]))
        other.initialize()
        self.assertEqual(other.get_job(job["id"])["status"], "ready")

    async def test_invalid_inputs_are_rejected_and_partial_files_removed(self):
        for url, upload in [("", None), ("https://example.com", self.upload()), ("", self.upload("script.exe")), ("", self.upload(content=b""))]:
            with self.assertRaises(other.ImportProblem):
                await other.create_import("", url, upload)
        with patch.object(other, "MAX_BYTES", 10):
            with self.assertRaises(other.ImportProblem):
                await other.create_import("", "", self.upload(content=b"a" * 11))
        self.assertFalse(other.list_jobs())
        self.assertFalse(list(other.root().glob("*/original*")))

    def test_private_urls_and_redirects_never_open_an_internal_connection(self):
        for url in ["http://127.0.0.1/", "http://169.254.169.254/", "http://[::1]/", "file:///etc/passwd", "https://user:password@example.com", "http://localhost/", "https://example.com:8000/"]:
            with self.subTest(url=url), self.assertRaises(other.ImportProblem):
                other.validate_url(url)
        with patch.object(other.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("10.1.2.3", 80))]), patch.object(other.urllib3, "HTTPConnectionPool") as pool:
            with self.assertRaises(other.ImportProblem):
                other.fetch_url("http://public-looking.example/")
            pool.assert_not_called()
        response = Mock(status=302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})
        with patch.object(other.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]), patch.object(other.urllib3, "HTTPSConnectionPool") as pool:
            pool.return_value.urlopen.return_value = response
            with self.assertRaises(other.ImportProblem):
                other.fetch_url("https://example.com/")
            self.assertEqual(pool.call_count, 1)
            self.assertEqual(pool.call_args.args[0], "93.184.216.34")
            self.assertEqual(pool.call_args.kwargs["server_hostname"], "example.com")

    def test_document_and_image_extraction_preserves_source(self):
        folder = Path(self.directory.name)
        word = folder / "guide.docx"
        with zipfile.ZipFile(word, "w") as archive:
            archive.writestr("word/document.xml", '<w:document xmlns:w="urn:w"><w:body><w:p><w:r><w:t>原始文档：请在个人信息页面找回客户号。</w:t></w:r></w:p></w:body></w:document>')
        text, images = other.prepare_file(word, folder)
        self.assertIn("请在个人信息页面找回客户号", text)
        self.assertFalse(images)
        picture = folder / "photo.webp"
        Image.new("RGB", (64, 64), "white").save(picture)
        _, images = other.prepare_file(picture, folder)
        self.assertEqual(len(images), 1)
        with Image.open(images[0]) as picture:
            self.assertEqual(picture.format, "PNG")
        transparent = folder / "transparent.png"
        Image.new("RGBA", (64, 64), (0, 0, 0, 0)).save(transparent)
        _, converted = other.prepare_file(transparent, folder)
        with Image.open(converted[0]) as picture:
            self.assertEqual(picture.getpixel((0, 0)), (255, 255, 255))
        pdf = folder / "scanned.pdf"
        with pymupdf.open() as document:
            document.new_page().insert_text((30, 30), "sample document")
            document.save(pdf)
        text, images = other.prepare_file(pdf, folder)
        self.assertIn("第 1 页", text)
        self.assertIn("sample document", text)
        self.assertEqual(len(images), 1)
        with Image.open(images[0]) as picture:
            self.assertLessEqual(max(picture.size), 2200)

    def test_unreadable_image_and_oversized_text_fail_before_model(self):
        folder = Path(self.directory.name)
        broken = folder / "fake.png"
        broken.write_text("this is not a picture")
        with self.assertRaises(other.ImportProblem):
            other.prepare_file(broken, folder)
        text = folder / "long.txt"
        text.write_text("正文" * 50001)
        with self.assertRaises(other.ImportProblem):
            other.prepare_file(text, folder)


if __name__ == "__main__":
    unittest.main()
