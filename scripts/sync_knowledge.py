"""Fetch the registered official documents and atomically publish a verified index."""

import hashlib
import io
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import pymupdf
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from knowledge.catalog import SOURCES, TOPICS

DEST = ROOT / "knowledge"
ORIGINALS = DEST / "originals"
RULE = re.compile(r"^(\d+\.\d+(?:\.\d+)?|第[一二三四五六七八九十百]+条)(?![\d.])\s*(.*)$")
NOTICE = re.compile(r"^([一二三四五六七八九十]+、)(.*)$")
CN = timezone(timedelta(hours=8))


def fetch(session, url):
    host = urlparse(url).hostname or ""
    if not any(host == d or host.endswith("." + d) for d in ("sse.com.cn", "szse.cn")):
        raise ValueError(f"Unsupported source domain {host}")
    response = session.get(url, timeout=(10, 40))
    response.raise_for_status()
    if urlparse(response.url).hostname != host:
        raise ValueError(f"Unexpected redirect for {url}")
    return response.content


def save_original(key, extension, content):
    digest = hashlib.sha256(content).hexdigest()
    name = f"{key}-{digest[:16]}.{extension}"
    (ORIGINALS / name).write_bytes(content)
    return name, digest


def paragraphs(raw, fmt, soup):
    if fmt == "docx":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            document = ET.fromstring(archive.read("word/document.xml"))
        for p in document.findall(".//{*}body/{*}p"):
            yield "".join(t.text or "" for t in p.iterfind(".//{*}t")).strip()
    elif fmt == "pdf":
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            for page in pdf:
                for line in page.get_text().splitlines():
                    if not re.fullmatch(r"[—－-]\s*\d+\s*[—－-]", line.strip()):
                        yield line.strip()
    else:
        content = soup.select_one(".allZoom, #desContent")
        if content is None:
            raise ValueError("Official notice body missing")
        for p in content.select("p"):
            yield re.sub(r"\s+", "", p.get_text())


def clauses(raw, fmt, soup):
    found = {}
    current = None
    for line in paragraphs(raw, fmt, soup):
        if not line:
            continue
        match = (NOTICE if fmt == "html" else RULE).match(line)
        if match:
            current = match[1]
            found[current] = [match[2].strip()] if match[2].strip() else []
        elif re.match(r"^(第.{1,5}[章节]|附件|上海证券交易所$|深圳证券交易所$|\d{4}年\d+月)", line):
            current = None
        elif current:
            found[current].append(line)
    joiner = "" if fmt == "pdf" else "\n"
    return {ref: joiner.join(lines).strip() for ref, lines in found.items()}


def collect(item):
    key, source = item
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=Retry(total=2, backoff_factor=0.5)))
        page = fetch(session, source["url"])
        soup = BeautifulSoup(page, "html.parser", from_encoding="utf-8")
        if not soup.title or source["title"] not in re.sub(r"\s+", "", soup.title.get_text()):
            raise ValueError(f"Official page title changed: {key}")
        if "失效" in soup.title.get_text() or "废止" in soup.title.get_text():
            raise ValueError(f"Source marked as repealed: {key}")
        page_name, _ = save_original(key, "html", page)
        fmt = source["format"]
        file_url, raw = source["url"], page
        if fmt != "html":
            candidates = [a["href"] for a in soup.select("a[href]")
                          if source["attachment"] in a.get_text(strip=True)
                          and a["href"].lower().endswith("." + fmt)
                          and not any(x in a.get_text() for x in ("起草说明", "暂缓", "修订说明"))]
            if not candidates:
                raise ValueError(f"Attachment missing: {key}")
            file_url = urljoin(file_url, candidates[0]).replace("http://", "https://")
            raw = fetch(session, file_url)
    filename, digest = save_original(key, fmt, raw)
    metadata = {k: source[k] for k in ("exchange", "title", "url", "published", "effective")}
    metadata.update(id=key, original=filename, page=page_name, file_url=file_url, sha256=digest)
    sections = clauses(raw, fmt, soup)
    return key, (metadata, sections)


def main():
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        collected = dict(pool.map(collect, SOURCES.items()))
    entries = []
    for key, source, locators, title, tags in TOPICS:
        _, sections = collected[source]
        parts = []
        for ref in locators.split():
            body = sections.get(ref, "")
            if len(body) < 8:
                raise ValueError(f"Missing clause {source} / {ref}")
            parts.append({"ref": ref, "text": body})
        entries.append(dict(id=key, source=source, title=title, tags=tags.split(), clauses=parts))
    catalog = dict(fetched_at=datetime.now(CN).isoformat(timespec="seconds"),
                   sources=[m for m, _ in collected.values()], entries=entries)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=DEST, delete=False) as f:
        json.dump(catalog, f, ensure_ascii=False, indent=2)
        temp = f.name
    os.replace(temp, DEST / "index.json")
    print(f"Indexed {len(entries)} topics from {len(collected)} official publications.")


if __name__ == "__main__":
    main()
