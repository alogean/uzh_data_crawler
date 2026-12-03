# Semanticer

This page explains the third stage of a run: how the semanticer summarizes and tags each document, and how the tags of all the documents grow into one taxonomy, `infered_taxonomy.json`. At the end you can run it, read its result, and correct it.

```bash
python -m uzh_crawler semanticer --out runs/oec          # needs a scraped run
python -m uzh_crawler infered tree --out runs/oec        # read the result
```

On the 170 pages of `oec-studies` this takes about 1 min 20 s.

## The idea

The semanticer works in two halves. The diagram reads from left to right: the first half looks at one document at a time, the second at the whole run.

```mermaid
flowchart LR
    raw[("raw/&lt;hash&gt;.md<br/>Markdown of a page")] --> read["Claude Haiku 5.5<br/>one call per document"]
    files[("files/&lt;hash&gt;.html<br/>page title")] -- "unit of the site" --> read
    read --> sum[("summaries/&lt;hash&gt;.md<br/>summary and intra tags")]
    sum --> grow["Grow the taxonomy:<br/>place every new tag"]
    scaffold[("scaffold.yaml<br/>what is known of the UZH")] --> grow
    grow --> same["Harmonise:<br/>unite what is the same"]
    same --> inf[("infered_taxonomy.json")]
    inf --> edits["infered apply<br/>corrections"]
    edits --> inf
```

Two kinds of words appear on this page:

- **Intra tags** are the key words of one document. They come from its content and, for the unit, from the title of its site. They are free: no list limits them.
- **The inferred taxonomy** is the tree of concepts of one run, made from the intra tags of its documents. Each run has its own.

`taxonomy.json`, the taxonomy that Taxon maintains, is something else: it covers the whole UZH, and only a person's decision changes it. The inferred taxonomy says what one site talks about; it can suggest units to add to `taxonomy.json` ([Taxonomy management](taxonomy.md#hints-from-a-run)).

## First half: one document

The Markdown is cleaned (images, link targets, repeated lines) and cut at 32,000 characters: the beginning, a list of the headings, the end. `raw/` keeps the full text. The model answers in plain text: a title, the summary, then five lines of tags.

```text
# Études de Bachelor en Finance
## Structure du programme
- …

TAG organisation: Department of Finance; Faculty of Business, Economics and Informatics
TAG public: Étudiants; Candidats
TAG type: Présentation de programme
TAG études: Bachelor
TAG thèmes: Finance; Gestion des risques; Structure du programme; Crédits ECTS
```

### Whose site is it?

Most pages do not name the unit that publishes them. Their title does. In the stored HTML, a title reads like this:

```text
Teaching Center | Department of Finance | UZH
```

The part before "UZH" is the unit of the site. The diagram shows how each document gets it; read it from the top.

```mermaid
flowchart TD
    doc["A document"] --> own{"Does its HTML title<br/>name a site?"}
    own -- "yes" --> site["That name"]
    own -- "no, or it is a PDF" --> host{"Do other pages of the<br/>same host name one?"}
    host -- "yes" --> usual["The most frequent name<br/>on that host"]
    host -- "no" --> none["No site: only the text counts"]
    site --> use["The model reads it as « Site : … »,<br/>the code puts it first in the organisation tags"]
    usual --> use
```

So every document of `www.df.uzh.ch` carries "Department of Finance", even a seating plan that names nobody. The model never sees the host itself: from `df.uzh.ch` it used to guess a faculty of law ("droit"). It sees the path, whose words often tell the subject.

### The axes

Every tag belongs to one of five **axes**. A unit, an audience and a subject are therefore never compared with each other, which is the first protection against overlaps.

| Axis | Question | Language of the tags | Tags at most |
| --- | --- | --- | --- |
| `organisation` | Which units and partners publish it or are named? | As written in the document | 5, and the unit of the site |
| `publics` | Who is it for? | That of `--lang` | 5 |
| `types_document` | What kind of document is it? | That of `--lang` | 2 |
| `offre_etudes` | Which study level or programme form? | That of `--lang` | 4 |
| `themes` | What is it about? | That of `--lang` | 8 |

