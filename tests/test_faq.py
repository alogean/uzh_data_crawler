import asyncio
import json
from pathlib import Path

import httpx
import pytest

from uzh_crawler.cli import main
from uzh_crawler.config import ConfigError
from uzh_crawler.faq import explorer
from uzh_crawler.faq.explorer import MARKS, explore, parse_answer
from uzh_crawler.faq.prompt import KINDS, MAX_CHARS, SYSTEM, excerpt
from uzh_crawler.faq.signals import questions_of, read_signals
from uzh_crawler.llm.ollama import ModelOutputError
from uzh_crawler.store.crawl_json import CrawlManifest, Page, save_manifest

FAQ = "https://www.phil.uzh.ch/de/faq.html"
COPY = "https://www.phil.uzh.ch/de/faq-copy.html"
PLAIN = "https://www.phil.uzh.ch/de/kontakt.html"
EMPTY = "https://www.phil.uzh.ch/de/leer.html"
FAQ_TEXT = "# FAQ\n\n## Wie melde ich mich an?\n\nOnline.\n\n## Bis wann?\n\n" + "Bis Ende Juli. " * 20
PLAIN_TEXT = "# Kontakt\n\n" + "Das Sekretariat ist offen. " * 20


class FakeClassifier:
    def __init__(self, failures: int = 0):
        self.failures = failures
        self.calls: list[str] = []

    async def prepare(self):
        pass

    async def contains_faq(self, *, url, title, markdown):
        self.calls.append(url)
        if len(self.calls) <= self.failures:
            raise ModelOutputError("not JSON")
        return "FAQ" in markdown, "registration questions"


def _run_dir(tmp_path: Path) -> Path:
    pages = []
    for name, url, status, text in (
        ("a", FAQ, "fetched", FAQ_TEXT),
        ("b", COPY, "tagged", FAQ_TEXT),
        ("c", PLAIN, "fetched", PLAIN_TEXT),
        ("d", EMPTY, "empty", "FAQ"),
    ):
        raw = tmp_path / "raw" / f"{name}.md"
        raw.parent.mkdir(exist_ok=True)
        raw.write_text(text, encoding="utf-8")
        pages.append(Page(url, url, None, 0, status, raw_path=f"raw/{name}.md", content_hash="sha256:old"))
    manifest = CrawlManifest("run", FAQ, "2026-11-30T10:00:00+01:00", {}, pages=pages)
    save_manifest(tmp_path / "crawl.json", manifest)
    return tmp_path


def _explore(out: Path, classifier, **options) -> dict:
    return asyncio.run(explore(out, model=options.pop("model", "m"), classifier=classifier, **options))


def _by_url(report: dict) -> dict[str, dict]:
    return {page["url"]: page for page in report["pages"]}


@pytest.mark.parametrize(
    "text",
    [
        "Häufig gestellte Fragen", "Häufige Fragen", "die am häufigsten gestellten Fragen: FAQs",
        "Fragen & Antworten", "Frequently asked questions", "Q&A", "Questions fréquentes",
    ],
)
def test_an_faq_word_is_enough_to_ask_the_model(text):
    assert read_signals(PLAIN, None, text).possible


def test_the_address_or_two_questions_are_enough_and_one_question_is_not():
    assert read_signals("https://www.uzh.ch/de/incoming-faq.html", None, "Anmeldung").possible
    assert read_signals(PLAIN, None, "Wann beginnt es?\n\nWo ist es?\n").possible
    assert not read_signals(PLAIN, None, "Wann beginnt es?\n\nMorgen.\n").possible


def test_question_marks_in_link_targets_and_binary_text_are_not_questions():
    assert not read_signals(PLAIN, None, "[Kurse](https://x.ch/?a=1) [Plan](https://x.ch/?b=2)").possible
    assert not read_signals(PLAIN, None, "��?\nab�?\n" * 20).possible


def test_questions_are_copied_without_their_markdown_marks_and_once():
    text = (
        "## 2. Wie melde ich mich an?\n\n**Was kostet es?** Nichts.\n\n- Wo finde ich Hilfe?\n"
        "- Wo finde ich Hilfe?\n\nDas ist so. Warum denn nur?\n\n" + "x" * 300 + "?\n"
    )
    assert questions_of(text) == [
        "Wie melde ich mich an?", "Was kostet es?", "Wo finde ich Hilfe?", "Warum denn nur?",
    ]


def test_the_end_of_a_question_cut_by_a_pdf_is_not_a_question():
    assert questions_of("Gilt das auch in Ihren SNF-\nprojects?\nPflichtenheft”)?\nund wann genau?\n") == []


def test_a_long_document_is_shown_as_its_beginning_and_its_questions():
    filler = "Text ohne Frage. " * 2000
    shown = excerpt(f"# Anfang\n{filler}\n## Wie geht das genau?\n\nSo geht das.\n{filler}", MARKS)
    assert shown.startswith("# Anfang")
    assert "Wie geht das genau?\n\nSo geht das." in shown
    assert len(shown) <= MAX_CHARS + 200
    many = excerpt("# Anfang\n" + "Wie geht das genau?\n\nSo.\n" + filler + "Und das? Ja.\n" * 3000, MARKS)
    assert len(many) <= MAX_CHARS + 200


