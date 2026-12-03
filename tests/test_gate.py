import copy
import csv
import io
import json
import shutil
from pathlib import Path

import pytest

from uzh_crawler.cli import main
from uzh_crawler.gate import changes
from uzh_crawler.gate.checks import RULES, check_taxonomy
from uzh_crawler.gate.export import FORMATS, export
from uzh_crawler.config import ConfigError
from uzh_crawler.gate.hints import unit_hints
from uzh_crawler.gate.read import find
from uzh_crawler.gate.store import dump_taxonomy, read_history, read_proposals
from uzh_crawler.semanticer.inferred import Inferred, save
from uzh_crawler.store.crawl_json import CrawlManifest, Page
from uzh_crawler.taxonomy import load_taxonomy

ROOT = Path(__file__).resolve().parents[1]
# The taxonomy of the repository changes with each decision; the tests work on its first version.
REPOSITORY = ROOT / "taxonomy.json"
TAXONOMY = ROOT / "tests" / "fixtures" / "taxonomy.json"
TODAY = "2026-11-27"


def _data() -> dict:
    return json.loads(TAXONOMY.read_text(encoding="utf-8"))


def _node(data: dict, node_id: str) -> dict:
    return next(node for axis in data["axes"] for node in axis["nodes"] if node["id"] == node_id)


def _copy(tmp_path: Path) -> Path:
    path = tmp_path / "taxonomy.json"
    shutil.copy(TAXONOMY, path)
    shutil.copy(TAXONOMY.with_name("taxonomy.history.jsonl"), tmp_path / "taxonomy.history.jsonl")
    return path


def _add(node_id: str = "philosophisches_seminar", **node) -> dict:
    base = {
        "id": node_id,
        "parent": "philosophische",
        "labels": {"de": "Philosophisches Seminar", "fr": "Séminaire de philosophie", "en": "Department of Philosophy"},
        "definition": {"de": "Seminar der Fakultät.", "fr": "Séminaire de la faculté.", "en": "Department of the faculty."},
        "sources": ["https://www.philosophie.uzh.ch/"],
    }
    base.update(node)
    return {"change": "add", "axis": "organisation", "node": base, "reason": "12 pages fell back to philosophische"}


def _cli(path: Path, *args: str) -> int:
    return main(["taxonomy", *args, "--taxonomy", str(path)])


def _propose(tmp_path: Path, path: Path, *items: dict) -> int:
    source = tmp_path / "change.json"
    source.write_text(json.dumps(list(items)), encoding="utf-8")
    return _cli(path, "propose", str(source))


# The taxonomy file and its rules ---------------------------------------------

def test_the_repository_format_of_the_taxonomy_survives_a_rewrite():
    raw = REPOSITORY.read_text(encoding="utf-8")
    assert dump_taxonomy(json.loads(raw)) == raw


def test_the_taxonomy_of_the_repository_passes_every_rule():
    assert check_taxonomy(json.loads(REPOSITORY.read_text(encoding="utf-8"))) == []


def _set(path: list, value):
    def mutate(data):
        target = _node(data, path[0]) if path[0] not in data else data
        keys = path[1:] if path[0] not in data else path
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
    return mutate


def _deprecate_all(axis_id):
    def mutate(data):
        data["status_legend"]["deprecated"] = {"de": "x", "fr": "x", "en": "x"}
        for node in next(axis for axis in data["axes"] if axis["id"] == axis_id)["nodes"]:
            node["status"] = "deprecated"
    return mutate


def _deprecate(node_id):
    def mutate(data):
        data["status_legend"]["deprecated"] = {"de": "x", "fr": "x", "en": "x"}
        _node(data, node_id)["status"] = "deprecated"
    return mutate


