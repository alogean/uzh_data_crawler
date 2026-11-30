"""Semanticer speed benchmark: how long does it take to summarize and tag 13 UZH documents?

The documents are fixed: semanticer_corpus/ holds the Markdown of 13 very
different pages and files (691 to 459,000 characters, German and English).
semanticer_reference/ holds, for each of them, the summary written by a large
model (Claude Fable) and the checklist of facts a good summary must contain.
semanticer_reference/tags.json holds, for each axis, the tags a document needs
and the ones it may have. A tag outside both is wrong (subjects: not judged).

    .venv/bin/python benchmarks/semanticer_speed.py                      # 3 runs, median
    .venv/bin/python benchmarks/semanticer_speed.py --label "my idea"    # and record it
    .venv/bin/python benchmarks/semanticer_speed.py -- --llm-concurrency 8
    .venv/bin/python benchmarks/semanticer_speed.py --score-reference    # check the checklist itself

The time is the wall-clock time of the real `semanticer` command with
`--tags-only` (the taxonomy has its own benchmark, semanticer_taxonomy.py). The
calls go to Claude on your subscription: the network and the hour count.

A run only counts when it passes the quality guard: every document summarized,
in French, with enough of the checklist facts, no more invented numbers than
the limit, and tags that are right often enough. A change cannot get faster by saying less or by making things up.
The summaries of the last run are kept in .cache/semanticer-last/ to be read.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CORPUS = HERE / "semanticer_corpus"
REFERENCE = HERE / "semanticer_reference"
RESULTS = HERE / "results.jsonl"
LAST = HERE / ".cache" / "semanticer-last"
DEFAULT_COMMAND = [sys.executable, "-m", "uzh_crawler"]

# The quality guard. See docs/semanticer-performance.md for how they were chosen.
MIN_COVERAGE = 0.70  # mean weighted share of the checklist facts found
MIN_DOC_COVERAGE = 0.30  # the same for the worst document
MIN_TAG_RECALL = 0.75  # share of the needed tags found
MIN_TAG_PRECISION = 0.75  # share of the tags that are needed or allowed
MAX_UNSUPPORTED = 4  # numbers written in the summaries and absent from the documents

_FRENCH = {"le", "la", "les", "des", "est", "une", "pour", "et", "dans", "sur", "du", "aux", "avec", "par"}
_NUMBER = re.compile(r"\d+")


def fold(text: str) -> str:
    """Lower case without accents, the form the checklist patterns are written for."""
    decomposed = unicodedata.normalize("NFKD", text.lower().replace("ß", "ss"))
    return "".join(char for char in decomposed if not unicodedata.combining(char))


TAGS = json.loads((REFERENCE / "tags.json").read_text(encoding="utf-8"))


def documents() -> list[dict]:
    return json.loads((CORPUS / "index.json").read_text(encoding="utf-8"))


def reference(name: str) -> dict:
    return json.loads((REFERENCE / f"{name}.json").read_text(encoding="utf-8"))


def coverage(name: str, title: str, summary: str) -> tuple[float, list[str]]:
    """Weighted share of the facts found, and the labels of the missing ones."""
    text = fold(f"{title}\n{summary}")
    found = total = 0
    missing = []
    for fact in reference(name)["facts"]:
        total += fact["weight"]
        if all(any(re.search(pattern, text) for pattern in group) for group in fact["all_of"]):
            found += fact["weight"]
        else:
            missing.append(fact["label"])
    return found / total, missing


def judge_tags(name: str, tags: dict) -> tuple[int, int, int, int, list[str]]:
    """Needed tags found, needed tags, right tags, judged tags, and what is wrong."""
    found = needed = right = judged = 0
    problems = []
    for axis, gold in TAGS[name].items():
        labels = [fold(label) for label in (tags or {}).get(axis, [])]
        for pattern in gold["need"]:
            needed += 1
            if any(re.search(pattern, label) for label in labels):
                found += 1
            else:
                problems.append(f"missing {axis}: {pattern}")
        if "allow" in gold:
            for label in labels:
                judged += 1
                if any(re.search(pattern, label) for pattern in (*gold["need"], *gold["allow"])):
                    right += 1
                else:
                    problems.append(f"wrong {axis}: {label}")
    return found, needed, right, judged, problems


def unsupported_numbers(source: str, summary: str) -> list[str]:
    """Numbers of two digits or more that the document does not contain."""
    known = {number.lstrip("0") for number in _NUMBER.findall(source)}
    squeezed = re.sub(r"(?<=\d)['’.,  ](?=\d)", "", source)
    found = []
    for number in _NUMBER.findall(re.sub(r"(?<=\d)['’  ](?=\d)", "", summary)):
        short = number.lstrip("0")
        if len(number) >= 2 and short not in known and number not in squeezed:
            if len(number) == 4 and number[2:] in known:  # 2026 written for a "26"
                continue
            found.append(number)
    return found


def is_french(text: str) -> bool:
    words = re.findall(r"[a-zàâéèêëîïôùûç]+", text.lower())
    return bool(words) and sum(word in _FRENCH for word in words) / len(words) > 0.08


def write_run(out: Path, docs: list[dict]) -> None:
    """A run directory as `scrape` leaves it, built from the stored documents."""
    sys.path.insert(0, str(ROOT / "src"))
    from uzh_crawler.store.crawl_json import CrawlManifest, Page, now_iso, save_manifest
    from uzh_crawler.text import content_hash, normalize_markdown

    (out / "raw").mkdir(parents=True)
    (out / "files").mkdir()
    pages = []
    for doc in docs:
        markdown = doc.get("markdown") or (CORPUS / f"{doc['name']}.md").read_text(encoding="utf-8")
        (out / "raw" / f"{doc['name']}.md").write_text(markdown, encoding="utf-8")
        # The page title names the unit of the site: the semanticer reads it there.
        file_path = f"files/{doc['name']}.html" if doc.get("site") else None
        if file_path:
            (out / file_path).write_text(f"<title>Page | {doc['site']} | UZH</title>", encoding="utf-8")
        pages.append(
            Page(
                url=doc["url"], normalized_url=doc["url"], discovered_from=None, depth=0, status="fetched",
                raw_path=f"raw/{doc['name']}.md", file_path=file_path,
                content_hash=content_hash(normalize_markdown(markdown)),
            )
        )
    manifest = CrawlManifest(run_id="bench", seed_url=docs[0]["url"], started_at=now_iso(), config={}, pages=pages)
    save_manifest(out / "crawl.json", manifest)


def semanticer(command: list[str], out: Path, extra: list[str]) -> tuple[float, str]:
    started = time.perf_counter()
    done = subprocess.run(
        [*command, "semanticer", "--tags-only", "--out", str(out), *extra], cwd=ROOT, capture_output=True, text=True
    )
    return time.perf_counter() - started, done.stderr


def check(out: Path, docs: list[dict]) -> dict:
    """Quality of one finished run."""
    manifest = json.loads((out / "crawl.json").read_text(encoding="utf-8"))
    pages = {page["url"]: page for page in manifest["pages"]}
    scores: dict[str, float] = {}
    problems: list[str] = []
    invented: dict[str, list[str]] = {}
    words = 0
    tag_counts = [0, 0, 0, 0]
    shutil.rmtree(LAST, ignore_errors=True)
    LAST.mkdir(parents=True)
    for doc in docs:
        name = doc["name"]
        page = pages[doc["url"]]
        if page.get("status") != "tagged":
            problems.append(f"not tagged: {name} ({page.get('status')}: {page.get('error')})")
            scores[name] = 0.0
            continue
        document = (out / page["summary_path"]).read_text(encoding="utf-8")
        (LAST / f"{name}.md").write_text(document, encoding="utf-8")
        body = document.split("\n---\n", 1)[1]
        *counts, wrong = judge_tags(name, page["intra_tags"])
        tag_counts = [a + b for a, b in zip(tag_counts, counts)]
        (LAST / f"{name}.tags.txt").write_text(
            json.dumps(page["intra_tags"], ensure_ascii=False, indent=1) + "\n" + "\n".join(wrong), encoding="utf-8"
        )
        words += len(body.split())
        scores[name], missing = coverage(name, page["title"], body)
        (LAST / f"{name}.missing.txt").write_text("\n".join(missing), encoding="utf-8")
        source = (out / page["raw_path"]).read_text(encoding="utf-8") + " " + doc["url"]
        numbers = unsupported_numbers(source, f"{page['title']}\n{body}")
        if numbers:
            invented[name] = numbers
        if not is_french(body):
            problems.append(f"not French: {name}")
    mean = statistics.mean(scores.values())
    worst = min(scores, key=scores.get)
    count = sum(len(numbers) for numbers in invented.values())
    recall = tag_counts[0] / max(tag_counts[1], 1)
    precision = tag_counts[2] / max(tag_counts[3], 1)
    if len(scores) == len(documents()):
        if recall < MIN_TAG_RECALL:
            problems.append(f"tag recall {recall:.3f} < {MIN_TAG_RECALL}")
        if precision < MIN_TAG_PRECISION:
            problems.append(f"tag precision {precision:.3f} < {MIN_TAG_PRECISION}")
        if mean < MIN_COVERAGE:
            problems.append(f"coverage {mean:.3f} < {MIN_COVERAGE}")
        if scores[worst] < MIN_DOC_COVERAGE:
            problems.append(f"coverage of {worst} {scores[worst]:.3f} < {MIN_DOC_COVERAGE}")
        if count > MAX_UNSUPPORTED:
            problems.append(f"{count} unsupported numbers: {invented}")
    return {
        "coverage": round(mean, 3), "worst": round(scores[worst], 3), "worst_doc": worst,
        "unsupported": count, "words": words, "problems": problems,
        "tag_recall": round(recall, 3), "tag_precision": round(precision, 3), "tags": tag_counts[3],
        "scores": {name: round(score, 2) for name, score in scores.items()},
    }


def score_reference() -> int:
    total = []
    for doc in documents():
        ref = reference(doc["name"])
        score, missing = coverage(doc["name"], ref["title"], ref["resume_markdown"])
        source = (CORPUS / f"{doc['name']}.md").read_text(encoding="utf-8") + " " + doc["url"]
        numbers = unsupported_numbers(source, f"{ref['title']}\n{ref['resume_markdown']}")
        total.append(score)
        print(f"{doc['name']:18} facts={len(ref['facts']):2} coverage={score:.2f} "
              f"words={len(ref['resume_markdown'].split()):4} unsupported={numbers} missing={missing}")
    print(f"mean {statistics.mean(total):.3f}")
    return 0


def main() -> int:
    argv = sys.argv[1:]
    extra: list[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, extra = argv[:split], argv[split + 1 :]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--label", help="record the result in results.jsonl under this name")
    parser.add_argument("--command", help="run this instead of python -m uzh_crawler")
    parser.add_argument("--docs", help="comma-separated names: only these documents (no coverage floor)")
    parser.add_argument("--score-reference", action="store_true")
    args = parser.parse_args(argv)
    if args.score_reference:
        return score_reference()

    command = shlex.split(args.command) if args.command else DEFAULT_COMMAND
    docs = documents()
    if args.docs:
        docs = [doc for doc in docs if doc["name"] in args.docs.split(",")]
    times: list[float] = []
    checks: list[dict] = []
    for index in range(args.runs):
        with tempfile.TemporaryDirectory(prefix="summarize-bench-") as temporary:
            directory = Path(temporary)
            out = directory / "run"
            write_run(out, docs)
            seconds, stderr = semanticer(command, out, extra)
            result = check(out, docs)
        times.append(seconds)
        checks.append(result)
        verdict = "WRONG" if result["problems"] else "ok"
        print(f"  run {index + 1}: {seconds:.1f}s  coverage={result['coverage']} worst={result['worst']} "
              f"({result['worst_doc']}) unsupported={result['unsupported']} words={result['words']} "
              f"tags: recall={result['tag_recall']} precision={result['tag_precision']}  {verdict}",
              file=sys.stderr)
        for problem in result["problems"][:8]:
            print(f"    {problem}", file=sys.stderr)
        if result["problems"] and any("not tagged" in p for p in result["problems"]):
            print(stderr[-600:], file=sys.stderr)

    record = {
        "label": args.label, "task": "semanticer", "median": round(statistics.median(times), 1),
        "min": round(min(times), 1), "max": round(max(times), 1), "runs": args.runs,
        "wrong": sum(bool(c["problems"]) for c in checks), "docs": len(docs),
        "coverage": round(statistics.mean(c["coverage"] for c in checks), 3),
        "worst": min(c["worst"] for c in checks),
        "unsupported": max(c["unsupported"] for c in checks),
        "words": round(statistics.mean(c["words"] for c in checks)),
        "tag_recall": round(statistics.mean(c["tag_recall"] for c in checks), 3),
        "tag_precision": round(statistics.mean(c["tag_precision"] for c in checks), 3),
        "extra": " ".join(extra), "command": args.command, "scores": checks[-1]["scores"],
    }
    print(json.dumps({k: v for k, v in record.items() if k != "scores"}, ensure_ascii=False))
    if args.label:
        with RESULTS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return 1 if record["wrong"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
