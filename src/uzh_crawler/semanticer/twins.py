"""Terms that are the same words written differently, found without a model.

"Scholars at Risk (SAR)" and "Scholars at Risk", "Chercheurs post-doctoraux" and
"Chercheurs postdoctoraux", "Sprachenzentrum de l'UZH" and "Sprachenzentrum UZH".
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from uzh_crawler.semanticer.tags import key, plain

_ACRONYM = re.compile(r"^(.+?)\s*\(([^()]{2,12})\)\s*$")
# Words that say where, not what.
_PLACE = {"uzh", "universite", "university", "universitat", "zurich", "schweiz", "suisse", "switzerland", "org"}
# Two names of one unit differ by the kind of unit; a subject keeps all its words.
_KIND = {
    "programme", "program", "abteilung", "departement", "department", "geschaftsstelle", "institut", "institute",
    "service", "fachstelle", "bureau", "office",
}
MIN_RATIO = 0.93


def _base(label: str) -> tuple[str, str | None]:
    """The name without the acronym that follows it, and the acronym."""
    match = _ACRONYM.match(label)
    if not match:
        return label, None
    acronym = match.group(2)
    return match.group(1), acronym if sum(char.isupper() for char in acronym) >= 2 else None


def _words(label: str, axis: str) -> str:
    filler = _PLACE | _KIND if axis == "organisation" else _PLACE
    joined = re.sub(r"(?<=\w)-(?=\w)", "", label)
    words = [_stem(word) for word in key(joined).split()]
    useful = [word for word in words if word not in filler]
    # A name made only of such words keeps them: "Institut UZH" is not nothing.
    return " ".join(sorted(useful if len("".join(useful)) > 3 else words))


def _stem(word: str) -> str:
    """Gender and number apart: postdoctoraux, postdoctorants and postdoctorat stay different."""
    if len(word) > 5 and word.endswith("e"):
        word = word[:-1]
    return word


def groups(labels: list[str], axis: str) -> list[list[str]]:
    """The labels put together when they are the same words. Each label is in one group."""
    parent = list(range(len(labels)))

    def root(number: int) -> int:
        while parent[number] != number:
            parent[number] = parent[parent[number]]
            number = parent[number]
        return number

    # An acronym that follows different names is the one of a wider unit: "Institut X (MNF)".
    owners: dict[str, set[str]] = {}
    for label in labels:
        name, acronym = _base(label)
        if acronym:
            owners.setdefault(plain(acronym), set()).add(_words(name, axis))
    seen: dict[str, int] = {}
    for number, label in enumerate(labels):
        name, acronym = _base(label)
        found = {_words(name, axis)}
        if acronym and len(owners[plain(acronym)]) == 1 and plain(acronym) not in _PLACE:
            found.add(_words(acronym, axis))
        for form in found:
            parent[root(number)] = root(seen.setdefault(form, number))
    plains = [plain(label) for label in labels]
    for number, text in enumerate(plains):
        if len(text) < 10:
            continue
        for other in range(number):
            if root(other) == root(number) or abs(len(plains[other]) - len(text)) > 3:
                continue
            if plains[other][:3] != text[:3] or plains[other][-1:].isdigit() or text[-1:].isdigit():
                continue
            if SequenceMatcher(None, plains[other], text).ratio() >= MIN_RATIO:
                parent[root(number)] = root(other)
    found: dict[int, list[str]] = {}
    for number, label in enumerate(labels):
        found.setdefault(root(number), []).append(label)
    return list(found.values())