FAULTS = {
    "axes-required": lambda data: data["axes"].pop(1),
    "version-format": _set(["version"], "1.0"),
    "uri-base": _set(["uri_base"], "urn:uzh:"),
    "fields-known": _set(["mnf", "defintion"], {"en": "typo"}),
    "id-format": _set(["mnf", "id"], "Mnf Faculty"),
    "id-unique": _set(["rwf", "id"], "mnf"),
    "parent-known": _set(["mnf", "parent"], "bachelor"),
    "hierarchy-cycle": _set(["universitaet", "parent"], "fakultaeten"),
    "labels-complete": lambda data: _node(data, "mnf")["labels"].pop("fr"),
    "definition-complete": _set(["mnf", "definition", "en"], " "),
    "label-unique": lambda data: _node(data, "mnf")["labels"].update(fr="Faculté de droit"),
    "labels-disjoint": _set(["mnf", "alt_labels"], {"de": ["Mathematisch-naturwissenschaftliche Fakultät"]}),
    "status-known": _set(["mnf", "status"], "draft"),
    "replacement-valid": _set(["mnf", "replaced_by"], ["rwf"]),
    "deprecated-parent": _deprecate("fakultaeten"),
    "axis-active": _deprecate_all("offre_etudes"),
    "alt-label-clash": _set(["mnf", "alt_labels"], {"fr": ["Faculté de droit"]}),
    "sources-present": lambda data: _node(data, "mnf").update(status="accepted", sources=[])
    or data["status_legend"].update(accepted={"de": "x", "fr": "x", "en": "x"}),
}


def test_every_rule_has_a_fault_that_shows_it():
    assert set(FAULTS) == set(RULES)


@pytest.mark.parametrize("rule", sorted(FAULTS))
def test_each_rule_catches_its_fault(rule):
    data = _data()
    FAULTS[rule](data)
    assert rule in {issue.rule for issue in check_taxonomy(data)}


def test_a_cycle_is_reported_on_its_nodes_only():
    data = _data()
    _node(data, "fakultaeten")["parent"] = "mnf"
    cycle = [issue.node for issue in check_taxonomy(data) if issue.rule == "hierarchy-cycle"]
    assert sorted(cycle) == ["fakultaeten", "mnf"]


# Proposing, accepting, rejecting ---------------------------------------------

def test_propose_writes_only_what_passes_the_checks(tmp_path, capsys):
    path = _copy(tmp_path)
    pending = tmp_path / "taxonomy.proposals.json"
    assert _propose(tmp_path, path, _add(labels={"de": "Nur Deutsch"})) == 2
    assert not pending.exists()
    assert _propose(tmp_path, path, _add(parent="bachelor")) == 2
    assert _propose(tmp_path, path, _add("philosophische")) == 2
    assert _propose(tmp_path, path, _add(sources=[])) == 2
    assert _propose(tmp_path, path, {**_add(), "reason": ""}) == 2
    assert "labels-complete" in capsys.readouterr().err

    # A second proposal may hang under the first.
    child = _add("lehrstuhl_ethik", parent="philosophisches_seminar",
                 labels={"de": "Lehrstuhl Ethik", "fr": "Chaire d'éthique", "en": "Chair of Ethics"})
    assert _propose(tmp_path, path, _add(), child) == 0
    assert [p["node"]["id"] for p in read_proposals(pending)["proposals"]] == [
        "philosophisches_seminar", "lehrstuhl_ethik",
    ]
    assert read_proposals(pending)["proposals"][0]["date"]
    # One pending change per node.
    assert _propose(tmp_path, path, _add()) == 2
    assert _cli(path, "check") == 0


