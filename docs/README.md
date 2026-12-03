# Documentation

`uzh_data_crawler` is the home of **Taxon**, an agent that maintains the taxonomy of the UZH web in [`taxonomy.json`](../taxonomy.json). Three of its skills drive the stages of the `uzh_crawler` package: list the URLs of a site, download them, and make sense of them (`semanticer`: summaries, tags, and the taxonomy of the run). Another, `faq_explorer`, finds the pages of a domain that contain an FAQ. `taxon-gate` keeps the taxonomy itself through the `taxonomy` command. Installation and a first command are in the [README](../README.md) at the repository root.

| Page | Content |
| --- | --- |
| [Taxon and its skills](agent.md) | What Taxon does, how to call it, who decides what |
| [Taxonomy management](taxonomy.md) | The rules of the taxonomy and their sources, proposals, versions, history, the `taxonomy` command, exports |
| [Command line](cli.md) | Commands, options, progress output, exit codes |
| [Crawl performance](crawl-performance.md) | How the speed of `crawl` is measured, what was tried, what limits it |
| [Scrape performance](scrape-performance.md) | How the speed of `scrape` is measured, how documents are converted in parallel, what was tried |
| [Scope](scope.md) | Hosts, path prefixes, sitemaps, exclusions, what is downloaded and extracted |
| [Resume and cache](resume-and-cache.md) | Resuming a run, HTTP cache, when a model call is skipped |
| [Semanticer](semanticer.md) | Summaries, intra tags, how `infered_taxonomy.json` grows, how to read and correct it |
| [Semanticer performance](semanticer-performance.md) | The two benchmarks of the semanticer, what was tried, local models against Haiku |
| [Dashboard](dashboard.md) | The page in `browser/`: catalogue, statistics, taxonomy, validation, documentation and export of a run; loading a run into it |
| [Validation](validation.md) | The tags compared with a catalogue filled in by hand: the join by URL, the verdicts, the note out of 100, what it does not measure |
| [FAQ explorer](faq.md) | Finding the pages that contain an FAQ: the rule, the model, the files, how it was measured |
| [Outputs](outputs.md) | `crawl.json`, `urls.txt`, `files/`, `raw/`, `summaries/`, `infered_taxonomy.json`, statuses, `validate` |
| [Original specification](SPEC-crawl-summary-tags-pipeline.md) | The v1 brief the tool was first built from. The pages above describe what the code does today |

## How a run works

A run is one directory, `runs/<name>/`, that three stages fill in turn. Each stage reads what the previous one wrote and records its progress in `crawl.json`, so any stage can be run alone, on a few URLs, or again later.

| Stage | Command | Reads | Writes |
| --- | --- | --- | --- |
| 1. Crawl | `crawl` | The site: sitemaps and links | `crawl.json`, `urls.txt` |
| 2. Scrape | `scrape` | The listed URLs | `files/`, `raw/` |
| 3. Semanticer | `semanticer` | `raw/` | `summaries/`, `infered_taxonomy.json` |

`run` chains the three. `faq` is a side reading: it reads `crawl.json` and `raw/` after the scrape and says which pages contain an FAQ, without changing any status ([FAQ explorer](faq.md)). `validate` re-checks a finished run without fetching or calling the model.

The diagram follows one URL through the three stages. Rounded boxes are the page statuses written to `crawl.json`; cylinders are files.

```mermaid
flowchart TD
    seeds["Domain or start URLs"] --> queue
    sitemaps["Sitemap URLs"] --> queue

    subgraph crawl["1. crawl: list the URLs"]
        queue["Queue<br/>breadth-first, deduplicated"] --> scope{"In scope?"}
        scope -- "other host" --> oos(["out_of_scope"])
        scope -- "same site, outside<br/>prefixes or excluded" --> dropped["Not recorded"]
        scope -- "yes" --> robots{"robots.txt<br/>allows it?"}
        robots -- "no" --> failed(["failed"])
        robots -- "yes" --> isdoc{"Document link,<br/>or at the depth limit?"}
        isdoc -- "yes: listed,<br/>not requested" --> discovered(["discovered"])
        isdoc -- "no" --> read["Read the HTML<br/>for its links"]
        read --> discovered
        read -. "links found" .-> queue
        read -- "401, 403" --> blocked(["blocked_auth"])
        read -- "error" --> failed
    end

    discovered --> urls[("urls.txt")]

    subgraph scrape["2. scrape: download and store"]
        get["Download, or reuse the<br/>HTML kept by the crawl"] --> extract{"Text can be<br/>extracted?"}
        extract -- "200 characters or more" --> fetched(["fetched"])
        extract -- "less, or a format<br/>with no extractor" --> empty(["empty"])
    end

    discovered --> get
    get --> files[("files/&lt;hash&gt;.&lt;ext&gt;<br/>original bytes")]
    fetched --> raw[("raw/&lt;hash&gt;.md<br/>Markdown text")]

    subgraph semanticer["3. semanticer: Claude Haiku"]
        s_need{"Same Markdown,<br/>model and language?"}
        s_need -- "yes" --> s_reuse["Summary and<br/>tags reused"]
        s_need -- "no" --> s_llm["One call: title,<br/>summary, intra tags"]
        s_llm -- "ok" --> tagged(["tagged"])
        s_llm -- "two failures" --> s_err(["semantic_error"])
        tagged --> grow["Grow the taxonomy:<br/>scaffold, twins,<br/>then the model"]
        s_reuse --> grow
    end

    raw --> s_need
    tagged --> sums[("summaries/&lt;hash&gt;.md<br/>summary and tags")]
    grow --> inferred[("infered_taxonomy.json")]
    raw --> f_rule
    subgraph faq["faq: side reading"]
        f_rule{"FAQ word<br/>or two questions?"}
        f_rule -- "no" --> f_no["Not an FAQ"]
        f_rule -- "yes" --> f_llm["Ollama: kind of questions,<br/>faq is a yes"]
    end
    f_llm --> f_out[("faq.json, faq_urls.txt,<br/>faq.md")]
    f_no --> f_out

    inferred -. "units" .-> hints["taxonomy hints"]
    sums --> validate["validate"]
    inferred --> validate
```

