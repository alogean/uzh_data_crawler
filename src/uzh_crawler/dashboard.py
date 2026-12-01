"""Prepare a run for the dashboard in ``browser/``.

The dashboard is a static page: it cannot read a run directory. ``build``
copies what it shows into one folder, by default ``browser/run/``:

- ``run.json``: the run, its sites, every tagged document with its metadata,
  its place in the file tree and the ids of its nodes, and the axes of
  ``infered_taxonomy.json``;
- ``s/<id>.md``: the summary of each document, without its header;
- ``c/<id>.md``: the Markdown content of each document;
- ``summaries.json``: every summary in one file, which the Export tab reads.

When the run was translated (``translate``), the labels of the nodes, the titles
and the first paragraphs get their other languages in ``run.json``, and each
language gets ``t/<lang>/<id>.md`` and ``summaries.<lang>.json``.
"""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit

from uzh_crawler.config import ConfigError

DEST = Path("browser/run")
KINDS = {
    "text/html": "html",
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "word",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "excel",
}
_FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)


def site_of(url: str) -> str:
    """The site of a URL: its host without ``www.``, so both spellings are one site."""
    host = urlsplit(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def folders_of(url: str) -> list[str]:
    """The folders a document sits in, as its URL path gives them.

    ``/dam/jcr:<uuid>/file.pdf`` loses its ``jcr:`` segment: every file of the
    media library would otherwise sit alone in a folder named by a number.
    """
    parts = [unquote(part) for part in urlsplit(url).path.split("/") if part]
    return [part for part in parts[:-1] if not part.startswith("jcr:")]


def name_of(url: str) -> str:
    parts = [part for part in urlsplit(url).path.split("/") if part]
    return unquote(parts[-1]) if parts else "/"


def excerpt_of(summary: str, limit: int = 300) -> str:
    """The first paragraph of a summary as plain text, cut at a word near ``limit``.

    The catalogue shows it on the card of a document and searches it.
    """
    for block in re.split(r"\n\s*\n", summary):
        lines = [line.strip() for line in block.splitlines() if not line.lstrip().startswith("#")]
        text = " ".join(re.sub(r"^(?:[-*+]|\d+\.)\s+", "", line) for line in lines)
        text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"[*_`]+", "", text).strip()
        if text:
            if len(text) <= limit:
                return text
            return text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return ""


