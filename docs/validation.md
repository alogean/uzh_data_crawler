# Validation against a hand-made catalogue

This page explains how the tags of the semanticer are compared with a catalogue a person filled in, how the note out of 100 is computed, what it does not measure, and how the result reaches the Validation tab of the dashboard. At the end you can run the comparison again and read its files.

```bash
.venv/bin/python benchmarks/catalogue_validation.py --subject --dest browser/validation
```

```text
parts: {'organisation': 94.6, 'theme': 86.0, 'level': 90.4, 'subject': 95.9, 'format': 99.5} -> note 91.9
validation: 511 rows, 411 scored, note 91.9 -> browser/validation/validation.json
```

## The idea

A person described 511 pages of the Faculty of Business, Economics and Informatics: which unit a page belongs to, which study level, which domain, which format. That list is the **catalogue**. The system never saw it. We let the system tag the same pages, then ask, field by field: does it say the same thing as the person?

Read the diagram from left to right: the catalogue and the run meet at the URL, each compared field gets a verdict, and the verdicts add up to the note.

```mermaid
flowchart LR
    cat[("manually_validated_wwf_data_catalog.csv<br/>511 rows, one URL each")] --> scrape
    subgraph run["runs/wwf-validation"]
        scrape["scrape<br/>the URLs on uzh.ch"] --> sem["semanticer<br/>summaries, tags, inferred taxonomy"]
    end
    cat --> join{"join by URL"}
    sem --> join
    join --> verdicts["one verdict per field<br/>exact, partial, wrong"]
    verdicts --> note["note out of 100"]
    verdicts --> json[("browser/validation/validation.json")]
```

## The steps

1. **The catalogue.** `manually_validated_wwf_data_catalog.csv` at the repository root: the first two sheets of an Excel workbook, merged without duplicates. It is not in git, because it names contact persons.
2. **A dedicated run.** `scrape URL… --out runs/wwf-validation` downloads the catalogue's URLs, then `semanticer --out runs/wwf-validation` tags them. The inferred taxonomy is **not corrected by hand**: the note must measure what the system produces alone.
3. **The join.** A row and a page are the same when their URLs match without `www.`, without `.html`, without a trailing slash, with decoded accents and sorted query parameters.
4. **The verdicts and the note**, below.

Not every row can be graded. The states of the 511 rows:

| State | Rows | Meaning |
| --- | --- | --- |
| `tagged` | 411 | Downloaded, read and tagged: these enter the note |
| `not_found` | 41 | The server answers 404: a dead link in the catalogue |
| `external` | 34 | Outside `uzh.ch`: the scraper does not download it |
| `empty` | 13 | Under 200 characters of text |
| `out_of_scope` | 6 | Redirects to another site |
| `robots` | 5 | Excluded by `robots.txt` |
| `blocked_auth` | 1 | Asks for a password |

## What is compared with what

| Catalogue column | Compared with | How | Weight |
| --- | --- | --- | --- |
| `scope` (UZH, OEC, DBA, IFI, DF, ECON) | The document's terms on the `organisation` axis | A fixed table: one set of units per value | 30 |
| `expert`, `topic` | Its terms on `themes`, and where it helps on `publics`, `types_document`, `organisation` | An expected concept per topic, tied by hand to terms of the run | 30 |
| `BA/MA` | Its terms `bachelor` and `master` on `offre_etudes` | A rule | 15 |
| `name`, `description` | Its title and the start of its summary | A model's judgement (Claude Haiku), with `--subject` | 20 |
| `source_type` | The content type of the downloaded file | Direct comparison | 5 |

`owner`, `contact_person`, `logic`, `priority`, `review_frequency`, `chunking_enabled` and `page_offset` have no counterpart in the tags and stay outside the note.

Each field gets one of three verdicts:

| Verdict | Counts | Example |
| --- | --- | --- |
| exact | 1 | A page with `scope` DBA carries "Institut für Betriebswirtschaftslehre", or a term below it |
| partial | 0.5 | The same page carries only "Faculté des sciences économiques", the broader term |
| wrong | 0 | It carries neither |

The note is the weighted mean of the five fields. Two details:

- **`scope` UZH** is exact as soon as the document carries one central unit, even next to a faculty term. With neither a central unit nor a faculty term it is partial.
- **`BA/MA` Both** is the catalogue's default value. Only the rows BA or MA enter the note; the rows Both are reported apart.

## The correspondence tables are tied to one run

The catalogue and the taxonomy do not share a vocabulary, and the `themes` axis has no reference: its terms are inferred anew by each run. So the sets of terms that count for each catalogue value (`WWF`, `CENTRAL`, `DEPT`, `TOPIC` at the top of [`benchmarks/catalogue_validation.py`](../benchmarks/catalogue_validation.py)) name node ids of the inferred taxonomy of `runs/wwf-validation`. They were written by hand after reading that tree.

After a new semanticer pass on that run the ids change. The script then stops on the first unknown id; read the new tree (`infered tree --out runs/wwf-validation --axis themes`) and write the sets again.

## What the note does not say

- **Presence, not precision.** A field is exact when one term of the document fits. A document carries about five theme terms and three organisation terms; a system that tags too widely would also score well. The catalogue gives one value per row, so it cannot measure terms that are too many.
- **The tables are a judgement.** Another person would decide a few cases differently.
- **The subject field tells little.** It compares two descriptions of the same URL and is almost never wrong.
- **Some "wrong" are choices of the catalogue.** A library page listed under the scope of a department is tagged with the library, which publishes it.
- **One faculty.** The note holds for these pages and says nothing about other faculties.

## The files

| File | Content | In git |
| --- | --- | --- |
| `runs/wwf-validation/validation_details.csv` | One line per catalogue row: manual values, terms found, verdict per field | No |
| `runs/wwf-validation/validation_report.json` | Counts per field, per `scope` and per topic | No |
| `runs/wwf-validation/subject_verdicts.json` | The model's verdicts on the subject, reused by later executions | No |
| `browser/validation/validation.json` | The data of the Validation tab, written with `--dest`: the figures, the correspondence tables and the rows, without `description`, `owner` and `contact_person` | Yes: public on GitHub Pages, as the user decided on 2026-12-02 |

## The Validation tab

The dashboard reads `browser/validation/validation.json` when the tab is opened ([Dashboard](dashboard.md#validation)). Without the file the tab says that no validation is loaded and shows the command.
