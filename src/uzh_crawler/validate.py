from __future__ import annotations

from pathlib import Path

from uzh_crawler.config import ConfigError
from uzh_crawler.semanticer import inferred
from uzh_crawler.semanticer.pages import parse_frontmatter, summary_hash
from uzh_crawler.store.crawl_json import load_manifest
from uzh_crawler.store.paths import safe_join
from uzh_crawler.text import content_hash, normalize_markdown


def validate_run(out_dir: Path) -> list[str]:
    """Return human-readable problems. An empty list means the files of the run agree."""
    manifest_path = out_dir / "crawl.json"
    if not manifest_path.is_file():
        raise ConfigError(f"crawl.json not found in {out_dir}")
    try:
        manifest = load_manifest(manifest_path)
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc

    errors: list[str] = []
    expected_model = manifest.config.get("semantic_model")
    tagged = inferred.tagged_pages(manifest)
    for page in tagged:
        for problem in _check_page(out_dir, page, expected_model):
            errors.append(f"{page.normalized_url}: {problem}")
    path = out_dir / inferred.FILE
    if not path.is_file():
        if tagged:
            errors.append(f"missing file {inferred.FILE}")
        return errors
    data = inferred.load(path)
    errors += [f"{inferred.FILE}: {problem}" for problem in inferred.check(data)]
    taxonomy = inferred.from_dict(data)
    waiting = [term.label for term in inferred.collect_terms(manifest) if not taxonomy.knows(term)]
    if waiting:
        errors.append(f"{inferred.FILE}: {len(waiting)} terms not placed yet, such as {', '.join(waiting[:3])}")
    if taxonomy.documents(manifest) != data.get("documents"):
        errors.append(f"{inferred.FILE}: its documents are not those of crawl.json; run semanticer again")
    return errors


def _check_page(out_dir: Path, page, expected_model: str | None) -> list[str]:
    """The Markdown and the summary a page claims must still be the files on disk."""
    problems: list[str] = []
    try:
        raw = _read(out_dir, page.raw_path, "raw")
        if content_hash(normalize_markdown(raw)) != page.content_hash:
            problems.append("raw markdown hash does not match content_hash")
    except ValueError as exc:
        problems.append(str(exc))
    try:
        summary = _read(out_dir, page.summary_path, "summary")
        if summary_hash(summary) != page.summary_hash:
            problems.append("summary file hash does not match summary_hash")
        meta, _body = parse_frontmatter(summary)
    except ValueError as exc:
        return [*problems, str(exc)]
    if meta.get("source") != page.normalized_url:
        problems.append("summary source does not match the page URL")
    if meta.get("content_hash") != page.content_hash:
        problems.append("summary was not made from the current text")
    if meta.get("intra_tags") != page.intra_tags:
        problems.append("intra_tags of the summary differ from crawl.json")
    if expected_model and meta.get("model") != expected_model:
        problems.append("summary model does not match this run")
    return problems


def _read(out_dir: Path, relative: str | None, what: str) -> str:
    if not relative:
        raise ValueError(f"no {what} path recorded")
    path = safe_join(out_dir, relative)
    if not path.is_file():
        raise ValueError(f"missing {what} file {relative}")
    return path.read_text(encoding="utf-8")
