"""What is known of a university site before reading it: concepts, their place and their names.

The file is ``scaffold.yaml``; its header says how to read it. A concept is only a
possibility: it becomes a node of ``infered_taxonomy.json`` when a document
brings one of its names.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from uzh_crawler.semanticer.tags import AXES, key

PATH = Path(__file__).with_name("scaffold.yaml")
LANGS = ("fr", "de", "en")
# In these axes the names after the three languages are narrower terms.
NARROWER_AXES = ("types_document", "themes")


@dataclass(eq=False)
class Concept:
    axis: str
    labels: dict[str, str]
    parent: Concept | None
    holder: bool = False  # it only holds others
    names: list[str] = field(default_factory=list)
    narrower: list[list[str]] = field(default_factory=list)  # each with its own other names

    @property
    def depth(self) -> int:
        return 0 if self.parent is None else self.parent.depth + 1


@dataclass
class Scaffold:
    concepts: list[Concept]
    # (axis, key of a name) -> the concept, and the narrower term when it is one
    index: dict[tuple[str, str], tuple[Concept, list[str] | None]]

    def axis(self, axis: str) -> list[Concept]:
        return [concept for concept in self.concepts if concept.axis == axis]


@lru_cache(maxsize=1)
def scaffold() -> Scaffold:
    data = yaml.safe_load(PATH.read_text(encoding="utf-8"))
    concepts: list[Concept] = []

    def read(axis: str, entries: dict, parent: Concept | None) -> None:
        for text, below in entries.items():
            concept = _concept(axis, text, parent)
            concepts.append(concept)
            if below:
                read(axis, below, concept)

    for axis in AXES:
        read(axis, data[axis], None)
    index: dict[tuple[str, str], tuple[Concept, list[str] | None]] = {}
    for concept in concepts:  # what names a concept wins over what is narrower than another
        for name in concept.names:
            index.setdefault((concept.axis, key(name)), (concept, None))
    for concept in concepts:
        for group in concept.narrower:
            for name in group:
                index.setdefault((concept.axis, key(name)), (concept, group))
    return Scaffold(concepts, index)


def _concept(axis: str, text: str, parent: Concept | None) -> Concept:
    parts = [part.strip() for part in text.lstrip("* ").split("|")]
    labels = dict(zip(LANGS, parts, strict=False))
    concept = Concept(axis, labels, parent, holder=text.startswith("*"), names=list(dict.fromkeys(parts[:3])))
    for item in parts[3].split(";") if len(parts) > 3 else []:
        item = item.strip()
        own = axis not in NARROWER_AXES or item.startswith("=")
        group = [name.strip() for name in item.lstrip("= ").split(" = ") if name.strip()]
        if own:
            concept.names += group
        elif group:
            concept.narrower.append(group)
    return concept
