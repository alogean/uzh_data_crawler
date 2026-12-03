# Dashboard

This page explains the dashboard in [`browser/`](../browser/), titled "Taxonomie askUZH" ("askUZH Taxonomy" in English): what its six tabs show, what the Export tab writes, how to load a run into it, and how its files are organised. At the end you can open it on your own run.

```bash
python -m uzh_crawler dashboard --out runs/studiverse --name askUZH    # prepare the run
python -m http.server 8000                                             # from the repository root
# then open http://localhost:8000/browser/
```

The dashboard is a static page: plain HTML, CSS and JavaScript, with no build step and no server of its own. It must be opened through a web server, because a browser does not let a page opened as a file read other files.

## The page

The top of the page is the same on every tab. Read the diagram from top to bottom: the masthead and the bar stay, the bar chooses the tab below.

```mermaid
flowchart TB
    mast["Masthead<br/>title, figures of the run,<br/>mosaic: one square per document"]
    bar["Sticky bar<br/>six tabs, search box, active filters"]
    mast --> bar
    bar --> cat["Catalogue"]
    bar --> stats["Statistics"]
    bar --> taxo["Taxonomy"]
    bar --> val["Validation"]
    bar --> docu["Documentation"]
    bar --> exp["Export"]
```

| Tab | Shows | Reads |
| --- | --- | --- |
| Catalogue | Every document of a run as a card; a sheet with its classification, summary, content and metadata | `browser/run/` |
| Statistics | Figures and bars for the current selection, a cross table | `browser/run/run.json` |
| Taxonomy | The reference taxonomy as a tree to walk through, with the sheet of each term | `taxonomy.json`, `taxonomy.history.jsonl`, `browser/run/run.json` |
| Validation | The tags of a run compared with a catalogue filled in by hand: the note, the method, every row | `browser/validation/validation.json` |
| Documentation | How the taxonomy is made, with the figures of the loaded run, and where the code is | The same files |
| Export | The taxonomy and the catalogue as Excel, JSON or SKOS Turtle | The same files, and `browser/run/summaries.json` |

