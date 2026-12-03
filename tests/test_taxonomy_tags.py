from pathlib import Path

import pytest

from uzh_crawler.taxonomy import (
    REQUIRED_AXES,
    TaxonomyError,
    load_taxonomy,
    taxonomy_from_dict,
)

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = ROOT / "taxonomy.json"


def test_load_taxonomy_of_the_repository_has_four_axes_and_its_first_nodes():
    taxonomy = load_taxonomy(TAXONOMY)
    assert tuple(taxonomy.axes)[:4] == REQUIRED_AXES
    assert all(len(taxonomy.ids(axis)) == len(taxonomy.id_set(axis)) > 0 for axis in REQUIRED_AXES)
    assert "philosophische" in taxonomy.id_set("organisation")
    assert "actualite" in taxonomy.id_set("types_document")
    assert len(taxonomy.sha256) == 64


def test_duplicate_node_id_is_rejected():
    node = {"id": "universitaet", "parent": None, "labels": {}, "definition": {}, "sources": []}
    raw = {
        "schema_version": 1,
        "kind": "taxonomy",
        "axes": [
            {"id": "organisation", "nodes": [node]},
            {"id": "publics", "nodes": [dict(node, id="universitaet")]},
            {"id": "types_document", "nodes": [{"id": "portail", "parent": None}]},
            {"id": "offre_etudes", "nodes": [{"id": "bachelor", "parent": None}]},
        ],
    }
    with pytest.raises(TaxonomyError, match="duplicate node id"):
        taxonomy_from_dict(raw)
