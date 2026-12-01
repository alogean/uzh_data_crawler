# Command line

The entry point is `python -m uzh_crawler` or `uzh-crawler`. Installation and the Ollama setup are in the [README](../README.md). Every command works on one run directory, given with `--out`.

## Commands

| Command | Role | Needs |
| --- | --- | --- |
| `crawl [DOMAIN…]` | Lists every URL of a domain or section | Network |
| `scrape [URL…]` | Downloads URLs, stores the original files, extracts their text | Network |
| `semanticer [URL…]` | Summarizes and tags the scraped documents, then infers the taxonomy of the run | `claude` |
| `infered ACTION` | Reads, checks and corrects `infered_taxonomy.json`, and lists the URLs with it: `tree`, `check`, `apply`, `export` | A run |
| `faq [URL…]` | Says which scraped pages contain an FAQ | Ollama |
| `run [DOMAIN…]` | Chains `crawl`, `scrape` and `semanticer` | All of them |
| `validate` | Checks `crawl.json`, the summaries and `infered_taxonomy.json` | A run |
| `translate` | Translates the titles, summaries, key words and inferred terms of a run into the other languages | `claude` |
| `dashboard` | Copies a run into `browser/run/` for the dashboard | A run read by the semanticer |
| `taxonomy ACTION` | Reads, checks, changes and exports the taxonomy: `tree`, `show`, `find`, `check`, `propose`, `pending`, `accept`, `reject`, `history`, `export`, `hints` | `taxonomy.json` |

```bash
python -m uzh_crawler crawl phil.uzh.ch --out runs/phil --max-pages 0
python -m uzh_crawler scrape --out runs/phil
python -m uzh_crawler semanticer --out runs/phil --lang en
```

`scrape`, `semanticer` and `faq` without URLs work on every page of the run that is ready for that stage and not already done. With URLs they work on those only, and redo them even if a result exists. `scrape URL…` can also start a run directory of its own, without a crawl. `semanticer` accepts only URLs that are already in the run; `faq` accepts only URLs that have a scraped text.

`--verbose` on any command prints debug logs. It goes after the command name.

## crawl

`crawl` needs at least one start point: a `DOMAIN` argument, `--seed`, or `--study-sections`. A `DOMAIN` is a host (`phil.uzh.ch`), a host with a path (`www.oec.uzh.ch/de/studies.html`), or a full URL. It must be under `uzh.ch`.

| Option | Default | Effect |
| --- | --- | --- |
| `--out` | required | Run directory. Its name becomes `run_id` |
| `--seed URL` | | Another way to give a start URL. Can be repeated |
| `--study-sections` | off | Adds the eight study and faculty sections and their prefixes. See [Scope](scope.md) |
| `--max-pages` | `500` | Maximum number of HTML pages read. `0` removes the ceiling |
| `--max-depth` | no limit | Depth of the links followed. Pages at that depth are listed without being read, since their links would not be followed. `0` lists the start URLs and the sitemap URLs and reads nothing |
| `--same-host` | yes | Stays on the start hosts. `www` and the bare host are the same site. This is the default; the flag only states it |
| `--allow-subdomains` | no | Follows any `*.uzh.ch` host. Cannot be combined with `--same-host` |
| `--include-prefix HOST PREFIX` | | Confines a host to a path. Repeat the option |
| `--exclude-path TEXT` | | Skips URLs whose path contains this text. Repeat the option |
| `--no-sitemap` | | Does not read sitemaps; the list comes from links only |
| `--sitemap-only` | | Lists the sitemap URLs and reads no page. The fastest mode |
| `--rate-limit` | `3` | Steady rate, in requests per second and per host. `0` does not wait |
| `--burst` | `20` | Requests a host receives at once before the steady rate applies |
| `--crawl-concurrency` | `20` | Parallel requests |
| `--ignore-robots` | off | Ignores `robots.txt` |

