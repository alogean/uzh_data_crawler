from __future__ import annotations

import re

from uzh_crawler.summarize.prompt import clean_for_llm

SYSTEM = """You decide whether a web document of the University of Zurich contains an FAQ. You read only the text given.

The document contains an FAQ when it carries, in its own text, a series of at least two questions that readers ask, each one followed by its answer. All of these count:
- a page titled FAQ, or an FAQ section inside a longer page;
- questions used as headings or bold lines with the answer below, even when the word FAQ is nowhere;
- questions about one subject, in German, English, French or Italian.

These are not an FAQ:
- a link to an FAQ that is on another page ("Zum FAQ", "see our FAQ"), without the answers;
- questions without answers: exam questions, research questions, course or thesis topics, a programme of an event;
- the fields of a form or of a checklist to fill in;
- an interview or portrait, long or short ("Kurzinterview"): questions put to one person about their career, opinions or life, even with their answers;
- a survey or a study and its results, a speech;
- titles of news, talks or publications that end with a question mark;
- rhetorical questions inside a text.

Answer with a JSON object: "reason", one short sentence in English that names what the questions of the document are, then "contains_faq", true or false."""

SCHEMA = {
    "type": "object",
    "properties": {"reason": {"type": "string"}, "contains_faq": {"type": "boolean"}},
    "required": ["reason", "contains_faq"],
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
        "\n\n---\nEnd of the document. Does it contain an FAQ? Answer with the JSON object."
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
