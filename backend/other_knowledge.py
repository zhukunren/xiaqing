"""Persistent user imports, bounded source extraction and a local Codex SDK worker."""

import asyncio
import hashlib
import io
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import time
import tomllib
import uuid
import zipfile
import xml.etree.ElementTree as ET
from contextlib import suppress
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

import certifi
import pymupdf
import urllib3
from bs4 import BeautifulSoup
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import database as db, insights

MAX_BYTES = 20 * 1024 * 1024
MAX_TEXT = 100_000
MAX_PAGES = 40
MAX_IMAGES = 12
DOCUMENTS = {".pdf", ".docx", ".pptx", ".txt", ".md", ".csv"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
Image.MAX_IMAGE_PIXELS = 30_000_000


class ImportProblem(ValueError):
    pass


class Topic(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=180)
    tags: list[str] = Field(default_factory=list, max_length=12)
    text: str = Field(min_length=1, max_length=12000)
    locator: str = Field(min_length=1, max_length=200)


class ParsedKnowledge(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=180)
    summary: str = Field(max_length=1200)
    topics: list[Topic] = Field(min_length=1, max_length=12)


def initialize():
    with db.connect() as conn:
        conn.execute("UPDATE knowledge_imports SET status='queued',phase='等待重新解析',error='' WHERE status='parsing'")


def root():
    return db.DATA / "knowledge"


def get_job(import_id):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM knowledge_imports WHERE id=?", (import_id,)).fetchone()
    if row is None:
        raise KeyError(import_id)
    return dict(row)


def public_job(job):
    result = json.loads(job["result"])
    return dict(id=job["id"], kind=job["kind"], title=result.get("title") or job["title"] or job["original_name"],
                original_name=job["original_name"], source_url=job["source_url"], status=job["status"],
                phase=job["phase"], error=job["error"], created_at=job["created_at"], updated_at=job["updated_at"],
                topics=len(result.get("topics", [])), first_entry_id=f"other-{job['id']}-0" if job["status"] == "ready" else None)


def list_jobs():
    with db.connect() as conn:
        return [public_job(dict(row)) for row in conn.execute("SELECT * FROM knowledge_imports ORDER BY created_at DESC,rowid DESC LIMIT 50")]


def update(import_id, **fields):
    assert fields and set(fields) <= {"filename", "sha256", "status", "phase", "error", "result", "source_url"}
    fields["updated_at"] = db.now()
    with db.connect() as conn:
        conn.execute("UPDATE knowledge_imports SET " + ",".join(key + "=?" for key in fields) + " WHERE id=?",
                     (*fields.values(), import_id))


def validate_url(value):
    try:
        parsed = urlsplit(value.strip())
        if (parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password
                or parsed.port not in {None, 80, 443} or len(value) > 2000):
            raise ValueError()
        hostname = parsed.hostname.encode("idna").decode("ascii")
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            address = None
        if address and not address.is_global:
            raise ValueError()
        if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal")):
            raise ValueError()
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", parsed.query, ""))
    except (ValueError, UnicodeError):
        raise ImportProblem("请输入公开的 HTTP 或 HTTPS 网址，不支持内网地址、登录凭据或其他端口。") from None


async def create_import(title, url, upload):
    url = url.strip()
    if bool(url) == bool(upload):
        raise ImportProblem("请提交一个网址或一个文件。")
    with db.connect() as conn:
        if conn.execute("SELECT COUNT(*) FROM knowledge_imports WHERE status IN ('queued','parsing')").fetchone()[0] >= 20:
            raise ImportProblem("当前等待解析的资料较多，请稍后再提交。")
    import_id = uuid.uuid4().hex
    folder = root() / import_id
    filename = digest = ""
    if upload:
        name = Path((upload.filename or "未命名文件").replace("\\", "/")).name[:180]
        extension = Path(name).suffix.lower()
        if extension not in DOCUMENTS | IMAGES:
            raise ImportProblem("不支持此格式。请使用 PDF、DOCX、PPTX、TXT、MD、CSV 或 PNG、JPG、WEBP 图片。")
        kind = "image" if extension in IMAGES else "document"
        filename = "original" + extension
        folder.mkdir(parents=True)
        try:
            size, checksum = 0, hashlib.sha256()
            with (folder / filename).open("wb") as stream:
                while chunk := await upload.read(65536):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise ImportProblem("单个文件不能超过 20 MB。")
                    checksum.update(chunk)
                    stream.write(chunk)
            if not size:
                raise ImportProblem("文件为空，请重新选择。")
            digest = checksum.hexdigest()
            with db.connect() as conn:
                duplicate = conn.execute("SELECT * FROM knowledge_imports WHERE sha256=? AND kind=? AND status IN ('ready','queued','parsing')",
                                         (digest, kind)).fetchone()
            if duplicate:
                shutil.rmtree(folder)
                return public_job(dict(duplicate))
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
    else:
        url = validate_url(url)
        kind, name = "url", url
        with db.connect() as conn:
            duplicate = conn.execute("SELECT * FROM knowledge_imports WHERE source_url=? AND status IN ('queued','parsing')", (url,)).fetchone()
        if duplicate:
            return public_job(dict(duplicate))
        folder.mkdir(parents=True)
    stamp = db.now()
    with db.connect() as conn:
        conn.execute("""INSERT INTO knowledge_imports
            (id,kind,title,source_url,original_name,filename,sha256,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?)""", (import_id, kind, title.strip(), url, name, filename, digest, stamp, stamp))
    return public_job(get_job(import_id))


def fetch_url(url):
    """Pin each connection to a checked public IP, including after redirects."""
    for _ in range(5):
        url = validate_url(url)
        parsed = urlsplit(url)
        hostname = parsed.hostname.encode("idna").decode("ascii")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            addresses = {record[4][0] for record in socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)}
        except OSError:
            raise ImportProblem("无法解析这个网址，请检查网址或上传网页导出文件。") from None
        if not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise ImportProblem("此网址指向内网或受限地址，无法读取。")
        address = sorted(addresses, key=lambda ip: (":" in ip, ip))[0]
        options = dict(port=port, timeout=urllib3.Timeout(connect=8, read=15), retries=False)
        if parsed.scheme == "https":
            pool = urllib3.HTTPSConnectionPool(address, assert_hostname=hostname, server_hostname=hostname,
                                              cert_reqs="CERT_REQUIRED", ca_certs=certifi.where(), **options)
        else:
            pool = urllib3.HTTPConnectionPool(address, **options)
        response = None
        try:
            target = quote(parsed.path or "/", safe="/%:@!$&'()*+,;=-._~")
            if parsed.query:
                target += "?" + quote(parsed.query, safe="%=&/?@:!$'()*+,;~-._")
            response = pool.urlopen("GET", target, headers={"Host": parsed.netloc, "User-Agent": "XiaqingKnowledge/1.0"},
                                    redirect=False, preload_content=False)
            if response.status in {301, 302, 303, 307, 308}:
                destination = response.headers.get("Location")
                if not destination:
                    raise ImportProblem("网页跳转地址为空。")
                url = urljoin(url, destination)
                continue
            if response.status != 200:
                raise ImportProblem(f"网页返回 HTTP {response.status}，请上传可读取的文档或截图。")
            size_header = response.headers.get("Content-Length", "")
            if size_header.isdigit() and int(size_header) > MAX_BYTES:
                raise ImportProblem("网页或附件超过 20 MB，请拆分后上传。")
            raw, deadline = bytearray(), time.monotonic() + 35
            for chunk in response.stream(65536):
                raw.extend(chunk)
                if len(raw) > MAX_BYTES or time.monotonic() > deadline:
                    raise ImportProblem("网页内容过大或读取超时，请改为上传文档。")
            return bytes(raw), response.headers.get("Content-Type", "").lower(), url
        except urllib3.exceptions.HTTPError:
            raise ImportProblem("无法读取网页，请检查网址或上传文档、截图。") from None
        finally:
            if response:
                response.close()
            pool.close()
    raise ImportProblem("网页跳转次数过多，请提交最终页面的网址。")


