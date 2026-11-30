# Resume and cache

Every command is resumable: run it again on the same `--out` and it continues. `crawl.json` records the status of each URL, and `finished_at` stays empty until a command has finished. An interruption leaves on disk everything already written; `crawl` and `scrape` save the manifest every two seconds, so at most the last two seconds of statuses are lost and redone.

Each command works out what is left to do from the statuses:

| Command | Takes pages that are | Skips |
| --- | --- | --- |
| `crawl` | In the queue from the start URLs, sitemaps and links | `blocked_auth` and `out_of_scope` |
| `scrape` | `discovered` or `failed` | Pages already stored, unless `--refresh` |
| `semanticer` | `fetched` or `semantic_error`, or whose summary is out of date; then the tags that have no place yet | `empty`, current summaries, tags already placed |
| `faq` | Scraped, with at least 200 characters of text | Answers of the model that are current |

## Scope of a run

The first `crawl` fixes the scope of a run directory. A later `crawl` or `run` on the same directory is refused, with exit code 1, when the start URLs are not the same, or when the prefixes, the exclusions or the sitemap choice differ. Changing `--max-pages` does not block a resume.

`scrape` and `semanticer` take the scope from the directory. Each command rewrites only its own settings in `crawl.json`: `semanticer` records its model and language and leaves the crawl limits alone.

## HTTP cache

`crawl` sends `If-None-Match` and `If-Modified-Since` for an HTML page it has already read, when the server gave those headers. On a 304 the links are read back from `raw/<hash>.links.txt` and nothing is downloaded. On a 200 with different bytes, a page that was already scraped goes back to `discovered`, so the next `scrape` reads the new copy.

`scrape` only asks again for stored pages with `--refresh`, and then with the same conditional headers. A 304 keeps everything. A 200 is extracted again; if the resulting Markdown is identical, the summary and tags are kept.

A host that returns a `Last-Modified` equal to the time of the request never produces a 304. The body is downloaded again, and the comparison of the Markdown decides.

`blocked_auth` and `out_of_scope` pages are not requested again. `failed` pages are, including a `robots.txt` refusal.

If a page that already has a stored copy fails on a later run, the copy and its status are kept, and the failure is written to the page's `error` field.

## When a model call is skipped

`runs/<id>/cache.sqlite` records what each summary was made from, one row per source URL in the table `semantics`. The summary and the tags of a page are reused when the hash of its Markdown, the model and the language are unchanged, and `summaries/<hash>.md` still exists.

| You change | Read again | Taxonomy |
| --- | --- | --- |
| The page content | That page | Grows with its new tags |
| The model | Every page | Grows with the new tags |
| `--lang` | Every page | Made again in that language |
| `infered_taxonomy.json`, through `infered apply` | Nothing | Keeps the corrections |
| `--rebuild` | Nothing | Made again from the tags |

A tag that has a place in `infered_taxonomy.json` is never asked again. Terms set aside stay aside, until `--rebuild`. The file is saved after each group of terms, so an interruption loses at most the groups in progress.

A new version of a prompt or of the cleaning does not make summaries out of date. Naming a URL on the command line of `semanticer` reads it again whatever the cache says. Pages of one site with the same text share one call.

Before a call, the page goes back to `fetched` and loses its summary and tags, and the manifest is written. A crash during the call therefore leaves the page to be read again, never with tags that belong to an older text. When the subscription limit is reached, the command stops with exit code 1; the pages not read yet keep the status `fetched`.

`faq` keeps its answers in `faq.json` and not in `cache.sqlite`. The model's answer for a page is reused when the Markdown, the model and the criterion (the prompt and the FAQ words) are unchanged. Unlike the other prompts, a change of the FAQ prompt does make old answers out of date. The rule, which calls no model, is applied again each time.

## Runs made by older versions

A run directory keeps its version in `schema_version`. An older one is upgraded in memory when a command opens it, and written back as version 3. The crawl is kept: stored Markdown, links, validators. The model work is done again by `semanticer`.

- **Version 2** had a summary stage and a classification stage. Pages in `summarized`, `summary_error`, `tagged` or `tag_error` go back to `fetched`. Their files in `summaries/` are replaced; `digests/` is no longer read and can be deleted.
- **Version 1** made both in one call. Pages in `digest_ok` and `digest_error` go back to `fetched`. Word and Excel files, which version 1 stored as if they were HTML, go back to `discovered` so that `scrape` handles them properly. There is no original under `files/` for the kept pages; `scrape --refresh` downloads them if you want them.

Version 1 only read sitemaps when prefixes were set. If such a run was made without them, pass `--no-sitemap` to `crawl` to match its recorded scope.
