"""First half of the semanticer: one model call per document gives its summary and its intra tags."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from uzh_crawler.config import RunConfig
from uzh_crawler.llm.errors import ModelOutputError
from uzh_crawler.progress import Progress
from uzh_crawler.scrape.extract import MIN_USEFUL_CHARS
from uzh_crawler.store.cache_sqlite import StageCache
from uzh_crawler.store.crawl_json import CrawlManifest, Page, save_manifest
from uzh_crawler.store.paths import safe_join, summary_relative
from uzh_crawler.semanticer.prompt import SUMMARY_HEADINGS, system_prompt, user_prompt
from uzh_crawler.semanticer.sites import site_names
from uzh_crawler.semanticer.tags import AXES, grounded, split_answer, with_site
from uzh_crawler.text import content_hash, normalize_markdown

logger = logging.getLogger(__name__)

_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)
_FENCE = re.compile(r"\A```[a-zA-Z]*\s*|\s*```\Z")
_TITLE_PREFIX = re.compile(r"^[#*\s]*(?:(?:titre|title|titel)\s*:)?", re.IGNORECASE)

_HEADING = re.compile(
    r"^##\s+(?:" + "|".join(SUMMARY_HEADINGS.values()) + r")\s*",
    re.IGNORECASE,
)


class PageSemantics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)
    resume_markdown: str = Field(min_length=1)
    intra_tags: dict[str, list[str]]


class ModelReader:
    def __init__(self, chat, *, model: str):
        self.chat = chat
        self.model = model

    async def prepare(self) -> None:
        await self.chat.prepare()

    async def read(self, *, url: str, markdown: str, lang: str, site: str | None = None) -> PageSemantics:
        answer = await self.chat.text(
            model=self.model,
            system=system_prompt(lang),
            user=user_prompt(url, markdown, lang, site),
        )
        return parse_answer(answer)


def parse_answer(answer: str) -> PageSemantics:
    """The model writes plain Markdown: the title on the first line, the summary, the tag lines."""
    text = _THINKING.sub("", answer).strip()
    text, tags = split_answer(_FENCE.sub("", text).strip())
    first, _, rest = text.partition("\n")
    title = _TITLE_PREFIX.sub("", first).strip(" *#")
    try:
        semantics = PageSemantics(title=title[:200], resume_markdown=rest.strip(), intra_tags=tags)
    except ValidationError as exc:
        raise ModelOutputError(f"no title and summary in the answer: {text[:200]!r}") from exc
    if not any(tags.values()):
        raise ModelOutputError(f"no tag line in the answer: {text[-200:]!r}")
    return semantics


def needs_reading(page: Page, cache: StageCache, config: RunConfig, run_dir: Path) -> bool:
    if not page.raw_path or not page.content_hash:
        return False
    if page.status in {"fetched", "semantic_error"}:
        return True
    if page.status != "tagged":
        return False
    return not cache.semantics_reusable(
        source=page.normalized_url,
        content_hash=page.content_hash,
        model=config.semantic_model,
        lang=config.lang,
        run_dir=run_dir,
    )


async def read_pages(
    config: RunConfig,
    manifest: CrawlManifest,
    cache: StageCache,
    reader,
    pages: list[Page],
    progress: Progress | None = None,
) -> None:
    semaphore = asyncio.Semaphore(config.llm_concurrency)
    manifest_path = config.out_dir / "crawl.json"
    sites = site_names(config.out_dir, manifest)
    # Pages of one site with the same text share one call: the first asks, the others wait for its answer.
    first: dict[tuple, asyncio.Lock] = {}
    answers: dict[tuple, PageSemantics] = {}

    async def one(page: Page) -> None:
        site = sites.get(page.normalized_url)
        lock = first.setdefault((page.content_hash or page.normalized_url, site), asyncio.Lock())
        async with lock, semaphore:
            status = await _read_page(config, cache, reader, page, manifest, progress, answers, site)
            save_manifest(manifest_path, manifest)
            logger.debug("%s %s", status, page.normalized_url)
            if progress is not None:
                progress.tick(status, page.normalized_url)

    await asyncio.gather(*(one(page) for page in pages))


async def _read_page(config, cache, reader, page: Page, manifest, progress, answers, site) -> str:
    # The old summary and its tags go first, so a crash cannot leave tags that
    # describe a text another model read.
    page.status = "fetched"
    page.clear_semantics()
    page.error = None
    save_manifest(config.out_dir / "crawl.json", manifest)
    try:
        raw_path = safe_join(config.out_dir, page.raw_path)
        markdown = normalize_markdown(raw_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        page.status = "semantic_error"
        page.error = str(exc)[:500]
        return "erreur"
    page.content_hash = content_hash(markdown)
    if len(markdown) < MIN_USEFUL_CHARS:
        page.status = "empty"
        return "vide"

    if progress is not None:
        progress.note(f"modèle en cours · {page.normalized_url}")
    semantics = answers.get((page.content_hash, site))
    error: Exception | None = None
    for _attempt in range(0 if semantics is not None else 2):
        try:
            semantics = await reader.read(
                url=page.normalized_url, markdown=markdown, lang=config.lang, site=site
            )
            break
        except ModelOutputError as exc:
            error = exc
    if semantics is None:
        page.status = "semantic_error"
        page.error = str(error)[:500]
        return "erreur"
    answers[page.content_hash, site] = semantics

    intra_tags = grounded(semantics.intra_tags, f"{page.normalized_url}\n{markdown}")
    intra_tags = with_site(intra_tags, site)
    title = semantics.title.strip() or page.title or page.normalized_url
    document = render_summary(
        title=title,
        source=page.normalized_url,
        content_hash=page.content_hash,
        model=config.semantic_model,
        lang=config.lang,
        resume=semantics.resume_markdown,
        intra_tags=intra_tags,
    )
    relative = summary_relative(page.normalized_url)
    target = safe_join(config.out_dir, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(document, encoding="utf-8", newline="\n")
    page.summary_path = relative
    page.summary_hash = summary_hash(document)
    page.title = title
    page.intra_tags = intra_tags
    page.status = "tagged"
    cache.put_semantics(
        source=page.normalized_url,
        content_hash=page.content_hash,
        model=config.semantic_model,
        lang=config.lang,
        output_file=relative,
        summary_hash=page.summary_hash,
    )
    return "tags"


def render_summary(
    *,
    title: str,
    source: str,
    content_hash: str,
    model: str,
    lang: str,
    resume: str,
    intra_tags: dict[str, list[str]],
) -> str:
    lines = [
        "---",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"source: {json.dumps(source, ensure_ascii=False)}",
        f"content_hash: {json.dumps(content_hash, ensure_ascii=False)}",
        f"model: {json.dumps(model, ensure_ascii=False)}",
        f"lang: {lang}",
        "intra_tags:",
        *(f"  {axis}: {json.dumps(intra_tags.get(axis, []), ensure_ascii=False)}" for axis in AXES),
        "---",
        "",
        f"## {SUMMARY_HEADINGS[lang]}",
        "",
        summary_body(resume),
        "",
    ]
    return "\n".join(lines)


def summary_body(text: str) -> str:
    """The summary text without its leading "## Summary" heading."""
    return _HEADING.sub("", text.strip()).strip()


def summary_hash(document: str) -> str:
    return content_hash(normalize_markdown(document))


def parse_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        raise ValueError("file is missing frontmatter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError("frontmatter is not closed")
    meta = yaml.safe_load(text[4:end])
    if not isinstance(meta, dict):
        raise ValueError("frontmatter must be a mapping")
    return meta, text[end + 5 :]
