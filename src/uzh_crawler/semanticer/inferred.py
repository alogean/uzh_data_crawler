"""infered_taxonomy.json: the taxonomy of one run, made of what its documents say.

A node is one concept. Its ``label`` names it, its ``alt_labels`` are the other
words found for it, and its ``narrower`` terms are more precise ones that too few
documents use to be nodes themselves. A term of a document belongs to exactly one
node of its axis, or to the terms set aside.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from uzh_crawler.config import ConfigError
from uzh_crawler.semanticer.tags import AXES, AXIS_LABELS, key, plain
from uzh_crawler.store.crawl_json import CrawlManifest, now_iso

FILE = "infered_taxonomy.json"
KIND = "infered_taxonomy"
MAX_DEPTH = 4


@dataclass
class Node:
    id: str
    axis: str
    label: str
    parent: str | None = None
    alt_labels: list[str] = field(default_factory=list)
    narrower: list[str] = field(default_factory=list)
    # "documents": a term of a document. "scaffold": known before, met in a document.
    # "group": only holds others together. "edit": added by a person or by Taxon.
    origin: str = "documents"

    def named(self, place: str) -> bool:
        """Whether this key is one of the node's names, not a narrower term."""
        return place in {key(label) for label in (self.label, *self.alt_labels)}


@dataclass(eq=False)
class Term:
    """One tag of one axis, over all the documents that carry it."""

    axis: str
    key: str
    forms: Counter = field(default_factory=Counter)
    documents: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return min(self.forms, key=lambda form: (-self.forms[form], len(form), form))


