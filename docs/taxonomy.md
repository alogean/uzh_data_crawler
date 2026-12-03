# Taxonomy management

This page explains how [`taxonomy.json`](../taxonomy.json) is built, which rules keep it sound and where those rules come from, how it changes over time, and how to read it or export it to other formats.

One command does all of this: `taxonomy`. It is the **gate** of the taxonomy: every read and every write goes through it, and nothing else edits the file. Taxon uses it through its `taxon-gate` skill ([`.claude/skills/taxon-gate/SKILL.md`](../.claude/skills/taxon-gate/SKILL.md)).

```bash
python -m uzh_crawler taxonomy tree --axis publics       # read
python -m uzh_crawler taxonomy check                     # verify every rule
python -m uzh_crawler taxonomy export --format ttl       # SKOS for other tools
```

## Three files

The taxonomy lives in three files at the root of the repository. The commands read and write them; a person reads them, and never edits them by hand.

| File | Holds | Changes when |
| --- | --- | --- |
| `taxonomy.json` | The taxonomy: the four axes of the protocol and the `themes` axis, their nodes, the version | A person accepts a proposal |
| `taxonomy.proposals.json` | Changes waiting for a decision | Taxon proposes, a person accepts or rejects |
| `taxonomy.history.jsonl` | One line per decision, accepted or rejected, with its date, version and reason | Each decision. Lines are only ever added |

All three are tracked by git. The two side files take their names from the taxonomy file: `--taxonomy other.json` works with `other.proposals.json` and `other.history.jsonl`.

## What a node is

A **node** is one concept of the taxonomy: a faculty, an audience, a kind of document. No command tags pages with these ids: the [semanticer](semanticer.md) gives documents free tags and each run its own taxonomy, whose units suggest what is missing here. Here is a node as `taxonomy.json` stores it:

```json
{
  "id": "mnf",
  "parent": "fakultaeten",
  "labels": {"de": "Mathematisch-naturwissenschaftliche Fakultät", "fr": "Faculté des sciences", "en": "Faculty of Science"},
  "alt_labels": {"de": ["MNF"]},
  "definition": {"de": "…", "fr": "…", "en": "…"},
  "status": "seed",
  "sources": ["https://www.mnf.uzh.ch/"]
}
```

The fields follow SKOS, the W3C standard for taxonomies and thesauri, so each one has a SKOS name in the Turtle export.

| Field | Meaning | Required | SKOS |
| --- | --- | --- | --- |
| `id` | The node's name for programs: permanent, never reused | yes | `skos:notation`, and the end of the URI |
| `parent` | The node just above, in the same axis; `null` at the top | yes | `skos:broader`, `skos:topConceptOf` |
| `labels` | The official name in German, French and English | yes | `skos:prefLabel` |
| `alt_labels` | Other names: abbreviations, older or informal names | no | `skos:altLabel` |
| `definition` | One sentence: what it is and where it sits | yes | `skos:definition` |
| `scope_note` | Where the line runs when two nodes could be confused | no | `skos:scopeNote` |
| `roles` | The functions that exist in a unit (dean, director, head of studies): each a label in de, fr, en and, optionally, the page that names it. No person is recorded: names change, the function stays | no | `skos:note` |
| `status` | Where the node stands, below | yes | `skos:editorialNote` |
| `sources` | Pages that show the node is real, usually the unit's home page | for new nodes | `dct:source` |
| `replaced_by` | For a retired node: the nodes to use instead | no | `dct:isReplacedBy` |

### The themes axis

The protocol the taxonomy started from has four axes: `organisation`, `publics`, `types_document` and `offre_etudes`. None says what a page is about. That is the fifth axis, `themes`.

| | The four axes of the protocol | `themes` |
| --- | --- | --- |
| In the file | Always: a file without one of them is refused | Optional: created by the first accepted proposal that adds a node to it |
| Its label and definition | In the file since version 1.0.0 | `OPTIONAL_AXES` in `src/uzh_crawler/taxonomy.py`; changed afterwards by an `update` of the axis, like any other |
| Where its terms come from | The protocol, then the units a run names | The key words the semanticer gives to documents, grown into a tree by each run ([Semanticer](semanticer.md)) |

