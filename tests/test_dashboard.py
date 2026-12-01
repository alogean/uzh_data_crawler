import json
from pathlib import Path

from uzh_crawler.cli import main
from uzh_crawler.dashboard import build, excerpt_of, folders_of, site_of

HOST = "https://www.es.uzh.ch"


def _run(tmp_path: Path) -> Path:
    """A run of three tagged documents: a page, its sub-page, and a PDF the page links to."""
    out = tmp_path / "run"
    (out / "raw").mkdir(parents=True)
    (out / "summaries").mkdir()
    pages = []
    for doc_id, url, mime, parent in [
        ("a1", f"{HOST}/en/studies.html", "text/html;charset=UTF-8", None),
        ("b2", f"{HOST}/en/studies/master.html", "text/html", f"{HOST}/en/studies.html"),
        ("c3", f"{HOST}/dam/jcr:0ee2/Guide%20MA.pdf", "application/pdf", f"{HOST}/en/studies/master.html"),
        ("d4", f"{HOST}/en/empty.html", "text/html", None),
    ]:
        (out / "raw" / f"{doc_id}.md").write_text(f"# Content of {doc_id}\n", encoding="utf-8")
        (out / "summaries" / f"{doc_id}.md").write_text(
            f'---\ntitle: "T"\nlang: fr\n---\n\n## Résumé\n\nSummary of {doc_id}.\n', encoding="utf-8"
        )
        pages.append({
            "url": url, "normalized_url": url, "discovered_from": parent, "depth": 1, "http_status": 200,
            "content_type": mime, "status": "empty" if doc_id == "d4" else "tagged", "title": f"Title {doc_id}",
            "raw_path": f"raw/{doc_id}.md", "summary_path": f"summaries/{doc_id}.md",
            "intra_tags": {"organisation": ["English Department"]},
        })
    manifest = {"schema_version": 3, "kind": "crawl_run", "run_id": "run", "started_at": "2026-11-30T17:10:40+01:00",
                "config": {"seeds": [f"{HOST}/en/studies.html"], "lang": "fr"}, "pages": pages}
    (out / "crawl.json").write_text(json.dumps(manifest), encoding="utf-8")
    inferred = {
        "kind": "infered_taxonomy", "lang": "fr", "model": "claude-haiku-5-5", "stats": {"terms": 3, "nodes": 2},
        "axes": [{"id": "organisation", "labels": {"fr": "Organisation"}, "nodes": [
            {"id": "facultes", "parent": None, "labels": {"fr": "Facultés"}, "origin": "group"},
            {"id": "englisches_seminar", "parent": "facultes", "labels": {"fr": "Englisches Seminar"}, "origin": "scaffold"},
        ]}],
        "documents": [{"url": page["url"], "nodes": ["englisches_seminar", "facultes"]} for page in pages[:3]],
    }
    (out / "infered_taxonomy.json").write_text(json.dumps(inferred), encoding="utf-8")
    return out


def test_both_spellings_of_a_host_are_one_site():
    assert site_of("https://www.phil.uzh.ch/de/a.html") == site_of("https://phil.uzh.ch/de/a.html") == "phil.uzh.ch"
    assert folders_of(f"{HOST}/dam/jcr:0ee2/Guide%20MA.pdf") == ["dam"]


def test_build_writes_the_tagged_documents_and_their_texts(tmp_path: Path, capsys):
    out, dest = _run(tmp_path), tmp_path / "browser-run"
    assert main(["dashboard", "--out", str(out), "--dest", str(dest)]) == 0
    assert "dashboard: 3 documents, 1 sites, 2 nodes" in capsys.readouterr().out
    data = json.loads((dest / "run.json").read_text(encoding="utf-8"))
    assert [doc["id"] for doc in data["documents"]] == ["a1", "b2", "c3"]
    assert data["counts"]["urls"] == 4 and data["counts"]["statuses"] == {"tagged": 3, "empty": 1}
    assert data["sites"] == [{"site": "es.uzh.ch", "documents": 3, "unit": "englisches_seminar",
                              "seeds": [f"{HOST}/en/studies.html"]}]
    # The summary loses its header, the content is copied as it is.
    assert (dest / "s" / "a1.md").read_text(encoding="utf-8").startswith("## Résumé")
    assert (dest / "c" / "c3.md").read_text(encoding="utf-8") == "# Content of c3\n"
    assert not (dest / "s" / "d4.md").exists()


