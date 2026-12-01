# Dashboard

This page explains the dashboard in [`browser/`](../browser/): what its three tabs show, how to load a run into it, and how its files are organised. At the end you can open it on your own run.

```bash
python -m uzh_crawler dashboard --out runs/studiverse     # prepare the run
python -m http.server 8000                                # from the repository root
# then open http://localhost:8000/browser/
```

The dashboard is a static page: plain HTML, CSS and JavaScript, with no build step and no server of its own. It must be opened through a web server, because a browser does not let a page opened as a file read other files.

## The three tabs

| Tab | Shows | Reads |
| --- | --- | --- |
| Documents | Every document of a run: where it sits, how it is classified, its summary, its content, its metadata | `browser/run/` |
| Taxonomy | A tree you can walk through, with the sheet of each term | `taxonomy.json`, `taxonomy.history.jsonl`, `browser/run/run.json` |
| Method | How the taxonomy is made, with the figures of the loaded run, and where the code is | The same files |

The interface exists in French, German and English, and in a light and a dark theme. The run's own texts (summaries, inferred terms) stay in the language of the run.

One colour stands for each axis, everywhere: `organisation` blue, `publics` teal, `types_document` violet, `offre_etudes` orange, `themes` green.

### Documents

The tab has three columns. Read the diagram from left to right: the left column narrows the list, the list selects one document, the right column shows it.

```mermaid
flowchart LR
    entry["Entry point<br/>one site, or all"] --> folders["Folders<br/>the site's file tree"]
    entry --> dims["Dimensions<br/>the five axes of the run's taxonomy"]
    folders --> list["List of documents"]
    dims --> list
    search["Search box"] --> list
    list --> doc["One document:<br/>classification, summary,<br/>content, metadata"]
    doc -. "click a term" .-> dims
    doc -. "graph icon" .-> taxo["Taxonomy tab"]
```

- **Entry point.** One row per site of the run, with the unit that owns it and its number of documents. `www.phil.uzh.ch` and `phil.uzh.ch` are one site.
- **Folders** and **Dimensions** are two ways to narrow the same list, and they add up. *Folders* is the file tree of the site. *Dimensions* lists the terms of the run's inferred taxonomy, axis by axis, each with the number of documents left if you pick it. Picking a term keeps the documents tagged with it or with a term below it.
- The filters in force appear as chips above the list, where each can be removed.
- **One document** shows its title and address, then a strip of five columns, one per axis, with its terms and the path above each. Below, three views: the summary, the Markdown content as the scrape extracted it, and the metadata (address, format, dates, where it was discovered, fingerprint, and the key words exactly as the model wrote them).

The file tree is not the raw URL path. Two rules make it readable:

| Document | Its place | Why |
| --- | --- | --- |
| `…/dam/jcr:0ee2…/Guide.pdf`, linked from `…/en/studies/master.html` | `en/studies/master/` | A file of the media library has a path that says nothing; the page that links to it says where it belongs |
| `…/en/studies.html`, when `en/studies/` holds other documents | `en/studies/`, marked as the page of the folder | A page and the folder of its sub-pages are one place |

### Taxonomy

The graph is a tree read from left to right: the taxonomy, its axes, then the terms. Click a term to open what is below it and to read its sheet on the right. Drag to move, scroll to zoom, and use the search box to jump to a term.

Two sources can be drawn:

| Source | File | Its sheet shows |
| --- | --- | --- |
| UZH reference | [`taxonomy.json`](../taxonomy.json) | The label and the definition in three languages, other names, status, source pages, the history of decisions |
| Inferred from the run | `runs/<name>/infered_taxonomy.json` | Other names, narrower terms, where the term comes from, its number of documents, and a button that lists them in the Documents tab |

When a term of the run and a term of the reference carry the same name on the same axis, each sheet links to the other.

### Method

A page for a first-time visitor: the five steps from a site to the taxonomy with the figures of the loaded run, the difference between the two taxonomies, the rules of the reference, the limits to keep in mind, and the commands to repeat the work from the GitHub repository.

## Loading a run

`dashboard` copies what the page shows from a run directory into `browser/run/`. The run must have been through the semanticer.

```text
$ python -m uzh_crawler dashboard --out runs/studiverse
dashboard: 1105 documents, 6 sites, 804 nodes -> browser/run
```

| Written | Content |
| --- | --- |
| `browser/run/run.json` | The run, its sites, every `tagged` document with its metadata, its folders and the ids of its nodes, and the axes of `infered_taxonomy.json` |
| `browser/run/s/<id>.md` | The summary of each document, without its header |
| `browser/run/c/<id>.md` | The Markdown content of each document, as in `raw/` |

`<id>` is the name of the document's file under `raw/`. The page loads `run.json` once, and one summary or one content only when you open it.

`--dest` writes somewhere else. Running the command again replaces the previous run: the dashboard shows one run at a time. Run it again after a new semanticer pass or after `infered apply`.

`browser/run/` is ignored by git: it holds a copy of the documents of a run, and publishing it is a decision of its own. Without it, the Documents tab says that no run is loaded, and the Taxonomy tab still shows the reference.

## The files

```text
browser/
  index.html     the page: top bar and the three views
  style.css      colours (light and dark), type, layout
  i18n.js        interface texts in fr, de, en, and the Method page
  md.js          Markdown to HTML, for summaries and contents
  app.js         data loading, state, routing, the Documents tab
  graph.js       the Taxonomy tab: layout, drawing, the sheets
  method.js      the Method tab
  assets/        the askUZH icon
  run/           the loaded run (not in git)
src/uzh_crawler/dashboard.py     the dashboard command
```

Three things to know before changing them:

- **Texts from documents are never trusted.** `md.js` escapes everything before it adds its own tags, drops images, and keeps only `http`, `https` and `mailto` links. Keep it that way: the content comes from web pages and from a model.
- **Addresses.** `#docs/<id>` opens a document, `#taxo/ref/<node>` and `#taxo/run/<node>` a term, `#method` the Method tab. Filters are not in the address.
- **A new interface text** goes into the three languages of `i18n.js`. The Method page states facts about the pipeline: when a stage changes, reread it against the code.

To check a change, serve the repository, open the page, and look at each tab in both themes and at phone width; the browser console must stay empty. `tests/test_dashboard.py` covers the `dashboard` command, not the page.
