"""Intra tags: the free key words a document gets from its own content.

Every tag belongs to one axis, so that a unit, an audience and a subject are
never compared with each other. The axes are the four of ``taxonomy.json`` and
one for the subjects; the words inside an axis are free.
"""

from __future__ import annotations

import re
import unicodedata

# The axis, and the word that starts its line in the model's answer.
AXES = {
    "organisation": "organisation",
    "publics": "public",
    "types_document": "type",
    "offre_etudes": "études",
    "themes": "thèmes",
}
AXIS_LABELS = {
    "organisation": {"de": "Organisation", "fr": "Organisation", "en": "Organisation"},
    "publics": {"de": "Zielgruppen", "fr": "Publics", "en": "Audiences"},
    "types_document": {"de": "Dokumenttypen", "fr": "Types de document", "en": "Document types"},
    "offre_etudes": {"de": "Studienangebot", "fr": "Offre d'études", "en": "Studies"},
    "themes": {"de": "Themen", "fr": "Thèmes", "en": "Subjects"},
}
MAX_TAGS = {"organisation": 5, "publics": 5, "types_document": 2, "offre_etudes": 4, "themes": 8}
MAX_LABEL = 60

_LINE = re.compile(r"^[\s*_#>•;-]*TAGS?\s+([^\W\d_]+)[\s*_]*[:：]\s*(.*)$", re.IGNORECASE)
# The model sometimes writes the five lines on one line.
_GLUED = re.compile(r"(?<=\S)[\s;,.]*(?=\bTAGS?\s+[^\W\d_]+\s*[:：])", re.IGNORECASE)
_HEADING = re.compile(r"^\s*(?:#|\W*(?:tags?|mots[- ]cl[ée]s|keywords|schlagw[öo]rter)\W*$)", re.IGNORECASE)
_SEPARATORS = (re.compile(r"[;•|](?![^(]*\))"), re.compile(r"[,/](?![^(]*\))"))
_WORD = re.compile(r"[^0-9a-z]+")
# "Nothing to say", in the words models use for it.
_NOTHING = {
    "", "aucun", "aucune", "non specifie", "non specifiee", "non precise", "non precisee", "non indique",
    "non mentionne", "non applicable", "n a", "na", "nicht angegeben", "keine", "not specified", "none",
    "unspecified", "general", "generale", "information generale", "informations generales", "divers",
}
# A bare kind of unit, or an audience that is everybody, says nothing about a document.
_BARE = {
    "organisation": {
        "faculte", "institut", "institute", "departement", "department", "service", "unite", "centre", "center",
        "universite", "university", "fakultat", "universitat", "campus", "organisation", "facultes", "instituts",
        "departements", "services", "unites", "institution",
    },
    "offre_etudes": {"etudes", "tous niveaux", "tous cycles", "tous les cycles", "cycle", "cycles", "niveaux academiques"},
    "publics": {"public", "tous", "lecteurs", "utilisateurs", "interesses"},
    "themes": {"universite de zurich", "uzh", "universite", "contact", "informations"},
}
# A level of studies is kept only when the document itself has a word for it:
# the model likes to add the levels it knows.
_EVIDENCE = {
    "bachelor": r"bachelor|\bb\.?\s?(a|sc|med)\b|licence|assessment|\bbsc\b",
    "master": r"master|\bm\.?\s?(a|sc|med)\b|\bmsc\b",
    "doctora": r"dok?tor|\bph\.?\s?d|promotion|promov|dissert",
    "doctoral": r"dok?tor|\bph\.?\s?d|promotion|promov|dissert",
    "postdoc": r"post-?\s?do[ck]",
    "formation continue": r"weiterbildung|continuing|formation continue|further education|\b(cas|das|mas)\b|executive",
    "habilitation": r"habilit",
    "minor": r"minor|nebenfach|mineur",
    "major": r"major|hauptfach|majeur",
}
# Words that do not tell two tags of UZH apart.
_EMPTY = {
    "le", "la", "les", "l", "un", "une", "des", "de", "du", "d", "et", "a", "au", "aux", "en", "pour", "sur",
    "der", "die", "das", "den", "und", "fur", "im", "am", "of", "the", "and", "for", "in",
}


def plain(text: str) -> str:
    """Lower case, no accents, words separated by single spaces."""
    text = unicodedata.normalize("NFKD", text.casefold().replace("ß", "ss"))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return _WORD.sub(" ", text).strip()


def key(label: str) -> str:
    """Two tags with the same key are the same tag: plural, case and small words apart."""
    words = [_singular(word) for word in plain(label).split() if word not in _EMPTY]
    return " ".join(words) or plain(label)


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("aux"):
        return word[:-3] + "al"
    if len(word) > 3 and word[-1] in "sx" and not word.endswith("ss"):
        return word[:-1]
    return word


def split_answer(text: str) -> tuple[str, dict[str, list[str]]]:
    """The answer without its tag lines, and the tags by axis."""
    tags: dict[str, list[str]] = {axis: [] for axis in AXES}
    kept = []
    for line in _GLUED.sub("\n", text).splitlines():
        match = _LINE.match(line)
        axis = _axis(match.group(1)) if match else None
        if axis is None:
            if any(tags.values()) and not re.search(r"\w", line):
                continue  # a bullet or a rule around the tag lines
            kept.append(line)
            continue
        # A comma only separates when nothing else does: names of faculties hold commas.
        strong, weak = _SEPARATORS
        found = strong.split(match.group(2))
        if len([label for label in found if plain(label)]) < 2:
            found = weak.split(match.group(2))
        for label in found:
            add(tags[axis], label, MAX_TAGS[axis])
    # A heading the model put above its tag lines announces nothing any more.
    while len(kept) > 1 and (not re.search(r"\w", kept[-1]) or _HEADING.match(kept[-1])):
        kept.pop()
    return "\n".join(kept).strip(), tags


def grounded(tags: dict[str, list[str]], source: str) -> dict[str, list[str]]:
    """The tags without those that say nothing and without the study levels the text does not name."""
    text = source.casefold()
    kept = {}
    for axis, labels in tags.items():
        bare = _BARE.get(axis, ())
        # "Beispiel…" units only exist in the example of the prompt.
        kept[axis] = [label for label in labels if plain(label) not in bare and "beispiel" not in plain(label)]
    kept["offre_etudes"] = [
        label for label in kept.get("offre_etudes", [])
        if all(re.search(pattern, text) for word, pattern in _EVIDENCE.items() if word in plain(label))
    ]
    return kept


def with_site(tags: dict[str, list[str]], site: str | None) -> dict[str, list[str]]:
    """The tags with the unit of the site in front, because it publishes the document."""
    if not site:
        return tags
    named = [label for label in tags.get("organisation", []) if key(label) != key(site)]
    return {**tags, "organisation": [site, *named]}


def _axis(word: str) -> str | None:
    start = plain(word)[:5]
    for axis, name in AXES.items():
        if start and (plain(name)[:5] == start or plain(axis)[:5] == start):
            return axis
    return None


def add(labels: list[str], label: str, limit: int) -> None:
    label = re.sub(r"\s+", " ", label).strip(" .*_-–\"'«»`[]")
    if label.count("(") != label.count(")"):
        label = label.replace("(", "").replace(")", "").strip()
    if plain(label) in _NOTHING or len(label) > MAX_LABEL or len(labels) >= limit:
        return
    if not re.search(r"[^\W\d_]", label):  # a date or a number is not a tag
        return
    if key(label) not in {key(other) for other in labels}:
        labels.append(label[0].upper() + label[1:])
