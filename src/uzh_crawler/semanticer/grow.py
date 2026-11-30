"""Second half of the semanticer: the intra tags of the documents make infered_taxonomy.json grow.

Documents are taken in the order of the run. Each term goes through the same
steps until one of them knows where it belongs:

1. the taxonomy itself already has it;
2. the scaffold knows it (``scaffold.yaml``);
3. it is written like a term already placed (``twins.py``);
4. the model is asked, by groups of terms, which concept it belongs to; what it
   leaves out or rejects is asked again.

Then the model looks at the members of each node and says which are the same.

A term that belongs under a concept is filed there, and becomes a node of its
own when ``PROMOTE`` documents use it.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass

from uzh_crawler.config import SEMANTIC_CONCURRENCY
from uzh_crawler.llm.errors import ModelOutputError
from uzh_crawler.progress import Progress
from uzh_crawler.semanticer.inferred import MAX_DEPTH, Inferred, Node, Term
from uzh_crawler.semanticer.scaffold import Concept, scaffold
from uzh_crawler.semanticer.tags import AXES, key
from uzh_crawler.semanticer.twins import groups

logger = logging.getLogger(__name__)

BATCH = 20
PROMOTE = 3
PACKET = 60
# The other two axes are small and almost entirely known by the scaffold.
HARMONISED = ("organisation", "publics", "themes")

ABOUT = {
    "organisation": "les unités de l'UZH (facultés, instituts, départements, services, centres) et les organisations partenaires",
    "publics": "les personnes à qui les documents s'adressent",
    "types_document": "la nature des documents",
    "offre_etudes": "les cycles et les formes d'études",
    "themes": "les sujets traités par les documents",
}

PLACE = """Tu ranges des mots-clés dans la taxonomie d'un site de l'Université de Zurich (UZH). Tu connais le monde universitaire suisse.
L'axe traité : {about}.

Voici les notions de la taxonomie ; le retrait montre ce qui est rangé sous quoi :
{tree}

On te donne des mots-clés, numérotés t1, t2, … Pour chacun, réponds par une seule ligne :
t1 = Nom de la notion   le mot-clé est un autre nom de cette notion (synonyme, traduction, sigle)
t1 < Nom de la notion   le mot-clé est plus précis que cette notion, il se range dessous
t1 = t7                 le mot-clé est un autre nom du mot-clé t7, qui le précède (même chose, autre formulation ou autre langue)
t1 x                    le mot-clé est le nom d'une personne, un pays, une date, ou n'a aucun sens

Recopie le nom de la notion exactement comme dans la liste. Choisis la notion la plus précise qui convient ; si aucune n'est proche, prends la plus large qui convient. « < » est le cas normal. Un mot-clé que tu ne connais pas se range quand même : « x » ne sert qu'aux cas cités.
{hint}
Réponds seulement par ces lignes, une par mot-clé, sans explication."""

SAME = """Tu harmonises la taxonomie d'un site de l'Université de Zurich (UZH). Tu connais le monde universitaire suisse.
L'axe traité : {about}.