def image_input(raw, destination):
    try:
        with Image.open(io.BytesIO(raw)) as picture:
            if picture.width * picture.height > 30_000_000:
                raise ImportProblem("图片尺寸过大，请缩小后上传。")
            picture = ImageOps.exif_transpose(picture)
            if picture.mode in {"RGBA", "LA"} or "transparency" in picture.info:
                rgba = picture.convert("RGBA")
                picture = Image.new("RGB", rgba.size, "white")
                picture.paste(rgba, mask=rgba.getchannel("A"))
            else:
                picture = picture.convert("RGB")
            picture.thumbnail((2200, 2200))
            picture.save(destination, "PNG")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ImportProblem("无法读取图片，请重新上传 PNG、JPG 或 WEBP 文件。") from None
    return str(destination.resolve())


def text_input(raw):
    encodings = ["utf-16"] if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ["utf-8-sig", "gb18030"]
    for encoding in encodings:
        try:
            text = raw.decode(encoding)
            if "\x00" not in text:
                return text
        except UnicodeError:
            continue
    raise ImportProblem("无法识别文档编码，请另存为 UTF-8 文本或 PDF。")


def prepare_file(path, folder):
    extension, images, parts = path.suffix.lower(), [], []
    if extension in IMAGES:
        images.append(image_input(path.read_bytes(), folder / "page-1.png"))
        return "附图 1 为上传的原始图片。", images
    if extension == ".pdf":
        try:
            with pymupdf.open(path) as document:
                if document.needs_pass:
                    raise ImportProblem("PDF 已加密，请上传可直接打开的副本。")
                if not 0 < len(document) <= MAX_PAGES:
                    raise ImportProblem("PDF 最多支持 40 页，请拆分后上传。")
                for i, page in enumerate(document):
                    text = page.get_text().strip()
                    parts.append(f"【第 {i+1} 页】\n{text}")
                    if len(document) <= MAX_IMAGES or len(text) < 30:
                        if len(images) >= MAX_IMAGES:
                            raise ImportProblem("扫描文档最多支持 12 页，请拆分后上传。")
                        image = folder / f"page-{i+1}.png"
                        longest = max(page.rect.width, page.rect.height)
                        if longest <= 0:
                            raise ImportProblem("PDF 页面尺寸异常，请重新导出。")
                        scale = min(1.6, 2200 / longest)
                        page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).save(image)
                        images.append(str(image.resolve()))
                        parts.append(f"附图 {len(images)} 对应 PDF 第 {i+1} 页。")
        except (pymupdf.FileDataError, pymupdf.EmptyFileError, RuntimeError):
            raise ImportProblem("PDF 损坏或无法读取，请重新导出后上传。") from None
    elif extension in {".docx", ".pptx"}:
        try:
            with zipfile.ZipFile(path) as archive:
                members = archive.infolist()
                if len(members) > 2000 or sum(m.file_size for m in members) > 80 * 1024 * 1024:
                    raise ImportProblem("文档展开后过大，请拆分后上传。")
                if extension == ".docx":
                    names = ["word/document.xml"]
                else:
                    names = sorted((n for n in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                                   key=lambda name: int(re.search(r"slide(\d+)", name)[1]))
                if not names or len(names) > MAX_PAGES:
                    raise ImportProblem("文档为空或超过 40 页，请拆分后上传。")
                for i, name in enumerate(names):
                    raw = archive.read(name)
                    if len(raw) > 10 * 1024 * 1024 or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
                        raise ImportProblem("文档结构异常，请重新导出为 PDF。")
                    tree = ET.fromstring(raw)
                    paragraphs = ["".join(p.itertext()) for p in tree.findall(".//{*}t")] if extension == ".pptx" else [
                        "".join(node.text or "" for node in p.findall(".//{*}t")) for p in tree.findall(".//{*}p")]
                    parts.append(f"【{'幻灯片 '+str(i+1) if extension=='.pptx' else '文档正文'}】\n" + "\n".join(paragraphs))
                media = [m for m in members if re.fullmatch(r"(?:word|ppt)/media/[^/]+\.(?:png|jpe?g|webp)", m.filename, re.I)]
                if len(media) > MAX_IMAGES:
                    raise ImportProblem("文档内图片超过 12 张，请拆分后上传。")
                for i, member in enumerate(media):
                    images.append(image_input(archive.read(member), folder / f"embedded-{i+1}.png"))
                    parts.append(f"附图 {i+1} 为文档中的第 {i+1} 张嵌入图片。")
        except (zipfile.BadZipFile, KeyError, ET.ParseError, RuntimeError):
            raise ImportProblem("文档无法读取，请使用有效的 DOCX、PPTX 或 PDF 文件。") from None
    else:
        parts.append(text_input(path.read_bytes()))
    text = "\n\n".join(parts)
    if len(text) > MAX_TEXT:
        raise ImportProblem("文档正文超过 10 万字，请拆分后上传。")
    if len(text.strip()) < 10 and not images:
        raise ImportProblem("未找到有效正文，请上传包含文字的文件或清晰图片。")
    return text, images


def prepare_source(job):
    folder = root() / job["id"]
    title = job["title"] or job["original_name"]
    if job["kind"] != "url":
        text, images = prepare_file(folder / job["filename"], folder)
        return title, text, images
    raw, content_type, final_url = fetch_url(job["source_url"])
    extension = Path(urlsplit(final_url).path).suffix.lower()
    document_type = {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
    }.get(content_type.split(";", 1)[0])
    if "application/pdf" in content_type or raw.startswith(b"%PDF"):
        extension = ".pdf"
    elif document_type:
        extension = document_type
    elif content_type.split(";", 1)[0] in {"image/png", "image/jpeg", "image/webp"}:
        extension = extension if extension in IMAGES else ".png"
    elif extension not in DOCUMENTS | IMAGES:
        extension = ".html" if "html" in content_type else ".txt" if content_type.startswith("text/") else ""
    if not extension:
        raise ImportProblem("此链接不是可读取的网页、文档或图片。")
    filename = "original" + extension
    (folder / filename).write_bytes(raw)
    update(job["id"], filename=filename, sha256=hashlib.sha256(raw).hexdigest(), source_url=final_url)
    if extension == ".html":
        soup = BeautifulSoup(raw, "html.parser")
        title = job["title"] or (soup.title.get_text(" ", strip=True) if soup.title else final_url)
        for tag in soup.select("script, style, noscript, header, footer, nav, form"):
            tag.decompose()
        body = soup.select_one("article,main,.detailBox .detail,div.section") or soup.body or soup
        text = body.get_text("\n", strip=True)
        if not 30 <= len(text) <= MAX_TEXT:
            raise ImportProblem("网页正文不足或过长，请上传网页导出的文档或截图。")
        return title[:180], text, []
    text, images = prepare_file(folder / filename, folder)
    return title[:180], text, images


async def parse_with_codex(title, text, images, directory):
    runner = db.ROOT / "scripts/parse_knowledge.mjs"
    config_root = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
    config_path = config_root / "config.toml"
    config = tomllib.loads(config_path.read_text()) if config_path.exists() else {}
    allowed = {"PATH", "HOME", "LANG", "LC_ALL", "CODEX_HOME", "OPENAI_API_KEY", "OPENAI_BASE_URL",
               "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR", "XIAQING_CODEX_BIN"}
    env = {key: value for key, value in os.environ.items() if key in allowed}
    provider = config.get("model_providers", {}).get(config.get("model_provider"), {})
    auth_key_name = provider.get("env_key", "OPENAI_API_KEY")
    if auth_key_name not in env:
        if os.environ.get(auth_key_name):
            env[auth_key_name] = os.environ[auth_key_name]
        else:
            auth_path = config_root / "auth.json"
            try:
                saved_key = json.loads(auth_path.read_text()).get("OPENAI_API_KEY")
            except (OSError, ValueError):
                saved_key = None
            if isinstance(saved_key, str) and saved_key:
                # Custom providers may require an environment key even after CLI login.
                # Reuse the local login in memory; never copy it into app settings or logs.
                env[auth_key_name] = saved_key
    process = await asyncio.create_subprocess_exec(
        shutil.which("node") or "node", str(runner), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        cwd=db.ROOT, env=env, start_new_session=True)
    payload = json.dumps(dict(title=title, text=text, images=images, directory=str(directory.resolve()),
                              disabledMcpServers=list(config.get("mcp_servers", {}))), ensure_ascii=False).encode()
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(payload), timeout=270)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
        try:
            await asyncio.wait_for(process.wait(), timeout=5)
        except asyncio.TimeoutError:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            await process.wait()
        if asyncio.current_task().cancelling():
            raise
        raise ImportProblem("解析超时，请拆分资料后重试。") from None
    if process.returncode:
        raise ImportProblem("Codex 解析未完成，请重试；若持续失败，请检查本机 Codex 登录与模型连接。")
    try:
        parsed = json.loads(stdout)
        if isinstance(parsed, dict) and not parsed.get("topics"):
            raise ImportProblem(str(parsed.get("summary") or "资料中没有可提取的知识，请换用清晰文件。")[0:240])
        result = ParsedKnowledge.model_validate(parsed)
        for topic in result.topics:
            topic.tags = [tag.strip()[:40] for tag in topic.tags if tag.strip()][:12]
        return result.model_dump()
    except (json.JSONDecodeError, ValidationError):
        raise ImportProblem("解析结果不完整，请重新解析或换用清晰的资料。") from None