def test_accept_adds_a_node_raises_the_minor_version_and_writes_history(tmp_path, capsys):
    path = _copy(tmp_path)
    other = _add("institut_fuer_informatik", parent="institut",
                 labels={"de": "Institut für Informatik", "fr": "Institut d'informatique", "en": "Department of Informatics"})
    assert _propose(tmp_path, path, _add(), other) == 0
    assert _cli(path, "accept", "inconnu") == 1
    assert _cli(path, "accept", "philosophisches_seminar") == 0
    assert "version: 1.0.0 -> 1.1.0" in capsys.readouterr().out

    taxonomy = load_taxonomy(path)
    node = taxonomy.node("philosophisches_seminar")
    assert (node.parent, node.status) == ("philosophische", "accepted")
    assert len(taxonomy.ids("organisation")) == 31
    data = json.loads(path.read_text(encoding="utf-8"))
    assert (data["version"], data["modified"]) == ("1.1.0", __import__("datetime").date.today().isoformat())
    ids = [node["id"] for node in next(axis for axis in data["axes"] if axis["id"] == "organisation")["nodes"]]
    assert ids.index("philosophisches_seminar") == ids.index("philosophische") + 1
    left = read_proposals(tmp_path / "taxonomy.proposals.json")["proposals"]
    assert [proposal["node"]["id"] for proposal in left] == ["institut_fuer_informatik"]
    last = read_history(tmp_path / "taxonomy.history.jsonl")[-1]
    assert (last["version"], last["change"], last["id"]) == ("1.1.0", "add", "philosophisches_seminar")
    assert check_taxonomy(data) == []


def test_a_child_cannot_be_accepted_without_its_parent(tmp_path):
    path = _copy(tmp_path)
    child = _add("lehrstuhl_ethik", parent="philosophisches_seminar",
                 labels={"de": "Lehrstuhl Ethik", "fr": "Chaire d'éthique", "en": "Chair of Ethics"})
    assert _propose(tmp_path, path, _add(), child) == 0
    assert _cli(path, "accept", "lehrstuhl_ethik") == 2
    assert _cli(path, "accept", "philosophisches_seminar", "lehrstuhl_ethik") == 0


def test_deprecate_retires_a_node_without_deleting_it(tmp_path):
    path = _copy(tmp_path)
    deprecate = {"change": "deprecate", "id": "fachbereich", "replaced_by": ["departement"],
                 "reason": "Same kind of unit as departement"}
    assert _propose(tmp_path, path, deprecate) == 0
    changes.accept(path, ["fachbereich"], TODAY)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["version"] == "2.0.0"
    node = _node(data, "fachbereich")
    assert (node["status"], node["replaced_by"]) == ("deprecated", ["departement"])
    taxonomy = load_taxonomy(path)
    assert "fachbereich" not in taxonomy.ids("organisation")
    # The id is never reused.
    assert _propose(tmp_path, path, _add("fachbereich", parent="types_unites")) == 2
    # When the replacement is retired in turn, the old node follows it.
    again = {"change": "deprecate", "id": "departement", "replaced_by": ["institut"], "reason": "test"}
    assert _propose(tmp_path, path, again) == 0
    changes.accept(path, ["departement"], TODAY)
    assert _node(json.loads(path.read_text(encoding="utf-8")), "fachbereich")["replaced_by"] == ["institut"]


def test_deprecate_needs_the_children_moved_first(tmp_path):
    path = _copy(tmp_path)
    retire = {"change": "deprecate", "id": "portail", "replaced_by": [], "reason": "test"}
    assert _propose(tmp_path, path, retire) == 2
    moves = [
        {"change": "move", "id": child, "parent": None, "reason": "test"}
        for child in ("studienangebot_portal", "vorlesungsverzeichnis")
    ]
    assert _propose(tmp_path, path, *moves, retire) == 0
    _, version, _ = changes.accept(path, ["studienangebot_portal", "vorlesungsverzeichnis", "portail"], TODAY)
    assert version == "2.0.0"


