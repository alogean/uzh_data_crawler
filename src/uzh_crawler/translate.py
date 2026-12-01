"""Translate what the semanticer wrote for a run, so the dashboard can show it in each language.

The semanticer writes in one language: the titles and summaries of the
documents, their key words, and the labels of ``infered_taxonomy.json``.
``translate`` asks the same Claude model for the other languages and writes,
for each target language, ``translations/<lang>/`` in the run directory:

- ``labels.json``: node id -> label;
- ``keywords.json``: key word as the semanticer wrote it -> translation;
- ``docs/<id>.md``: the title on the first line, a blank line, then the summary;
- ``docs.json``: document id -> fingerprint of the summary that was translated.

The command resumes: a label, a key word or a summary that is already
translated, and whose source did not change, is not sent again. The content of
the documents is never translated.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path

from uzh_crawler.config import READ_EFFORT, SEMANTIC_CONCURRENCY, SEMANTIC_MODEL, SUMMARY_LANGUAGES, ConfigError
from uzh_crawler.llm.errors import ModelOutputError
from uzh_crawler.progress import Progress

NAMES = {"fr": "French", "de": "German", "en": "English"}
BATCH = 80
_FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
_HINT = re.compile(r"\s*\[other names:.*\]?\s*$", re.S)  # the hint sent with a label, when the model copies it

_RULES = (
    "The text describes pages of the University of Zurich. "
    "Keep proper names as the university writes them: a unit, a degree, a regulation or a system named in German or English "
    "keeps that name (Institut für Politikwissenschaft, Dekanat, Master of Arts, OLAT); do not invent a translation for them. "
    "German uses Swiss spelling: ss, never ß. English uses British spelling. "
    "Translate everything else, faithfully and without adding or dropping anything."
)


def terms_system(source: str, target: str, what: str) -> str:
    return (
        f"You translate {what} from {NAMES[source]} into {NAMES[target]}. {_RULES} "
        "A term that is already a proper name, or already in the target language, is returned unchanged. "
        "A term may be followed by other names in square brackets. They are only a hint: when the term is a description in the "
        "source language of a unit or a thing whose official name in the target language is among them, answer with that name. "
        "A term that is itself a proper name stays as it is, whatever the brackets say. "
        "Never copy the brackets or the list into the answer: one name only. "
        "Each translation is short, a noun phrase like its source, with the same capitalisation habits as a heading in the target language. "
        "The input is a JSON object. Answer with one JSON object that has exactly the same keys, each with its translation, and nothing else."
    )


def label_with_names(node: dict, source: str) -> str:
    """A label as it is sent: followed by the other names of the node, among which the official name often is."""
    label = (node.get("labels") or {}).get(source) or node["id"]
    others = [name for names in (node.get("alt_labels") or {}).values() for name in names][:6]
    return f"{label} [other names: {'; '.join(others)}]" if others else label


def summary_system(source: str, target: str) -> str:
    return (
        f"You translate the title and the summary of a web document from {NAMES[source]} into {NAMES[target]}. {_RULES} "
        "Keep the Markdown exactly: the same headings, lists, bold marks and links, in the same order; translate the text of the headings too. "
        "Answer with the translated title alone on the first line, then an empty line, then the translated summary, and nothing else."
    )


def split_summary(text: str) -> tuple[str, str]:
    """The title and the body of a summary file written by the semanticer."""
    title = ""
    match = _FRONT_MATTER.match(text)
    if match:
        found = re.search(r'^title:\s*"?(.*?)"?\s*$', match.group(0), re.M)
        title = found.group(1).replace('\\"', '"') if found else ""
    return title, _FRONT_MATTER.sub("", text, count=1).strip()


def parse_object(answer: str, keys: list[str]) -> dict[str, str]:
    """The JSON object of an answer, checked against the keys that were asked."""
    start, end = answer.find("{"), answer.rfind("}")
    try:
        data = json.loads(answer[start : end + 1])
    except (ValueError, TypeError) as exc:
        raise ModelOutputError("the translation is not a JSON object") from exc
    if not isinstance(data, dict) or set(data) != set(keys):
        raise ModelOutputError("the translation does not have the keys that were asked")
    if any(not isinstance(value, str) or not value.strip() for value in data.values()):
        raise ModelOutputError("the translation has an empty value")
    cleaned = {key: _HINT.sub("", data[key]).strip() for key in keys}
    if any(not value for value in cleaned.values()):
        raise ModelOutputError("the translation has an empty value")
    return cleaned


def parse_document(answer: str, source_body: str) -> tuple[str, str]:
    title, _, body = answer.strip().partition("\n")
    title, body = title.strip().lstrip("#").strip(), body.strip()
    if not title or not body:
        raise ModelOutputError("the translation lacks a title or a summary")
    if len(re.findall(r"^#{1,6} ", body, re.M)) != len(re.findall(r"^#{1,6} ", source_body, re.M)):
        raise ModelOutputError("the translation does not have the headings of the summary")
    return title, body


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


async def translate(out_dir: Path, chat, *, langs: list[str] | None = None, model: str = SEMANTIC_MODEL,
                    concurrency: int = SEMANTIC_CONCURRENCY) -> dict:
    """Translate the run in ``out_dir``. Returns ``{"done": n, "skipped": n, "failed": [(what, error)]}``."""
    manifest_path, inferred_path = out_dir / "crawl.json", out_dir / "infered_taxonomy.json"
    if not manifest_path.is_file() or not inferred_path.is_file():
        raise ConfigError(f"crawl.json or infered_taxonomy.json not found in {out_dir}; run semanticer first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inferred = json.loads(inferred_path.read_text(encoding="utf-8"))
    source = inferred.get("lang") or (manifest.get("config") or {}).get("lang") or "fr"
    targets = [lang for lang in (langs or SUMMARY_LANGUAGES) if lang != source]
    for lang in targets:
        if lang not in NAMES:
            raise ConfigError(f"unknown language: {lang}")
    await chat.prepare()

    labels = {node["id"]: label_with_names(node, source)
              for axis in inferred.get("axes", []) for node in axis.get("nodes", [])}
    pages = [page for page in manifest["pages"] if page.get("status") == "tagged" and page.get("raw_path") and page.get("summary_path")]
    keywords = sorted({word for page in pages for words in (page.get("intra_tags") or {}).values() for word in words})
    documents = {Path(page["raw_path"]).stem: split_summary((out_dir / page["summary_path"]).read_text(encoding="utf-8")) for page in pages}

    gate = asyncio.Semaphore(max(1, concurrency))
    report = {"done": 0, "skipped": 0, "failed": []}
    jobs = []

    async def call(system: str, user: str, parse, attempts: int = 2):
        async with gate:
            for attempt in range(attempts):
                try:
                    return parse(await chat.text(model=model, system=system, user=user))
                except ModelOutputError:
                    if attempt == attempts - 1:
                        raise

    for lang in targets:
        folder = out_dir / "translations" / lang
        (folder / "docs").mkdir(parents=True, exist_ok=True)

        def terms_jobs(name: str, wanted: dict[str, str], what: str, lang=lang, folder=folder):
            """``wanted`` maps a stable key to its source text; the file maps it to its translation."""
            path = folder / name
            known = _load(path)
            state = {"data": {key: known[key] for key in wanted if key in known}}
            todo = [key for key in wanted if key not in state["data"]]
            report["skipped"] += len(wanted) - len(todo)
            if len(state["data"]) != len(known):
                _save(path, state["data"])

            async def batch(keys: list[str]):
                # The model gets short numeric keys: ids and long key words are easy to mistype.
                numbered = {str(i + 1): wanted[key] for i, key in enumerate(keys)}
                try:
                    result = await call(terms_system(source, lang, what), json.dumps(numbered, ensure_ascii=False),
                                        lambda answer: parse_object(answer, list(numbered)))
                except ModelOutputError as exc:
                    report["failed"].append((f"{lang} {name} ({len(keys)} terms)", str(exc)))
                    progress.tick("failed", f"{lang} {name}")
                    return
                for i, key in enumerate(keys):
                    state["data"][key] = result[str(i + 1)]
                _save(path, state["data"])
                report["done"] += len(keys)
                progress.tick("translated", f"{lang} {name} {len(state['data'])}/{len(wanted)}")

            return [batch(todo[start : start + BATCH]) for start in range(0, len(todo), BATCH)]

        jobs += terms_jobs("labels.json", labels, "the labels of the terms of a taxonomy")
        jobs += terms_jobs("keywords.json", {word: word for word in keywords}, "key words noted in documents")

        index_path = folder / "docs.json"
        index = {doc_id: mark for doc_id, mark in _load(index_path).items() if doc_id in documents}
        for stale in (folder / "docs").glob("*.md"):
            if stale.stem not in documents:
                stale.unlink()

        async def document(doc_id: str, title: str, body: str, lang=lang, folder=folder, index=index, index_path=index_path):
            headings = len(re.findall(r"^#{1,6} ", body, re.M))
            insist = (f" The summary has {headings} lines that start with '#'. The answer must have the same {headings} "
                      "heading lines, translated, each starting with the same '#' marks.")
            try:
                try:
                    new_title, new_body = await call(summary_system(source, lang), f"{title}\n\n{body}",
                                                     lambda answer: parse_document(answer, body), attempts=1)
                except ModelOutputError:
                    # Now and then the model drops the headings: say how many there are and ask again.
                    new_title, new_body = await call(summary_system(source, lang) + insist, f"{title}\n\n{body}",
                                                     lambda answer: parse_document(answer, body))
            except ModelOutputError as exc:
                report["failed"].append((f"{lang} {doc_id}", str(exc)))
                progress.tick("failed", f"{lang} {doc_id}")
                return
            (folder / "docs" / f"{doc_id}.md").write_text(f"{new_title}\n\n{new_body}\n", encoding="utf-8")
            index[doc_id] = _fingerprint(title + "\n" + body)
            _save(index_path, index)
            report["done"] += 1
            progress.tick("translated", f"{lang} {doc_id}")

        for doc_id, (title, body) in documents.items():
            if not body:
                continue
            if index.get(doc_id) == _fingerprint(title + "\n" + body) and (folder / "docs" / f"{doc_id}.md").is_file():
                report["skipped"] += 1
            else:
                jobs.append(document(doc_id, title, body))

    progress = Progress("translate", len(jobs))
    await asyncio.gather(*jobs)
    return report


def read(out_dir: Path, source: str) -> dict[str, dict]:
    """What ``translate`` wrote for a run: ``{lang: {"labels", "keywords", "docs": {id: (title, summary)}}}``."""
    found = {}
    root = out_dir / "translations"
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        if folder.name == source or folder.name not in NAMES:
            continue
        docs = {}
        for doc_id in _load(folder / "docs.json"):
            path = folder / "docs" / f"{doc_id}.md"
            if path.is_file():
                title, _, body = path.read_text(encoding="utf-8").partition("\n")
                docs[doc_id] = (title.strip(), body.strip())
        found[folder.name] = {"labels": _load(folder / "labels.json"), "keywords": _load(folder / "keywords.json"), "docs": docs}
    return found


def run(args) -> int:
    from uzh_crawler.llm.claude_cli import ClaudeCliChat

    langs = [lang.strip() for lang in args.langs.split(",") if lang.strip()] if args.langs else None
    report = asyncio.run(translate(Path(args.out), ClaudeCliChat(effort=READ_EFFORT), langs=langs,
                                   model=args.model, concurrency=args.llm_concurrency))
    print(f"translate: {report['done']} translated, {report['skipped']} already done, {len(report['failed'])} failed")
    for what, error in report["failed"][:20]:
        print(f"  failed: {what}: {error}")
    return 2 if report["failed"] else 0
