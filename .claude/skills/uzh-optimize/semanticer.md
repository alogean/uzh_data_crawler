# Semanticer: what was tried

Measures, one per idea, are in `docs/semanticer-performance.md`. Benchmarks: `benchmarks/semanticer_speed.py` (summary and tags of 13 documents) and `benchmarks/semanticer_taxonomy.py` (the taxonomy, from fixed tags of four sites).

## In the code, and why

- **Claude Haiku 5.5 through `claude -p`**, on the subscription. Four times faster than `gemma4:e2b` on documents, with better summaries; half the time and better trees than `qwen3.5:9b` on the taxonomy. Each call is a process: about 1 s of start-up, which runs in parallel.
- **One call per document** for the summary and the tags.
- **The unit of the site comes from the page titles, and the code adds it** (`sites.py`). The model gets it for the summary, and the path of the address without the host.
- **Five `TAG axis:` lines**, after the summary, with an invented example whose words are filtered.
- **Scaffold first**: known names need no model, and the top of the tree is never left to it.
- **Answers by concept name**, not by number: Haiku miscounts in a list of 125.
- **Effort `low` to read, `medium` to place.** Low places worse.
- **20 terms per call**, up to three rounds, then one pass that unites the members of a node.
- **A node from 3 documents.**

## Rejected: do not retry without a new reason

- Free placement in a tree that grows from nothing: "Astrophysique = Biologie" with `qwen3.5:9b`.
- Letting the model open a top-level concept: a hundred roots.
- Showing the host to the model: it reads abbreviations as units (`df` = faculty of law, `IPZ` = psychology).
- Asking the model to write the unit of the site on the `TAG organisation` line: it names fewer other units.
- Dropping the units whose words are not in the text: many of them are right (inflected, cut over two lines, translated).
- Tag lines before the summary: the summary disappears (`gemma4`).
- A real unit or study level in the example of the prompt: it leaks into the answers (`gemma4`).
- Local models for either half. `qwen3.5:9b` answering by number is the best of them for the taxonomy.

## Traps

- **The benchmark barely sees a wrong unit**: its 13 documents come from sites the model guesses right. After a change of the prompt, count on a whole run the documents that carry the unit of their site, and read those of a faculty that has no host in the run.
- **Uniting settled nodes again makes the tree drift**: each growth merged a few more ("Notes de diplôme", 46 pages, into "Mentions de diplôme", 11). `grow` leaves alone what was there before it started.
- **The scaffold was written after reading the tags of `mnf` and `students`.** They score 0.99 and prove nothing. `grc` and `int` are the measure, and two concepts were added after seeing them: judge a change on a site nobody looked at as well.
- **`benchmarks/semanticer_taxonomy/` holds tags written by `gemma4:e2b`**, kept so that numbers stay comparable.
- The score varies by about 0.02 between runs. Use `--runs 2` at least.
- The speed depends on the network and the hour.
- The gold of the tags was written for French tags: a German tag counts as missing.
