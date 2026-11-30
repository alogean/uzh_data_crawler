"""What a page must show before the model is asked: an FAQ word, or two questions.

Most pages of a site show neither, so they are settled without a model call.
The test is deliberately loose: it only discards pages that cannot hold an FAQ.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from uzh_crawler.semanticer.prompt import clean_for_llm

MIN_QUESTIONS = 2
MAX_QUESTION_CHARS = 250

FAQ_WORDS = re.compile(
    r"\bfaqs?\b"
    r"|\bh(?:ä|ae)ufig(?:e|en|er|ste|sten)?\s+(?:gestellte[nr]?\s+)?frage"
    r"|\bfragen\s*(?:und|&|\+)\s*antworten"
    r"|\bfrequently\s+asked"
    r"|\bcommon\s+questions"
    r"|\bquestions?\s*(?:and|&|\+)\s*answers?"
    r"|\bq\s*&\s*a\b"
    r"|\bquestions\s+(?:les\s+plus\s+)?fréquentes"
    r"|\bfoire\s+aux\s+questions"
    r"|\bdomande\s+frequenti",
    re.IGNORECASE,
)
_FAQ_URL = re.compile(r"(?:^|[^a-z])faqs?(?:[^a-z]|$)|haeufige?[-_]?fragen|frequently[-_]asked", re.IGNORECASE)
_QUESTION_MARK = re.compile(r"\?(?=[\s*_\"'»”“’)|]|$)", re.MULTILINE)
# What may stand before a question on its line: heading, list, number, bold, table cell.
_LINE_PREFIX = re.compile(r"^(?:[#>*_|\-–•\s]|\d+(?:\.\d+)*[.)]\s)+")
_UNREADABLE = re.compile("[�\x00-\x08\x0b\x0c\x0e-\x1f]")


@dataclass(frozen=True)
class Signals:
    faq_word: bool
    faq_url: bool
    question_marks: int
    questions: tuple[str, ...]

    @property
    def possible(self) -> bool:
        return self.faq_word or self.faq_url or self.question_marks >= MIN_QUESTIONS


def read_signals(url: str, title: str | None, markdown: str) -> Signals:
    text = clean_for_llm(markdown)
    path = unquote(urlsplit(url).path)
    if len(_UNREADABLE.findall(text)) > len(text) / 100:
        # A binary file that an old run stored as text: its bytes say nothing.
        return Signals(False, bool(_FAQ_URL.search(path)), 0, ())
    return Signals(
        faq_word=bool(FAQ_WORDS.search(f"{title or ''}\n{text}")),
        faq_url=bool(_FAQ_URL.search(path)),
        question_marks=len(_QUESTION_MARK.findall(text)),
        questions=tuple(questions_of(text)),
    )


def questions_of(text: str) -> list[str]:
    """The questions that open a line, copied as the page writes them, each one once."""
    found: dict[str, None] = {}
    for raw in text.splitlines():
        line = _LINE_PREFIX.sub("", raw.strip())
        match = _QUESTION_MARK.search(line)
        if match is None:
            continue
        question = " ".join(line[: match.end()].split())
        if len(question) > MAX_QUESTION_CHARS:
            continue
        # "The fee is due. When?" opens with a statement, not with a question.
        if re.search(r"[.!:]\s+\S", question):
            question = re.split(r"(?<=[.!:])\s+", question)[-1] if line.endswith("?") else ""
        if _is_whole(question):
            found.setdefault(question)
    return list(found)


def _is_whole(question: str) -> bool:
    """A PDF cuts a long question over two lines; its end alone ("projects?") is not one."""
    start = question.lstrip("«„“\"'‘(¿ ")
    return len(question.split()) >= 2 and not start[:1].islower() and question.count(")") <= question.count("(")
