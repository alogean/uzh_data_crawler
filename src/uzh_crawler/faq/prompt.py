from __future__ import annotations

import re

from uzh_crawler.semanticer.prompt import clean_for_llm

# What the questions of a document can be. The model names the kind and the code
# turns it into yes or no: asked for a yes or no directly, it recognised an
# interview and answered yes all the same.
KINDS = ("faq", "interview", "link", "unanswered", "form", "study", "title", "rhetorical", "none")

SYSTEM = """You read a web document of the University of Zurich and say what kind of questions it contains. You read only the text given.

The kinds:
- faq: at least two questions or problems of readers (students, applicants, staff, visitors), each one followed by its answer. They are about a procedure, a rule, a programme or a service. The word FAQ is not needed. A short section at the end of a longer document is enough.
- interview: questions to one named person about their career, work, opinions or life, with that person's answers. A portrait with questions in bold is an interview, even when every question is answered and nobody calls it an interview.
- link: an FAQ is only mentioned or linked ("Zum FAQ", "see our FAQ"); its answers are on another page.
- unanswered: questions without answers: exam or research questions, thesis topics, topics of an event.
- form: the fields or points of a form, template, checklist or guide that the reader has to answer.
- study: the questions of a survey, a study or a report, with its results.
- title: titles of news, talks, events or publications that end with a question mark.
- rhetorical: questions an author asks the reader, in a speech, an advertisement, an introduction or a description ("Interested?", "Have you experienced this?"), and questions in a row with no answer between them.
- none: no questions.

Rules:
- When one part of the document is an faq, the kind is faq, whatever the rest is.
- The questions of an faq may be headings, numbered headings, bold lines, table cells or plain lines, and a PDF may cut one over two lines. A problem stated in the first person ("I have no lunch break on one day.") followed by its answer counts as a question.
- A numbered list of conditions or criteria, or an instruction with a list of points ("What to say: who, where, what"), contains no questions.
- Count only questions that stand in the text. One answered question alone is not an faq, unless the page itself is titled or addressed as an FAQ. A list that says whom to contact for which questions is not an faq.

Answer with a JSON object: "reason", one short sentence in English that says who asks the questions, about what, and whether the answers follow; then "kind", one of the kinds above."""

SCHEMA = {
    "type": "object",
    "properties": {"reason": {"type": "string"}, "kind": {"type": "string", "enum": list(KINDS)}},
    "required": ["reason", "kind"],
    "additionalProperties": False,
}

# A document up to this size is shown whole. A longer one is shown as its
# beginning and the passages around its questions and FAQ words.
MAX_CHARS = 8_000
_HEAD = 2_000
_AFTER = 250
_BEFORE = 80


def user_prompt(url: str, title: str | None, markdown: str, marks: re.Pattern[str]) -> str:
    return (
        f"URL: {url}\nTitle: {title or ''}\n\nDocument:\n{excerpt(markdown, marks)}"
        "\n\n---\nEnd of the document. What kind of questions does it contain? Answer with the JSON object."
    )


def excerpt(markdown: str, marks: re.Pattern[str], limit: int = MAX_CHARS) -> str:
    text = clean_for_llm(markdown).strip()
    if len(text) <= limit:
        return text
    spans = [(0, _HEAD)]
    for match in marks.finditer(text, _HEAD):
        start, end = max(match.start() - _BEFORE, 0), min(match.end() + _AFTER, len(text))
        if start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], end)
        else:
            spans.append((start, end))
    passages = _spread([text[start:end] for start, end in spans], limit)
    return "\n[...]\n".join(passages)


def _spread(passages: list[str], limit: int) -> list[str]:
    """The beginning, then the longest passages in document order, within the limit."""
    head, rest = passages[0][:limit], passages[1:]
    room = limit - len(head)
    if sum(map(len, rest)) <= room:
        return [head, *rest]
    # An FAQ is a run of neighbouring questions, so it makes a long passage.
    kept: dict[int, str] = {}
    for index in sorted(range(len(rest)), key=lambda i: -len(rest[i])):
        piece = rest[index][: min(room, 3_000)]
        if not piece:
            break
        kept[index] = piece
        room -= len(piece)
    return [head, *(kept[index] for index in sorted(kept))]
