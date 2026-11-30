# Documentation

`uzh_data_crawler` is the home of **Taxon**, an agent that maintains the taxonomy of the UZH web in [`taxonomy.json`](../taxonomy.json). Four of its skills drive four commands of the `uzh_crawler` package: list the URLs of a site, download them, summarize each document with a local model, and tag each summary with the taxonomy. A fifth, `faq_explorer`, finds the pages of a domain that contain an FAQ. A sixth, `taxon-gate`, keeps the taxonomy itself through the `taxonomy` command. Installation and a first command are in the [README](../README.md) at the repository root.

| Page | Content |
| --- | --- |
| [Taxon and its skills](agent.md) | What Taxon does, how to call it, who decides what |
| [Taxonomy management](taxonomy.md) | The rules of the taxonomy and their sources, proposals, versions, history, the `taxonomy` command, exports |
| [Command line](cli.md) | Commands, options, progress output, exit codes |
| [Crawl performance](crawl-performance.md) | How the speed of `crawl` is measured, what was tried, what limits it |
| [Scrape performance](scrape-performance.md) | How the speed of `scrape` is measured, how documents are converted in parallel, what was tried |
| [Scope](scope.md) | Hosts, path prefixes, sitemaps, exclusions, what is downloaded and extracted |
| [Resume and cache](resume-and-cache.md) | Resuming a run, HTTP cache, when a model call is skipped |
| [Summarize performance](summarize-performance.md) | The benchmark of `summarize`, its quality guard, the 50 ideas tried |
| [FAQ explorer](faq.md) | Finding the pages that contain an FAQ: the rule, the model, the files, how it was measured |
| [Outputs](outputs.md) | `crawl.json`, `urls.txt`, `files/`, `raw/`, `summaries/`, `digests/`, statuses, `validate` |
| [Tags](tags.md) | Taxonomy contract, the two model calls, tag validation |
| [Original specification](SPEC-crawl-summary-tags-pipeline.md) | The v1 brief the tool was first built from. The pages above describe what the code does today |

## How a run works

A run is one directory, `runs/<name>/`, that four stages fill in turn. Each stage reads what the previous one wrote and records its progress in `crawl.json`, so any stage can be run alone, on a few URLs, or again later.

| Stage | Command | Reads | Writes |
| --- | --- | --- | --- |
| 1. Crawl | `crawl` | The site: sitemaps and links | `crawl.json`, `urls.txt` |
| 2. Scrape | `scrape` | The listed URLs | `files/`, `raw/` |
| 3. Summarize | `summarize` | `raw/` | `summaries/` |
| 4. Classify | `classify` | `summaries/`, `taxonomy.json` | `digests/` |

`run` chains the four. `faq` is a side reading: it reads `crawl.json` and `raw/` after the scrape and says which pages contain an FAQ, without changing any status ([FAQ explorer](faq.md)). `validate` re-checks a finished run without fetching or calling the model.

The diagram follows one URL through the four stages. Rounded boxes are the page statuses written to `crawl.json`; cylinders are files.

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

    subgraph summarize["3. summarize: local model"]
        s_need{"Same Markdown,<br/>model and language?"}
        s_need -- "yes" --> s_reuse["Summary reused"]
        s_need -- "no" --> s_llm["Ollama: title<br/>and summary"]
        s_llm -- "ok" --> summarized(["summarized"])
        s_llm -- "two failures" --> s_err(["summary_error"])
    end

    raw --> s_need
    summarized --> sums[("summaries/&lt;hash&gt;.md")]

    subgraph classify["4. classify: local model"]
        c_need{"Same summary,<br/>model and taxonomy?"}
        c_need -- "yes" --> c_reuse["Tags reused"]
        c_need -- "no" --> c_llm["Ollama: tags from<br/>a closed list of ids"]
        c_llm -- "valid" --> tagged(["tagged"])
        c_llm -- "two failures" --> c_err(["tag_error"])
    end

    sums --> c_need
    taxonomy[("taxonomy.json")] --> c_llm
    raw --> f_rule
    subgraph faq["faq: side reading"]
        f_rule{"FAQ word<br/>or two questions?"}
        f_rule -- "no" --> f_no["Not an FAQ"]
        f_rule -- "yes" --> f_llm["Ollama: kind of questions,<br/>faq is a yes"]
    end
    f_llm --> f_out[("faq.json, faq_urls.txt,<br/>faq.md")]
    f_no --> f_out

    tagged --> out[("digests/&lt;hash&gt;.md<br/>summary and tags")]
    tagged -. "missing_unit" .-> hints["taxonomy hints<br/>units with no node"]

    out --> validate["validate"]
```

The rules behind each decision are in [Scope](scope.md) for crawl and scrape, and in [Resume and cache](resume-and-cache.md) and [Tags](tags.md) for the two model stages.

## Code layout

The package has one sub-package per stage, and `gate/` for the taxonomy itself.

```text
CLAUDE.md                      Taxon, the agent: loaded when the project is opened
AGENTS.md                      points Codex to CLAUDE.md
taxonomy.json                  the taxonomy: four axes of nodes, a version
taxonomy.proposals.json        changes waiting for a person's decision (absent when none)
taxonomy.history.jsonl         every decision, one line each
.claude/
  skills/uzh-*/SKILL.md        its skills: one per stage, and uzh-optimize
  skills/faq_explorer/SKILL.md how to find the pages of a domain that contain an FAQ
  skills/taxon-gate/SKILL.md   how to read, change and export the taxonomy
  skills/uzh-optimize/         how to make a stage faster; crawl.md, scrape.md, summarize.md record what was tried
  agents/taxon.md              Taxon as a subagent, for delegated tasks
benchmarks/
  crawl_speed.py               measures how fast crawl lists URLs
  scrape_speed.py              measures how fast scrape converts 55 documents
  scrape_urls.txt              the 55 URLs of that test
  summarize_speed.py           measures how fast summarize is, and whether quality holds
  summarize_corpus/            the 13 documents of that test
  summarize_reference/         their reference summaries and checklists, written by a large model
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
  taxonomy.py         loads taxonomy.json for classification, validates tag ids and cardinalities
  gate/               the taxonomy command: every read and write of taxonomy.json
    store.py          the three taxonomy files, versions
    checks.py         the quality rules (RULES)
    changes.py        proposals: add, update, move, deprecate; accept, reject
    read.py           tree, show, find
    export.py         CSV, JSON, Markdown, SKOS Turtle
    hints.py          units a run could not name
    commands.py       the taxonomy subcommands
  validate.py         checks crawl.json, summaries and digests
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
  summarize/          stage 3
    summarizer.py     the summary call, the stage loop, the summary file format
    prompt.py         system and user prompts, input truncation
  classify/           stage 4
    classifier.py     the classification call and the stage loop
    schema.py         Pydantic model built from the taxonomy ids
    prompt.py         system prompt with the list of ids, user prompt
    render.py         writes and parses a digest file
  faq/                the faq command, a side reading of the scraped pages
    explorer.py       judges each page, keeps current answers, writes the three report files
    signals.py        the rule: FAQ words, questions found in a text
    prompt.py         the criterion given to the model, the excerpt of a long document
  llm/
    ollama.py         the Ollama chat call shared by stages 3 and 4 and by faq
  store/
    crawl_json.py     the manifest: pages, statuses, counters, version 1 upgrade
    cache_sqlite.py   what each summary and classification was made from
    paths.py          file names inside a run directory
```
