# FAQ explorer

This page explains how Taxon finds the pages of a domain that contain an FAQ (frequently asked questions): what counts as one, how a page is judged, which files come out, how good the answers are, and what was tried to improve them.

## The idea

You give a domain, for example `int.uzh.ch`. Three commands turn it into a list of FAQ pages:

```bash
python -m uzh_crawler crawl int.uzh.ch --out runs/int --max-pages 0   # list all the URLs
python -m uzh_crawler scrape --out runs/int                           # download, convert to Markdown
python -m uzh_crawler faq --out runs/int                              # yes or no for each page
cat runs/int/faq_urls.txt
```

In Claude Code, the `faq_explorer` skill does the same and checks the result. Ask: *Which pages of int.uzh.ch contain an FAQ?*

The first two commands are the ordinary stages of a run ([how a run works](README.md#how-a-run-works)). `faq` is a side reading: it reads `crawl.json` and the Markdown in `raw/`, and writes its own files. It changes no page status, so it can run before, after or without `summarize` and `classify`.

## What counts as an FAQ

A page contains an FAQ when it carries, in its own text, **at least two questions that readers ask, each followed by its answer**.

| Yes | No |
| --- | --- |
| A page titled FAQ | A link to an FAQ on another page |
| A "Häufige Fragen" section inside a longer page | Questions without answers: exam or research questions, thesis topics |
| Questions as headings with answers below, without the word FAQ | The fields of a form or a checklist |
| The same in a PDF or a Word file | An interview, a portrait, a survey, a speech |
| | Titles of news or talks that end with a question mark |

For example, `phil.uzh.ch/de/fakultaet/lenkungsabgabe.html` is a page about a flight levy whose last part answers five questions: *yes*. `oec.uzh.ch/de/studies/admission/master.html` has a box "FAQ Masterzulassung" that only links to the FAQ: *no*.

## How a page is judged

Most pages of a site show no sign of an FAQ. A rule settles those at no cost, and the model is asked only about the rest. The diagram follows one page from left to right; the cylinder is the result.

```mermaid
flowchart LR
    page["Scraped page<br/>raw/&lt;hash&gt;.md"] --> signs{"FAQ word, faq in the<br/>address, or 2 questions?"}
    signs -- "no" --> no["No, by the rule"]
    signs -- "yes" --> current{"Same text, model<br/>and criterion as before?"}
    current -- "yes" --> reuse["Answer reused"]
    current -- "no" --> model["Ollama: names the kind<br/>of the questions"]
    model -- "two failures" --> error["error"]
    model -- "faq" --> yes["Yes"]
    model -- "any other kind" --> other["No"]
    no --> out[("faq.json")]
    reuse --> out
    yes --> out
    other --> out
    error --> out
```

- **The rule** looks for a word such as FAQ, *häufige Fragen*, *Fragen und Antworten*, Q&A, *frequently asked*, *questions fréquentes*; for `faq` in the address; or for two sentences that end with a question mark. A question mark inside a link target does not count. The rule is loose on purpose: it only discards a page that shows none of these.
- **The model** is `qwen3.5:9b`. It receives the address, the title and the text, and answers with a reason and the kind of the questions, from the list below. The code answers yes when the kind is `faq`. A text of more than 8,000 characters is shown as its first 2,000 characters and the passages around its questions and FAQ words, the longest ones when they do not all fit.
- **The same text at several addresses** is asked once and gets one answer.
- **A failed call** is tried twice. Then the page gets an `error`, and the next `faq` tries it again.

The kinds the model can name:

| Kind | The questions are |
| --- | --- |
| `faq` | Asked by readers, about a procedure, a rule or a service, and each answered on the page. The only *yes* |
| `interview` | Put to one named person about their career, work or life |
| `link` | On another page: an FAQ is only mentioned or linked |
| `unanswered` | Without answers: exams, research, thesis topics |
| `form` | Fields or points the reader has to answer |
| `study` | Those of a survey or a report |
| `title` | Titles of news, talks or publications |
| `rhetorical` | Asked by the author to the reader, or in a row with no answer between them |
| `none` | Absent |

A problem stated without a question mark ("Ich habe an einem Tag keine Mittagspause.") counts when its answer follows. When one part of a document is an FAQ, the answer is yes whatever the rest is.

Why a kind and not a plain yes or no: asked for a yes or no, the model wrote "four specific questions asked in an interview format" and answered yes.

Pages with status `empty` are not judged: they hold under 200 characters of text, or a format that is not read. An FAQ in a scanned PDF, behind a login, or loaded by JavaScript is therefore not seen.

## The files

| File | Content |
| --- | --- |
| `faq_urls.txt` | The URLs that contain an FAQ, one per line |
| `faq.md` | The same pages with the title, the reason and the questions found |
| `faq.json` | Every page judged, with the counters in `stats` |

One page in `faq.json`:

```json
{
  "url": "https://www.phil.uzh.ch/de/fakultaet/lenkungsabgabe.html",
  "title": "…",
  "raw_path": "raw/09a348a4c90f68d3.md",
  "content_hash": "sha256:…",
  "contains_faq": true,
  "decided_by": "model",
  "model": "qwen3.5:9b",
  "criterion": "…",
  "reason": "faq: The section titled 'Häufige Fragen' contains a series of specific questions …",
  "questions": ["Wird die Lenkungsabgabe auch auf drittmittelfinanzierte Flüge erhoben?", "…"],
  "error": null
}
```

| Field | Meaning |
| --- | --- |
| `contains_faq` | `true`, `false`, or `null` when the call failed or has not happened yet |
| `decided_by` | `rule` or `model` |
| `criterion` | Fingerprint of the prompt and of the rule's words. When it changes, the model is asked again |
| `reason` | One sentence, by the rule, or by the model after the kind it named (`interview: …`) |
| `questions` | Lines of the page that open with a question, copied by code and not by the model. A page that mixes an FAQ with other text can list a question outside it |

`stats` counts `pages`, `faq`, `not_faq`, `errors`, `waiting` (not judged yet, after an interruption), `decided_by_rule` and `decided_by_model`.

`faq URL… --out runs/int` asks the model again about the given pages and keeps the other answers. A given page that shows no sign of an FAQ is still settled by the rule.

## How it was measured

There is no list of the FAQ pages of UZH, so the answers below were judged by reading. A page whose headings are questions, without being an FAQ in name, can be argued either way: numbers within one or two pages of each other mean nothing.

### The benchmark

[`benchmarks/faq_pages.json`](../benchmarks/faq_pages.json) holds 92 addresses with the answer a person gives for each. The text of the pages is not in the repository: the first run downloads it into `benchmarks/.cache/`.

```bash
.venv/bin/python benchmarks/faq_accuracy.py            # one pass, lists the wrong answers
.venv/bin/python benchmarks/faq_accuracy.py --runs 2   # two, to see answers that change
```

It exits with code 1 when an answer is wrong. Today one is, so the code is 1: compare the wrong answers it lists with the one named below. Run it after any change to the prompt, the rule or the model. The prompt was written while looking at these pages, so a good score is necessary and not sufficient: judge a change on a site it was not written for as well.

### What was tried

Measured on 30 November 2026. The first two rows are on 996 pages of an older run, where 146 texts went to the model.

| Change | Result | Decision |
| --- | --- | --- |
| `gemma4:e2b`, the model answers yes or no | 71 yes, among them many interviews, study reports and bare links; 1 min 25 s | Dropped |
| `qwen3.5:9b`, same prompt | 23 yes, 3 of them interviews; 6 min 00 s | Kept |
| Interviews named in the prompt | 17 yes on the same pages. On the benchmark 85 of 92: 2 FAQs missed, 5 wrong yes | Replaced by the next row |
| The model names the **kind** of questions, the code decides | 76 of the first 78 pages of the benchmark, where the row above had 73 | Kept |
| "A slide title or a topic heading is not a question" | One wrong yes fewer, one FAQ missed | Dropped |
| "An instruction with a list of points contains no questions" | 78 of 78 | Kept |
| Questions asked *to* the reader, one question alone, lists of contacts are not FAQs | 91 of 92, the same in two passes | Kept: the code today |

The wrong answer left is `www.students.uzh.ch/en/new/preparing/organisation.html`, a page that says whom to contact, called an FAQ.

### Whole sites

Each site was judged with the third row of the table above ("before") and with the code today ("after"). `mnf`, `int` and `students` gave pages to the benchmark; `grc` was not looked at before the prompt was final.

| Site | Pages judged | Asked to the model | Yes before | clearly wrong | Yes after | clearly wrong |
| --- | --- | --- | --- | --- | --- | --- |
| `mnf` | 862 | 142 | 20 | 3 (interviews) | 18 | 0 |
| `int` | 489 | 102 | 20 | 1 | 20 | 1 |
| `students` | 377 | 100 | 24 | 1 | 24 | 1 |
| `grc` | 342 | 82 | 11 | 3 | 11 | 1 |

On `mnf` one document was missed before and is found now, a PDF for first-year students. On `grc`, four of the pages found have questions as headings and could be argued either way. The three wrong answers left are the page above, an event announcement (`int`) and a page with a single question (`grc`). Judging a site took 2 to 5 and a half minutes.

Pages with one to three questions remain the weak spot. The skill therefore has Taxon read every *yes* and the most doubtful *no* answers.