On te donne des termes numérotés, par groupe. Dans chaque groupe, trouve ceux qui désignent la même chose : synonyme, traduction (allemand, français, anglais), sigle, autre formulation. Un terme plus précis ou plus large qu'un autre n'est pas la même chose, deux organisations différentes non plus.
Une ligne par doublon : « 12 = 5 » veut dire que 12 est une autre façon de dire 5.
Réponds seulement par ces lignes, ou par « rien » s'il n'y en a pas."""

HINT = {
    "organisation": "Une unité de l'UZH se range sous sa faculté ou sous les services. Tout ce qui n'est pas de l'UZH (autre université, fondation, association, programme, musée, entreprise) se range sous la bonne notion des partenaires externes ou des associations.",
    "publics": "Range chaque groupe de personnes sous le groupe plus large dont il fait partie.",
    "types_document": "Range chaque nature de document sous la nature la plus proche.",
    "offre_etudes": "Un programme particulier se range sous son cycle ou sous sa forme.",
    "themes": "Un sujet scientifique se range sous sa discipline, un sujet d'études, de carrière ou de vie étudiante sous la rubrique correspondante.",
}

_LINE = re.compile(r"^\W*t(\d+)\b[^=<]*?(=|<|\bx\W*$)\s*(.*)$", re.IGNORECASE)
_SAME = re.compile(r"^\W*(\d+)\s*=\s*(\d+)\W*$")
_TERM = re.compile(r"t(\d+)\b", re.IGNORECASE)


class ModelGrower:
    def __init__(self, chat, *, model: str):
        self.chat = chat
        self.model = model

    async def prepare(self) -> None:
        await self.chat.prepare()

    async def ask(self, *, system: str, user: str) -> str:
        return await self.chat.text(model=self.model, system=system, user=user)


@dataclass
class Spot:
    """A place where a term can go: a node of the taxonomy, or a concept it does not have yet."""

    label: str
    depth: int
    node: Node | None = None
    concept: Concept | None = None


def batches(inferred: Inferred, terms: list[Term]) -> int:
    """How many groups of terms the model will be asked about."""
    waiting = [term.axis for term in _one_of_each([t for t in terms if not _known(inferred, t)], _twins(terms))]
    return sum(-(-waiting.count(axis) // BATCH) for axis in AXES)


def _known(inferred: Inferred, term: Term) -> bool:
    return inferred.knows(term) or (term.axis, term.key) in scaffold().index


async def grow(
    inferred: Inferred,
    terms: list[Term],
    grower,
    *,
    concurrency: int = SEMANTIC_CONCURRENCY,
    saved: Callable[[], None] = lambda: None,
    progress: Progress | None = None,
) -> list[str]:
    """Place the terms that have no node yet. Returns what went wrong."""
    errors: list[str] = []
    # What an earlier growth or a reader settled is not questioned again.
    settled = set(inferred.index)
    uses = {(term.axis, term.key): len(term.documents) for term in terms}
    for term in terms:
        if not inferred.knows(term):
            _from_scaffold(inferred, term, uses)
    twins = _twins(terms)
    _follow(inferred, terms, twins)
    saved()
    spots = {axis: _spots(inferred, axis) for axis in AXES}
    semaphore = asyncio.Semaphore(concurrency)

    async def ask(axis: str, batch: list[Term], last: bool) -> None:
        async with semaphore:
            await _place(inferred, axis, batch, spots[axis], twins, grower, errors, last=last)
            saved()
            if progress is not None:
                progress.tick(f"{axis} · {len(batch)} termes", f"{len(inferred.nodes)} nœuds")

    async def harmonise(axis: str, sets: list[list[str]]) -> None:
        async with semaphore:
            await _harmonise(inferred, axis, sets, known, twins, settled, grower, errors)

    known = {(term.axis, term.key): term for term in terms}
    asked = False
    for last in (False, True, True):  # what a round left out or rejected is asked again
        waiting = _one_of_each([term for term in terms if not inferred.knows(term)], twins)
        of_axis = {axis: [term for term in waiting if term.axis == axis] for axis in AXES}
        rounds = [(axis, group[start : start + BATCH])
                  for axis, group in of_axis.items() for start in range(0, len(group), BATCH)]
        asked = asked or bool(rounds)
        if last and progress is not None:
            progress.set_total((progress.total or 0) + len(rounds))
        await asyncio.gather(*(ask(axis, batch, last) for axis, batch in rounds))
        _follow(inferred, terms, twins)
    if asked:
        await asyncio.gather(*(
            harmonise(axis, sets) for axis in HARMONISED for sets in _sets(inferred, axis, settled)
        ))
    _promote(inferred, terms, twins)
    saved()
    return errors


def _from_scaffold(inferred: Inferred, term: Term, uses: dict) -> None:
    found = scaffold().index.get((term.axis, term.key))
    if found is None:
        return
    concept, group = found
    if group is None:
        inferred.alias(_ensure(inferred, concept).id, term.label)
        return
    for name in group:
        node = inferred.names(term.axis, name)
        if node is not None:
            inferred.alias(node.id, term.label)
            return
    node = _ensure(inferred, concept)
    if sum(uses.get((term.axis, name), 0) for name in {key(name) for name in group}) >= PROMOTE and _room(inferred, node):
        inferred.alias(inferred.add(term.axis, group[0], node.id).id, term.label)
    else:
        inferred.file(node.id, term.label)


def _ensure(inferred: Inferred, concept: Concept) -> Node:
    """The node of a concept, with the ones above it."""
    label = concept.labels.get(inferred.lang) or concept.labels["fr"]
    for name in (label, *concept.names):
        node = inferred.names(concept.axis, name)
        if node is not None:
            return node
    parent = None if concept.parent is None else _ensure(inferred, concept.parent).id
    return inferred.add(concept.axis, label, parent, origin="group" if concept.holder else "scaffold")


def _room(inferred: Inferred, node: Node) -> bool:
    return len(inferred.ancestors(node.id)) < MAX_DEPTH - 1


def _twins(terms: list[Term]) -> dict[tuple[str, str], list[Term]]:
    """Each term with the ones that are the same words, itself included."""
    found: dict[tuple[str, str], list[Term]] = {}
    for axis in AXES:
        of_axis = {term.label: term for term in terms if term.axis == axis}
        for labels in groups(list(of_axis), axis):
            together = [of_axis[label] for label in labels]
            found.update({(axis, term.key): together for term in together})
    return found


def _one_of_each(waiting: list[Term], twins: dict) -> list[Term]:
    """One term per group of twins: the others go where it goes."""
    seen: set[int] = set()
    kept = []
    for term in waiting:
        group = id(twins[term.axis, term.key])
        if group not in seen:
            seen.add(group)
            kept.append(term)
    return kept


def _follow(inferred: Inferred, terms: list[Term], twins: dict) -> None:
    """A term without a place joins its twins: as a name of the node they name, or filed beside them."""
    for term in terms:
        if inferred.knows(term):
            continue
        others = [other for other in twins[term.axis, term.key] if other is not term]
        node = next((found for other in others if (found := inferred.names(term.axis, other.label))), None)
        if node is not None:
            inferred.alias(node.id, term.label)
            continue
        owner = next((inferred.index[place] for other in others
                      if (place := (other.axis, other.key)) in inferred.index), None)
        if owner is not None:
            inferred.file(owner, term.label)
        elif any((other.axis, other.key) in inferred.rejected for other in others):
            inferred.reject(term.axis, term.label)


def _promote(inferred: Inferred, terms: list[Term], twins: dict) -> None:
    """Narrower terms that enough documents use become nodes, with their twins as other names."""
    for term in terms:
        node_id = inferred.index.get((term.axis, term.key))
        if node_id is None or inferred.nodes[node_id].named(term.key):
            continue
        owner = inferred.nodes[node_id]
        same = [other for other in twins[term.axis, term.key]
                if inferred.index.get((other.axis, other.key)) == node_id]
        if any(owner.named(other.key) for other in same):
            inferred.alias(node_id, term.label)
            continue
        if len({url for other in same for url in other.documents}) < PROMOTE:
            continue
        if not _room(inferred, inferred.nodes[node_id]):
            continue
        best = max(same, key=lambda other: len(other.documents))
        node = inferred.promote(best.label, best.axis)
        for other in same:
            if other is not best:
                inferred.index.pop((other.axis, other.key), None)
                owner.narrower = [text for text in owner.narrower if key(text) != other.key]
                inferred.alias(node.id, other.label)


def _spots(inferred: Inferred, axis: str) -> list[Spot]:
    """Everything a term can be placed under, in tree order: the scaffold, then what it does not have."""
    spots: list[Spot] = []
    seen: set[str] = set()
    for concept in scaffold().axis(axis):
        label = concept.labels.get(inferred.lang) or concept.labels["fr"]
        node = next((found for name in (label, *concept.names) if (found := inferred.names(axis, name))), None)
        if node is not None:
            seen.add(node.id)
        spots.append(Spot(label, concept.depth, node, concept))
    for depth, node in inferred.walk(axis):
        if node.id not in seen and depth <= 1:
            spots.append(Spot(node.label, depth, node))
    return spots


# Words that many names share, so that sharing them proves nothing.
_COMMON = {
    "institu", "departm", "departe", "service", "univers", "zurich", "faculte", "fakulta", "facult", "centre",
    "zentrum", "abteilu", "office", "bureau", "program", "etudian", "recherc", "scienti", "academi", "gestion",
    "conseil", "soutien", "formati", "projet", "person",
}


def _same_words(label: str, spot: Spot, node: Node) -> bool:
    """Whether a distinctive word of the label is in a name of the concept.

    The model says "another name" too easily; a term that shares no word with
    the concept is kept as a narrower one, which loses nothing.
    """
    if spot.concept is not None and spot.concept.holder:
        return False
    names = [node.label, *node.alt_labels, *(spot.concept.names if spot.concept else [])]
    mine = _stems(label)
    return bool(mine) and any(mine == _stems(name) or (mine & _stems(name)) - _COMMON for name in names)


def _stems(label: str) -> set[str]:
    return {word[:7] for word in key(label).split() if len(word) > 2}


async def _ask(grower, errors: list[str], system: str, user: str) -> str:
    error: Exception | None = None
    for _attempt in range(2):
        try:
            return await grower.ask(system=system, user=user)
        except ModelOutputError as exc:
            error = exc
    errors.append(str(error)[:300])
    return ""


async def _place(inferred, axis: str, batch: list[Term], spots: list[Spot], twins: dict, grower, errors, *, last: bool) -> None:
    tree = "\n".join(f"{'  ' * spot.depth}{spot.label}" for spot in spots)
    asked = "\n".join(f"t{number} {term.label}" for number, term in enumerate(batch, start=1))
    answer = await _ask(
        grower, errors, PLACE.format(about=ABOUT[axis], tree=tree, hint=HINT[axis]), f"Mots-clés :\n{asked}"
    )
    by_name: dict[str, Spot] = {}
    for spot in spots:
        for name in (spot.label, *(spot.concept.names if spot.concept else [])):
            by_name.setdefault(key(name), spot)
    labels = {term.key: number for number, term in enumerate(batch, start=1)}
    done: set[int] = set()
    for line in answer.splitlines():
        match = _LINE.match(line)
        if not match:
            continue
        number, sign, target = int(match.group(1)), match.group(2).lower()[0], match.group(3).strip(" *.«»\"")
        if not 1 <= number <= len(batch) or number in done:
            continue
        term = batch[number - 1]
        # Some answers give the way to the concept, or name the other keyword instead of its number.
        target = target.rsplit(">", 1)[-1].strip()
        spot = by_name.get(key(target)) if target else None
        found = _TERM.match(target)
        other = int(found.group(1)) if found else labels.get(key(target), 0) if target else 0
        if sign == "x":
            if not last:
                continue  # set aside only when the model says so twice
            inferred.reject(axis, term.label)
        elif spot is not None:
            node = spot.node if spot.node is not None and spot.node.id in inferred.nodes else None
            node = node or _ensure(inferred, spot.concept)
            if sign == "=" and _same_words(term.label, spot, node):
                inferred.alias(node.id, term.label)
            else:
                inferred.file(node.id, term.label)
        elif other in done and other < number:
            first = batch[other - 1]
            if (axis, first.key) not in inferred.index:
                continue
            _join(twins, first, term)
            node = inferred.names(axis, first.label)
            if node is not None:
                inferred.alias(node.id, term.label)
            else:
                inferred.file(inferred.index[axis, first.key], term.label)
        else:
            continue
        done.add(number)


def _sets(inferred: Inferred, axis: str, settled: set) -> list[list[list[str]]]:
    """Terms that could be the same, those of one node together, in packets of about PACKET terms.

    Members that are all settled are left out.
    """
    packets: list[list[list[str]]] = []
    size = PACKET
    for _depth, node in inferred.walk(axis):
        members = [node.label, *(child.label for child in inferred.children(node.id, axis)), *node.narrower]
        if len(members) < 3:
            continue
        for start in range(0, len(members), PACKET):
            part = members[start : start + PACKET]
            if all((axis, key(label)) in settled for label in part):
                continue
            if size + len(part) > PACKET:
                packets.append([])
                size = 0
            packets[-1].append(part)
            size += len(part)
    return packets


async def _harmonise(
    inferred, axis: str, sets: list[list[str]], known: dict, twins: dict, settled: set, grower, errors
) -> None:
    """Put together the members of a node that the model says are the same thing."""
    labels: list[str] = []
    group_of: list[int] = []
    lines = []
    for number, members in enumerate(sets, start=1):
        lines.append(f"\nGroupe {number}")
        for label in members:
            labels.append(label)
            group_of.append(number)
            lines.append(f"{len(labels)} {label}")
    answer = await _ask(grower, errors, SAME.format(about=ABOUT[axis]), "\n".join(lines).strip())
    for line in answer.splitlines():
        match = _SAME.match(line)
        if not match:
            continue
        first, second = int(match.group(2)), int(match.group(1))
        if first == second or not all(1 <= number <= len(labels) for number in (first, second)):
            continue
        if group_of[first - 1] != group_of[second - 1]:
            continue
        pair = labels[first - 1], labels[second - 1]
        if all((axis, key(label)) in settled for label in pair):
            continue
        _unite(inferred, axis, *pair, known, twins, settled)


def _unite(
    inferred: Inferred, axis: str, first: str, second: str, known: dict, twins: dict, settled: set
) -> None:
    """Two terms are one: one node when one of them is a node, twins when both are narrower terms."""
    one, two = inferred.names(axis, first), inferred.names(axis, second)
    if one is not None and two is not None:
        if one.id != two.id and one.origin != "group" and two.origin != "group":
            # The scaffold knows better which name to keep, and never loses a concept to another.
            if two.origin == "scaffold" and one.origin == "scaffold":
                return
            stays = two.origin == "scaffold" or (
                one.origin != "scaffold" and (axis, key(second)) in settled
            )
            keep, lose = (two, one) if stays else (one, two)
            inferred.merge(lose.id, keep.id)
    elif one is not None or two is not None:
        node, label = (one, second) if one is not None else (two, first)
        if node.origin == "group" or inferred.index.get((axis, key(label))) is None:
            return
        owner = inferred.nodes[inferred.index.pop((axis, key(label)))]
        owner.narrower = [text for text in owner.narrower if key(text) != key(label)]
        inferred.alias(node.id, label)
    else:
        terms = [known.get((axis, key(label))) for label in (first, second)]
        if all(terms):
            _join(twins, *terms)


def _join(twins: dict, first: Term, second: Term) -> None:
    """The model says that two terms are one: from here on they are twins."""
    together = list(dict.fromkeys([*twins[first.axis, first.key], *twins[second.axis, second.key]]))
    for term in together:
        twins[term.axis, term.key] = together
