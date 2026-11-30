"""FAQ exploration: a yes or no for every scraped page of a run.

It reads crawl.json and raw/ and writes its own files. Page statuses and the
other stages are left as they are, so it can run before or after them.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx

from uzh_crawler.config import ConfigError
from uzh_crawler.faq.prompt import KINDS, MAX_CHARS, SCHEMA, SYSTEM, user_prompt
from uzh_crawler.faq.signals import FAQ_WORDS, MIN_QUESTIONS, read_signals
from uzh_crawler.llm.ollama import ModelOutputError, OllamaChat
from uzh_crawler.progress import Progress
from uzh_crawler.store.crawl_json import STORED_STATUSES, CrawlManifest, Page, load_manifest, now_iso
from uzh_crawler.store.paths import safe_join
from uzh_crawler.text import content_hash, normalize_markdown

REPORT = "faq.json"
LIST = "faq_urls.txt"
TABLE = "faq.md"
MARKS = re.compile(rf"\?|{FAQ_WORDS.pattern}", FAQ_WORDS.flags)
# Changes whenever the criterion does, so that older answers are asked again.
CRITERION = hashlib.sha256(
    json.dumps([SYSTEM, FAQ_WORDS.pattern, MIN_QUESTIONS, MAX_CHARS]).encode()
).hexdigest()[:16]
RULE_REASON = f"no FAQ word and fewer than {MIN_QUESTIONS} questions"


@dataclass
class Entry:
    url: str
    title: str | None
    raw_path: str
    content_hash: str
    contains_faq: bool | None = None
    decided_by: str | None = None  # "rule" or "model"
    model: str | None = None
    criterion: str | None = None
    reason: str | None = None
    questions: list[str] = field(default_factory=list)
    error: str | None = None


class OllamaFaqClassifier:
    def __init__(self, chat: OllamaChat, *, model: str):
        self.chat = chat
        self.model = model

    async def prepare(self) -> None:
        await self.chat.prepare()

    async def contains_faq(self, *, url: str, title: str | None, markdown: str) -> tuple[bool, str]:
        data = await self.chat.json_object(
            model=self.model,
            system=SYSTEM,
            user=user_prompt(url, title, markdown, MARKS),
            schema=SCHEMA,
        )
        return parse_answer(data)


def parse_answer(data: dict) -> tuple[bool, str]:
    kind = data.get("kind")
    if kind not in KINDS:
        raise ModelOutputError(f"kind is not one of the expected values: {data!r}"[:300])
    reason = " ".join(str(data.get("reason") or "").split())[:300]
    return kind == "faq", f"{kind}: {reason}"


async def explore(
    out_dir: Path,
    *,
    model: str,
    urls: tuple[str, ...] = (),
    ollama_url: str = "http://localhost:11434",
    concurrency: int = 4,
    num_ctx: int = 8192,
    temperature: float = 0.0,
    classifier=None,
) -> dict:
    """Judge the pages of a run and write the three report files. Returns the report."""
    manifest = _open(out_dir)
    readable = [page for page in manifest.pages if _readable(page)]
    by_url = {page.normalized_url: page for page in readable}
    for url in urls:
        if url not in by_url:
            raise ConfigError(f"URL has no scraped text in this run: {url}")
    previous = _previous(out_dir, by_url)
    entries: dict[str, Entry] = {}
    groups: dict[str, list[tuple[Entry, str]]] = {}
    for page in readable:
        entry, markdown = _read(out_dir, page)
        old = previous.get(page.normalized_url)
        forced = page.normalized_url in urls
        if urls and not forced:
            # A command on chosen URLs leaves the others as they were.
            if old is not None:
                entries[page.normalized_url] = old
            continue
        entries[page.normalized_url] = entry
        if entry.error:
            continue
        signals = read_signals(entry.url, entry.title, markdown)
        entry.questions = list(signals.questions)
        if not signals.possible:
            entry.contains_faq, entry.decided_by, entry.reason = False, "rule", RULE_REASON
        elif not forced and _current(old, entry, model):
            entry.contains_faq, entry.decided_by = old.contains_faq, old.decided_by
            entry.model, entry.criterion, entry.reason = old.model, old.criterion, old.reason
        else:
            groups.setdefault(entry.content_hash, []).append((entry, markdown))

    def save() -> dict:
        return _write(out_dir, manifest, model, list(entries.values()))

    progress = Progress("faq", len(groups) or None)
    progress.note(f"{len(entries)} page(s) lues · {len(groups)} texte(s) à soumettre à {model}")
    if groups:
        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=10.0), trust_env=False) as client:
            if classifier is None:
                chat = OllamaChat(client, ollama_url=ollama_url, temperature=temperature, num_ctx=num_ctx)
                classifier = OllamaFaqClassifier(chat, model=model)
                await classifier.prepare()
            semaphore = asyncio.Semaphore(concurrency)

            async def one(group: list[tuple[Entry, str]]) -> None:
                async with semaphore:
                    await _judge(classifier, model, group)
                    save()
                    first = group[0][0]
                    status = "erreur" if first.error else "FAQ" if first.contains_faq else "pas de FAQ"
                    progress.tick(status, first.url)

            await asyncio.gather(*(one(group) for group in groups.values()))
    report = save()
    stats = report["stats"]
    progress.note(
        f"{stats['faq']} page(s) avec FAQ sur {stats['pages']} · {stats['errors']} erreur(s) · {out_dir / TABLE}"
    )
    return report


def _open(out_dir: Path) -> CrawlManifest:
    path = out_dir / "crawl.json"
    if not path.is_file():
        raise ConfigError(f"crawl.json not found in {out_dir}")
    try:
        return load_manifest(path)
    except ValueError as exc:
        raise ConfigError(str(exc)) from exc


def _readable(page: Page) -> bool:
    return bool(page.raw_path) and page.status in STORED_STATUSES - {"empty"}


def _read(out_dir: Path, page: Page) -> tuple[Entry, str]:
    entry = Entry(page.normalized_url, page.title, page.raw_path, page.content_hash or "")
    try:
        markdown = normalize_markdown(safe_join(out_dir, page.raw_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        entry.error = str(exc)[:500]
        return entry, ""
    entry.content_hash = content_hash(markdown)
    return entry, markdown


def _current(old: Entry | None, entry: Entry, model: str) -> bool:
    return (
        old is not None
        and old.contains_faq is not None
        and old.decided_by == "model"
        and (old.content_hash, old.model, old.criterion) == (entry.content_hash, model, CRITERION)
    )


async def _judge(classifier, model: str, group: list[tuple[Entry, str]]) -> None:
    """One call for pages that share one text: the same document at several addresses."""
    first, markdown = group[0]
    answer: tuple[bool, str] | None = None
    error: Exception | None = None
    for _attempt in range(2):
        try:
            answer = await classifier.contains_faq(url=first.url, title=first.title, markdown=markdown)
            break
        except (ModelOutputError, httpx.HTTPError, json.JSONDecodeError) as exc:
            error = exc
    for entry, _ in group:
        entry.decided_by, entry.model, entry.criterion = "model", model, CRITERION
        if answer is None:
            entry.error = f"{type(error).__name__}: {error}"[:500]
        else:
            entry.contains_faq, entry.reason = answer


def _previous(out_dir: Path, known: dict[str, Page]) -> dict[str, Entry]:
    path = out_dir / REPORT
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        entries = [Entry(**item) for item in data["pages"]]
    except (ValueError, KeyError, TypeError) as exc:
        raise ConfigError(f"{path} cannot be read, delete it to start again: {exc}") from exc
    return {entry.url: entry for entry in entries if entry.url in known}


def _write(out_dir: Path, manifest: CrawlManifest, model: str, entries: list[Entry]) -> dict:
    entries = sorted(entries, key=lambda entry: entry.url)
    found = [entry for entry in entries if entry.contains_faq]
    report = {
        "kind": "faq_report",
        "run_id": manifest.run_id,
        "model": model,
        "updated_at": now_iso(),
        "stats": {
            "pages": len(entries),
            "faq": len(found),
            "not_faq": sum(entry.contains_faq is False for entry in entries),
            "errors": sum(entry.error is not None for entry in entries),
            "waiting": sum(entry.contains_faq is None and entry.error is None for entry in entries),
            "decided_by_rule": sum(entry.decided_by == "rule" for entry in entries),
            "decided_by_model": sum(entry.decided_by == "model" for entry in entries),
        },
        "pages": [asdict(entry) for entry in entries],
    }
    _replace(out_dir / REPORT, json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    _replace(out_dir / LIST, "".join(f"{entry.url}\n" for entry in found))
    _replace(out_dir / TABLE, _table(manifest.run_id, report["stats"], found))
    return report


def _table(run_id: str, stats: dict, found: list[Entry]) -> str:
    lines = [f"# FAQ pages of {run_id}", "", f"{stats['faq']} of {stats['pages']} pages contain an FAQ.", ""]
    for entry in found:
        lines += [f"## {_one_line(entry.title) or entry.url}", "", f"<{entry.url}>", ""]
        if entry.reason:
            lines += [entry.reason, ""]
        if entry.questions:
            lines += [f"{len(entry.questions)} questions:", ""]
            lines += [f"- {question}" for question in entry.questions] + [""]
    return "\n".join(lines).rstrip() + "\n"


def _one_line(text: str | None) -> str:
    return " ".join((text or "").lstrip("# ").split())


def _replace(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\n")
    temporary.replace(path)