def test_only_the_kind_faq_is_a_yes_and_an_unknown_kind_is_refused():
    assert parse_answer({"reason": " a\nb ", "kind": "faq"}) == (True, "faq: a b")
    for kind in KINDS:
        assert parse_answer({"reason": "r", "kind": kind}) == (kind == "faq", f"{kind}: r")
        assert f"- {kind}:" in SYSTEM
    for data in ({"reason": "x"}, {"kind": "yes"}, {"kind": True}):
        with pytest.raises(ModelOutputError):
            parse_answer(data)


def test_the_run_is_judged_and_the_three_files_are_written(tmp_path: Path):
    out = _run_dir(tmp_path)
    before = (out / "crawl.json").read_bytes()
    classifier = FakeClassifier()
    report = _explore(out, classifier)
    pages = _by_url(report)
    assert set(pages) == {FAQ, COPY, PLAIN}  # an empty page is not read
    assert pages[FAQ]["contains_faq"] is True and pages[FAQ]["decided_by"] == "model"
    assert pages[FAQ]["questions"] == ["Wie melde ich mich an?", "Bis wann?"]
    assert pages[PLAIN]["contains_faq"] is False and pages[PLAIN]["decided_by"] == "rule"
    assert len(classifier.calls) == 1  # the same text at two addresses: one call
    assert pages[COPY]["contains_faq"] is True
    assert report["stats"] == {
        "pages": 3, "faq": 2, "not_faq": 1, "errors": 0, "waiting": 0,
        "decided_by_rule": 1, "decided_by_model": 2,
    }
    assert json.loads((out / "faq.json").read_text(encoding="utf-8")) == report
    assert (out / "faq_urls.txt").read_text(encoding="utf-8") == f"{COPY}\n{FAQ}\n"
    assert "- Wie melde ich mich an?" in (out / "faq.md").read_text(encoding="utf-8")
    assert (out / "crawl.json").read_bytes() == before


def test_an_answer_is_kept_until_the_text_the_model_or_the_criterion_changes(tmp_path: Path, monkeypatch):
    out = _run_dir(tmp_path)
    _explore(out, FakeClassifier())
    again = FakeClassifier()
    assert _by_url(_explore(out, again))[FAQ]["contains_faq"] is True
    assert again.calls == []
    other = FakeClassifier()
    _explore(out, other, model="n")
    assert len(other.calls) == 1
    monkeypatch.setattr(explorer, "CRITERION", "new")
    changed = FakeClassifier()
    _explore(out, changed, model="n")
    assert len(changed.calls) == 1
    (out / "raw" / "a.md").write_text(FAQ_TEXT + "Neu.", encoding="utf-8")
    edited = FakeClassifier()
    _explore(out, edited, model="n")
    assert edited.calls == [FAQ]


def test_chosen_urls_are_judged_again_and_the_others_keep_their_answer(tmp_path: Path):
    out = _run_dir(tmp_path)
    _explore(out, FakeClassifier())
    classifier = FakeClassifier()
    report = _explore(out, classifier, urls=(FAQ,))
    assert classifier.calls == [FAQ]
    assert set(_by_url(report)) == {FAQ, COPY, PLAIN}
    with pytest.raises(ConfigError, match="no scraped text"):
        _explore(out, classifier, urls=(EMPTY,))


def test_a_failed_answer_is_tried_twice_then_recorded_and_retried_next_time(tmp_path: Path):
    out = _run_dir(tmp_path)
    once = FakeClassifier(failures=1)
    assert _explore(out, once)["stats"]["errors"] == 0
    out_url = _explore(out, FakeClassifier(failures=2), model="n")
    page = _by_url(out_url)[FAQ]
    assert page["contains_faq"] is None and "not JSON" in page["error"]
    assert out_url["stats"]["errors"] == 2
    fixed = _explore(out, FakeClassifier(), model="n")
    assert fixed["stats"]["errors"] == 0 and fixed["stats"]["faq"] == 2


def test_the_model_call_goes_through_ollama(tmp_path: Path):
    from uzh_crawler.faq.explorer import OllamaFaqClassifier
    from uzh_crawler.llm.ollama import OllamaChat

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        assert payload["format"]["required"] == ["reason", "kind"]
        assert "Wie melde ich mich an?" in payload["messages"][1]["content"]
        return httpx.Response(200, json={"message": {"content": '{"reason": "r", "kind": "faq"}'}})

    async def ask():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            chat = OllamaChat(client, ollama_url="http://ollama.test", temperature=0, num_ctx=8192)
            return await OllamaFaqClassifier(chat, model="m").contains_faq(
                url=FAQ, title="FAQ", markdown=FAQ_TEXT
            )

    assert asyncio.run(ask()) == (True, "faq: r")


def test_a_directory_without_a_run_is_a_config_error(tmp_path: Path):
    assert main(["faq", "--out", str(tmp_path)]) == 1
