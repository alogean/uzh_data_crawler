"""Semanticer taxonomy benchmark: how good is infered_taxonomy.json, and how long does it take?

The input is fixed: semanticer_taxonomy/<site>.json holds the intra tags of 120
pages of a site, as gemma4:e2b wrote them. The default sites, grc and int, are
judged almost only on terms that scaffold.yaml did not know when it was written.
mnf and students were read to write it: they only show that nothing broke.
semanticer_taxonomy/gold.json holds what a reader who knows the University
expects of some of these tags:

- same: labels that must lead to one node;
- different: pairs of labels that must not be names of one node;
- under: a label, and words one of which must be on the way from the top to it.

`own` is the share of the terms used by 3 documents or more that name a node,
rather than being filed under a wider one. The score is the mean of the four.

    .venv/bin/python benchmarks/semanticer_taxonomy.py                   # 1 run
    .venv/bin/python benchmarks/semanticer_taxonomy.py --runs 3 --label "my idea"
    .venv/bin/python benchmarks/semanticer_taxonomy.py --show            # and print the trees

The time is the wall-clock time of the real `semanticer` command on a run whose
pages are all tagged. The trees of the last run stay in .cache/semanticer-taxonomy/.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))

from uzh_crawler.config import SEMANTIC_MODEL  # noqa: E402
from uzh_crawler.semanticer import inferred as store  # noqa: E402
from uzh_crawler.semanticer.edits import tree  # noqa: E402
from uzh_crawler.semanticer.pages import render_summary, summary_hash  # noqa: E402
from uzh_crawler.semanticer.tags import AXES, key, plain  # noqa: E402
from uzh_crawler.store.crawl_json import CrawlManifest, Page, load_manifest, now_iso, save_manifest  # noqa: E402
from uzh_crawler.text import content_hash, normalize_markdown  # noqa: E402

DATA = HERE / "semanticer_taxonomy"
LAST = HERE / ".cache" / "semanticer-taxonomy"
RESULTS = HERE / "results.jsonl"
MAX_CHILDREN = 25


def write_run(out: Path, name: str) -> None:
    """A run directory as the first half of the semanticer leaves it."""
    (out / "raw").mkdir(parents=True)
    (out / "summaries").mkdir()
    pages = []
    for number, row in enumerate(json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))):
        raw, summary = f"raw/{number}.md", f"summaries/{number}.md"
        text = f"Seite {number}. " * 40
        (out / raw).write_text(text, encoding="utf-8")
        hashed = content_hash(normalize_markdown(text))
        document = render_summary(
            title=f"Page {number}", source=row["url"], content_hash=hashed, model=SEMANTIC_MODEL, lang="fr",
            resume="Résumé.", intra_tags=row["intra_tags"],
        )
        (out / summary).write_text(document, encoding="utf-8")
        pages.append(Page(
            url=row["url"], normalized_url=row["url"], discovered_from=None, depth=0, status="tagged", raw_path=raw,
            content_hash=hashed, title=f"Page {number}", summary_path=summary, summary_hash=summary_hash(document),
            intra_tags=row["intra_tags"],
        ))
    save_manifest(out / "crawl.json", CrawlManifest(
        run_id=name, seed_url=pages[0].url, started_at=now_iso(), config={}, pages=pages
    ))
    from uzh_crawler.store.cache_sqlite import StageCache

    with StageCache(out / "cache.sqlite") as cache:
        for page in pages:
            cache.put_semantics(
                source=page.url, content_hash=page.content_hash, model=SEMANTIC_MODEL, lang="fr",
                output_file=page.summary_path, summary_hash=page.summary_hash,
            )


def fold(text: str) -> str:
    return plain(text)


def judge(data: dict, gold: dict, used: list) -> dict:
    taxonomy = store.from_dict(data)

    def place(axis: str, label: str):
        """(node id, True when the label is a name of the node rather than a narrower term)."""
        node_id = taxonomy.index.get((axis, key(label)))
        if node_id is None or node_id not in taxonomy.nodes:
            return None, False
        node = taxonomy.nodes[node_id]
        return node_id, key(label) in {key(text) for text in (node.label, *node.alt_labels)}

    def known(axis: str, label: str) -> bool:
        return (axis, key(label)) in terms

    terms = {(term.axis, term.key) for term in used}
    wrong: list[str] = []
    counts = {"same": [0, 0], "different": [0, 0], "under": [0, 0]}

    def note(kind: str, good: bool, text: str) -> None:
        counts[kind][1] += 1
        counts[kind][0] += good
        if not good:
            wrong.append(f"{kind}: {text}")

    for axis, *labels in gold["same"]:
        labels = [label for label in labels if known(axis, label)]
        for other in labels[1:]:
            one, two = place(axis, labels[0]), place(axis, other)
            note("same", one[0] is not None and one[0] == two[0], f"{labels[0]} / {other}")
    for axis, first, second in gold["different"]:
        if not (known(axis, first) and known(axis, second)):
            continue
        one, two = place(axis, first), place(axis, second)
        together = one[0] is not None and one[0] == two[0] and one[1] and two[1]
        note("different", not together, f"{first} / {second}")
    for axis, expected in gold["under"].items():
        for label, pattern in expected.items():
            if not known(axis, label):
                continue
            node_id, named = place(axis, label)
            path = ""
            if node_id is not None:
                way = [*reversed(taxonomy.ancestors(node_id)), node_id]
                path = " > ".join(taxonomy.nodes[step].label for step in way)
            above = path.rsplit(" > ", 1)[0] if " > " in path else path
            good = bool(path) and bool(re.search(pattern, fold(path if not named else above) + " " + fold(path)))
            note("under", good, f"{label} is in {path or 'nothing'}")

    # A taxonomy that files everything under a few nodes would be right about the rest.
    frequent = [term for term in used if len(term.documents) >= 3]
    own = sum(place(term.axis, term.label)[1] for term in frequent)

    wide = max(
        (len(taxonomy.children(parent, axis)) for axis in AXES
         for parent in [None, *(node.id for node in taxonomy.axis_nodes(axis))]), default=0,
    )
    stats = data["stats"]
    return {
        **{kind: round(good / total, 3) for kind, (good, total) in counts.items() if total},
        "placed": round(stats["terms_placed"] / stats["terms"], 3),
        "own": round(own / len(frequent), 3), "nodes": stats["nodes"], "widest": wide,
        "roots": max(len(taxonomy.children(None, axis)) for axis in AXES),
        "problems": store.check(data), "wrong": wrong,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--sites", default="grc,int")
    parser.add_argument("--label")
    parser.add_argument("--show", action="store_true")
    parser.add_argument("extra", nargs="*", help="options of the semanticer command, after --")
    args = parser.parse_args()
    gold = json.loads((DATA / "gold.json").read_text(encoding="utf-8"))
    LAST.mkdir(parents=True, exist_ok=True)
    records = []
    for index in range(args.runs):
        for name in args.sites.split(","):
            with tempfile.TemporaryDirectory(prefix="semanticer-tax-") as temporary:
                out = Path(temporary) / "run"
                write_run(out, name)
                started = time.perf_counter()
                done = subprocess.run(
                    [sys.executable, "-m", "uzh_crawler", "semanticer", "--out", str(out), *args.extra],
                    cwd=ROOT, capture_output=True, text=True,
                )
                seconds = time.perf_counter() - started
                data = store.load(out / store.FILE)
                used = store.collect_terms(load_manifest(out / "crawl.json"))
            result = judge(data, gold[name], used)
            result["seconds"] = round(seconds, 1)
            result["score"] = round(statistics.mean(result[kind] for kind in ("same", "different", "under", "own")), 3)
            records.append(result)
            (LAST / f"{name}.tree.txt").write_text(tree(data), encoding="utf-8")
            (LAST / f"{name}.wrong.txt").write_text("\n".join(result["wrong"]), encoding="utf-8")
            (LAST / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            shown = {name_: value for name_, value in result.items() if name_ not in ("wrong", "problems")}
            print(f"  {name} run {index + 1}: {shown}", file=sys.stderr)
            for problem in result["problems"][:5]:
                print(f"    {problem}", file=sys.stderr)
            if done.returncode:
                print(done.stderr[-800:], file=sys.stderr)
            if args.show:
                print(tree(data))
                print("\n".join(result["wrong"]))
    record = {
        "label": args.label, "task": "semanticer_taxonomy", "runs": args.runs,
        "seconds": round(sum(r["seconds"] for r in records) / args.runs, 1),
        **{name: round(statistics.mean(r[name] for r in records), 3)
           for name in ("score", "same", "different", "under", "own", "placed")},
        "nodes": round(sum(r["nodes"] for r in records) / args.runs),
        "widest": max(r["widest"] for r in records), "problems": sum(len(r["problems"]) for r in records),
        "extra": " ".join(args.extra),
    }
    print(json.dumps(record, ensure_ascii=False))
    if args.label:
        with RESULTS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return 1 if record["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