async def process_job(job):
    update(job["id"], status="parsing", phase="正在读取资料", error="")
    try:
        title, text, images = await asyncio.to_thread(prepare_source, job)
        update(job["id"], phase="Codex 正在解析并提取知识")
        result = await parse_with_codex(title, text, images, root() / job["id"])
        if job["title"]:
            result["title"] = job["title"]
        update(job["id"], status="ready", phase=f"已添加 {len(result['topics'])} 条知识", result=json.dumps(result, ensure_ascii=False))
    except ImportProblem as error:
        update(job["id"], status="failed", phase="解析失败", error=str(error))
    except Exception:
        update(job["id"], status="failed", phase="解析失败", error="资料读取或解析失败，请检查文件后重试。")


async def worker():
    while True:
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM knowledge_imports WHERE status='queued' ORDER BY created_at,rowid LIMIT 1").fetchone()
        if row:
            await process_job(dict(row))
        else:
            await asyncio.sleep(1)


def retry(import_id):
    job = get_job(import_id)
    if job["status"] != "failed":
        raise ImportProblem("只有解析失败的资料可以重试。")
    update(import_id, status="queued", phase="等待重新解析", error="")
    return public_job(get_job(import_id))


def original_path(import_id):
    job = get_job(import_id)
    if not job["filename"]:
        raise KeyError(import_id)
    path = root() / job["id"] / job["filename"]
    if not path.is_file():
        raise KeyError(import_id)
    return path


def knowledge():
    sources, entries = [], {}
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM knowledge_imports WHERE status='ready' ORDER BY created_at DESC,rowid DESC").fetchall()
    for row in rows:
        job = dict(row)
        result = json.loads(job["result"])
        source = dict(id="other-"+job["id"], exchange="其他", title=result["title"], kind="用户导入资料",
                      url=job["source_url"] or None, published=None, effective=None, import_id=job["id"],
                      original_name=job["original_name"], sha256=job["sha256"], fetched_at=job["updated_at"])
        sources.append(source)
        for i, topic in enumerate(result["topics"]):
            entry_id = f"other-{job['id']}-{i}"
            tags = list(dict.fromkeys(topic["tags"] + insights.keywords(topic["title"] + " " + topic["text"])))
            entries[entry_id] = dict(id=entry_id, source=source["id"], title=topic["title"], tags=tags,
                                    clauses=[dict(ref=topic["locator"], text=topic["text"])], doc=source,
                                    exchange="其他", fetched_at=job["updated_at"])
    return sources, entries
