# FAQ explorer

This page explains how Taxon finds the pages of a domain that contain an FAQ (frequently asked questions): what counts as one, how a page is judged, which files come out, and how good the answers are.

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
    current -- "no" --> model["Ollama: reason,<br/>then yes or no"]
    model -- "two failures" --> error["error"]
    no --> out[("faq.json")]
    reuse --> out
    model --> out
    error --> out
```

- **The rule** looks for a word such as FAQ, *häufige Fragen*, *Fragen und Antworten*, Q&A, *frequently asked*, *questions fréquentes*; for `faq` in the address; or for two sentences that end with a question mark. A question mark inside a link target does not count. The rule is loose on purpose: it only discards a page that shows none of these.
- **The model** is `qwen3.5:9b`. It receives the address, the title and the text, and answers with a reason and true or false. A text of more than 8,000 characters is shown as its first 2,000 characters and the passages around its questions and FAQ words, the longest ones when they do not all fit.
- **The same text at several addresses** is asked once and gets one answer.
- **A failed call** is tried twice. Then the page gets an `error`, and the next `faq` tries it again.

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
  "reason": "The section titled 'Häufige Fragen' contains a series of specific questions …",
  "questions": ["Wird die Lenkungsabgabe auch auf drittmittelfinanzierte Flüge erhoben?", "…"],
  "error": null
}
```

| Field | Meaning |
| --- | --- |
| `contains_faq` | `true`, `false`, or `null` when the call failed or has not happened yet |
| `decided_by` | `rule` or `model` |
| `criterion` | Fingerprint of the prompt and of the rule's words. When it changes, the model is asked again |
| `reason` | One sentence, by the model or by the rule |
| `questions` | Lines of the page that open with a question, copied by code and not by the model. A page that mixes an FAQ with other text can list a question outside it |

`stats` counts `pages`, `faq`, `not_faq`, `errors`, `waiting` (not judged yet, after an interruption), `decided_by_rule` and `decided_by_model`.

`faq URL… --out runs/int` asks the model again about the given pages and keeps the other answers. A given page that shows no sign of an FAQ is still settled by the rule.

## How it was measured

There is no reference list of the FAQ pages of UZH, so the answers were read by hand, in two steps, on 30 November 2026.

**Choosing the model.** The 996 readable pages of an older run (`phil`, `oec`, `es`, `econ`, `df` and `ipz`, study sections) were judged with both local models and the same first prompt. The rule settled 832 pages; 164 pages, with 146 different texts, went to the model.

| Model and prompt | Yes | Time | What the yes answers were |
| --- | --- | --- | --- |
| `gemma4:e2b`, first prompt | 71 | 1 min 25 s | Many interviews, study reports and bare links to an FAQ |
| `qwen3.5:9b`, first prompt | 23 | 6 min 00 s | FAQs, three interviews, some pages with only two questions |
| `qwen3.5:9b`, interviews named in the prompt | 17 | 6 min 13 s | FAQs, and two pages that are debatable |

The last line is the code today. One document was wrongly left out: a PDF on module booking whose headings are numbered questions.

**A domain the prompt was not tuned on.** `int.uzh.ch`, from start to end:

| Step | Result | Time |
| --- | --- | --- |
| `crawl` | 517 URLs in `urls.txt` | 2 min 26 s |
| `scrape` | 489 pages readable, 21 `empty`, 1 `blocked_auth`, 6 `failed` (HTTP 404) | |
| `faq` | 20 yes; 387 pages settled by the rule, 102 asked (92 texts) | 2 min 28 s |

- All 14 scraped pages with `faq` in their address are a *yes*. The model also found six others, five of them right: a table of questions on Erasmus+, a health insurance fact sheet in PDF, a flyer, and a page on summer schools in two languages.
- One *yes* is wrong: `/en/staff/staffweeks_staffmob/st-in.html`, which has no question with its answer.
- Among the *no* answers that were opened, `/de/in/refugees/explore/students.html` is debatable: a page about volunteering, four of whose headings are questions.
- Pages that only link to an FAQ, such as `/de/in.html`, are all a *no*.

The weak spot is a page with only two or three questions, and headings that happen to be questions. The skill therefore has Taxon read every *yes* and the most doubtful *no* answers.