def test_the_file_tree_follows_pages_not_the_media_library(tmp_path: Path):
    out, dest = _run(tmp_path), tmp_path / "browser-run"
    build(out, dest)
    docs = {doc["id"]: doc for doc in json.loads((dest / "run.json").read_text(encoding="utf-8"))["documents"]}
    # A page with sub-pages is the index of the folder that carries its name.
    assert (docs["a1"]["folders"], docs["a1"]["index"]) == (["en", "studies"], True)
    # A PDF sits with the page that links to it, and that page becomes a folder too.
    assert (docs["c3"]["folders"], docs["c3"]["attached_to"]) == (["en", "studies", "master"], "b2")
    assert (docs["b2"]["folders"], docs["b2"]["index"]) == (["en", "studies", "master"], True)
    assert docs["c3"]["name"] == "Guide MA.pdf" and docs["c3"]["kind"] == "pdf"


def test_a_second_build_removes_what_left_the_run(tmp_path: Path):
    out, dest = _run(tmp_path), tmp_path / "browser-run"
    build(out, dest)
    (dest / "s" / "old.md").write_text("old", encoding="utf-8")
    build(out, dest)
    assert not (dest / "s" / "old.md").exists()


def test_a_run_without_its_taxonomy_is_refused(tmp_path: Path):
    out = _run(tmp_path)
    (out / "infered_taxonomy.json").unlink()
    assert main(["dashboard", "--out", str(out), "--dest", str(tmp_path / "x")]) == 1


def test_the_excerpt_is_the_first_paragraph_as_plain_text():
    summary = "## Résumé\n\nCette page est le **portail** des [études](https://x.ch/a).\n\n## Contenu\n\n- point\n"
    assert excerpt_of(summary) == "Cette page est le portail des études."
    long = "## Résumé\n\n" + "mot " * 200
    assert len(excerpt_of(long)) <= 301 and excerpt_of(long).endswith("mot…")
    assert excerpt_of("") == ""
    assert excerpt_of("- Unité : faculté\n- Public : étudiants\n") == "Unité : faculté Public : étudiants"


def test_build_names_the_run_and_gathers_the_summaries(tmp_path: Path):
    out, dest = _run(tmp_path), tmp_path / "browser-run"
    assert main(["dashboard", "--out", str(out), "--dest", str(dest), "--name", "askUZH"]) == 0
    data = json.loads((dest / "run.json").read_text(encoding="utf-8"))
    assert (data["name"], data["run_id"]) == ("askUZH", "run")
    assert data["documents"][0]["excerpt"] == "Summary of a1."
    summaries = json.loads((dest / "summaries.json").read_text(encoding="utf-8"))
    assert sorted(summaries) == ["a1", "b2", "c3"] and summaries["a1"].startswith("## Résumé")
    build(out, dest)
    assert json.loads((dest / "run.json").read_text(encoding="utf-8"))["name"] == "run"


def test_no_content_leaves_the_extracted_text_out(tmp_path: Path):
    out, dest = _run(tmp_path), tmp_path / "browser-run"
    build(out, dest)
    assert (dest / "c" / "a1.md").is_file()
    assert main(["dashboard", "--out", str(out), "--dest", str(dest), "--no-content"]) == 0
    data = json.loads((dest / "run.json").read_text(encoding="utf-8"))
    assert data["content"] is False and data["documents"][0]["chars"] > 0
    assert not (dest / "c").exists() and (dest / "s" / "a1.md").is_file()
