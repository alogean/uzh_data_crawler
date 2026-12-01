# Outputs

Everything lives in the `--out` directory. `runs/` is ignored by git.

```text
runs/<id>/
  crawl.json                 state of the run: one entry per URL        all stages
  urls.txt                   every in-scope URL, one per line           crawl
  files/<hash>.<ext>         the original bytes as served               crawl (HTML), scrape
  raw/<hash>.md              the text of an HTML, PDF, Word or Excel    scrape
                             document, as Markdown
  raw/<hash>.links.txt       the links of an HTML page                  crawl, scrape
  summaries/<hash>.md        title, summary and intra tags              semanticer
  translations/<lang>/       the same in another language (cli.md)      translate
  infered_taxonomy.json      the taxonomy of the run                    semanticer, infered
  infered_taxonomy.previous.json  the one before a rebuild                 semanticer
  faq.json                   yes or no for every scraped page           faq
  faq_urls.txt               the URLs that contain an FAQ               faq
  faq.md                     the same pages, with their questions       faq
  cache.sqlite               what each summary was made from            semanticer
```

`<hash>` is the first 16 hexadecimal characters of the SHA-256 of the normalized URL. `<id>` is the name of the directory. Each page entry in `crawl.json` gives the exact paths of its files.

To read a result, open a file in `summaries/`: the tags are in the YAML header and the summary follows. `infered_taxonomy.json` is described in [Semanticer](semanticer.md#reading-the-result). To get the list of URLs of a site, read `urls.txt`. The three `faq` files are described in [FAQ explorer](faq.md). `cache.sqlite` is described in [Resume and cache](resume-and-cache.md).

## crawl.json

The manifest has `schema_version` 3 and `kind` `crawl_run`. It holds `run_id`, `seed_url` (the first start URL), `started_at`, `finished_at`, the run configuration `config`, the counters `stats`, and the list `pages`. Timestamps are local time in ISO 8601 with the UTC offset. The file is replaced atomically each time it is saved.

Each page has these fields:

| Fields | Set by | Content |
| --- | --- | --- |
| `url`, `normalized_url`, `discovered_from`, `depth` | crawl | The URL (both fields hold the normalized form), the page or sitemap that named it, its distance from a start URL |
| `status`, `error` | every stage | See below. `error` is the cause of a failure, or a note on a page that kept its copy |
| `http_status`, `content_type`, `etag`, `last_modified`, `fetched_at` | crawl, scrape | What the server answered |
| `file_path` | crawl, scrape | The original under `files/` |
| `raw_path`, `content_hash` | scrape | The Markdown under `raw/` and `sha256:` plus its fingerprint, after normalizing line endings and trailing spaces |
| `title` | crawl, semanticer | The HTML title, replaced by the model's title once summarized |
| `summary_path`, `summary_hash` | semanticer | The summary file and its fingerprint |
| `intra_tags` | semanticer | The tags of the document: a list for each of the five axes |

`config` is written in parts: each command records its own settings and leaves the others.

| Keys | Written by | Content |
| --- | --- | --- |
| `seeds`, `allow_subdomains`, `include_prefixes`, `exclude_path_contains`, `discover_sitemaps` | crawl | The scope. `include_prefixes` maps a host without `www` to its list of prefixes |
| `max_pages`, `max_depth`, `sitemap_only` | crawl | Limits. `null` means no limit |
| `rate_limit`, `burst`, `crawl_concurrency`, `ignore_robots` | crawl, scrape | Request behaviour |
| `js_fallback` | scrape | |
| `semantic_model`, `lang`, `llm_concurrency` | semanticer | The model, the language, the calls at a time |

The counters in `stats` are recomputed on every save:

| Counter | Counts |
| --- | --- |
| `urls_discovered` | All entries in the list, `out_of_scope` ones included |
| `urls_fetched_ok` | Pages with a scraped copy: `fetched`, `empty`, `tagged`, `semantic_error` |
| `urls_failed` | Status `failed` |
| `urls_tagged` | Status `tagged` |

## Statuses

A page moves down this table as the stages run.

| Status | Set by | Meaning |
| --- | --- | --- |
| `discovered` | crawl | Listed and in scope. Not scraped yet, or changed since it was |
| `fetched` | scrape | Stored, with at least 200 characters of text. Waiting for the semanticer |
| `empty` | scrape | Stored, but with under 200 characters of text, or in a format `scrape` cannot read (anything but HTML, PDF, Word `.docx`, Excel `.xlsx` and plain text). Not read by the semanticer |
| `tagged` | semanticer | Summary and tags written. The end state |
| `semantic_error` | semanticer | The model failed twice. Retried by the next `semanticer` |
| `blocked_auth` | crawl, scrape | HTTP 401 or 403. Not requested again |
| `out_of_scope` | crawl, scrape | Host out of scope, or a redirect left the scope or the section. Not requested again |
| `failed` | crawl, scrape | Request error, a PDF, Word or Excel file that cannot be opened, or `robots.txt` refusal. Retried |

## Summary file

```markdown
---
title: "Studies"
source: "https://www.es.uzh.ch/en/studies.html"
content_hash: "sha256:…"
model: "claude-haiku-5-5"
lang: en
intra_tags:
  organisation: ["English Department"]
  publics: ["Students"]
  types_document: ["Home page"]
  offre_etudes: ["Bachelor", "Master"]
  themes: ["English literature", "Linguistics"]
---

## Summary

…
```

The section heading is `## Résumé`, `## Zusammenfassung` or `## Summary`, depending on `--lang`. The title is the one returned by the model, or else the HTML title, or else the URL.

## validate

`validate` reads the run again without fetching or calling the model. For each `tagged` page it checks that:

- the file in `raw/` exists and its hash is the page's `content_hash`;
- the summary file exists, its hash is the page's `summary_hash`, and its header has the same `source`, `content_hash` and `intra_tags` as the page;
- the `model` of the header is the one of the run configuration.

For `infered_taxonomy.json` it checks that:

- the file exists and keeps its rules ([Semanticer](semanticer.md#reading-the-result));
- every tag of the run has its place in it;
- its list of documents is the one that `crawl.json` gives.

It prints `validate: ok` when there is nothing to report. Otherwise it lists the problems on standard error and exits with code 2. A missing or unreadable `crawl.json` exits with code 1.

`validate` shows that the files are well formed and agree. It cannot tell whether the tags are the right ones.