A run infers hundreds of themes, most of them carried by a handful of pages and different from one run to the next. The reference keeps what holds across runs: the first two levels of that tree. A theme is a subject ("Admission", "Climate"), not a unit and not a kind of document; its definition says which pages carry it and names two or three typical subjects.

```bash
.venv/bin/python -m uzh_crawler taxonomy tree --axis themes
```

### The organisation axis is the whole university

Four axes grow from what crawls find: three of the protocol and `themes`. The `organisation` axis is different since version 1.2.0: it is a complete organisation chart, whether or not a run has pages of a unit. Read the diagram from top to bottom; each box is a level of the tree.

```mermaid
flowchart TB
    uni["universitaet"] --> lead["Governing bodies<br/>Universitätsrat, Universitätsleitung, Senat, Stände, commissions"]
    uni --> central["services_centraux<br/>Rektorat, Prorektorate, Direktionen and their divisions"]
    uni --> fac["fakultaeten<br/>the seven faculties"]
    uni --> cross["structures_transversales<br/>UFSP, competence centres, NCCR, associated institutes, hospitals, museums"]
    fac --> unit["Institutes, seminars, departments, clinics, centres"]
    fac --> body["Bodies and offices of the faculty<br/>Dekanat, Fakultätsvorstand …"]
    unit --> sub["Sub-units the faculty lists"]
    unit --> prog["Study programmes the unit is responsible for<br/>bachelor_…, master_…, doktorat_…"]
    fac --> prog
```

| What | How it is recorded |
| --- | --- |
| A unit | Its German name as id, the official names in `labels`, abbreviations in `alt_labels`, a definition, its own page in `sources` |
| A study programme | A node under the unit responsible for it, or under the faculty when no single unit is; one node per programme and level, its id starting with `bachelor_`, `master_`, `doktorat_` |
| The people in charge | `roles` on the unit: the functions (dean, director, head of studies), never a name |
| A unit two faculties share | One node, under the faculty that leads it; the definition names the other |

The 925 nodes of this consolidation were read on uzh.ch on 2026-12-01, one research file per faculty (`runs/org-research/`, not in git, with the scraped pages in `runs/org-<faculty>/`), and accepted together on the user's decision. French labels, and English ones where a unit has no English page, are translations. Where no page names the unit responsible for a programme, its place is inferred from the institute that presents it; the research files list these cases under `gaps`.

The top of the file carries `version`, `modified` (the date of the last accepted change) and `uri_base`, the start of every node's URI.

### The life of a node

A node is always in one status. The diagram reads from left to right: a node is born `seed` or `accepted`, and may later be retired.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> seed: in the first skeleton
    [*] --> proposed: taxonomy propose
    proposed --> accepted: taxonomy accept
    proposed --> [*]: taxonomy reject
    seed --> deprecated: deprecate accepted
    accepted --> deprecated: deprecate accepted
