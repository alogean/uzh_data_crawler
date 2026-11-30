---
name: semanticer
description: Summarize and tag every scraped document of a UZH run from its content, then grow the run's own taxonomy, infered_taxonomy.json, from those tags. Use after scraping, for one URL or a whole run, to read, check, correct or export an infered_taxonomy.json, or to work on the semanticer's code, scaffold or prompts.
---

# Semanticer: from scraped pages to the taxonomy of a run

The semanticer loads the Markdown of each page and the unit of its site (from the stored HTML titles), writes a summary and free key words (`intra_tags`), and grows `infered_taxonomy.json`, one taxonomy per run, inferred from those tags. The last step is yours: read the tree and correct it with what you know of the University.

```bash
.venv/bin/python -m uzh_crawler semanticer --out runs/phil                 # every page not read yet, then the taxonomy
.venv/bin/python -m uzh_crawler semanticer URL… --out runs/phil            # read these again
.venv/bin/python -m uzh_crawler semanticer --out runs/phil --tags-only     # leave the taxonomy as it is
.venv/bin/python -m uzh_crawler semanticer --out runs/phil --rebuild       # make the taxonomy again from the tags
```

## 1. Run it

The model is Claude Haiku 5.5 through the `claude` command, on the user's subscription: the documents leave the machine, so run it on public pages only. `claude` must be installed and logged in.

Count the pages to read first (`fetched` in `crawl.json`): about 4 pages per second with 16 calls at once, then 30 to 60 seconds for the taxonomy. Beyond a hundred pages, run it in the background and report from `[semanticer n/total]` and `[taxonomie n/total]`.

Exit code 1 with a message about a limit means that the subscription is used up: run the same command later, it continues. Exit code 2 means pages in `semantic_error` or a failed taxonomy call: read the `error` fields, run once more, report what still fails.

Done when no page is left `fetched` or `semantic_error`, and `validate --out <run>` prints `validate: ok`. When it says that terms are not placed yet, run the command once more.

## 2. Read the tree

```bash
.venv/bin/python -m uzh_crawler infered tree --out runs/phil --axis themes
```

A line is `label [id] documents = other names > narrower terms`. Look for:

- **doubles**: two nodes for one thing, often a unit under two names or a German and a French word;
- **overlaps**: siblings where one contains the other; the narrower one moves below;
- **misplaced** nodes, especially units under the wrong faculty and partners under the services;
- **false names**: a name after `=` that is another thing, above all units: check a faculty or a service against the hosts of its documents;
- **empty words**: nodes that say nothing about a document;
- labels left in the wrong language.

When a name is unknown to you, open a page that carries it (`documents` in the file) before deciding.

Done when every line of the five axes has been read and each defect is either a change below or named in the report.

## 3. Correct it

Write the changes as a JSON list and apply them: all are right or none is written.

```bash
.venv/bin/python -m uzh_crawler infered apply --out runs/phil --file changes.json
```

`{"change": "merge", "id", "into"}`, `{"change": "move", "id", "parent"}`, `{"change": "rename", "id", "label"}`, `{"change": "drop", "id"}`, `{"change": "detach", "id", "name", "parent"}`, `{"change": "add", "axis", "label", "parent"}`; `reason` is free. `detach` makes a node of a false name after `=` or of a narrower term after `>`; a following `merge` can put that node (`teaching_center` for "Teaching Center") where it belongs. `--rebuild` loses the corrections, so apply them once the tags are final.

Done when `infered check` prints `infered: ok`.

## 4. Export, when asked for the URLs

`infered export --out <run> --format csv|json --output FILE` lists every URL in scope with its nodes. Run it after the corrections.

## Report

The counts (documents, terms, placed, set aside, nodes), the top of each axis with its documents, the changes you applied, what still looks wrong, and three summaries compared with their `raw/` Markdown.

The units a run names are the raw material of `taxonomy.json` proposals: `taxonomy hints --out <run>`, then the `taxon-gate` skill.

## Changing the semanticer

Read `docs/semanticer-performance.md` and `.claude/skills/uzh-optimize/semanticer.md` first. Prompts are in `semanticer/prompt.py` (documents) and `semanticer/grow.py` (taxonomy); general knowledge goes to `semanticer/scaffold.yaml`, whose header explains its form. Measure with `benchmarks/semanticer_speed.py` and `benchmarks/semanticer_taxonomy.py`, both before and after. A changed prompt does not make existing summaries out of date: name the URLs to read them again.
