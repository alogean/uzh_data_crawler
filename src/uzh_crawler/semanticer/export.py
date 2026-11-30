"""Every URL of a run with what infered_taxonomy.json says of it, as CSV or JSON."""

from __future__ import annotations

import csv
import io
import json

from uzh_crawler.semanticer.inferred import from_dict
from uzh_crawler.semanticer.tags import AXES
from uzh_crawler.store.crawl_json import CrawlManifest

FORMATS = ("csv", "json")


def rows(data: dict, manifest: CrawlManifest) -> list[dict]:
    """One row per URL in scope, in URL order. A URL that was not read has empty axes and its status."""
    taxonomy = from_dict(data)
    nodes_of = {row["url"]: row["nodes"] for row in data.get("documents", [])}
    found = []
    for page in sorted(manifest.pages, key=lambda page: page.normalized_url):
        if page.status == "out_of_scope":
            continue
        row: dict = {
            "url": page.normalized_url,
            "title": page.title,
            "status": page.status,
            "error": page.error,
            "content_type": (page.content_type or "").split(";")[0] or None,
            "summary_path": page.summary_path,
        }
        for axis in AXES:
            row[axis] = []
        for node_id in nodes_of.get(page.normalized_url, []):
            node = taxonomy.nodes[node_id]
            path = [taxonomy.nodes[up].label for up in reversed(taxonomy.ancestors(node_id))]
            row[node.axis].append({"id": node_id, "label": node.label, "path": [*path, node.label]})
        found.append(row)
    return found


def to_json(data: dict, manifest: CrawlManifest) -> str:
    document = {"run_id": data.get("run_id"), "updated_at": data.get("updated_at"), "urls": rows(data, manifest)}
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def to_csv(data: dict, manifest: CrawlManifest) -> str:
    """Two columns per axis: the labels, then the way from the top. Several values are separated by " | "."""
    plain = ("url", "title", "status", "error", "content_type", "summary_path")
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([*plain, *(name for axis in AXES for name in (axis, f"{axis}_path"))])
    for row in rows(data, manifest):
        line = [row[name] or "" for name in plain]
        for axis in AXES:
            line.append(" | ".join(node["label"] for node in row[axis]))
            line.append(" | ".join(" > ".join(node["path"]) for node in row[axis]))
        writer.writerow(line)
    return out.getvalue()
