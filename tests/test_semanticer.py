import asyncio
import json
import stat
from pathlib import Path

import pytest

from uzh_crawler.config import ConfigError
from uzh_crawler.llm.claude_cli import ClaudeCliChat
from uzh_crawler.llm.errors import ModelOutputError
from uzh_crawler.semanticer import edits, grow, inferred
from uzh_crawler.semanticer.inferred import Inferred, collect_terms
from uzh_crawler.semanticer.pages import parse_answer
from uzh_crawler.semanticer.prompt import clean_for_llm, user_prompt
from uzh_crawler.semanticer.scaffold import scaffold
from uzh_crawler.semanticer.sites import site_names, site_of_title
from uzh_crawler.semanticer.tags import AXES, grounded, key, split_answer, with_site
from uzh_crawler.semanticer.twins import groups
from uzh_crawler.store.crawl_json import CrawlManifest, Page

# --- one document ----------------------------------------------------------------


def test_cleaning_keeps_the_words_and_drops_the_noise():
    markdown = (
        "![Logo](/a.jpg)\n[Master in Politik](/de/master.html)\n"
        "| Modul | | |\n| --- | --- | --- |\n"
        "Mehr Informationen zum Studiengang\nMehr Informationen zum Studiengang\n**ECTS**\n"
    )
    text = clean_for_llm(markdown)
    assert "Master in Politik" in text and "Modul" in text and "ECTS" in text
    assert "/a.jpg" not in text and "master.html" not in text and "---" not in text
    assert text.count("Mehr Informationen zum Studiengang") == 1


def test_long_document_is_cut_and_the_language_is_asked_after_it():
    prompt = user_prompt("https://www.uzh.ch/x", "Studium. " * 20_000, "fr")
    assert len(prompt) < 33_000
    assert prompt.endswith("en français, puis les cinq lignes TAG.")


def test_answer_gives_title_summary_and_tags_by_axis():
    answer = parse_answer(
        "```markdown\n# Studium am IPZ\n\n## Public\n- étudiants\n\n"
        "**TAG organisation**: Institut für Politikwissenschaft; Faculty of Business, Economics and Informatics\n"
        "TAG public: Étudiants, Candidats; TAG type: page d'accueil\n"
        "TAG études: Bachelor; Master\nTAG thèmes: Admission; 2026; non spécifié; admissions\n```"
    )
    assert answer.title == "Studium am IPZ"
    assert answer.resume_markdown == "## Public\n- étudiants"
    assert answer.intra_tags == {
        "organisation": ["Institut für Politikwissenschaft", "Faculty of Business, Economics and Informatics"],
        "publics": ["Étudiants", "Candidats"],
        "types_document": ["Page d'accueil"],
        "offre_etudes": ["Bachelor", "Master"],
        "themes": ["Admission"],
    }


@pytest.mark.parametrize("heading", ["## Mots-clés", "## TAG", "**Tags**\n\n---"])
def test_a_heading_above_the_tag_lines_is_not_part_of_the_summary(heading):
    answer = parse_answer(f"# Titre\n\n## Public\n\n- étudiants\n\n{heading}\n\nTAG thèmes: Admission")
    assert answer.resume_markdown == "## Public\n\n- étudiants"


@pytest.mark.parametrize("answer", ["# Un titre seul", "# Titre\n\nUn résumé sans aucun tag."])
def test_an_answer_without_summary_or_tags_is_refused(answer):
    with pytest.raises(ModelOutputError):
        parse_answer(answer)


def test_study_levels_the_text_does_not_name_and_bare_words_are_dropped():
    _text, tags = split_answer(
        "TAG organisation: Faculté; Physik-Institut; Institut für Beispielkunde\nTAG études: Bachelor; Doctorat"
    )
    kept = grounded(tags, "Der Bachelor am Physik-Institut")
    assert kept["organisation"] == ["Physik-Institut"]
    assert kept["offre_etudes"] == ["Bachelor"]