def test_update_changes_one_language_and_keeps_the_others(tmp_path):
    path = _copy(tmp_path)
    update = {"change": "update", "id": "mnf",
              "set": {"labels": {"en": "Faculty of Science"}, "alt_labels": {"de": ["MNF"]}},
              "reason": "Official English name"}
    assert _propose(tmp_path, path, update) == 0
    old, new, entries = changes.accept(path, ["mnf"], TODAY)
    assert (old, new) == ("1.0.0", "1.0.1")
    node = _node(json.loads(path.read_text(encoding="utf-8")), "mnf")
    assert node["labels"]["en"] == "Faculty of Science"
    assert node["labels"]["de"] == "Mathematisch-naturwissenschaftliche Fakultät"
    assert node["alt_labels"] == {"de": ["MNF"]}
    assert entries[0]["before"]["alt_labels"] is None
    assert list(node) == ["id", "parent", "labels", "alt_labels", "definition", "status", "sources"]


def test_update_changes_the_texts_of_an_axis_and_nothing_else(tmp_path, capsys):
    path = _copy(tmp_path)
    before = json.loads(path.read_text(encoding="utf-8"))
    update = {"change": "update", "id": "publics", "set": {"definition": {"en": "Whom a page is for."}}, "reason": "Shorter"}
    for wrong in (
        {**update, "set": {"sources": ["https://www.uzh.ch/"]}},
        {**update, "set": {"definition": {"en": ""}}},
        {"change": "move", "id": "publics", "parent": None, "reason": "test"},
        {"change": "deprecate", "id": "publics", "replaced_by": [], "reason": "test"},
    ):
        assert _propose(tmp_path, path, wrong) == 2
    assert _propose(tmp_path, path, update) == 0
    assert changes.accept(path, ["publics"], TODAY)[:2] == ("1.0.0", "1.0.1")
    after = json.loads(path.read_text(encoding="utf-8"))
    axis = next(axis for axis in after["axes"] if axis["id"] == "publics")
    old = next(axis for axis in before["axes"] if axis["id"] == "publics")
    assert axis["definition"] == {**old["definition"], "en": "Whom a page is for."}
    axis["definition"] = old["definition"]
    assert after["axes"] == before["axes"]

    entry = read_history(tmp_path / "taxonomy.history.jsonl")[-1]
    assert (entry["id"], entry["axis"], entry["after"]["definition"]["en"]) == ("publics", "publics", "Whom a page is for.")
    capsys.readouterr()
    assert _cli(path, "show", "publics", "--json") == 0
    shown = json.loads(capsys.readouterr().out)
    assert (shown["nodes"], shown["history"]) == (10, [f"1.0.1 {TODAY} update: Shorter"])
    assert _cli(path, "history", "organisation") == 0
    assert "no change recorded" in capsys.readouterr().out
    assert "1.0.1 (" + TODAY + ") update: Shorter" in export(after, read_history(tmp_path / "taxonomy.history.jsonl"), "ttl")


@pytest.mark.parametrize("field", ["labels", "definition"])
def test_an_axis_needs_its_texts_in_every_language(field):
    data = _data()
    data["axes"][0][field].pop("fr")
    assert [(issue.node, issue.level) for issue in check_taxonomy(data)] == [("organisation", "error")]


def test_move_refuses_a_cycle(tmp_path):
    path = _copy(tmp_path)
    assert _propose(tmp_path, path, {"change": "move", "id": "fakultaeten", "parent": "mnf", "reason": "x"}) == 2
    assert _propose(tmp_path, path, {"change": "move", "id": "mnf", "parent": "bachelor", "reason": "x"}) == 2
    assert _propose(tmp_path, path, {"change": "move", "id": "dsi", "parent": "services_centraux", "reason": "x"}) == 0
    assert changes.accept(path, ["dsi"], TODAY)[1] == "1.1.0"


def test_reject_keeps_the_reason_and_recalls_it(tmp_path, capsys):
    path = _copy(tmp_path)
    assert _propose(tmp_path, path, _add()) == 0
    assert _cli(path, "reject", "philosophisches_seminar", "--reason", "Not a unit of its own") == 0
    assert read_proposals(tmp_path / "taxonomy.proposals.json")["proposals"] == []
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == "1.0.0"
    last = read_history(tmp_path / "taxonomy.history.jsonl")[-1]
    assert (last["change"], last["reason"]) == ("reject", "Not a unit of its own")
    capsys.readouterr()
    assert _propose(tmp_path, path, _add()) == 0
    assert "was rejected on" in capsys.readouterr().err


