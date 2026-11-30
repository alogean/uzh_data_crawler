"""The ``infered`` command: read the taxonomy of a run, check it, change it, export the URLs with it.

The model that makes the taxonomy grow sees one axis at a time. A reader who
knows the University sees the whole and can correct it: merge, move, rename,
drop, detach, add. Every change is checked before the file is written, and later growth
keeps it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from uzh_crawler.config import ConfigError
from uzh_crawler.semanticer import export
from uzh_crawler.semanticer import inferred as store
from uzh_crawler.semanticer.tags import AXES
from uzh_crawler.store.crawl_json import load_manifest

_FIELDS = {
    "merge": ({"id", "into"}, set()),
    "move": ({"id", "parent"}, set()),
    "rename": ({"id", "label"}, set()),
    "drop": ({"id"}, set()),
    "detach": ({"id", "name"}, {"parent"}),
    "add": ({"axis", "label"}, {"parent"}),
}


def add_parser(sub, parser_class) -> None:
    command = sub.add_parser("infered", help="Lit, vérifie et corrige infered_taxonomy.json")
    actions = command.add_subparsers(dest="action", required=True, parser_class=parser_class)
    tree = actions.add_parser("tree", help="Affiche l'arbre de chaque axe")
    tree.add_argument("--axis", choices=tuple(AXES))
    tree.add_argument("--min-documents", type=int, default=0, help="Cache les nœuds moins fréquents")
    actions.add_parser("check", help="Vérifie la structure")
    apply = actions.add_parser("apply", help="Applique une liste JSON de corrections lue sur l'entrée standard")
    apply.add_argument("--file", help="Lit les corrections dans ce fichier")
    exporter = actions.add_parser("export", help="Liste toutes les URL du run avec leurs nœuds")
    exporter.add_argument("--format", choices=export.FORMATS, default="csv")
    exporter.add_argument("--output", help="Fichier à écrire (défaut : sortie standard)")
    for action in actions.choices.values():
        action.add_argument("--out", required=True, help="Répertoire du run")
        action.add_argument("--verbose", action="store_true")


def run(args: argparse.Namespace) -> int:
    out = Path(args.out)
    path = out / store.FILE
    if not path.is_file():
        raise ConfigError(f"{store.FILE} not found in {out}")
    data = store.load(path)
    if args.action == "tree":
        print(tree(data, axis=args.axis, minimum=args.min_documents))
        return 0
    if args.action == "check":
        return _report(store.check(data))
    if args.action == "export":
        manifest = load_manifest(out / "crawl.json")
        text = (export.to_csv if args.format == "csv" else export.to_json)(data, manifest)
        if args.output:
            # The mark lets Excel read the accents of a CSV file.
            Path(args.output).write_text(text, encoding="utf-8-sig" if args.format == "csv" else "utf-8", newline="")
        else:
            sys.stdout.write(text)
        return 0
    text = Path(args.file).read_text(encoding="utf-8") if args.file else sys.stdin.read()
    try:
        changes = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"the changes are not valid JSON: {exc}") from exc
    inferred = store.from_dict(data)
    problems = apply(inferred, changes)
    if problems:
        return _report(problems)
    manifest = load_manifest(out / "crawl.json")
    inferred.prune(manifest)
    data = inferred.to_dict(manifest, model=data.get("model"))
    problems = store.check(data)
    if problems:
        return _report(problems)
    store.save(path, data)
    print(f"{len(changes)} change(s) applied, {len(inferred.nodes)} nodes")
    return 0


def _report(problems: list[str]) -> int:
    if not problems:
        print("infered: ok")
        return 0
    for problem in problems:
        print(problem, file=sys.stderr)
    return 2


def apply(inferred: store.Inferred, changes) -> list[str]:
    """Apply every change in order. With problems, the caller keeps the file as it was."""
    if not isinstance(changes, list):
        return ["the changes must be a list"]
    problems: list[str] = []
    for number, change in enumerate(changes, start=1):
        try:
            _apply(inferred, change)
        except (ValueError, KeyError) as exc:
            problems.append(f"change {number}: {exc}")
    return problems


def _apply(inferred: store.Inferred, change) -> None:
    kind = change.get("change") if isinstance(change, dict) else None
    if kind not in _FIELDS:
        raise ValueError(f"change must be one of {', '.join(_FIELDS)}")
    needed, optional = _FIELDS[kind]
    given = set(change) - {"change", "reason"}
    if not needed <= given or given - needed - optional:
        raise ValueError(f"{kind} takes {', '.join(sorted(needed | optional))}")
    for name in ("id", "into"):
        if name in change and change[name] not in inferred.nodes:
            raise ValueError(f"no node {change[name]}")
    if kind == "merge":
        inferred.merge(change["id"], change["into"])
    elif kind == "move":
        inferred.move(change["id"], change["parent"])
    elif kind == "rename":
        inferred.rename(change["id"], change["label"])
    elif kind == "drop":
        inferred.drop(change["id"])
    elif kind == "detach":
        inferred.detach(change["id"], change["name"], change.get("parent"))
    else:
        if change["axis"] not in AXES:
            raise ValueError(f"axis must be one of {', '.join(AXES)}")
        inferred.add(change["axis"], change["label"], change.get("parent"), origin="edit")


def tree(data: dict, *, axis: str | None = None, minimum: int = 0) -> str:
    stats = data["stats"]
    inferred = store.from_dict(data)
    counts = {node["id"]: node for part in data["axes"] for node in part["nodes"]}
    lines = [f"{data['run_id']}: {stats['documents']} documents, {stats['terms']} terms, {stats['nodes']} nodes"]
    for name in AXES:
        if axis not in (None, name):
            continue
        lines += ["", f"{name} ({len(inferred.axis_nodes(name))} nodes)"]
        for depth, node in inferred.walk(name):
            if counts[node.id]["documents_below"] < minimum:
                continue
            other = f"  = {', '.join(node.alt_labels)}" if node.alt_labels else ""
            below = f"  > {', '.join(node.narrower)}" if node.narrower else ""
            lines.append(
                f"{'  ' * (depth + 1)}{node.label} [{node.id}] {counts[node.id]['documents_below']}{other}{below}"
            )
    return "\n".join(lines)
