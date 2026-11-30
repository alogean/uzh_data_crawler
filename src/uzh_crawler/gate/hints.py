"""Units that a run names and taxonomy.json does not: the raw material of add proposals.

The semanticer writes ``infered_taxonomy.json``, whose ``organisation`` axis
holds every unit and partner the documents name. ``unit_hints`` lists those
nodes, most frequent first.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from uzh_crawler.config import ConfigError
from uzh_crawler.gate.read import normalize_text
from uzh_crawler.semanticer import inferred as store
from uzh_crawler.taxonomy import DEPRECATED


def unit_hints(out_dir: Path, taxonomy_data: dict | None = None) -> list[dict]:
    """Units of a run, most frequent first.

    With the taxonomy, each unit also lists the nodes whose label or
    alternative label is one of its names (``matches``): a unit with matches
    has a node already.
    """
    path = out_dir / store.FILE
    if not path.is_file():
        raise ConfigError(f"{store.FILE} not found in {out_dir}; run semanticer first")
    data = store.load(path)
    inferred = store.from_dict(data)
    names = _names(taxonomy_data) if taxonomy_data else {}
    pages: dict[str, list[str]] = {}
    for row in data.get("documents", []):
        for node_id in row["nodes"]:
            pages.setdefault(node_id, []).append(row["url"])
    hints = []
    for node in inferred.axis_nodes("organisation"):
        urls = pages.get(node.id, [])
        if node.origin == "group" or not urls:
            continue
        hint = {
            "unit": node.label,
            "other_names": node.alt_labels,
            "under": [inferred.nodes[up].label for up in reversed(inferred.ancestors(node.id))],
            "pages": len(urls),
            "hosts": dict(Counter(url.split("/")[2] for url in urls).most_common()),
            "examples": urls[:5],
        }
        if taxonomy_data:
            found = [names.get(normalize_text(name), []) for name in (node.label, *node.alt_labels)]
            hint["matches"] = list(dict.fromkeys(node_id for ids in found for node_id in ids))
        hints.append(hint)
    return sorted(hints, key=lambda hint: (-hint["pages"], hint["unit"]))


def _names(data: dict) -> dict[str, list[str]]:
    """Every label and alternative label of an active organisation node, in plain form."""
    names: dict[str, list[str]] = {}
    for axis in data.get("axes", []):
        if axis.get("id") != "organisation":
            continue
        for node in axis.get("nodes", []):
            if node.get("status") == DEPRECATED:
                continue
            texts = list((node.get("labels") or {}).values())
            texts += [text for values in (node.get("alt_labels") or {}).values() for text in values]
            for text in texts:
                ids = names.setdefault(normalize_text(text), [])
                if node["id"] not in ids:
                    ids.append(node["id"])
    return names