def test_history_shows_a_rejected_proposal_that_never_became_a_node(tmp_path, capsys):
    path = _copy(tmp_path)
    assert _propose(tmp_path, path, _add()) == 0
    assert _cli(path, "reject", "philosophisches_seminar", "--reason", "Not a unit of its own") == 0
    capsys.readouterr()
    assert _cli(path, "history", "philosophisches_seminar") == 0
    out = capsys.readouterr().out
    assert "reject" in out and "philosophisches_seminar: Not a unit of its own" in out and len(out.splitlines()) == 1
    assert _cli(path, "history", "philosophisches_seminar", "--json") == 0
    assert [entry["change"] for entry in json.loads(capsys.readouterr().out)] == ["reject"]
    # A node without any change, and an id nobody ever proposed.
    assert _cli(path, "history", "mnf") == 0
    assert "no change recorded" in capsys.readouterr().out
    assert _cli(path, "history", "nothing") == 1


# Reading and exporting -------------------------------------------------------

def test_find_ignores_accents_and_ranks_labels_first():
    data = _data()
    assert find(data, "Universitat Zurich")[0]["id"] == "universitaet"
    assert find(data, "faculte des lettres")[0]["id"] == "philosophische"
    assert find(data, "philosophie")[0]["id"] == "philosophische"
    assert [item["id"] for item in find(data, "mnf")][:1] == ["mnf"]


def test_show_and_tree_answer_from_the_cli(tmp_path, capsys):
    path = _copy(tmp_path)
    assert _cli(path, "show", "mnf", "--json") == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["path"] == ["universitaet", "fakultaeten", "mnf"]
    assert _cli(path, "show", "nothing") == 1
    assert _cli(path, "tree", "--axis", "publics") == 0
    assert "studierende_bachelor" in capsys.readouterr().out


@pytest.mark.parametrize("fmt", FORMATS)
def test_every_export_holds_every_node(fmt):
    data = _data()
    history = read_history(TAXONOMY.with_name("taxonomy.history.jsonl"))
    text = export(data, history, fmt, lang="fr")
    ids = [node["id"] for axis in data["axes"] for node in axis["nodes"]]
    if fmt == "csv":
        assert [row["id"] for row in csv.DictReader(io.StringIO(text))] == ids
    elif fmt == "json":
        assert [node["id"] for axis in json.loads(text)["axes"] for node in axis["nodes"]] == ids
    else:
        assert all(f"`{node_id}`" in text or f"tx:{node_id} " in text for node_id in ids)


def test_the_turtle_export_is_valid_skos():
    rdflib = pytest.importorskip("rdflib")
    data = _data()
    changed = copy.deepcopy(data)
    changed["status_legend"]["deprecated"] = {"de": "x", "fr": "x", "en": "x"}
    _node(changed, "fachbereich").update(status="deprecated", replaced_by=["departement"])
    graph = rdflib.Graph()
    graph.parse(data=export(changed, [], "ttl"), format="turtle")
    skos = rdflib.Namespace("http://www.w3.org/2004/02/skos/core#")
    concepts = set(graph.subjects(rdflib.RDF.type, skos.Concept))
    assert len(concepts) == sum(len(axis["nodes"]) for axis in data["axes"])
    assert len(set(graph.subjects(rdflib.RDF.type, skos.ConceptScheme))) == 4
    retired = rdflib.URIRef(data["uri_base"] + "fachbereich")
    assert (retired, rdflib.OWL.deprecated, rdflib.Literal(True)) in graph
    assert (retired, skos.broader, None) not in graph
    for child, parent in graph.subject_objects(skos.broader):
        assert (parent, skos.narrower, child) in graph


# Hints from a run ------------------------------------------------------------