```

| Status | Meaning | Active |
| --- | --- | --- |
| `seed` | From the protocol that started the taxonomy, not yet checked on a page | yes |
| `proposed` | Waiting in `taxonomy.proposals.json`; not in the taxonomy yet | no |
| `accepted` | Proposed from a crawl and accepted by a person | yes |
| `deprecated` | Retired. It stays in the file so that what used it keeps its meaning | no |

## The rules

A taxonomy is only useful while each node means one thing, sits in one place, and keeps its name. The rules below say how. Most come from three references, listed at the end of this page: the W3C SKOS Reference, the quality checks of qSKOS, and the ANSI/NISO Z39.19 standard for controlled vocabularies.

There are two kinds. **Checked rules** are verified by code on every `taxonomy check`, `propose` and `accept`. **Editorial rules** need judgement: Taxon applies them when it writes a proposal, and the person who decides checks them.

### Checked by the code

An `error` blocks the change. A `warning` is printed and does not.

| Rule | Level | What it requires | Source |
| --- | --- | --- | --- |
| `axes-required` | error | The four axes of the protocol exist, each once, and every axis is a known one | Contract of the file |
| `version-format` | error | `version` is `MAJOR.MINOR.PATCH` | Semantic versioning |
| `uri-base` | error | `uri_base` is an http(s) URI ending in `/` or `#` | SKOS: concepts are named by URIs |
| `fields-known` | error | A node has only the fields above; its texts only `de`, `fr`, `en` | Catches typos such as `defintion` |
| `id-format` | error | An id is lower case letters and digits joined by `_` | Stable, readable URIs |
| `id-unique` | error | An id appears once in the file and is not an axis id | SKOS: one URI, one concept |
| `parent-known` | error | A parent is a node of the same axis | One tree per axis |
| `hierarchy-cycle` | error | Following the parents never leads back to the node | qSKOS: cyclic hierarchical relations |
| `labels-complete` | error | A label in each language, for nodes and axes, not blank, no control characters | qSKOS: missing labels, incomplete language coverage |
| `definition-complete` | error | A definition in each language, for nodes and axes | qSKOS: undocumented concepts |
| `label-unique` | error | Two active nodes of an axis never share a label in one language | qSKOS: overlapping labels |
| `labels-disjoint` | error | An alternative label is not the node's own label, nor repeated | SKOS integrity condition S13 |
| `status-known` | error | The status is explained in `status_legend` | |
| `replacement-valid` | error | Only a retired node has `replaced_by`, naming active nodes of the same axis | Z39.19 §11.3.2.1 |
| `deprecated-parent` | error | An active node never hangs under a retired one | |
| `axis-active` | error | Every axis keeps at least one active node | Classification needs a choice |
| `alt-label-clash` | warning | An alternative label is not the label of another node of the axis | Z39.19 §5.3.1: ambiguity |
| `sources-present` | warning | An accepted node names a source page | Z39.19 §5.3.5: warrant |

For example, proposing to move `fakultaeten` under `mnf` is refused, because the two would be each other's parent:

```text
fakultaeten (move): error: hierarchy-cycle: fakultaeten: its parents lead back to it
fakultaeten (move): error: hierarchy-cycle: mnf: its parents lead back to it
propose: refused, nothing was written
```

### Editorial rules

1. **One node, one concept, one id for ever.** The id is never renamed and never given to another concept, even after the node is retired. A better name goes into `labels`; a wrong concept is retired and a new node is added.
2. **Warrant.** A node enters because pages need it, not because it might exist: several pages of a run fell back to a broader node (*literary warrant*), and the unit's own page shows its official name (*organizational warrant*) (Z39.19 §5.3.5).
3. **The parent passes the "all and some" test.** Every page about the child is, by definition, about the parent: every Philosophisches Seminar is part of the Philosophische Fakultät. All the children of one parent share the same relation to it, "is a kind of" or "is part of" (Z39.19 §8.3).
4. **Siblings do not overlap** on `organisation` and `types_document`: a page must fit one sibling only. When two could be confused, a `scope_note` says where the line runs (Z39.19 §6.2.2).
5. **Labels are official names**, in each language as the unit's own pages give them. Abbreviations and other names go to `alt_labels`, so that `taxonomy find MNF` and `taxonomy hints` recognise them.
6. **A definition is one sentence** that says what the node is and where it sits, in the style of the existing nodes.
7. **Retire, never delete.** A node that is wrong, merged or split is deprecated, with the nodes that replace it in `replaced_by`. What used it then still explains itself (Z39.19 §11.3.2.1).
8. **Every change has a reason and a person decides.** A proposal says why, with example pages. Only a person accepts it, and only by naming its id (Z39.19 §11.3.1).
9. **Every decision is recorded**, accepted or rejected, with its date and reason. A rejected idea is recalled when it is proposed again (Z39.19 §11.3.2.2).
10. **Group changes.** A batch of changes accepted at once makes one new version, not ten.
11. **One parent per node.** The taxonomy has a single hierarchy per axis, so each node has one path from the top. SKOS allows several parents; this taxonomy deliberately does not.

## How a change travels

A change is first a **proposal**, then a **decision**. The diagram reads from top to bottom.