def build(out_dir: Path, dest: Path = DEST, name: str | None = None, content: bool = True) -> dict:
    """Write the dashboard data of a run to ``dest``. Returns the counts.

    ``name`` is the name the page shows for the run; by default its ``run_id``.
    With ``content=False`` the extracted text of the documents is left out
    (no ``c/`` folder): the page then sends the reader to the original.
    """
    manifest_path = out_dir / "crawl.json"
    inferred_path = out_dir / "infered_taxonomy.json"
    if not manifest_path.is_file():
        raise ConfigError(f"crawl.json not found in {out_dir}")
    if not inferred_path.is_file():
        raise ConfigError(f"infered_taxonomy.json not found in {out_dir}; run semanticer first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inferred = json.loads(inferred_path.read_text(encoding="utf-8"))
    nodes_of = {row["url"]: row["nodes"] for row in inferred.get("documents", [])}

    from uzh_crawler.translate import read as read_translations

    source = inferred.get("lang") or (manifest.get("config") or {}).get("lang") or "fr"
    translations = read_translations(out_dir, source)
    for stale in dest.glob("summaries.*.json"):
        stale.unlink()
    shutil.rmtree(dest / "t", ignore_errors=True)
    translated = {lang: {} for lang in translations}
    for lang in translations:
        (dest / "t" / lang).mkdir(parents=True)
    for axis in inferred.get("axes", []):
        for node in axis.get("nodes", []):
            for lang, found in translations.items():
                if found["labels"].get(node["id"]):
                    node.setdefault("labels", {})[lang] = found["labels"][node["id"]]

    for folder in ("s", "c"):
        shutil.rmtree(dest / folder, ignore_errors=True)
        if folder == "s" or content:
            (dest / folder).mkdir(parents=True)

    documents = []
    summaries = {}
    for page in manifest["pages"]:
        if page.get("status") != "tagged" or not page.get("raw_path") or not page.get("summary_path"):
            continue
        url = page["normalized_url"]
        doc_id = Path(page["raw_path"]).stem
        text_of_page = (out_dir / page["raw_path"]).read_text(encoding="utf-8")
        summary = (out_dir / page["summary_path"]).read_text(encoding="utf-8")
        summary = _FRONT_MATTER.sub("", summary, count=1).lstrip("\n")
        if content:
            (dest / "c" / f"{doc_id}.md").write_text(text_of_page, encoding="utf-8")
        (dest / "s" / f"{doc_id}.md").write_text(summary, encoding="utf-8")
        summaries[doc_id] = summary
        titles, excerpts = {}, {}
        for lang, found in translations.items():
            if doc_id in found["docs"]:
                titles[lang], text = found["docs"][doc_id]
                excerpts[lang] = excerpt_of(text)
                (dest / "t" / lang / f"{doc_id}.md").write_text(text, encoding="utf-8")
                translated[lang][doc_id] = text
        mime = (page.get("content_type") or "").split(";")[0].strip()
        documents.append({
            "id": doc_id,
            "url": url,
            "title": page.get("title") or name_of(url),
            "site": site_of(url),
            "folders": folders_of(url),
            "name": name_of(url),
            "kind": KINDS.get(mime, "other"),
            "mime": mime,
            "http_status": page.get("http_status"),
            "fetched_at": page.get("fetched_at"),
            "last_modified": page.get("last_modified"),
            "discovered_from": page.get("discovered_from"),
            "depth": page.get("depth"),
            "content_hash": page.get("content_hash"),
            "chars": len(text_of_page),
            "excerpt": excerpt_of(summary),
            "titles": titles,
            "excerpts": excerpts,
            "nodes": nodes_of.get(url, []),
            "tags": page.get("intra_tags") or {},
        })

    _file_tree(documents)
    config = manifest.get("config") or {}
    statuses = Counter(page.get("status") for page in manifest["pages"])
    data = {
        "kind": "dashboard_run",
        "run_id": manifest.get("run_id"),
        "name": name or manifest.get("run_id"),
        "started_at": manifest.get("started_at"),
        "finished_at": manifest.get("finished_at"),
        "lang": source,
        "langs": [source, *translations],
        "content": content,
        "keywords": {lang: found["keywords"] for lang, found in translations.items()},
        "model": inferred.get("model") or config.get("semantic_model"),
        "taxonomy_updated_at": inferred.get("updated_at"),
        "counts": {
            "urls": len(manifest["pages"]),
            "statuses": dict(statuses),
            "documents": len(documents),
            **{key: (inferred.get("stats") or {}).get(key) for key in ("terms", "terms_placed", "terms_rejected", "nodes")},
        },
        "sites": _sites(documents, config.get("seeds") or [], inferred),
        "axes": inferred.get("axes", []),
        "documents": documents,
    }
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "run.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    (dest / "summaries.json").write_text(
        json.dumps(summaries, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    for lang, texts in translated.items():
        (dest / f"summaries.{lang}.json").write_text(
            json.dumps(texts, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
        )
    return {"documents": len(documents), "sites": len(data["sites"]), "nodes": data["counts"]["nodes"]}


def _file_tree(documents: list[dict]) -> None:
    """Turn URL paths into the folders a person expects.

    A file of the media library (``/dam/``) moves under the page that links to
    it, because its own path says nothing. A page then becomes the index of
    the folder that carries its name: ``de/studies.html`` goes into
    ``de/studies/``, with its sub-pages and its files.
    """
    by_url = {document["url"]: document for document in documents}
    for document in documents:
        document["attached_to"] = None
        document["index"] = False
    for document in documents:
        parent = by_url.get(document["discovered_from"] or "")
        if document["folders"][:1] == ["dam"] and parent and parent["folders"][:1] != ["dam"]:
            document["attached_to"] = parent["id"]
            document["site"] = parent["site"]
            document["folders"] = [*parent["folders"], _stem(parent["name"])]
    used = {(document["site"], *document["folders"][:end])
            for document in documents for end in range(1, len(document["folders"]) + 1)}
    for document in documents:
        if document["attached_to"] is None and document["kind"] == "html":
            own = (document["site"], *document["folders"], _stem(document["name"]))
            if own in used:
                document["folders"] = list(own[1:])
                document["index"] = True


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0] if "." in name else name


def _sites(documents: list[dict], seeds: list[str], inferred: dict) -> list[dict]:
    """The entry points of the run: one per site, with its seeds and the unit that owns it.

    The unit is the organisation node most documents of the site carry; when
    two tie, the deeper one, which is the more specific.
    """
    organisation = next((axis for axis in inferred.get("axes", []) if axis.get("id") == "organisation"), {})
    nodes = {node["id"]: node for node in organisation.get("nodes", [])}

    def depth(node_id: str) -> int:
        count, parent = 0, nodes[node_id].get("parent")
        while parent in nodes:
            count, parent = count + 1, nodes[parent].get("parent")
        return count

    by_site: dict[str, list[dict]] = {}
    for document in documents:
        by_site.setdefault(document["site"], []).append(document)
    sites = []
    for site, members in by_site.items():
        units = Counter(
            node_id
            for document in members
            for node_id in document["nodes"]
            if node_id in nodes and nodes[node_id].get("origin") != "group"
        )
        unit = max(units, key=lambda node_id: (units[node_id], depth(node_id)), default=None)
        sites.append({
            "site": site,
            "documents": len(members),
            "unit": unit,
            "seeds": [seed for seed in seeds if site_of(seed) == site],
        })
    return sorted(sites, key=lambda item: (-item["documents"], item["site"]))
