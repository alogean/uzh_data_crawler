---
name: faq_explorer
description: Find every page of a uzh.ch domain that contains an FAQ — crawl the domain, scrape the pages to Markdown, then let a classifier answer yes or no for each one. Use when asked which pages of a domain hold FAQs or question-and-answer sections, or to judge the pages of an existing run.
---

# FAQ explorer: which pages of a domain contain an FAQ

The input is one domain (`int.uzh.ch`) or section URL. The output is the list of its pages that contain an FAQ. Three commands work on one run directory, `runs/<name>`, named after the domain:

```bash
.venv/bin/python -m uzh_crawler crawl int.uzh.ch --out runs/int --max-pages 0   # 1. all URLs
.venv/bin/python -m uzh_crawler scrape --out runs/int                           # 2. Markdown
.venv/bin/python -m uzh_crawler faq --out runs/int                              # 3. FAQ, yes or no
```

When `runs/` already holds a run of the domain, reuse it and start at the first step that is not done: `crawl.json` says where it stands.

## 1. Crawl

Load `uzh-crawl` and list the whole domain. Pass `--max-pages 0`: an FAQ often sits deep in a site, and the default cap of 500 pages would miss it. Report the number of URLs and the expected scrape time (about a third of a second per document) before going on.

Done when `urls.txt` exists and every `failed` page has a cause you have read.

## 2. Scrape

Load `uzh-scrape` and scrape the run, in the background beyond a hundred pages. PDF and Word files are scraped too: some FAQs are documents.

Done when no page is left `discovered`.

## 3. Classify

Ollama must answer with `qwen3.5:9b` pulled (`curl -s localhost:11434/api/tags`). `faq` decides each page in two steps:

1. **Rule, no model.** A page with no FAQ word (FAQ, häufige Fragen, Q&A, …), no `faq` in its address and fewer than two questions is a *no*. On most sites this settles four pages out of five.
2. **Model.** Every other text goes to `qwen3.5:9b`, which names the kind of its questions with a reason, about 2.5 seconds each. The kind `faq` is a *yes*, every other kind (`interview`, `link`, `form`, `title`, …) a *no*. `faq` means the page itself carries at least two reader questions followed by their answers, under the word FAQ or not. A link to an FAQ elsewhere, an interview, a form, a survey or a list of research questions is a *no*.

The command is resumable and leaves page statuses as they are, so it can run before, after or without `summarize` and `classify`. An answer is asked again only when the text, the model or the criterion changed; `faq --out <run> URL…` asks chosen pages again. Keep the default model: `gemma4:e2b` is four times faster and says *yes* to interviews, study reports and bare links to an FAQ (`docs/faq.md`).

Done when `waiting` and `errors` are 0 in the `stats` of `faq.json`. Exit code 2 means `errors` is not 0: read the `error` fields, run the command once more, report what still fails.

## What it writes

| File | Content |
| --- | --- |
| `faq_urls.txt` | The deliverable: the URLs that contain an FAQ, one per line |
| `faq.md` | The same pages for a reader: title, URL, reason, questions found |
| `faq.json` | Every page judged: `contains_faq`, `decided_by` (`rule` or `model`), `reason` (the model's begins with the kind), `questions`, `error` |

`questions` are copied from the page by a rule, for orientation. On a page that mixes an FAQ with other text they can include a question outside the FAQ.

## Check, then report

Read every *yes* in `faq.md`; open the Markdown (`raw_path` in `faq.json`) of those whose reason or questions look doubtful. Among the model's *no*, open those with `faq` in the address and the five with the most `questions`. Say which answers look wrong and why, and leave the files as the command wrote them.

Report:

- the counts: URLs listed, pages scraped, pages judged, *yes*, settled by rule, asked to the model;
- a table of the *yes* pages: title, link, number of questions. Group addresses with the same `content_hash`, which are one document;
- what was out of reach: `failed`, `blocked_auth`, and `empty` pages (under 200 characters of text, or a format that is not read), where an FAQ would go unseen.

## Changing the criterion

Read "What was tried" in `docs/faq.md` first. Edit `src/uzh_crawler/faq/`, run `.venv/bin/python benchmarks/faq_accuracy.py` before and after, then compare the *yes* pages of a site the prompt was not written for. Add a row to that table for each attempt, kept or not. `benchmarks/faq_pages.json` holds addresses and answers only: the GitHub repository is public, so the text of the pages stays in `benchmarks/.cache/`.