```mermaid
sequenceDiagram
    participant T as Taxon
    participant G as taxonomy command
    participant P as Person
    T->>G: taxonomy propose (one JSON change)
    G->>G: try it on a copy, run every rule
    G-->>T: refused with the reasons, or added to taxonomy.proposals.json
    T->>P: table of pending proposals
    P->>T: "accept philosophisches_seminar"
    T->>G: taxonomy accept philosophisches_seminar
    G->>G: apply, raise the version, write the history
```

### The four kinds of change

Each proposal is one JSON object about one node, or about the texts of one axis. It has a `change`, a `reason`, optional `evidence` URLs, and the fields of its kind.

**Add** a node. The new id must never have existed. Its `sources` must name at least one page.

```json
{
  "change": "add",
  "axis": "organisation",
  "node": {
    "id": "philosophisches_seminar",
    "parent": "philosophische",
    "labels": {"de": "Philosophisches Seminar", "fr": "Séminaire de philosophie", "en": "Department of Philosophy"},
    "definition": {"de": "…", "fr": "…", "en": "…"},
    "sources": ["https://www.philosophie.uzh.ch/"]
  },
  "reason": "34 pages of runs/phil fell back to philosophische",
  "evidence": ["https://www.philosophie.uzh.ch/de/studium.html"]
}
```

**Update** the texts of a node: `labels`, `alt_labels`, `definition`, `scope_note`, `sources` or `roles`. Only the languages given change; the others stay. An empty value removes that language. `sources` and `roles` are lists and are replaced whole:

```json
{"change": "update", "id": "mnf", "set": {"roles": [{"labels": {"de": "Dekan", "fr": "Doyen", "en": "Dean"}, "source": "https://www.mnf.uzh.ch/de/fakultaet.html"}]}, "reason": "The faculty page lists its leadership"}
```

```json
{"change": "update", "id": "mnf", "set": {"alt_labels": {"de": ["MNF"]}}, "reason": "Pages and summaries call the faculty MNF"}
```

The same change works on an **axis**, for its `labels` and its `definition`. An axis has no other change: its id and its existence are fixed.

```json
{"change": "update", "id": "publics", "set": {"definition": {"en": "Whom a page is for."}}, "reason": "Shorter"}
```

**Move** a node under another parent of the same axis, or to the top with `"parent": null`. Its children move with it.

```json
{"change": "move", "id": "dsi", "parent": "services_centraux", "reason": "…"}
```

**Deprecate** a node. It stays in the file, is no longer active, and points to its successors. Its children must be moved first: a proposal that moves them can come earlier in the same batch.

```json
{"change": "deprecate", "id": "fachbereich", "replaced_by": ["departement"], "reason": "Fachbereich and Departement name the same kind of unit on UZH pages"}
```

### What each step does

- **`taxonomy propose [FILE]`** reads one change, or a list of them, from a file or from standard input. It tries each on a copy of the taxonomy with the pending proposals already applied, and runs every checked rule. Only the problems that the new change brings count against it. If any change is refused, nothing is written. There is one pending proposal per node or axis at a time.
- **`taxonomy pending`** lists what waits for a decision.
- **`taxonomy accept ID…`** applies the proposals for those ids, in the order of the file. Either all of them pass the rules again and are written, or none is. It raises the version, sets `modified`, removes them from the pending file and writes one history line each. A child can be accepted only with its parent, or after it.
- **`taxonomy reject ID… --reason TEXT`** removes proposals and keeps the reason in the history. The taxonomy and its version do not change.

```text
$ python -m uzh_crawler taxonomy accept philosophisches_seminar fachbereich mnf
accepted: philosophisches_seminar (add)
accepted: fachbereich (deprecate)
accepted: mnf (update)
version: 1.0.0 -> 2.0.0
```

## Versions

The version follows semantic versioning: `MAJOR.MINOR.PATCH`. Which part rises depends on what the change can do to those who use the ids. A batch raises the highest part among its changes.

| Change | Part | Why |
| --- | --- | --- |
| `deprecate` | major, `1.4.2 → 2.0.0` | An id that was active is retired: whoever uses it must move |
| `add`, `move` | minor, `1.4.2 → 1.5.0` | Every id stays valid; the tree gains a node or a new shape |
| `update` | patch, `1.4.2 → 1.4.3` | Only texts change |

