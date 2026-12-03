# uzh_data_crawler

**Taxon** is an agent that maintains a taxonomy of the web of the University of Zurich. It surveys `uzh.ch` sites, summarizes and tags their documents, infers one taxonomy per site, and turns what [`taxonomy.json`](taxonomy.json) lacks into proposals for a person to accept.

Taxon is [Claude Code](https://claude.com/claude-code) opened in this repository: [`CLAUDE.md`](CLAUDE.md) gives it its name and its mission, and it has six skills. Three of them each drive one stage command of the `uzh_crawler` Python package, which does the actual work and can be used on its own. Summaries, tags and inferred taxonomies come from Claude Haiku 5.5, through the `claude` command; the FAQ search uses a model on your machine through [Ollama](https://ollama.com/).

| Skill | Command | What it does |
| --- | --- | --- |
| `uzh-crawl` | `crawl` | Lists every URL of a domain or section, without downloading the documents |
| `uzh-scrape` | `scrape` | Downloads URLs, stores the original files and extracts their text |
| `semanticer` | `semanticer`, `infered` | Summarizes and tags each document, then infers the taxonomy of the run |
| `faq_explorer` | `crawl`, `scrape`, `faq` | Finds the pages of a domain that contain an FAQ |
| `taxon-gate` | `taxonomy` | Reads, checks, changes and exports the taxonomy: proposals, versions, history, CSV, JSON, Markdown, SKOS |
| `uzh-optimize` | the benchmarks | Makes a stage faster, and remembers what was already tried |

The repository also holds a dashboard in [`browser/`](browser/), a static page with six tabs: the catalogue of a run's documents with their classification, summary and content; statistics; the reference taxonomy as one tree to walk through; the validation of the tags against a hand-made catalogue ([Validation](docs/validation.md)); the documentation of the method; and an export to Excel, JSON and SKOS ([Dashboard](docs/dashboard.md)).

## Documentation

| Page | Content |
| --- | --- |
| [Taxon and its skills](docs/agent.md) | What Taxon does, how to call it, who decides what |
| [Taxonomy management](docs/taxonomy.md) | The rules of the taxonomy and their sources, proposals, versions, history, exports |
| [How a run works](docs/README.md#how-a-run-works) | Workflow diagram of the three stages |
| [Command line](docs/cli.md) | Commands, options, progress output, exit codes |
| [Crawl performance](docs/crawl-performance.md) | How the speed of `crawl` is measured, what was tried, what limits it |
| [Scrape performance](docs/scrape-performance.md) | How the speed of `scrape` is measured, how documents are converted in parallel, what was tried |
| [Scope](docs/scope.md) | Hosts, path prefixes, sitemaps, exclusions, what is downloaded and extracted |
| [Resume and cache](docs/resume-and-cache.md) | Resuming a run, HTTP cache, when a model call is skipped |
| [Semanticer](docs/semanticer.md) | Summaries, intra tags, and how `infered_taxonomy.json` grows; reading and correcting it |
| [Semanticer performance](docs/semanticer-performance.md) | How fast and how good it is, how it is measured, what was tried, why Haiku |
| [Dashboard](docs/dashboard.md) | The page in `browser/`: its six tabs, the exports, loading a run into it, its files |
| [Validation](docs/validation.md) | The tags compared with a catalogue filled in by hand: the method, the note out of 100, its limits |
| [FAQ explorer](docs/faq.md) | Finding the pages of a domain that contain an FAQ: the rule, the model, the files, how it was measured |
| [Outputs](docs/outputs.md) | `crawl.json`, `urls.txt`, `files/`, `raw/`, `summaries/`, `infered_taxonomy.json`, statuses, `validate` |
| [Code layout](docs/README.md#code-layout) | Which module does what |
| [Original specification](docs/SPEC-crawl-summary-tags-pipeline.md) | The v1 brief the tool was first built from |

## Installation

Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

The entry point is `python -m uzh_crawler` or `uzh-crawler`.

The JavaScript fallback (`scrape --js-fallback`) is optional:

```bash
pip install -e ".[js]"
playwright install chromium
```

## Models

| Command | Model | Where it runs | Calls at a time |
| --- | --- | --- | --- |
| `semanticer` | `claude-haiku-5-5` | Anthropic, through the `claude` command and your subscription | 16 |
| `faq` | `qwen3.5:9b` | Your machine, through Ollama on `http://localhost:11434` | 4 |

`semanticer` needs [Claude Code](https://claude.com/claude-code) installed and logged in. It sends the text of the pages to Anthropic. `faq` needs Ollama and its model:

```bash
ollama pull qwen3.5:9b
```

`crawl`, `scrape` and `validate` use no model. `--model` and `--llm-concurrency` change the defaults. Why these: [Semanticer performance](docs/semanticer-performance.md) and [FAQ explorer](docs/faq.md).

## Quick start

Open Claude Code in this repository. [`CLAUDE.md`](CLAUDE.md) is loaded at the start of the session and makes it Taxon, so you can ask directly:

```text
Survey phil.uzh.ch and tell me which units have no node in the taxonomy.
```

By hand, the same work is three commands on one run directory, and one to check it:

```bash
python -m uzh_crawler crawl phil.uzh.ch --out runs/phil --max-pages 0
python -m uzh_crawler scrape --out runs/phil
python -m uzh_crawler semanticer --out runs/phil --lang en
python -m uzh_crawler validate --out runs/phil
python -m uzh_crawler infered tree --out runs/phil          # read runs/phil/infered_taxonomy.json
```

`run` chains the first three. Each command can also take URLs to work on a few documents only, and running a command again resumes where it stopped.

To find the pages of a domain that contain an FAQ, `faq` takes the place of the semanticer ([FAQ explorer](docs/faq.md)):

```bash
python -m uzh_crawler crawl int.uzh.ch --out runs/int --max-pages 0
python -m uzh_crawler scrape --out runs/int
python -m uzh_crawler faq --out runs/int        # runs/int/faq_urls.txt, faq.md, faq.json
```

To look at a run in the dashboard, prepare it and serve the repository ([Dashboard](docs/dashboard.md)):

```bash
python -m uzh_crawler translate --out runs/phil    # optional: the run in the two other languages
python -m uzh_crawler dashboard --out runs/phil    # writes browser/run/
python -m http.server 8000                         # then open http://localhost:8000/browser/
```

The taxonomy has a command of its own, `taxonomy`, its only way in and out ([Taxonomy management](docs/taxonomy.md)):

```bash
python -m uzh_crawler taxonomy tree --axis organisation     # read the tree
python -m uzh_crawler taxonomy hints --out runs/phil        # units a run names
python -m uzh_crawler taxonomy check                        # every quality rule
python -m uzh_crawler taxonomy export --format ttl --output taxonomy.ttl
```

## Tests

```bash
pytest
```

The tests call neither the UZH site nor a model. They use a simulated HTTP client and fake models.