The code then removes what says nothing: bare words ("Faculté"), dates, "non spécifié". A study level is kept only when the document has a word for it, because models like to add the levels they know.

The result is one file per document, `summaries/<hash>.md`, with the tags in its header. The same tags are in `crawl.json` as the page's `intra_tags`. Pages of one site with the same text share one call.

The themes are the one axis the reference takes over from a run as a whole: the first two levels of a run's `themes` tree are the `themes` axis of `taxonomy.json` since version 1.4.0 ([Taxonomy management](taxonomy.md#the-themes-axis)). The deeper levels stay in the run.

## Second half: the taxonomy grows

Documents are taken in the order of the run. Each term that is new goes down this list until one step knows where it belongs. Read the diagram from the top; only the last box calls the model.

```mermaid
flowchart TD
    term["A new term"] --> known{"Already in the<br/>taxonomy?"}
    known -- "yes" --> done["Its node"]
    known -- "no" --> scaf{"A name of<br/>the scaffold?"}
    scaf -- "yes" --> node["The concept enters,<br/>with what is above it"]
    scaf -- "no" --> twin{"Written like a term<br/>already placed?"}
    twin -- "yes" --> follow["Goes with it"]
    twin -- "no" --> model["Claude: under which concept?<br/>20 terms per call"]
    model -- "under a concept" --> file["Filed there"]
    model -- "another name" --> follow
    model -- "person, date, country" --> aside["Set aside"]
    file --> three{"3 documents<br/>or more?"}
    three -- "yes" --> own["A node of its own"]
    three -- "no" --> narrower["Kept as a narrower<br/>term of the concept"]
```

**The scaffold**, [`scaffold.yaml`](../src/uzh_crawler/semanticer/scaffold.yaml), is the general knowledge of the context, written by Taxon: about 350 concepts of a university site (faculties, institutes, services, audiences, kinds of documents, subjects), each with its names in French, German and English. It gives the tree its shape. Nothing of it appears in a run by itself: a concept enters only when a document brings one of its names or a term that belongs under it. For example "MNF", "Faculty of Science" and "Mathematisch-naturwissenschaftliche Fakultät" lead to one node, under "Facultés".

**Twins** are the same words written differently, found without a model: "Scholars at Risk (SAR)" and "Scholars at Risk", "Powercoders" and "Powercoders.org".

**The model** sees the list of concepts and answers one line per term: `t3 < Doctorat`. What a round leaves out or rejects is asked again, up to three rounds.

**Harmonising** comes last. The model looks at the members of each node and says which are the same thing: "Mercator Awards" and "Prix Mercator". Two concepts of the scaffold are never united. In a later growth, only what is new is compared: nodes that were there stay as they are, so a correction is never undone.

A new growth keeps everything that is there. When documents change or disappear, the concepts and the names that none supports any more leave the file.

## Reading the result

`infered tree` prints each axis. A line gives the label, the id, the number of documents at or below the node, the other names after `=`, the narrower terms after `>`:

```text
  Études et enseignement [etudes_et_enseignement] 162
    Admission [admission] 33  = Zulassung  > Délai d'admission, Admission sur dossier
      Admission Master [admission_master] 14  = Admission au master, Zulassung zum Master
```

`--axis themes` shows one axis, `--min-documents 5` hides rare nodes. The file itself, `infered_taxonomy.json`, has these parts:

| Part | Content |
| --- | --- |
| `stats` | Documents, terms, terms placed and set aside, nodes |
| `axes` | The five axes and their nodes, in tree order |
| `terms` | For each axis, every known term and its node |
| `rejected` | The terms set aside |
| `documents` | Every document with the ids of its nodes |

A node looks like this:

```json
{
  "id": "admission_master",
  "parent": "admission",
  "labels": {"fr": "Admission Master"},
  "alt_labels": {"fr": ["Admission au master", "Zulassung zum Master"]},
  "narrower": {"fr": []},
  "documents": 14,
  "documents_below": 14,
  "origin": "documents"
}
```