The page exists in French, German and English (buttons at the top right), and in a light and a dark theme. The language buttons switch everything a model wrote as well: titles, summaries, key words and inferred terms, when the run was translated ([Loading a run](#loading-a-run)). Three things keep their own language: the extracted content of a document (the language of the document), names of units and degrees, and the reasons in the history of decisions (English).

**The selection.** The search box and the filters define one selection of documents, shared by all tabs. The filters in force appear as chips in the bar, where each can be removed. The mosaic shows it too: squares outside the selection turn pale.

**Colours.** A colour stands for a first-level term of an axis. On each axis, the nine terms with the most documents get a colour and the others are grey. The select above the mosaic chooses the axis that colours the mosaic and the cards.

The `organisation` axis is the exception, because its first level is one term, the university. There a colour stands for a faculty or for the central services:

| Colour | Stands for |
| --- | --- |
| One of eight colours | Each faculty and the central services, by number of documents |
| Slate | The other units of the university: its bodies, its cross-faculty structures |
| Grey | Terms the reference does not know ("Not in the reference") |

A document that carries several organisation terms takes the colour of the first one that lies in a faculty or in the central services. The legend under the mosaic then counts each document once, under the colour of its square.

**The tabs.** The open tab is filled with the accent colour; on a narrow screen the row of tabs scrolls sideways and brings the open tab into view.

### Catalogue

The left column narrows the list, a card opens the sheet of a document.

```mermaid
flowchart LR
    entry["Entry point<br/>one sub-domain, or all"] --> folders["Folders<br/>of the chosen site"]
    entry --> list["Cards"]
    folders --> list
    terms["askUZH Taxonomy<br/>five axes of the run's tree"] --> list
    search["Search box"] --> list
    list --> doc["Sheet of a document"]
    doc -. "click a term" .-> terms
    doc -. "Show in the taxonomy" .-> taxo["Taxonomy tab"]
```

- **Entry point.** One row per sub-domain of the run, with the unit that owns it and its number of documents. `www.phil.uzh.ch` and `phil.uzh.ch` are one site. Choosing a site shows its folders below it; a folder narrows the list further.
- **askUZH Taxonomy.** Five axes. Each opens into its tree; a number says how many documents of the selection carry the term or a term below it. Choosing several terms keeps the documents that carry all of them.
  - `organisation` is the reference axis of `taxonomy.json`, whole: every unit and study programme of the university is listed, also those without a document (count 0). The page replaces each organisation term of the run by the reference node that has its id or one of its names; the terms the reference does not know (partners outside the UZH, groupings, tools) stay under one extra node, "Not in the reference".
  - The four other axes are those of the run's inferred taxonomy; terms no document of the selection carries are hidden.
- **A card** shows the first term of the document on the colouring axis, its title, the first paragraph of its summary, its document type and study level, and its site.
- **The sheet** opens on the right: address, summary, the terms on each axis, the key words exactly as the model wrote them, the extracted content (loaded when you open it), and the metadata of the crawl. The arrows, or the left and right keys, go to the previous and next document of the list.

The folders are not the raw URL path. Two rules make them readable:

| Document | Its place | Why |
| --- | --- | --- |
| `…/dam/jcr:0ee2…/Guide.pdf`, linked from `…/en/studies/master.html` | `en/studies/master/` | A file of the media library has a path that says nothing; the page that links to it says where it belongs |
| `…/en/studies.html`, when `en/studies/` holds other documents | `en/studies/`, marked as the page of the folder | A page and the folder of its sub-pages are one place |

### Statistics

Everything here counts the current selection. Five figures open the tab. Then come the terms of one axis (first level, then the terms below each), the first level of all five axes, a table that crosses one axis with a site, a format, a text size or another axis, and the attributes of the crawl. A document can carry several terms of one axis, so bars add up to more than the total. A click on a bar or a cell filters; a second click on a bar removes the filter.

### Taxonomy

This tab shows one taxonomy: the reference, [`taxonomy.json`](../taxonomy.json), the consolidated result that a person accepted proposal by proposal. The taxonomy a run infers is working material; it is used by the Catalogue and the Statistics, and is not shown here. Its themes are the exception since version 1.4.0: their first two levels were accepted into the reference as the `themes` axis ([Taxonomy management](taxonomy.md#the-themes-axis)), while the Catalogue goes on filtering by the run's own, deeper themes.

The whole taxonomy is one tree. Read the diagram from left to right, as the page draws it: the taxonomy at the top, its five axes below it, the terms of each axis below that.

```mermaid
flowchart LR
    root["askUZH taxonomy"] --> org["Organisation<br/>961 terms"]
    root --> pub["Publics<br/>10 terms"]
    root --> typ["Types de documents<br/>32 terms"]
    root --> off["Offre d'études<br/>9 terms"]
    root --> the["Thèmes<br/>108 terms"]
    org --> uni["Université de Zurich"] --> fac["Facultés"] --> wwf["Faculté des sciences économiques"] --> more["…"]
```

- **The band** above the tree draws the five axes (top row) and their first level (bottom row): the width of a block is the number of terms below it. On `organisation`, whose first level is the university alone, the bottom row starts one level lower.
- **The tree** opens on its first level: the taxonomy and its five axes, folded. It unfolds from left to right. A box is a term; a line links it to its sub-terms; the number in a box says how many sub-terms it has, with `+` when they are folded and `−` when they are shown. The top box and the axes show their number of terms. A click on a box selects it and unfolds it; a second click folds it. The path from the top to the selected box is drawn in black. The tree scrolls in both directions.
- **Three buttons** unfold one more level, unfold everything, or fold back to the top box. The search box jumps to a term by any of its names and unfolds the way to it.
- **With the keyboard**, the arrow keys walk the tree: right unfolds a box or goes to its first sub-term, left folds it or goes to its parent, up and down go to the previous and next visible box.
- **Colours** are those of the mosaic: on `organisation`, one colour per faculty and one for the central services.

The sheet on the right follows the selection. For the top box it lists the axes with their definitions; for an axis, its definition in three languages. For a term: the label and the definition in three languages, the other names, the scope note, the functions in the unit, the status, the source pages and the history of decisions. When a run is loaded and one of its terms is the same term (same id on `organisation`, same name on the other axes), the sheet also lists the documents of the selection that carry it, with a button that filters the Catalogue.

An address written for the earlier two-source tab, `#taxonomy/run/<node>`, opens the reference term of the same name when there is one.

### Validation

How far can the tags be trusted? This tab answers with one experiment: 511 pages a person described by hand, tagged again by the system, and compared field by field ([Validation](validation.md) explains the method). It has its own data and ignores the selection of the other tabs.

From top to bottom:

| Part | Shows |
| --- | --- |
| The note | The note out of 100 and a bar cut into five fields. Each field is as wide as its weight and filled as far as it agrees with the catalogue, so the filled part of the bar is the note |
| The method | The four steps with their figures, a diagram of which catalogue column is compared with which axis and how, and the three verdicts |
| One square per row | The 511 rows of the catalogue, coloured by the state of their page (tagged, dead link, external site…) or by the verdict of one field. A click on a square opens its row in the table |
| Agreement, field by field | One stacked bar per field, then per `scope` and per `topic`: exact, partial, wrong. A click on a bar filters the table |
| The correspondence tables | Which terms of the run count as exact or partial for each value of the catalogue |
| All rows | The whole catalogue as a table: search, four filters, sortable columns, a CSV download of the rows shown. A click on a row puts the manual value and the terms found side by side, field by field |

Exact is blue with a check mark, partial amber with `≈`, wrong red with a cross: the mark carries the verdict as well as the colour. The terms of the run stay in French, the language the model wrote them in.

The data is `browser/validation/validation.json`. Write it with:

```bash
.venv/bin/python benchmarks/catalogue_validation.py --dest browser/validation
```

### Documentation

A page for a first-time visitor: the five steps from a site to the taxonomy with the figures of the loaded run, the difference between the two taxonomies, the rules of the reference, the limits to keep in mind (among them what the Validation and Taxonomy tabs show), and the commands to repeat the work from the GitHub repository.

### Export

Tick what the file must contain, then download it in one of three formats. The files are built in the browser; nothing is sent anywhere.

| Content | What it is |
| --- | --- |
| Catalogue | One entry per document, either all of them or the current selection; optionally with the full summaries |
| Taxonomy inferred from the run | The five axes and their terms, with the number of documents of each |
| Reference taxonomy | `taxonomy.json`: labels and definitions in three languages |

| Format | File | Inside |
| --- | --- | --- |
| Excel | `askuzh-taxonomy-<date>.xlsx` | One sheet per content (`Catalogue`, `Run taxonomy`, `Reference taxonomy`) and a sheet `About`. Headers are in English, titles, summaries and terms in the language of the page; the first row is frozen and has a filter |
| JSON | `askuzh-taxonomy-<date>.json` | `reference_taxonomy` as in `taxonomy.json`, `run`, `inferred_taxonomy`, and `catalogue`, where each document lists its terms per axis with their id, label and path |
| SKOS / Turtle | `askuzh-taxonomy-<date>.ttl` | Each axis a `skos:ConceptScheme`, each term a `skos:Concept`, each document a `foaf:Document` linked to its terms by `dct:subject` |

In the Turtle file the reference taxonomy is written as `taxonomy export --format ttl` writes it, under the prefix `tx:`. The terms of the run have no published address, so they get the prefix `run:`, a `urn:askuzh:run:<name>:` identifier. To export the reference taxonomy alone, with the checks of the gate, use the command ([Taxonomy management](taxonomy.md)).

## Loading a run

`dashboard` copies what the page shows from a run directory into `browser/run/`. The run must have been through the semanticer.

```text
$ python -m uzh_crawler translate --out runs/studiverse      # once, and again after a new semanticer pass
$ python -m uzh_crawler dashboard --out runs/studiverse --name askUZH
dashboard: 1105 documents, 6 sites, 804 nodes -> browser/run
```

| Written | Content |
| --- | --- |
| `browser/run/run.json` | The run and its name, its sites, every `tagged` document with its metadata, its folders, the first paragraph of its summary and the ids of its nodes, and the axes of `infered_taxonomy.json` |
| `browser/run/s/<id>.md` | The summary of each document, without its header |
| `browser/run/c/<id>.md` | The Markdown content of each document, as in `raw/` |
| `browser/run/summaries.json` | Every summary in one file, read by the Export tab when summaries are asked for |
| `browser/run/t/<lang>/<id>.md`, `browser/run/summaries.<lang>.json` | The same summaries in each language `translate` wrote |

`translate` is optional ([Command line](cli.md#translate)). Without it the page still switches its own texts, and shows the titles, summaries and terms in the language of the run, with a note on each sheet. With it, `run.json` also holds the labels, titles and first paragraphs in each language, and the exports follow the language of the page.

`<id>` is the name of the document's file under `raw/`. The page loads `run.json` once, and one summary or one content only when you open it.

`--name` is the name of the run in the exports; without it, the name of the run directory. `--dest` writes somewhere else. Running the command again replaces the previous run: the dashboard shows one run at a time. Run it again after a new semanticer pass or after `infered apply`.

### Publishing

The page is public at <https://alogean.github.io/uzh_data_crawler/browser/>: GitHub Pages serves the branch, so whatever is committed under `browser/` is online a minute after the push.

```bash
python -m uzh_crawler dashboard --out runs/studiverse --name askUZH --no-content
git add browser/run && git commit && git push
```

| Published | Not published |
| --- | --- |
| `run.json`, the summaries in each language (`s/`, `t/`), `summaries*.json`; `validation/validation.json`, the data of the Validation tab | `c/`, the extracted text of the documents: `--no-content` does not write it, and `.gitignore` keeps it out |

On the published page the sheet of a document shows its summary and a link to the original instead of the extracted content. Summaries are a model's text about public pages; they can name people and functional e-mail addresses those pages give. Which run is published, and whether its text is, is the user's decision. Without `browser/run/run.json`, the page opens on the Taxonomy tab with the reference, the Catalogue says that no run is loaded, and the Export tab offers the reference taxonomy only.

## The files

```text
browser/
  index.html     the page: masthead, sticky bar, the six views, the document sheet
  style.css      colours (light and dark), type, layout
  i18n.js        interface texts in fr, de, en, and the Documentation page
  md.js          Markdown to HTML, for summaries and contents
  app.js         data loading, state, filters, masthead, the Catalogue tab, the sheet
  stats.js       the Statistics tab
  taxo.js        the Taxonomy tab: the band, the tree and its layout, the sheet of a term
  validation.i18n.js   the texts of the Validation tab in fr, de, en
  validation.js  the Validation tab: the note, the diagrams, the squares, the table
  docs.js        the Documentation tab
  export.js      the Export tab: the three writers, among them a small .xlsx writer
  assets/        the askUZH icon
  run/           the loaded run (in git without c/, the extracted text)
  validation/    validation.json, the data of the Validation tab
src/uzh_crawler/dashboard.py     the dashboard command
```

Things to know before changing them:

- **Texts from documents are never trusted.** Every value is escaped before it enters the page. `md.js` escapes everything before it adds its own tags, drops images, and keeps only `http`, `https` and `mailto` links. Keep it that way: the content comes from web pages and from a model.
- **Addresses.** `#catalogue`, `#stats`, `#taxonomy`, `#validation`, `#documentation` and `#export` open a tab; `#doc/<id>` opens the sheet of a document; `#taxonomy/ref/<node>` opens a term of the reference. Filters are not in the address.
- **A new interface text** goes into the three languages of `i18n.js`; the texts of the Validation tab are in `validation.i18n.js`. The Documentation page states facts about the pipeline: when a stage changes, reread it against the code.
- **Browsers keep the files for ten minutes.** GitHub Pages lets a browser reuse a script or the style sheet for that long, so a visitor could see the old page after a push. `index.html` therefore names each of them with a version, `taxo.js?v=2026-12-03.3`: after changing a script or `style.css`, raise that version on every line, and the browser fetches the new files as soon as it has the new `index.html`.
- **The exports use no library.** `export.js` writes the `.xlsx` itself, as a zip of XML parts. After changing it, open the file in a spreadsheet program and parse the `.ttl` with an RDF parser.

To check a change, serve the repository, open the page, and look at each tab in both themes and at phone width; the browser console must stay empty. `tests/test_dashboard.py` covers the `dashboard` command, not the page.