@pytest.mark.parametrize(
    ("title", "site"),
    [
        ("Teaching Center | Department of Finance | UZH", "Department of Finance"),
        ("Law &amp; Finance | Seminar |\n  Department of  Finance | UZH ", "Department of Finance"),
        ("Faculty of Science | UZH", None),  # the title of the page, not of a site
        ("News | | UZH", None),
        ("Bund | Amt | Admin", None),
    ],
)
def test_the_title_of_a_page_names_its_site(title, site):
    assert site_of_title(title) == site


def test_a_document_without_title_has_the_usual_site_of_its_host(tmp_path):
    (tmp_path / "files").mkdir()
    pages = []
    for number, (url, text) in enumerate([
        ("https://www.df.uzh.ch/en/a.html", "<title>A | Department of Finance | UZH</title>"),
        ("https://www.df.uzh.ch/en/b.html", "<title>B | Department of Finance | UZH</title>"),
        ("https://www.df.uzh.ch/de/c.html", "<title>C | Institut für Finanzen | UZH</title>"),
        ("https://df.uzh.ch/dam/d.pdf", None),
        ("https://www.other.uzh.ch/e.pdf", None),
    ]):
        page = Page(url=url, normalized_url=url, discovered_from=None, depth=0, status="fetched")
        if text:
            page.file_path = f"files/{number}.html"
            (tmp_path / page.file_path).write_text(f"<html><head>{text}", encoding="utf-8")
        pages.append(page)
    pages[1].file_path = "files/gone.html"
    manifest = CrawlManifest(run_id="run", seed_url="", started_at="", config={}, pages=pages)
    assert site_names(tmp_path, manifest) == {
        "https://www.df.uzh.ch/en/a.html": "Department of Finance",
        "https://www.df.uzh.ch/en/b.html": "Department of Finance",
        "https://www.df.uzh.ch/de/c.html": "Institut für Finanzen",
        "https://df.uzh.ch/dam/d.pdf": "Department of Finance",
    }


def test_the_model_gets_the_site_and_never_the_host():
    prompt = user_prompt("https://www.df.uzh.ch/dam/Pr%C3%BCfung.pdf", "Text", "fr", "Department of Finance")
    assert prompt.startswith("Site : Department of Finance\nAdresse : /dam/Prüfung.pdf\n")
    assert "df.uzh.ch" not in prompt
    assert user_prompt("https://www.df.uzh.ch/a", "Text", "fr").startswith("Adresse : /a\n")


def test_the_site_is_the_first_unit_of_its_documents():
    tags = {"organisation": ["Teaching Center", "Department of Finance"], "publics": ["Étudiants"]}
    assert with_site(tags, "Department of Finance") == {
        "organisation": ["Department of Finance", "Teaching Center"], "publics": ["Étudiants"],
    }
    assert with_site(tags, None) == tags


# --- words -----------------------------------------------------------------------


def test_keys_ignore_plural_accents_and_small_words():
    assert key("Conditions d'admission") == key("condition admission")
    assert key("Masters") != key("Bachelor")


def test_twins_are_the_same_words_written_differently():
    labels = [
        "Scholars at Risk", "Scholars at Risk (SAR)", "SAR", "Powercoders", "Powercoders.org",
        "Institut für Geographie", "Département de Géographie", "Institut X (MNF)", "Institut Y (MNF)", "MNF",
    ]
    found = [sorted(group) for group in groups(labels, "organisation") if len(group) > 1]
    assert ["SAR", "Scholars at Risk", "Scholars at Risk (SAR)"] in found
    assert ["Powercoders", "Powercoders.org"] in found
    assert ["Département de Géographie", "Institut für Geographie"] in found
    assert not any("MNF" in group for group in found)  # the acronym of a wider unit
    assert groups(["Projet de recherche", "Recherche"], "themes") == [["Projet de recherche"], ["Recherche"]]