The rules behind each decision are in [Scope](scope.md) for crawl and scrape, and in [Semanticer](semanticer.md) and [Resume and cache](resume-and-cache.md) for the semanticer.

## Code layout

The package has one sub-package per stage, and `gate/` for the taxonomy itself.

```text
CLAUDE.md                      Taxon, the agent: loaded when the project is opened
AGENTS.md                      points Codex to CLAUDE.md
taxonomy.json                  the taxonomy: five axes of nodes, a version
taxonomy.proposals.json        changes waiting for a person's decision (absent when none)
taxonomy.history.jsonl         every decision, one line each
.claude/
  skills/uzh-crawl, uzh-scrape how to run the first two stages
  skills/semanticer/SKILL.md   how to run the third, read the inferred taxonomy and correct it
  skills/faq_explorer/SKILL.md how to find the pages of a domain that contain an FAQ
  skills/taxon-gate/SKILL.md   how to read, change and export the taxonomy
  skills/uzh-optimize/         how to make a stage faster; one file per stage records what was tried
  agents/taxon.md              Taxon as a subagent, for delegated tasks
browser/                       the dashboard: a static page with six tabs (docs/dashboard.md)
  run/                         the run it shows, written by the dashboard command (published without the extracted text)
  validation/                  the data of its Validation tab, written by benchmarks/catalogue_validation.py
benchmarks/
  crawl_speed.py               measures how fast crawl lists URLs
  scrape_speed.py              measures how fast scrape converts 55 documents
  scrape_urls.txt              the 55 URLs of that test
  semanticer_speed.py          measures how fast documents are read, and whether summaries and tags hold
  semanticer_corpus/           the 13 documents of that test
  semanticer_reference/        their reference summaries and checklists, and the tags they need
  semanticer_taxonomy.py       measures the inferred taxonomy: quality and time
  catalogue_validation.py      compares the tags of a run with a catalogue filled in by hand (docs/validation.md)
  semanticer_taxonomy/         the tags of four sites, and what a reader expects of them
  expected_scrape/             the Markdown each of them must give
  faq_accuracy.py              measures whether faq gives the right yes or no
  faq_pages.json               the 92 addresses of that test and their answers
  experiments/go-crawl/        the benchmark crawl in Go, kept as a comparison
src/uzh_crawler/
  cli.py              argument parsing, RunConfig construction, the validate command
  config.py           RunConfig, user agent, which command owns which config key
  pipeline.py         opens the run, chains the stages, picks the pages each one handles, exit code
  progress.py         progress lines with elapsed and remaining time
  scope.py            host and section rules (Scope), prefixes, exclusions, dedupe key
  sections.py         the eight --study-sections URLs and their prefixes
  urls.py             URL normalization, uzh.ch host check
  text.py             Markdown normalization and content hash
  taxonomy.py         loads taxonomy.json and checks its shape
  gate/               the taxonomy command: every read and write of taxonomy.json
    store.py          the three taxonomy files, versions
    checks.py         the quality rules (RULES)
    changes.py        proposals: add, update, move, deprecate; accept, reject
    read.py           tree, show, find
    export.py         CSV, JSON, Markdown, SKOS Turtle
    hints.py          the units a run names
    commands.py       the taxonomy subcommands
  validate.py         checks crawl.json, summaries and infered_taxonomy.json
  translate.py        translates what the semanticer wrote into the other languages
  dashboard.py        copies a run into browser/run/ for the dashboard
  crawl/              stage 1
    discover.py       queue, workers, link following, urls.txt
    links.py          title and links of an HTML page (lexbor parser)
    sitemap.py        sitemap discovery and parsing
    robots.py         robots.txt, fetched once per host
    limiter.py        per-host token bucket: a burst, then a steady rate
  scrape/             stage 2
    scraper.py        download or reuse, store the original, hand the conversion to worker processes, set the status
    fetch.py          one HTTP exchange: conditional request, size limit, content type; the client built on first use
    extract.py        HTML, PDF, Word and Excel to Markdown
    js_fallback.py    optional Playwright render
  semanticer/         stage 3
    prompt.py         what is asked about one document, cleaning and cutting
    tags.py           the five axes, reading the tag lines, the key of a tag
    sites.py          the unit a site belongs to, read in the page titles
    pages.py          the call and the loop over documents, the summary file
    scaffold.yaml     what is known of the UZH: concepts and their names
    scaffold.py       reads it
    twins.py          terms that are the same words written differently
    grow.py           how the tags make the taxonomy grow
    inferred.py       infered_taxonomy.json: nodes, file, checks
    edits.py          the infered command: tree, check, apply, export
    export.py         every URL of a run with its nodes, CSV or JSON
  faq/                the faq command, a side reading of the scraped pages
    explorer.py       judges each page, keeps current answers, writes the three report files
    signals.py        the rule: FAQ words, questions found in a text
    prompt.py         the criterion given to the model, the excerpt of a long document
  llm/
    claude_cli.py     a call to Claude through the claude command (semanticer)
    ollama.py         a call to Ollama with a JSON schema (faq)
    errors.py         an answer that cannot be used
  store/
    crawl_json.py     the manifest: pages, statuses, counters, upgrade of older versions
    cache_sqlite.py   what each summary was made from
    paths.py          file names inside a run directory
```