@dataclass
class Inferred:
    lang: str = "fr"
    nodes: dict[str, Node] = field(default_factory=dict)
    index: dict[tuple[str, str], str] = field(default_factory=dict)
    rejected: dict[tuple[str, str], str] = field(default_factory=dict)

    # --- reading -------------------------------------------------------------

    def axis_nodes(self, axis: str) -> list[Node]:
        return [node for node in self.nodes.values() if node.axis == axis]

    def children(self, node_id: str | None, axis: str) -> list[Node]:
        return [node for node in self.nodes.values() if node.axis == axis and node.parent == node_id]

    def ancestors(self, node_id: str) -> list[str]:
        found: list[str] = []
        parent = self.nodes[node_id].parent
        while parent in self.nodes and parent not in found:
            found.append(parent)
            parent = self.nodes[parent].parent
        return found

    def walk(self, axis: str) -> list[tuple[int, Node]]:
        """(depth, node) in tree order."""
        below: dict[str | None, list[Node]] = {}
        for node in self.axis_nodes(axis):
            below.setdefault(node.parent, []).append(node)
        found: list[tuple[int, Node]] = []

        def visit(parent: str | None, depth: int) -> None:
            for node in below.get(parent, []):
                found.append((depth, node))
                visit(node.id, depth + 1)

        visit(None, 0)
        return found

    def knows(self, term: Term) -> bool:
        return (term.axis, term.key) in self.index or (term.axis, term.key) in self.rejected

    def names(self, axis: str, label: str) -> Node | None:
        """The node that this label names, if any."""
        node_id = self.index.get((axis, key(label)))
        node = self.nodes.get(node_id) if node_id else None
        return node if node is not None and node.named(key(label)) else None

    # --- changing ------------------------------------------------------------

    def add(self, axis: str, label: str, parent: str | None = None, origin: str = "documents") -> Node:
        """The node for this label, created when no node of the axis has it."""
        known = self.index.get((axis, key(label)))
        if known is not None:
            return self.nodes[known]
        if parent is not None and (parent not in self.nodes or self.nodes[parent].axis != axis):
            raise ValueError(f"no parent {parent} in axis {axis}")
        node = Node(self._new_id(label, axis), axis, label, parent, origin=origin)
        self.nodes[node.id] = node
        self.index[axis, key(label)] = node.id
        self.rejected.pop((axis, key(label)), None)
        return node

    def file(self, node_id: str, label: str) -> None:
        """A more precise term, kept with the node until enough documents use it."""
        node = self.nodes[node_id]
        place = (node.axis, key(label))
        self.rejected.pop(place, None)
        if self.index.setdefault(place, node_id) == node_id and not node.named(place[1]):
            if place[1] not in {key(text) for text in node.narrower}:
                node.narrower.append(label)

    def promote(self, label: str, axis: str) -> Node:
        """A narrower term becomes a node below the one that kept it."""
        owner = self.nodes[self.index.pop((axis, key(label)))]
        owner.narrower = [text for text in owner.narrower if key(text) != key(label)]
        return self.add(axis, label, owner.id)

    def alias(self, node_id: str, label: str) -> None:
        """Another name of the node."""
        node = self.nodes[node_id]
        place = (node.axis, key(label))
        self.rejected.pop(place, None)
        node.narrower = [text for text in node.narrower if key(text) != place[1]]
        if self.index.setdefault(place, node_id) == node_id and plain(label) not in {
            plain(text) for text in (node.label, *node.alt_labels)
        }:
            node.alt_labels.append(label)

    def reject(self, axis: str, label: str) -> None:
        self.rejected[axis, key(label)] = label

    def merge(self, node_id: str, into: str) -> None:
        """The first node becomes a name of the second, and its children move there."""
        if node_id == into:
            return
        node, target = self.nodes[node_id], self.nodes[into]
        if node.axis != target.axis:
            raise ValueError(f"{node_id} and {into} are not in the same axis")
        if node_id in self.ancestors(into):  # the target takes the place of its ancestor
            target.parent = node.parent
        for child in self.children(node_id, node.axis):
            if child.id != into:
                child.parent = into
        del self.nodes[node_id]
        for place, owner in list(self.index.items()):
            if owner == node_id:
                self.index[place] = into
        for label in (node.label, *node.alt_labels):
            self.alias(into, label)
        for label in node.narrower:
            self.file(into, label)

    def move(self, node_id: str, parent: str | None) -> None:
        node = self.nodes[node_id]
        if parent is not None:
            if parent not in self.nodes or self.nodes[parent].axis != node.axis:
                raise ValueError(f"no parent {parent} in axis {node.axis}")
            if parent == node_id or node_id in self.ancestors(parent):
                raise ValueError(f"{parent} is below {node_id}")
        node.parent = parent

    def rename(self, node_id: str, label: str) -> None:
        node = self.nodes[node_id]
        owner = self.index.get((node.axis, key(label)))
        if owner not in (None, node_id):
            raise ValueError(f"{label!r} already names {owner}; merge them instead")
        old, node.label = node.label, label
        self.index[node.axis, key(label)] = node_id
        if old != label:
            node.alt_labels = [text for text in node.alt_labels if plain(text) != plain(label)]
            if plain(old) != plain(label):
                node.alt_labels.append(old)

    def detach(self, node_id: str, name: str, parent: str | None = None) -> Node:
        """A name of the node that is another thing becomes a node of its own."""
        node = self.nodes[node_id]
        place = (node.axis, key(name))
        if place[1] == key(node.label):
            raise ValueError(f"{name!r} is the label of {node_id}")
        if self.index.get(place) != node_id:
            raise ValueError(f"{name!r} is not a name of {node_id}")
        if parent is not None and (parent not in self.nodes or self.nodes[parent].axis != node.axis):
            raise ValueError(f"no parent {parent} in axis {node.axis}")
        del self.index[place]
        node.alt_labels = [text for text in node.alt_labels if key(text) != place[1]]
        node.narrower = [text for text in node.narrower if key(text) != place[1]]
        return self.add(node.axis, name, parent)

    def drop(self, node_id: str) -> None:
        """Set the node's terms aside. Its children go up one level."""
        node = self.nodes.pop(node_id)
        for child in [other for other in self.nodes.values() if other.parent == node_id]:
            child.parent = node.parent
        for place, owner in list(self.index.items()):
            if owner == node_id:
                del self.index[place]
        for label in (node.label, *node.alt_labels, *node.narrower):
            self.reject(node.axis, label)

    def _new_id(self, label: str, axis: str) -> str:
        base = plain(label).replace(" ", "_")[:60] or "x"
        for candidate in (base, f"{base}_{axis}"):
            if candidate not in self.nodes:
                return candidate
        number = 2
        while f"{base}_{number}" in self.nodes:
            number += 1
        return f"{base}_{number}"

    # --- documents -----------------------------------------------------------

    def documents(self, manifest: CrawlManifest) -> list[dict]:
        """Every tagged document with the nodes its tags lead to."""
        rows = []
        for page in tagged_pages(manifest):
            ids: list[str] = []
            for axis in AXES:
                for label in page.intra_tags.get(axis, []):
                    node_id = self.index.get((axis, key(label)))
                    if node_id is not None and node_id not in ids:
                        ids.append(node_id)
            rows.append({"url": page.normalized_url, "title": page.title, "nodes": ids})
        return rows

    def prune(self, manifest: CrawlManifest) -> None:
        """Remove the nodes and the names that no document supports any more."""
        used: set[str] = set()
        for row in self.documents(manifest):
            for node_id in row["nodes"]:
                used.update((node_id, *self.ancestors(node_id)))
        for node_id in [node_id for node_id in self.nodes if node_id not in used]:
            if self.nodes[node_id].origin != "edit":
                del self.nodes[node_id]
        # A name leaves with the last document that uses it.
        met = {(term.axis, term.key) for term in collect_terms(manifest)}
        for node in self.nodes.values():
            node.alt_labels = [text for text in node.alt_labels if (node.axis, key(text)) in met]
            node.narrower = [text for text in node.narrower if (node.axis, key(text)) in met]
        self.index = {
            place: owner for place, owner in self.index.items()
            if owner in self.nodes and (place in met or place[1] == key(self.nodes[owner].label))
        }

    # --- file ----------------------------------------------------------------

    def to_dict(self, manifest: CrawlManifest, *, model: str | None = None) -> dict:
        rows = self.documents(manifest)
        direct = Counter(node_id for row in rows for node_id in row["nodes"])
        below: Counter = Counter()
        for row in rows:
            below.update({up for node_id in row["nodes"] for up in (node_id, *self.ancestors(node_id))})
        axes = []
        for axis in AXES:
            axes.append({
                "id": axis,
                "labels": AXIS_LABELS[axis],
                "nodes": [
                    {
                        "id": node.id,
                        "parent": node.parent,
                        "labels": {self.lang: node.label},
                        "alt_labels": {self.lang: node.alt_labels},
                        "documents": direct[node.id],
                        "documents_below": below[node.id],
                        "narrower": {self.lang: node.narrower},
                        "origin": node.origin,
                    }
                    for _depth, node in self.walk(axis)
                ],
            })
        terms = collect_terms(manifest)
        return {
            "schema_version": 1,
            "kind": KIND,
            "run_id": manifest.run_id,
            "lang": self.lang,
            "model": model,
            "updated_at": now_iso(),
            "stats": {
                "documents": len(rows),
                "terms": len(terms),
                "terms_placed": sum((term.axis, term.key) in self.index for term in terms),
                "terms_rejected": sum((term.axis, term.key) in self.rejected for term in terms),
                "nodes": len(self.nodes),
            },
            "axes": axes,
            "rejected": {
                axis: sorted(label for (owner, _), label in self.rejected.items() if owner == axis) for axis in AXES
            },
            # A term whose node has another name keeps the way to it.
            "terms": {
                axis: {place: owner for (of, place), owner in sorted(self.index.items()) if of == axis}
                for axis in AXES
            },
            "documents": rows,
        }


