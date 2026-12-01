import asyncio
import json
from pathlib import Path

import pytest

from test_dashboard import _run
from uzh_crawler.dashboard import build
from uzh_crawler.llm.errors import ModelOutputError
from uzh_crawler.translate import parse_document, parse_object, split_summary, translate


class FakeChat:
    """Answers like the model: a JSON object for terms, a title and a summary for a document."""

    def __init__(self):
        self.calls = []

    async def prepare(self) -> None:
        pass

    async def text(self, *, model: str, system: str, user: str) -> str:
        self.calls.append(user)
        lang = "DE" if "into German" in system else "EN"
        if user.lstrip().startswith("{"):
            return json.dumps({key: f"{lang} {value}" for key, value in json.loads(user).items()})
        title, _, body = user.partition("\n")
        return f"{lang} {title}\n\n{body.strip().replace('Summary', lang + ' summary')}"


def test_split_summary_reads_the_title_and_drops_the_header():
    assert split_summary('---\ntitle: "T \\"x\\""\nlang: fr\n---\n\n## Résumé\n\nTexte.\n') == ('T "x"', "## Résumé\n\nTexte.")


def test_answers_that_do_not_fit_are_refused():
    assert parse_object('Here: {"1": "a", "2": "b"}', ["1", "2"]) == {"1": "a", "2": "b"}
    assert parse_object('{"1": "Doktorat [other names: Doctorat; PhD]"}', ["1"]) == {"1": "Doktorat"}
    with pytest.raises(ModelOutputError):
        parse_object('{"1": "a"}', ["1", "2"])
    with pytest.raises(ModelOutputError):
        parse_object('{"1": ""}', ["1"])
    assert parse_document("Titel\n\n## Zusammenfassung\n\nText.", "## Résumé\n\nTexte.") == ("Titel", "## Zusammenfassung\n\nText.")
    with pytest.raises(ModelOutputError):
        parse_document("Titel\n\nText ohne Überschrift.", "## Résumé\n\nTexte.")


def test_translate_writes_each_language_and_resumes(tmp_path: Path):
    out, chat = _run(tmp_path), FakeChat()
    report = asyncio.run(translate(out, chat))
    assert report["failed"] == []
    de = out / "translations" / "de"
    assert json.loads((de / "labels.json").read_text(encoding="utf-8")) == {
        "englisches_seminar": "DE Englisches Seminar", "facultes": "DE Facultés"}
    assert json.loads((de / "keywords.json").read_text(encoding="utf-8")) == {"English Department": "DE English Department"}
    assert (de / "docs" / "a1.md").read_text(encoding="utf-8") == "DE T\n\n## Résumé\n\nDE summary of a1.\n"
    assert (out / "translations" / "en" / "docs" / "c3.md").is_file() and not (de / "docs" / "d4.md").exists()
    # A second pass sends nothing; a changed summary is sent again, for each language.
    calls = len(chat.calls)
    assert asyncio.run(translate(out, chat))["done"] == 0 and len(chat.calls) == calls
    (out / "summaries" / "a1.md").write_text('---\ntitle: "T"\n---\n\n## Résumé\n\nSummary, changed.\n', encoding="utf-8")
    assert asyncio.run(translate(out, chat))["done"] == 2
    assert "changed" in (de / "docs" / "a1.md").read_text(encoding="utf-8")


def test_the_dashboard_carries_the_translations(tmp_path: Path):
    out, dest = _run(tmp_path), tmp_path / "browser-run"
    asyncio.run(translate(out, FakeChat(), langs=["de"]))
    build(out, dest)
    data = json.loads((dest / "run.json").read_text(encoding="utf-8"))
    assert data["langs"] == ["fr", "de"] and data["keywords"] == {"de": {"English Department": "DE English Department"}}
    assert data["axes"][0]["nodes"][0]["labels"] == {"fr": "Facultés", "de": "DE Facultés"}
    assert data["documents"][0]["titles"] == {"de": "DE T"} and data["documents"][0]["excerpts"] == {"de": "DE summary of a1."}
    assert (dest / "t" / "de" / "a1.md").read_text(encoding="utf-8").startswith("## Résumé")
    assert sorted(json.loads((dest / "summaries.de.json").read_text(encoding="utf-8"))) == ["a1", "b2", "c3"]
    # Without translations the same build writes none of it.
    (out / "translations" / "de" / "docs.json").unlink()
    build(out, dest)
    assert json.loads((dest / "run.json").read_text(encoding="utf-8"))["documents"][0]["titles"] == {}
    assert not (dest / "t" / "de" / "a1.md").exists()