def test_scaffold_names_lead_to_one_concept():
    known = scaffold()
    names: dict = {}
    for concept in known.concepts:
        assert concept.axis in AXES and set(concept.labels) == {"fr", "de", "en"}
        assert concept.depth < inferred.MAX_DEPTH
        assert concept.parent is None or concept.parent.axis == concept.axis
        names.setdefault((concept.axis, key(concept.labels["fr"])), []).append(concept)
    assert all(len(concepts) == 1 for concepts in names.values())
    mnf = known.index["organisation", key("Mathematisch-naturwissenschaftliche Fakultät")]
    assert mnf == known.index["organisation", key("Faculty of Science")] and mnf[1] is None
    concept, narrower = known.index["themes", key("Quarks")]
    assert concept.labels["en"] == "Particle physics" and narrower == ["Quarks"]


# --- growing ---------------------------------------------------------------------


def _run(*documents: dict) -> CrawlManifest:
    pages = [
        Page(url=f"https://www.uzh.ch/{n}", normalized_url=f"https://www.uzh.ch/{n}", discovered_from=None, depth=0,
             status="tagged", intra_tags=tags)
        for n, tags in enumerate(documents)
    ]
    return CrawlManifest(run_id="r", seed_url="https://www.uzh.ch/0", started_at="2026-11-30T10:00:00+01:00",
                         config={}, pages=pages)


class Grower:
    """Answers with the line given for a keyword, or with the pairs given for a member list."""

    def __init__(self, places: dict[str, str] | None = None, same: tuple[str, str] | None = None):
        self.places = places or {}
        self.same = same
        self.asked: list[str] = []

    async def ask(self, *, system: str, user: str) -> str:
        self.asked.append(user)
        lines = [line.split(" ", 1) for line in user.splitlines() if " " in line]
        if user.startswith("Groupe"):
            number = {label: number for number, label in lines}
            if self.same and all(label in number for label in self.same):
                return f"{number[self.same[0]]} = {number[self.same[1]]}"
            return "rien"
        return "\n".join(f"{number} {self.places[label]}" for number, label in lines if label in self.places)


def _grow(manifest: CrawlManifest, grower: Grower, taxonomy: Inferred | None = None) -> Inferred:
    taxonomy = taxonomy or Inferred(lang="fr")
    assert asyncio.run(grow.grow(taxonomy, collect_terms(manifest), grower)) == []
    taxonomy.prune(manifest)
    assert inferred.check(taxonomy.to_dict(manifest)) == []
    return taxonomy


def test_known_names_need_no_model_and_come_with_what_is_above_them():
    grower = Grower()
    taxonomy = _grow(_run(
        {"organisation": ["MNF"], "themes": ["Quarks"]},
        {"organisation": ["Faculty of Science"], "themes": ["Bosons"]},
        {"themes": ["Bosons"]},
        {"themes": ["Bosons"]},
    ), grower)
    assert not any("t1" in text for text in grower.asked)
    faculty = taxonomy.names("organisation", "Faculty of Science")
    assert faculty.label == "Faculté des sciences (MNF)" and "MNF" in faculty.alt_labels
    assert taxonomy.nodes[faculty.parent].label == "Facultés"
    particles = taxonomy.names("themes", "Physique des particules")
    assert particles.narrower == ["Quarks"]  # one document: filed
    assert taxonomy.names("themes", "Bosons").parent == particles.id  # three documents: a node


def test_new_terms_go_where_the_model_says_and_twins_follow():
    grower = Grower({
        "Aviron": "< Vie universitaire et services > Sport",
        "Voile": "< Sport",
        "Course à la voile": "= t2",
        "Anna Muster": "x",
    })
    manifest = _run(
        {"themes": ["Aviron"]}, {"themes": ["Voile"]}, {"themes": ["Course à la voile", "Anna Muster"]},
        {"themes": ["Voile"]},
    )
    taxonomy = _grow(manifest, grower)
    sport = taxonomy.names("themes", "Sport")
    assert "Aviron" in sport.narrower
    sail = taxonomy.names("themes", "Voile")
    assert sail.parent == sport.id and taxonomy.names("themes", "Course à la voile") is sail
    # Set aside only after the model said so twice.
    assert taxonomy.rejected == {("themes", key("Anna Muster")): "Anna Muster"}
    assert sum("Anna Muster" in text for text in grower.asked if text.startswith("Mots")) == 2
    # A second growth asks nothing new.
    again = Grower()
    _grow(manifest, again, taxonomy)
    assert not again.asked


