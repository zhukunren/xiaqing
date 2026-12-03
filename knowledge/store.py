"""Merge independently collected official sources without losing other collections."""

import json
import os
import tempfile


def merge_catalog(existing, sources, entries, fetched_at):
    source_ids = {source["id"] for source in sources}
    entry_ids = {entry["id"] for entry in entries}
    if len(source_ids) != len(sources) or len(entry_ids) != len(entries):
        raise ValueError("Duplicate source or topic ID")
    if any(entry["source"] not in source_ids for entry in entries):
        raise ValueError("Topic references an uncollected source")
    if any(entry["id"] in entry_ids and entry["source"] not in source_ids for entry in existing["entries"]):
        raise ValueError("Topic ID collides with another collection")
    previous_time = existing.get("fetched_at", fetched_at)
    kept_sources = [{"fetched_at": previous_time, **source} for source in existing["sources"]
                    if source["id"] not in source_ids]
    return dict(fetched_at=fetched_at,
                sources=kept_sources + [{**source, "fetched_at": fetched_at} for source in sources],
                entries=[entry for entry in existing["entries"] if entry["source"] not in source_ids] + entries)


def publish_catalog(directory, sources, entries, fetched_at):
    index = directory / "index.json"
    existing = json.loads(index.read_text("utf-8")) if index.exists() else dict(sources=[], entries=[])
    catalog = merge_catalog(existing, sources, entries, fetched_at)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as file:
            json.dump(catalog, file, ensure_ascii=False, indent=2)
            file.write("\n")
            temporary = file.name
        os.replace(temporary, index)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)
    return catalog
