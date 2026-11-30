from __future__ import annotations

import re
from urllib.parse import unquote, urlsplit

LANG_NAMES = {"fr": "français", "de": "allemand", "en": "anglais"}
# What the model must do with a German or English keyword.
TRANSLATED = {
    "fr": "« Anmeldefrist » devient « Délai d'inscription », « exam retake » devient « Répétition d'examen »",
    "de": "« exam retake » devient « Prüfungswiederholung »",
    "en": "« Anmeldefrist » devient « Registration deadline »",
}
SUMMARY_HEADINGS = {"fr": "Résumé", "de": "Zusammenfassung", "en": "Summary"}
# Reading a document costs the model as much time as writing its summary, so
# only this much of it is sent (docs/semanticer-performance.md).
_INPUT_LIMIT = 32_000

_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_TABLE_RULE = re.compile(r"^[|: \t-]*-{3}[|: \t-]*$\n?", re.MULTILINE)
_EMPTY_CELLS = re.compile(r"(\|[ \t]*){2,}")  # never across lines: a row stays a row
_BARE_PIPE = re.compile(r"^\|[ \t]*$\n?", re.MULTILINE)
_SPACES = re.compile(r"[ \t]{2,}")
_BLANK_LINES = re.compile(r"\n{3,}")


def system_prompt(lang: str) -> str:
    language = LANG_NAMES[lang]
    example = TRANSLATED[lang]
    return f"""Tu résumes un document du web de l'Université de Zurich déjà extrait en Markdown, puis tu lui donnes des mots-clés.
Tu t'appuies uniquement sur ce Markdown.

Réponds directement en Markdown, sans préambule. La première ligne est le titre du document, court, précédé de « # ». Vient ensuite le résumé en {language}, fidèle au texte, concis, structuré avec des titres de niveau ## et des listes.

Le résumé permet de connaître le document sans relire le texte. Il nomme donc, quand le texte les indique :
- l'unité de l'UZH qui publie le document (faculté, institut, département, service) ;
- le public auquel il s'adresse ;
- sa nature (page d'accueil, règlement, formulaire, actualité, événement, offre d'emploi, etc.) ;
- le cycle ou la forme d'études concernés (bachelor, master, doctorat, formation continue, etc.).
La ligne « Site », quand elle est là, donne le nom de l'unité de l'UZH à qui le site appartient. C'est elle qui publie le document, sauf si le texte en nomme une autre.
Ce que le texte ne dit pas, le résumé ne le dit pas non plus : aucune supposition, aucune déduction à partir de l'adresse.

Le résumé compte 250 mots au plus.
Il est rédigé entièrement en {language}, titres et fonctions des personnes compris, même quand le document est en allemand ou en anglais.

Termine toujours par ces cinq lignes, chacune avec des mots-clés séparés par des points-virgules, ou « - » quand le texte ne dit rien :
TAG organisation: l'institut, le département, le service ou la faculté qui publie le document, puis toutes les autres unités que le texte nomme
TAG public: à qui il s'adresse
TAG type: un seul mot-clé, la nature du document
TAG études: seulement les cycles ou formes d'études que le texte nomme, souvent aucun
TAG thèmes: 3 à 8 sujets précis, les plus importants du document
Exemple de lignes, pour une page inventée :
TAG organisation: Institut für Beispielkunde; Beispielwissenschaftliche Fakultät
TAG public: Étudiants
TAG type: Règlement
TAG études: -
TAG thèmes: Beispielkunde; Contrôle des prestations; Délai de recours

Un mot-clé est un nom ou groupe nominal de 1 à 4 mots. Les lignes public, type, études et thèmes sont toujours en {language}, traduites quand le document est dans une autre langue ({example}). Sur la ligne organisation, les noms restent tels qu'ils sont écrits dans le document. Pas de noms de personnes, de dates ni de numéros.
"""


def user_prompt(url: str, markdown: str, lang: str, site: str | None = None) -> str:
    text = truncate_for_llm(clean_for_llm(markdown))
    # The host is left out: the model took its abbreviation for a unit (semanticer/sites.py).
    owner = f"Site : {site}\n" if site else ""
    # The reminder comes after the document: put only before it, a long German
    # document made the model answer in German.
    return (
        f"{owner}Adresse : {unquote(urlsplit(url).path)}\n\nMarkdown:\n{text}"
        f"\n\n---\nFin du document. Rédige maintenant le titre et le résumé en {LANG_NAMES[lang]}, puis les cinq lignes TAG."
    )


def clean_for_llm(markdown: str) -> str:
    """Drop what carries no text for a summary: images, link targets, table rules, repeats."""
    text = _IMAGE.sub("", markdown)
    text = _LINK.sub(r"\1", text)
    text = _TABLE_RULE.sub("", text)
    text = _EMPTY_CELLS.sub("| ", text)
    text = _BARE_PIPE.sub("", text)
    text = _SPACES.sub(" ", text)
    seen: set[str] = set()
    kept = []
    for line in text.splitlines():
        key = line.strip()
        if len(key) > 25 and key in seen:
            continue
        seen.add(key)
        kept.append(line)
    text = "\n".join(kept).replace("**", "").replace("__", "")
    return _BLANK_LINES.sub("\n\n", text)


def truncate_for_llm(markdown: str, limit: int = _INPUT_LIMIT) -> str:
    """Keep the head, a heading list, and the tail when a document is very long."""
    if len(markdown) <= limit:
        return markdown
    headings = [line for line in markdown.splitlines() if line.startswith("#")][:100]
    marker = "\n\n[...]\n\n"
    if headings:
        toc = "\n".join(headings)
        marker = f"\n\n## Table des matières extraite\n{toc}\n\n[...]\n\n"
    budget = limit - len(marker)
    if budget < 1000:
        return markdown[:limit]
    head_len = int(budget * 0.75)
    tail_len = budget - head_len
    combined = markdown[:head_len] + marker + markdown[-tail_len:]
    return combined[:limit]