def test_members_of_a_node_that_are_the_same_become_one():
    grower = Grower(
        {"Prix Mercator": "< Prix et distinctions", "Mercator Awards": "< Prix et distinctions",
         "Prix du jury": "< Prix et distinctions"},
        same=("Mercator Awards", "Prix Mercator"),
    )
    taxonomy = _grow(_run({"themes": ["Prix Mercator"]}, {"themes": ["Mercator Awards"]}, {"themes": ["Prix du jury"]},
                          {"themes": ["Prix Mercator"]}), grower)
    node = taxonomy.names("themes", "Prix Mercator")
    assert node is taxonomy.names("themes", "Mercator Awards")
    assert taxonomy.nodes[node.parent].label == "Prix et distinctions"


def test_a_later_growth_unites_only_what_is_new():
    places = {name: "< Prix et distinctions" for name in ("Prix Mercator", "Prix du jury", "Prix FAN", "FAN Awards")}
    first = [{"themes": ["Prix Mercator", "Prix du jury", "Prix FAN"]}] * 3
    taxonomy = _grow(_run(*first), Grower(places))
    more = _run(*first, *[{"themes": ["FAN Awards"]}] * 3)
    # Two nodes that were there stay two, whatever the model says of them now.
    _grow(more, Grower(places, same=("Prix Mercator", "Prix du jury")), taxonomy)
    assert taxonomy.names("themes", "Prix Mercator") is not taxonomy.names("themes", "Prix du jury")

    taxonomy = _grow(_run(*first), Grower(places))
    # The model would keep the new name; the node that was there keeps its own.
    _grow(more, Grower(places, same=("Prix FAN", "FAN Awards")), taxonomy)
    assert taxonomy.names("themes", "FAN Awards").label == "Prix FAN"

    # With nothing new under a node, the model is not asked about it.
    again = Grower({"Voile": "< Sport"})
    _grow(_run(*first, *[{"themes": ["FAN Awards"]}] * 3, {"themes": ["Voile"]}), again, taxonomy)
    assert not any(text.startswith("Groupe") and "Prix FAN" in text for text in again.asked)


def test_a_term_without_answer_waits_for_the_next_growth():
    manifest = _run({"themes": ["Aviron"]})
    taxonomy = _grow(manifest, Grower())
    assert not any(taxonomy.knows(term) for term in collect_terms(manifest))
    _grow(manifest, Grower({"Aviron": "< Sport"}), taxonomy)
    assert taxonomy.index["themes", key("Aviron")] == "sport"


def test_a_concept_no_document_supports_any_more_leaves():
    taxonomy = _grow(_run({"themes": ["Quarks"]}, {"themes": ["Admission"]}), Grower())
    taxonomy.prune(_run({"themes": ["Admission"]}))
    assert {node.label for node in taxonomy.nodes.values()} == {"Études et enseignement", "Admission"}


# --- file and edits --------------------------------------------------------------


def test_a_name_leaves_with_the_last_document_that_uses_it():
    name = {"organisation": ["Rechtswissenschaftliche Fakultät"]}
    taxonomy = _grow(_run(name, {"organisation": ["Faculty of Law"]}), Grower())
    node = taxonomy.names("organisation", "Faculty of Law")
    assert "Faculty of Law" in node.alt_labels
    taxonomy.prune(_run(name))
    assert node.alt_labels == ["Rechtswissenschaftliche Fakultät"]
    assert taxonomy.names("organisation", "Faculty of Law") is None
    assert taxonomy.names("organisation", node.label) is node


