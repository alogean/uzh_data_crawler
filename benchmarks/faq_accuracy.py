"""FAQ accuracy benchmark: does `faq` give the right yes or no?

faq_pages.json holds the addresses of real UZH pages and the answer a person
gives for each. Their text is not in the repository: the first run scrapes them
into .cache/faq-pages/. The benchmark sends every page through the rule and the
model, as the `faq` command does, and lists the wrong answers.

    .venv/bin/python benchmarks/faq_accuracy.py                    # 1 pass
    .venv/bin/python benchmarks/faq_accuracy.py --runs 3           # answers that change from one pass to the next
    .venv/bin/python benchmarks/faq_accuracy.py --model gemma4:e2b

It needs Ollama, and the network the first time. The answers it knows were used to write the prompt, so a good
score is necessary and not sufficient: judge a change on a new domain as well.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from uzh_crawler.config import FAQ_CONCURRENCY, FAQ_MODEL  # noqa: E402
from uzh_crawler.faq.explorer import OllamaFaqClassifier  # noqa: E402
from uzh_crawler.faq.signals import read_signals  # noqa: E402
from uzh_crawler.llm.ollama import ModelOutputError, OllamaChat  # noqa: E402
from uzh_crawler.store.crawl_json import load_manifest  # noqa: E402
from uzh_crawler.text import normalize_markdown  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGES = HERE / "faq_pages.json"
RUN = HERE / ".cache" / "faq-pages"


def documents() -> list[dict]:
    """The labelled pages with their text. One that is gone from the web is left out, and said so."""
    labelled = json.loads(PAGES.read_text(encoding="utf-8"))
    known = {}
    if (RUN / "crawl.json").is_file():
        known = {page.normalized_url: page for page in load_manifest(RUN / "crawl.json").pages}
    missing = [item["url"] for item in labelled if item["url"] not in known]
    if missing:
        command = [sys.executable, "-m", "uzh_crawler", "scrape", *missing, "--out", str(RUN)]
        subprocess.run(command, cwd=ROOT, check=False)
        known = {page.normalized_url: page for page in load_manifest(RUN / "crawl.json").pages}
    found = []
    for item in labelled:
        page = known[item["url"]]
        if page.status != "fetched":
            print(f"left out, {page.status}: {item['url']}", file=sys.stderr)
            continue
        text = normalize_markdown((RUN / page.raw_path).read_text(encoding="utf-8"))
        found.append({**item, "title": page.title, "text": text})
    return found


async def one_pass(model: str, pages: list[dict]) -> list[tuple[bool | None, str]]:
    semaphore = asyncio.Semaphore(FAQ_CONCURRENCY)
    async with httpx.AsyncClient(trust_env=False) as client:
        chat = OllamaChat(client, ollama_url="http://localhost:11434", temperature=0.0, num_ctx=8192)
        classifier = OllamaFaqClassifier(chat, model=model)

        async def judge(document: dict) -> tuple[bool | None, str]:
            text = document["text"]
            if not read_signals(document["url"], document["title"], text).possible:
                return False, "rule"
            async with semaphore:
                for _attempt in range(2):
                    try:
                        return await classifier.contains_faq(
                            url=document["url"], title=document["title"], markdown=text
                        )
                    except (ModelOutputError, httpx.HTTPError, json.JSONDecodeError) as exc:
                        error = exc
            return None, f"error: {error}"

        return await asyncio.gather(*(judge(document) for document in pages))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default=FAQ_MODEL)
    parser.add_argument("--runs", type=int, default=1)
    args = parser.parse_args()
    pages = documents()
    worst = 0
    for number in range(1, args.runs + 1):
        started = time.monotonic()
        answers = asyncio.run(one_pass(args.model, pages))
        wrong = [(d, a, why) for d, (a, why) in zip(pages, answers) if a is not d["faq"]]
        missed = sum(d["faq"] for d, _, _ in wrong)
        worst = max(worst, len(wrong))
        print(
            f"run {number}: {len(pages) - len(wrong)}/{len(pages)} right, {missed} FAQ missed, "
            f"{len(wrong) - missed} wrongly called FAQ, {time.monotonic() - started:.0f} s"
        )
        for document, answer, why in wrong:
            print(f"  {answer!s:5} should be {document['faq']!s:5} {document['url']}\n        {why}")
    return 1 if worst else 0


if __name__ == "__main__":
    raise SystemExit(main())
