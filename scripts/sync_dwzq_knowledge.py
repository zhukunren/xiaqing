"""Fetch reviewed DWZQ website sections and merge them into the knowledge snapshot."""

import hashlib
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from knowledge.dwzq_catalog import SOURCES, TOPICS
from knowledge.store import publish_catalog

ALLOWED_HOSTS = {"www.dwzq.com.cn", "edu.dwzq.com.cn"}
ORIGINALS = ROOT / "knowledge/originals"
CN = timezone(timedelta(hours=8))


def fetch(session, url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("Only the registered official DWZQ hosts are allowed")
    # A redirect is never followed before its destination can be verified.
    response = session.get(url, timeout=(10, 30), allow_redirects=False)
    response.raise_for_status()
    if response.status_code != 200 or not response.headers.get("Content-Type", "").startswith("text/html"):
        raise ValueError(f"Expected an official HTML page: {url}")
    return response.content


def body_lines(soup, selector, education=False):
    node = soup.select_one(selector)
    if node is None:
        raise ValueError(f"Official body missing: {selector}")
    for tag in node.select("script, style, noscript"):
        tag.decompose()
    if education:
        # Joining inline spans preserves dates, percentages and words such as C4.
        text = "\n".join(p.get_text("", strip=True) for p in node.select("p"))
        text = text.split("免责声明：", 1)[0]
    else:
        text = node.get_text("\n", strip=True)
    return [re.sub(r"\s+", " ", line).strip() for line in text.splitlines() if line.strip()]


def locate(lines, marker):
    matches = [i for i, line in enumerate(lines) if line.startswith(marker)]
    if len(matches) != 1:
        raise ValueError(f"Expected one section marker, got {len(matches)}: {marker}")
    return matches[0]


def extract_topic(soup, source, topic):
    lines = body_lines(soup, topic.get("selector") or source["selector"], source["kind"] == "投资者教育")
    start = locate(lines, topic["start"])
    end = locate(lines, topic["end"]) if topic.get("end") else len(lines)
    if end <= start:
        raise ValueError(f"Invalid section bounds: {topic['id']}")
    text = "\n".join(lines[start:end])
    if len(text) < 30 or "暂无数据" in text or "Invalid Date" in text:
        raise ValueError(f"Incomplete official text: {topic['id']}")
    return dict(id=topic["id"], source=topic["source"], title=topic["title"], tags=topic["tags"],
                clauses=[dict(ref=topic["ref"], text=text)])


def collect(item):
    key, source = item
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=Retry(total=2, backoff_factor=.3)))
        raw = fetch(session, source["url"])
    soup = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    lines = body_lines(soup, source["selector"], source["kind"] == "投资者教育")
    if source["expected"] not in "\n".join(lines):
        raise ValueError(f"Unexpected official page body: {key}")
    published = None
    if source.get("published"):
        date_node = soup.select_one(".detailBox .desc .txt")
        date = re.search(r"\d{4}-\d{2}-\d{2}", date_node.get_text() if date_node else "")
        if not date or date[0] != source["published"]:
            raise ValueError(f"Official publication date changed: {key}")
        if source["title"].strip() != soup.title.get_text(strip=True):
            raise ValueError(f"Official article title changed: {key}")
        published = date[0]
    entries = [extract_topic(soup, source, topic) for topic in TOPICS if topic["source"] == key]
    digest = hashlib.sha256(raw).hexdigest()
    filename = f"{key}-{digest[:16]}.html"
    (ORIGINALS / filename).write_bytes(raw)
    metadata = dict(id=key, exchange="东吴证券", publisher="东吴证券", kind=source["kind"],
                    title=source["title"], url=source["url"], published=published, effective=None,
                    original=filename, page=filename, file_url=source["url"], sha256=digest)
    if source.get("note"):
        metadata["note"] = source["note"]
    elif source["kind"] == "投资者教育":
        metadata["note"] = "本条为东吴证券投教解读，发布日期见下方；业务办理请核对适用的现行规则。"
    return metadata, entries


def main():
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        collected = list(pool.map(collect, SOURCES.items()))
    sources = [source for source, _ in collected]
    entries = [entry for _, topics in collected for entry in topics]
    catalog = publish_catalog(ROOT / "knowledge", sources, entries, datetime.now(CN).isoformat(timespec="seconds"))
    print(f"Collected {len(entries)} DWZQ topics from {len(sources)} official pages. "
          f"Knowledge base: {len(catalog['entries'])} topics / {len(catalog['sources'])} sources.")


if __name__ == "__main__":
    main()