`documents` counts the documents that carry the node itself, `documents_below` adds those of the nodes under it. `origin` says where the node comes from: `documents` (a tag), `scaffold` (a concept known before, met in a document), `group` (it only holds others) or `edit` (added by hand).

The rules the file always keeps, checked by `infered check` and by `validate`: every parent exists in the same axis, no loop, four levels at most, and a name belongs to one node of its axis.

## Correcting it

The model sees one axis at a time. A reader who knows the University sees the whole, and corrects it with `infered apply`, which reads a JSON list of changes:

```bash
python -m uzh_crawler infered apply --out runs/oec <<'EOF'
[
  {"change": "merge", "id": "office_des_etudes", "into": "decanat_des_etudes", "reason": "same office"},
  {"change": "move", "id": "mobilitat", "parent": "relations_internationales"},
  {"change": "rename", "id": "sperre", "label": "Blocage"},
  {"change": "drop", "id": "proposal"},
  {"change": "detach", "id": "enseignement_et_developpement", "name": "Teaching Center", "parent": "department_of_finance"},
  {"change": "add", "axis": "themes", "label": "Vie sur le campus", "parent": null}
]
EOF
```

| Change | Effect |
| --- | --- |
| `merge` | The node becomes a name of the other one; its children follow |
| `move` | A new parent in the same axis; `null` is the top |
| `rename` | A new label; the old one stays as another name |
| `drop` | The terms are set aside; the children go up one level |
| `detach` | A name or a narrower term that is another thing leaves the node and becomes a node itself, below `parent` (at the top without one) |
| `add` | A node that no document brought |

The changes are applied in order, so a detached name can be merged into another node by the next change: its id is its name in lower case, without accents, the words joined by `_`. All the changes are right or none is written. Later growth keeps them. `semanticer --rebuild` does not: it makes the taxonomy again from the tags, and keeps the former file as `infered_taxonomy.previous.json`.

## Exporting the URLs

`infered export` lists every URL of the run with its nodes, to use the taxonomy elsewhere:

```bash
python -m uzh_crawler infered export --out runs/oec --format csv --output runs/oec/urls_metadata.csv
```

There is one row per URL in scope, in URL order. A URL that was not read (`empty`, `failed`, `blocked_auth`) is in the list with its status and no node.

| Format | For each axis |
| --- | --- |
| `csv` | A column with the labels and a column `<axis>_path` with the way from the top ("Études et enseignement > Admission"). Several values are separated by ` | ` |
| `json` | A list of nodes, each with `id`, `label` and `path` |

Both also give the title, the status, the error, the content type and the path of the summary. The nodes are those of the corrected taxonomy, so export after `infered apply`.

## The model, and what leaves your machine

Both halves use **Claude Haiku 5.5** through the `claude` command of Claude Code, on the subscription you are logged in with. The text of each document is sent to Anthropic. The pages of a crawl are public; do not run the semanticer on documents that are not.

Each call is a process without tools, settings or memory, in an empty directory. `ANTHROPIC_API_KEY` is hidden from it, because the command would otherwise bill that key instead of the subscription. When the subscription reaches its limit, the command stops with exit code 1 and says so; run it again later and it continues.

| Half | Effort | Calls at a time |
| --- | --- | --- |
| Reading documents | `low` | 16 |
| Growing the taxonomy | `medium` | 16 |

Why this model and not a local one, and what else was tried: [Semanticer performance](semanticer-performance.md).

## Limits

- The names in `infered_taxonomy.json` are in the language of `--lang`, except official names. On German pages some German labels remain ("Wahlpflichtbereich").
- Two runs on the same tags do not give exactly the same tree: the model's answers vary a little.
- A wrong intra tag ("Institut für die Forscher zu Risiko") enters the tree if the document says it. Corrections are for that.
- The unit of the site needs a stored HTML page of the same host. A run that holds only PDFs has none. Summaries written before this was added keep their tags until their URLs are named on the command line.
- The order of the axes and the top of the tree come from the scaffold. A site about something the scaffold does not know is filed under its widest concepts.