def test_a_false_name_becomes_a_node_of_its_own():
    manifest = _run({"organisation": ["Department of Finance"]}, {"organisation": ["Teaching Center"]})
    taxonomy = Inferred(lang="fr")
    finance = taxonomy.add("organisation", "Department of Finance")
    other = taxonomy.add("organisation", "Lehrentwicklung", origin="edit")
    taxonomy.alias(other.id, "Teaching Center")
    change = {"change": "detach", "id": other.id, "name": "Teaching Center", "parent": finance.id}
    assert edits.apply(taxonomy, [change]) == []
    node = taxonomy.names("organisation", "Teaching Center")
    assert (node.id, node.parent, other.alt_labels) == ("teaching_center", finance.id, [])
    assert inferred.check(taxonomy.to_dict(manifest)) == []
    problems = edits.apply(taxonomy, [change, {**change, "name": "Lehrentwicklung"}, {**change, "id": finance.id, "parent": "x", "name": "y"}])
    assert len(problems) == 3 and "is not a name" in problems[0] and "is the label" in problems[1]


def test_the_file_gives_the_taxonomy_back():
    manifest = _run({"organisation": ["MNF"], "themes": ["Quarks", "Admission"]}, {"themes": ["Admission"]})
    taxonomy = _grow(manifest, Grower())
    data = taxonomy.to_dict(manifest, model="m")
    again = inferred.from_dict(json.loads(json.dumps(data)))
    assert again == taxonomy
    nodes = {node["id"]: node for axis in data["axes"] for node in axis["nodes"]}
    assert nodes["admission"]["documents"] == 2
    assert nodes["etudes_et_enseignement"]["documents_below"] == 2
    assert data["documents"][1]["nodes"] == ["admission"]


def test_edits_change_the_file_only_when_all_are_right(tmp_path: Path, capsys):
    from uzh_crawler.cli import main
    from uzh_crawler.store.crawl_json import save_manifest

    manifest = _run({"themes": ["Admission", "Quarks"]}, {"themes": ["Sport"]})
    taxonomy = _grow(manifest, Grower())
    path = tmp_path / inferred.FILE
    save_manifest(tmp_path / "crawl.json", manifest)
    inferred.save(path, taxonomy.to_dict(manifest))
    before = path.read_bytes()
    changes = tmp_path / "changes.json"

    def apply(*edit: dict) -> int:
        changes.write_text(json.dumps(list(edit)), encoding="utf-8")
        return main(["infered", "apply", "--out", str(tmp_path), "--file", str(changes)])

    assert apply({"change": "rename", "id": "sport", "label": "Sport universitaire"}, {"change": "drop", "id": "x"}) == 2
    assert path.read_bytes() == before and "no node x" in capsys.readouterr().err
    assert apply({"change": "move", "id": "sciences_naturelles", "parent": "physique"}) == 2

    assert apply(
        {"change": "add", "axis": "themes", "label": "Vie sur le campus"},
        {"change": "move", "id": "sport", "parent": "vie_sur_le_campus"},
        {"change": "rename", "id": "sport", "label": "Sport universitaire", "reason": "clearer"},
        {"change": "merge", "id": "admission", "into": "etudes_et_enseignement"},
    ) == 0
    edited = inferred.from_dict(inferred.load(path))
    assert edited.names("themes", "Sport").parent == "vie_sur_le_campus"
    assert edited.names("themes", "Admission").id == "etudes_et_enseignement"
    assert main(["infered", "check", "--out", str(tmp_path)]) == 0
    assert main(["infered", "tree", "--out", str(tmp_path), "--axis", "themes"]) == 0
    assert "Sport universitaire [sport] 1  = Sport" in capsys.readouterr().out