## History

`taxonomy.history.jsonl` has one JSON object per line. Lines are only ever added; git shows who added each one. Accepting the `add` above, for example, writes:

```json
{"version": "1.1.0", "date": "2026-12-02", "change": "add", "id": "philosophisches_seminar", "axis": "organisation", "after": {"id": "philosophisches_seminar", "…": "…"}, "reason": "34 pages of runs/phil fell back to philosophische", "evidence": ["https://www.philosophie.uzh.ch/de/studium.html"]}
```

An `update`, `move` or `deprecate` line also has `before`, so a change can be understood, and undone by a new proposal, without reading git. A `reject` line keeps the whole proposal. The first line, `init`, marks version 1.0.0.

`taxonomy history` prints the lines, and `taxonomy history mnf` those of one id. The id of a rejected proposal works too, although no node has it: `taxonomy history hallenzuteilung` prints why it was turned down. After the `update` of `mnf` shown above, the whole history reads:

```text
1.0.0  2026-11-27  init       -: Version numbering starts: 66 seed nodes in 4 axes, taken from the uzh-metadata-explorer protocol.
1.0.1  2026-12-02  update     mnf: Pages and summaries call the faculty MNF
```

## Reading the taxonomy

The reading commands answer in plain text for a person; `--json` gives the same content to a program or a model.

| Command | Answers | Options |
| --- | --- | --- |
| `taxonomy tree` | The tree of each axis, with each node's status | `--axis`, `--lang`, `--deprecated` |
| `taxonomy show ID` | Everything about one node: path from the top, children, labels, definition, sources, history, a pending proposal. For an axis: its texts, top nodes, history, a pending proposal | |
| `taxonomy find WORD…` | Nodes whose id or labels hold the words | `--lang` |
| `taxonomy pending` | Proposals waiting for a decision | |
| `taxonomy history [ID]` | Decisions, of one node, axis or rejected proposal, or of all | |

```text
$ python -m uzh_crawler taxonomy tree --axis publics
Taxonomie du web UZH — version 1.4.0

publics — Publics (10 active, 0 deprecated)
  studierende — Étudiants [seed]
    studierende_bachelor — Étudiants bachelor [seed]
    studierende_master — Étudiants master [seed]
  doktorierende — Doctorants [seed]
  …
```

`find` ignores case, accents and punctuation, so `Universitat Zurich` finds `Universität Zürich`. It ranks the matches: the whole label first, then every word inside the id or a label, then inside the definition, and last a word that shares its first six letters with a label word, so that `philosophie` finds `Philosophische Fakultät`.

```text
$ python -m uzh_crawler taxonomy find MNF
mnf  organisation  Faculté des sciences  [seed]  (id)
```

`taxonomy check` verifies every checked rule on the taxonomy, then on the pending proposals. It ends with a summary:

```text
taxonomy: ok — version 1.4.0, 1120 nodes (66 seed, 1054 accepted), 0 pending, 0 errors, 0 warnings
```

## Exports

An export is computed from `taxonomy.json` and its history. It is printed on standard output, or written to the file given with `--output`. Nodes come in tree order, axis by axis.

| Command | Gives | For |
| --- | --- | --- |
| `taxonomy export --format csv` | One row per node: axis, id, URI, parent, path, depth, status, labels, alternative labels, definitions and scope notes in three languages, sources, replacements | A spreadsheet |
| `taxonomy export --format json` | Each axis with its nodes, each node with its URI, path and children, then the history | Another program |
| `taxonomy export --format md` | A document: a nested list per axis, retired nodes, statuses, history. In the language of `--lang` | A person |
| `taxonomy export --format ttl` | SKOS in Turtle: each axis a `skos:ConceptScheme`, each node a `skos:Concept` | Taxonomy and linked-data tools (Skosmos, VocBench, qSKOS) |

```bash
python -m uzh_crawler taxonomy export --format md --lang de --output taxonomie.md
python -m uzh_crawler taxonomy export --format ttl --output taxonomy.ttl
```

In CSV, lists are joined with ` | ` and the path with ` > `. The file is UTF-8 with a header row.