def test_hints_list_the_units_of_a_run_and_the_nodes_that_name_them(tmp_path: Path):
    inferred = Inferred(lang="fr")
    group = inferred.add("organisation", "Facultés", origin="group")
    law = inferred.add("organisation", "Rechtswissenschaftliche Fakultät", group.id)
    seminar = inferred.add("organisation", "Ethik-Zentrum")
    inferred.add("themes", "Éthique")
    pages = [
        Page(url=url, normalized_url=url, discovered_from=None, depth=0, status="tagged",
             intra_tags={"organisation": units})
        for url, units in (
            ("https://www.ius.uzh.ch/a", [law.label]),
            ("https://www.ius.uzh.ch/b", [law.label, seminar.label]),
            ("https://www.ethik.uzh.ch/c", []),
        )
    ]
    manifest = CrawlManifest(run_id="r", seed_url=pages[0].url, started_at="2026-11-30T10:00:00+01:00",
                             config={}, pages=pages)
    with pytest.raises(ConfigError, match="run semanticer first"):
        unit_hints(tmp_path, _data())
    save(tmp_path / "infered_taxonomy.json", inferred.to_dict(manifest))
    hints = unit_hints(tmp_path, _data())
    assert [(hint["unit"], hint["pages"]) for hint in hints] == [
        ("Rechtswissenschaftliche Fakultät", 2), ("Ethik-Zentrum", 1),
    ]
    assert hints[0]["under"] == ["Facultés"] and hints[0]["hosts"] == {"www.ius.uzh.ch": 2}
    assert hints[0]["matches"] == ["rwf"] and hints[1]["matches"] == []


def test_roles_are_checked_and_no_person_fits_in_them():
    from uzh_crawler.gate.checks import roles_problem

    role = {"labels": {"de": "Dekan", "fr": "Doyen", "en": "Dean"}, "source": "https://www.mnf.uzh.ch/de/fakultaet.html"}
    assert roles_problem([role]) is None and roles_problem(None) is None
    assert roles_problem([{**role, "name": "Prof. X"}]) == "a role has labels and, optionally, source"
    assert roles_problem([{"labels": {"de": "Dekan"}}]) == "a role has a label in de, fr and en"
    assert roles_problem([{**role, "source": "mnf"}]) == "the source of a role is a URL"
    data = _data()
    _node(data, "mnf")["roles"] = [{**role, "name": "Prof. X"}]
    assert "fields-known" in {issue.rule for issue in check_taxonomy(data)}
    _node(data, "mnf")["roles"] = [role]
    assert not [issue for issue in check_taxonomy(data) if issue.node == "mnf"]


def test_the_first_node_of_the_themes_axis_creates_the_axis(tmp_path):
    path = _copy(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["axes"] = [axis for axis in data["axes"] if axis["id"] != "themes"]
    path.write_text(dump_taxonomy(data), encoding="utf-8")
    node = {
        "id": "gezeitenkunde", "parent": None,
        "labels": {"de": "Gezeitenkunde", "fr": "Étude des marées", "en": "Tidal studies"},
        "definition": {"de": "Seiten über Gezeiten.", "fr": "Pages sur les marées.", "en": "Pages about tides."},
        "sources": ["https://www.uzh.ch/"],
    }
    theme = {"change": "add", "axis": "themes", "node": node, "reason": "3 pages of a run carry the theme"}
    # An axis the gate does not know is refused.
    assert _propose(tmp_path, path, {**theme, "axis": "couleurs"}) == 2
    assert _propose(tmp_path, path, theme) == 0
    assert _cli(path, "accept", "gezeitenkunde") == 0
    after = json.loads(path.read_text(encoding="utf-8"))
    axis = after["axes"][-1]
    assert (axis["id"], axis["labels"]["fr"], [n["id"] for n in axis["nodes"]]) == ("themes", "Thèmes", ["gezeitenkunde"])
    assert set(axis["definition"]) == {"de", "fr", "en"}
    assert check_taxonomy(after) == []