def test_export_lists_every_url_with_the_way_to_its_nodes(tmp_path: Path, capsys):
    from uzh_crawler.cli import main
    from uzh_crawler.store.crawl_json import save_manifest

    manifest = _run({"organisation": ["MNF"], "themes": ["Admission", "Sport"]})
    for path, status in (("z-empty", "empty"), ("y-elsewhere", "out_of_scope")):
        url = f"https://www.uzh.ch/{path}"
        manifest.upsert(Page(url=url, normalized_url=url, discovered_from=None, depth=1, status=status))
    save_manifest(tmp_path / "crawl.json", manifest)
    inferred.save(tmp_path / inferred.FILE, _grow(manifest, Grower()).to_dict(manifest))
    assert main(["infered", "export", "--out", str(tmp_path), "--format", "json"]) == 0
    first, empty = json.loads(capsys.readouterr().out)["urls"]
    assert [node["label"] for node in first["themes"]] == ["Admission", "Sport"]
    assert first["organisation"] == [{
        "id": "faculte_des_sciences_mnf", "label": "Faculté des sciences (MNF)",
        "path": ["Facultés", "Faculté des sciences (MNF)"],
    }]
    assert (empty["status"], empty["themes"]) == ("empty", [])
    target = tmp_path / "urls.csv"
    assert main(["infered", "export", "--out", str(tmp_path), "--output", str(target)]) == 0
    lines = target.read_text(encoding="utf-8-sig").splitlines()
    assert len(lines) == 3 and "Études et enseignement > Admission | Vie universitaire et services > Sport" in lines[1]


def test_check_sees_a_broken_file():
    manifest = _run({"themes": ["Admission"]})
    data = _grow(manifest, Grower()).to_dict(manifest)
    nodes = next(axis for axis in data["axes"] if axis["id"] == "themes")["nodes"]
    nodes.append(dict(nodes[-1], id="double", parent="nulle_part"))
    problems = inferred.check(data)
    assert any("nulle_part" in problem for problem in problems)
    nodes[-1]["parent"] = None
    assert any("also names" in problem for problem in inferred.check(data))


def test_edits_refuse_what_they_do_not_know():
    taxonomy = Inferred()
    assert edits.apply(taxonomy, {"change": "add"}) == ["the changes must be a list"]
    problems = edits.apply(taxonomy, [{"change": "paint"}, {"change": "add", "axis": "couleurs", "label": "x"}])
    assert len(problems) == 2


# --- the claude command ----------------------------------------------------------


def _fake_claude(tmp_path: Path, body: dict) -> str:
    script = tmp_path / "claude"
    script.write_text(
        "#!/bin/sh\ncat > " + str(tmp_path / "stdin") + "\necho \"$ANTHROPIC_API_KEY\" > " + str(tmp_path / "key")
        + "\npwd > " + str(tmp_path / "cwd") + "\ncat <<'END'\n" + json.dumps(body) + "\nEND\n"
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return str(script)


def _ask(command: str) -> str:
    return asyncio.run(ClaudeCliChat(effort="low", command=command).text(model="m", system="s", user="texte"))


def test_claude_is_called_without_the_api_key_and_away_from_the_project(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    assert _ask(_fake_claude(tmp_path, {"result": "# Titre", "is_error": False})) == "# Titre"
    assert (tmp_path / "stdin").read_text() == "texte"
    assert (tmp_path / "key").read_text().strip() == ""
    assert "uzh-claude-" in (tmp_path / "cwd").read_text()


@pytest.mark.parametrize(("body", "error"), [
    ({"result": "", "is_error": False}, ModelOutputError),
    ({"result": "coupé", "stop_reason": "max_tokens"}, ModelOutputError),
    ({"result": "API Error", "is_error": True}, ModelOutputError),
    # Nothing more can be read until the limit is over: the command stops and resumes later.
    ({"result": "You've hit your usage limit", "is_error": True}, ConfigError),
])
def test_claude_answers_that_cannot_be_used(tmp_path: Path, body, error):
    with pytest.raises(error):
        _ask(_fake_claude(tmp_path, body))


def test_a_missing_claude_command_is_said_before_any_call():
    with pytest.raises(ConfigError, match="claude"):
        asyncio.run(ClaudeCliChat(effort="low", command="no-such-claude").prepare())