In Turtle, a node reads like this:

```turtle
tx:fachbereich a skos:Concept ;
    skos:inScheme tx:organisation ;
    skos:notation "fachbereich" ;
    skos:prefLabel "Fachbereich"@de, "Domaine"@fr, "Subject area"@en ;
    skos:definition "…"@de, "…"@fr, "…"@en ;
    skos:changeNote "2.0.0 (2026-11-27) deprecate: Fachbereich and Departement name the same kind of unit on UZH pages."@en ;
    owl:deprecated true ;
    dct:isReplacedBy tx:departement .
```

The accepted changes of a node, or of an axis, are its `skos:changeNote`. A retired node stays a concept, marked `owl:deprecated`, with `dct:isReplacedBy`, and leaves the hierarchy: no `skos:broader`, `skos:narrower` or top concept. Every `skos:broader` has its `skos:narrower` in the other direction. The test suite parses the export with `rdflib`, installed by `pip install -e ".[dev]"`, and checks both.

A node's URI is `uri_base` followed by its id: today `https://github.com/alogean/uzh_data_crawler/blob/taxonomie-uzh/taxonomy.json#mnf`. The base can be changed until the URIs are used outside this repository; after that it stays, like the ids.

## Hints from a run

`taxonomy hints --out RUN` starts most `add` proposals. The [semanticer](semanticer.md) writes the taxonomy of a run, whose `organisation` axis holds every unit and partner the documents name. The command lists them, most frequent first, and prints JSON, for example:

```json
[
  {
    "unit": "Institut für Betriebswirtschaftslehre",
    "other_names": ["IBW"],
    "under": ["Facultés", "Faculté des sciences économiques"],
    "pages": 9,
    "hosts": {"www.oec.uzh.ch": 9},
    "examples": ["https://www.oec.uzh.ch/de/studies.html"],
    "matches": []
  }
]
```

`matches` lists the nodes of `taxonomy.json` whose label or alternative label is one of those names. A match means the node exists already. Units outside the UZH are in the list too: they are partners, not candidates.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Done. For `check`: no error, warnings may be printed |
| `1` | A file is missing or unreadable, an id is unknown, or no proposal is pending for it |
| `2` | Refused: `check` found an error, `propose` or `accept` broke a rule, or `find` found nothing |

## Keeping this page current

The test file [`tests/test_gate_docs.py`](../tests/test_gate_docs.py) fails when a command, a checked rule, an export format or a kind of change exists in the code without being named on this page and in the `taxon-gate` skill. It checks names, not meanings: whoever changes the behaviour also rewrites the sentences that describe it.

The code is in [`src/uzh_crawler/gate/`](../src/uzh_crawler/gate/): `store.py` (files, versions), `checks.py` (the checked rules), `changes.py` (proposals, accept, reject), `read.py`, `export.py`, `hints.py`, and `commands.py` for the command line.

## Sources

- W3C, [SKOS Simple Knowledge Organization System Reference](https://www.w3.org/TR/skos-reference/) (2009): the data model, the integrity conditions (S13, S14, S27), the documentation properties.
- C. Mader, [qSKOS quality issues](https://github.com/cmader/qSKOS/wiki/Quality-Issues), and C. Mader, B. Haslhofer, A. Isaac, [Finding Quality Issues in SKOS Vocabularies](https://arxiv.org/abs/1206.1339) (2012): the catalogue of structural and labelling problems.
- NISO, [ANSI/NISO Z39.19-2005 (R2010), Guidelines for the Construction, Format, and Management of Monolingual Controlled Vocabularies](https://groups.niso.org/higherlogic/ws/public/download/6484/): warrant (§5.3.5), scope and history notes (§6.2), hierarchical relationships and the all-and-some test (§8.3), maintenance, deletion and history of changes (§11.3).
- J. Neubert, [proposal for deprecating concepts in SKOS](https://lists.w3.org/Archives/Public/public-lod/2010Mar/0271.html) (2010): `owl:deprecated` with `dct:isReplacedBy`, version information on the scheme rather than on each concept.
- [Semantic Versioning 2.0.0](https://semver.org/).