def from_dict(data: dict) -> Inferred:
    if not isinstance(data, dict) or data.get("kind") != KIND:
        raise ConfigError(f"kind must be {KIND}")
    if data.get("schema_version") != 1:
        raise ConfigError(f"unsupported {FILE} schema_version")
    lang = data.get("lang") or "fr"
    inferred = Inferred(lang=lang)
    for axis in data.get("axes", []):
        for raw in axis.get("nodes", []):
            inferred.nodes[raw["id"]] = Node(
                raw["id"], axis["id"], raw["labels"][lang], raw.get("parent"),
                list((raw.get("alt_labels") or {}).get(lang, [])), list((raw.get("narrower") or {}).get(lang, [])),
                raw.get("origin") or "documents",
            )
    for axis, places in (data.get("terms") or {}).items():
        for place, owner in places.items():
            inferred.index[axis, place] = owner
    for axis, labels in (data.get("rejected") or {}).items():
        for label in labels:
            inferred.rejected[axis, key(label)] = label
    return inferred


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON") from exc


def save(path: Path, data: dict) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    temporary.replace(path)


def tagged_pages(manifest: CrawlManifest) -> list:
    return [page for page in manifest.pages if page.status == "tagged" and page.intra_tags]


def collect_terms(manifest: CrawlManifest) -> list[Term]:
    """Every term of the run, in the order the documents bring them."""
    terms: dict[tuple[str, str], Term] = {}
    for page in tagged_pages(manifest):
        for axis in AXES:
            for label in page.intra_tags.get(axis, []):
                term = terms.setdefault((axis, key(label)), Term(axis, key(label)))
                term.forms[label] += 1
                if page.normalized_url not in term.documents:
                    term.documents.append(page.normalized_url)
    return list(terms.values())


def check(data: dict) -> list[str]:
    """What is wrong with the taxonomy of a run. An empty list means nothing."""
    inferred = from_dict(data)
    problems: list[str] = []
    for axis in AXES:
        names: dict[str, str] = {}
        for node in inferred.axis_nodes(axis):
            if node.parent is not None and (
                node.parent not in inferred.nodes or inferred.nodes[node.parent].axis != axis
            ):
                problems.append(f"{node.id}: parent {node.parent} is not in axis {axis}")
                continue
            up = inferred.ancestors(node.id)
            if node.id in up:
                problems.append(f"{node.id}: is below itself")
            elif len(up) >= MAX_DEPTH:
                problems.append(f"{node.id}: {len(up) + 1} levels deep, {MAX_DEPTH} at most")
            for label in (node.label, *node.alt_labels):
                other = names.setdefault(key(label), node.id)
                if other != node.id:
                    problems.append(f"{node.id}: {label!r} also names {other}")
        for (of, place), owner in inferred.index.items():
            if of == axis and owner not in inferred.nodes:
                problems.append(f"term {place!r}: no node {owner}")
        reached = {node.id for _depth, node in inferred.walk(axis)}
        problems += [f"{node.id}: cannot be reached from the top" for node in inferred.axis_nodes(axis)
                     if node.id not in reached and node.id not in inferred.ancestors(node.id)]
    for row in data.get("documents", []):
        problems += [f"{row['url']}: no node {node_id}" for node_id in row["nodes"] if node_id not in inferred.nodes]
    return problems