Sitemaps are read by default. The three ways to build the list are compared in [Scope](scope.md#how-the-list-is-built). How fast a crawl is, and why, is in [Crawl performance](crawl-performance.md).

## scrape

| Option | Default | Effect |
| --- | --- | --- |
| `--out` | required | Run directory |
| `--refresh` | off | Also asks again for pages already stored, with a conditional request |
| `--js-fallback` | off | One Playwright pass when the useful text is under 200 characters |
| `--workers` | one per processor | Processes that convert documents to Markdown. `1` converts in the main process. A scrape of fewer than 8 documents never starts workers |
| `--max-pages` | `0` | Maximum number of downloads in this execution. `0` means no ceiling |
| `--rate-limit`, `--burst`, `--crawl-concurrency`, `--ignore-robots` | as for `crawl` | |

The scope of the run is the one recorded by `crawl`; `scrape` has no scope options. Which formats are read, and what their Markdown looks like, is in [Scope](scope.md#what-scrape-stores-and-extracts). How fast a scrape is, and why, is in [Scrape performance](scrape-performance.md).

The HTTP client identifies itself as `askUZH-TaxonomyCrawler/0.1 (+local; research)`, follows redirects, and uses a 60-second timeout. `HTTP_PROXY` and `HTTPS_PROXY` apply to `crawl` and `scrape`. Calls to Ollama ignore them; the `claude` command reads the environment itself.

## semanticer

| Option | Default | Effect |
| --- | --- | --- |
| `--out` | required | Run directory, already scraped |
| `--model` | `claude-haiku-5-5` | The Claude model |
| `--llm-concurrency` | `16` | Calls at the same time |
| `--lang` | `fr` | `fr`, `de` or `en`. Language of the summaries, of the tags and of the taxonomy. With another language than the file's, the taxonomy is made again |
| `--tags-only` | off | Reads the documents and leaves `infered_taxonomy.json` as it is |
| `--rebuild` | off | Makes `infered_taxonomy.json` again from the tags. The former file becomes `infered_taxonomy.previous.json` |

What happens to a document and how the taxonomy grows is in [Semanticer](semanticer.md).

## infered

```bash
python -m uzh_crawler infered tree --out runs/oec --axis themes --min-documents 5
python -m uzh_crawler infered check --out runs/oec
python -m uzh_crawler infered apply --out runs/oec --file changes.json
python -m uzh_crawler infered export --out runs/oec --format csv --output oec.csv
```

`tree` takes `--axis` and `--min-documents`. `apply` reads a JSON list of changes from `--file` or from standard input. `export` takes `--format csv` (default) or `json`, and `--output`; without it the text goes to standard output. The changes are described in [Semanticer](semanticer.md#correcting-it).

## faq

```bash
python -m uzh_crawler faq --out runs/int
python -m uzh_crawler faq https://www.int.uzh.ch/de/in/faq.html --out runs/int
```

| Option | Default | |
| --- | --- | --- |
| `--out` | required | Run directory, already scraped |
| `--model` | `qwen3.5:9b` | The model that answers yes or no |
| `--ollama-url` | `http://localhost:11434` | |
| `--llm-concurrency` | `4` | Parallel model calls |

How a page is judged, and the files written, are in [FAQ explorer](faq.md).

## run

`run` accepts the options of the three stages. It is the same as running `crawl`, `scrape` and `semanticer` in turn on one directory, with one difference: its `--max-pages` (500 by default) caps the pages read by the crawl and, separately, the downloads of the scrape. Pass `--max-pages 0` for a complete run.

## translate

The semanticer writes in one language (`--lang`, French by default). `translate` asks the same Claude model for the two other languages, so that the dashboard can show a run entirely in French, German or English.

```bash
python -m uzh_crawler translate --out runs/studiverse              # the two other languages
python -m uzh_crawler translate --out runs/studiverse --langs de   # one of them
```

For each target language it writes `runs/<name>/translations/<lang>/`:

| File | Content |
| --- | --- |
| `labels.json` | Node id of `infered_taxonomy.json` → its label |
| `keywords.json` | A key word as the semanticer wrote it → its translation |
| `docs/<id>.md` | The title of a document on the first line, then its summary |
| `docs.json` | Document id → fingerprint of the summary that was translated |

What is translated and what is not:

| Text | Translated |
| --- | --- |
| Titles and summaries of the documents, their key words | Yes, one call per document and per language; key words 80 per call |
| Labels of the inferred terms | Yes, 80 per call. The other names of a term are sent with it, because the official name in the target language is often among them |
| Proper names: a unit, a degree, a regulation named in German or English | Kept as the university writes them |
| The extracted content of a document | No: it stays in the language of the document |
| `infered_taxonomy.json` and the summaries under `summaries/` | Not changed: the translations live beside them |

The command resumes: a term or a summary already translated, whose source did not change, is not sent again. It prints one progress line per call and ends with `translate: <n> translated, <n> already done, <n> failed`. Exit code 2 means some calls failed; run it again. `--model` and `--llm-concurrency` work as for `semanticer`. Run `dashboard` afterwards: it picks the translations up.

A translation is a model's output, like a summary: it can be wrong.

## dashboard

```bash
python -m uzh_crawler dashboard --out runs/studiverse --name askUZH
```

Writes `run.json`, `summaries.json`, the translations when `translate` was run, the summaries and the contents of the `tagged` documents to `browser/run/`, or to the folder given with `--dest`, and prints `dashboard: <n> documents, <n> sites, <n> nodes -> <folder>`. It replaces what a previous run left there. `--name` is the name the exports give to the run; without it, the name of the run directory. `--no-content` leaves the extracted text of the documents out (no `c/` folder): use it for the copy that is published, where the page sends the reader to the original instead. What the page does with these files is in [Dashboard](dashboard.md).

## taxonomy

```bash
python -m uzh_crawler taxonomy tree --axis organisation
python -m uzh_crawler taxonomy hints --out runs/phil
python -m uzh_crawler taxonomy propose < change.json
python -m uzh_crawler taxonomy accept philosophisches_seminar
python -m uzh_crawler taxonomy export --format csv --output taxonomy.csv
```

Every action takes `--taxonomy` (default `taxonomy.json`) and works on the two files beside it, `taxonomy.proposals.json` and `taxonomy.history.jsonl`. The actions, the rules they apply and their outputs are in [Taxonomy management](taxonomy.md).

## Progress output

Progress is written to standard error, one line at a time, with the elapsed time and an estimate of the time left. Standard output carries only `validate: ok` and the answers of the `taxonomy` command; its refusals and warnings go to standard error.

```text
[crawl] 1 URL de départ · profondeur libre · sans plafond · écoulé 0s
[crawl 12/340] · lu · https://www.phil.uzh.ch/de/studium.html · écoulé 14s · reste ~6min 12s
[crawl] 512 URL dans urls.txt · écoulé 3min 02s
[scrape 40/512] · fetched · https://www.phil.uzh.ch/dam/jcr:…/Wegleitung.pdf · écoulé 21s · reste ~4min 08s
[semanticer 3/120] · tags · https://www.phil.uzh.ch/de/studium.html · écoulé 4s · reste ~2min 36s
[taxonomie 3/28] · themes · 20 termes · 197 nœuds · écoulé 9s · reste ~1min 15s
[taxonomie] 286 nœuds dans infered_taxonomy.json · écoulé 37s
[faq 3/24] · FAQ · https://www.int.uzh.ch/de/in/faq.html · écoulé 8s · reste ~56s
```

The option help (`--help`) and these progress messages are in French. The words that appear in a progress line:

| Text | Meaning |
| --- | --- |
| `écoulé`, `reste` | Elapsed time, estimated time left |
| `URL de départ`, `profondeur`, `plafond` | Start URLs, depth, page ceiling (`libre` and `sans plafond` mean no limit) |
| `lu` | crawl: the HTML page was read for its links |
| `listé` | crawl: the URL was added to the list without a download |
| `copie locale` | scrape: the file kept by the crawl was used, with no new request |
| `cache HTTP` | The server answered 304; the stored copy is kept |
| `fetched`, `empty`, `failed`, `blocked_auth` | The page status just written. See [Outputs](outputs.md) |
| `hors périmètre` | The host is out of scope |
| `hors section` | Same site, but outside the prefixes or excluded, or a redirect left the section |
| `robots` | Refused by `robots.txt` |
| `déjà classé` | Already `blocked_auth` or `out_of_scope`; not requested again |
| `lecture des sitemaps` | Reading sitemaps |
| `modèle en cours` | The model is working on this document |
| `tags`, `vide`, `erreur` | semanticer: summary and tags written, document too short, failed twice |
| `termes`, `nœuds` | taxonomie: terms just placed, nodes so far. The total grows when terms are asked again |
| `aucun terme nouveau` | Every tag has its place; the model was not called |
| `page(s) lues`, `texte(s) à soumettre à` | faq: pages judged, texts to ask the model about |
| `FAQ`, `pas de FAQ`, `erreur` | faq: the answer, or a call that failed twice |
| `rien à relire … modèle non rappelé` | Every document is current; the model was not called |

The last line of `crawl`, `scrape`, `semanticer` and `run` gives the counters: `<run_id>: discovered=… fetched_ok=… failed=… tagged=…`.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Finished, no page in `failed` or `semantic_error`. For `validate`, `infered check` and `taxonomy check`: nothing to report |
| `1` | Invalid configuration, a run directory that does not match the command, a URL that is not in the run, Ollama unreachable, the `claude` command missing, or its subscription limit reached |
| `2` | The command finished, but at least one page of the run is `failed` or `semantic_error`, or a call for the taxonomy failed twice. For `validate` and `infered`: at least one problem. For `taxonomy`: a change or a check refused, see [Taxonomy management](taxonomy.md#exit-codes) |

For `faq`, code 2 means that a page in `faq.json` has an `error`, and the page statuses play no part.

The exit code reflects the whole run directory, not only the pages this command touched. A URL refused by `robots.txt` is `failed` with the error `disallowed by robots.txt` and does not cause code 2 on its own.

An argparse usage error also exits with code 1, so it is not mistaken for a partial failure.
