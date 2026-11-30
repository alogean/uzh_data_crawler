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


def test_load_real_taxonomy_has_four_axes_and_unique_ids():
    taxonomy = load_taxonomy(TAXONOMY)
    assert tuple(taxonomy.axes) == REQUIRED_AXES
    assert len(taxonomy.ids("organisation")) == 30
    assert len(taxonomy.ids("publics")) == 10
    assert len(taxonomy.ids("types_document")) == 17
    assert len(taxonomy.ids("offre_etudes")) == 9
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
