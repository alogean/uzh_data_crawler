# Semanticer performance

This page says how fast and how good the [semanticer](semanticer.md) is, how both are measured, what was tried, and why it uses Claude Haiku 5.5 instead of a model on your machine. Read it before changing a prompt, the scaffold, the model or the calls.

## The result

Measured on 30 November 2026, on an Apple M3 Max with 48 GB. "Local" is the best setting found with local models, `gemma4:e2b` for the documents and `qwen3.5:9b` for the taxonomy.

| | First version (local) | Best local | **Now (Haiku 5.5)** |
| --- | --- | --- | --- |
| Reading 13 documents | 32.5 s | 34 s | **8 s** |
| Facts found in the summaries | 80% | 86% | **97%** |
| Needed tags found | 69% | 91% | 90% |
| Tags that are right | 70% | 88% | 89% |
| Taxonomy of two sites, score | 0.60 | 0.83 | **0.92** |
| Taxonomy of two sites, time | 232 s | 189 s | **97 s** |

The first version's taxonomy was measured on `mnf` and `students`, before `grc` and `int` were prepared. The two tag lines are equal within the noise; they are measured on prompts first tuned for `gemma4`.

A whole site nobody had looked at, `oec-studies` (163 pages read): 1 min 19 s to 1 min 25 s in all, over three runs, no failed page, about 285 nodes, and `validate: ok`. Its tree was read from the top: it is coherent; some German labels remain, and a few names are too particular ("RVO16").

### What it costs

The calls go through the `claude` command, on the subscription. At list prices ($0.10 and $0.50 per million tokens), a document is estimated at less than $0.001: a site of 1,000 pages at less than a dollar. Each call starts a process, about 1 s, which counts little because 16 run at once. The API used directly would save that second; it could not be measured, for lack of credits on the key.

## How it is measured

### Documents

```bash
.venv/bin/python benchmarks/semanticer_speed.py --runs 3        # the times need several runs
```

The documents are fixed, in [`benchmarks/semanticer_corpus/`](../benchmarks/semanticer_corpus/), each with the unit of its site, and chosen to be as different as possible: from 691 to 459,000 characters, German and English.

| Kind | Documents |
| --- | --- |
| Web pages | an event, a news list, a study home page, a programme page, exam dates, a FAQ |
| PDF | an organisation chart, a leaflet, a regulation, a reading list, a regulation of 459,000 characters |
| Word and Excel | a registration form, a study planning table |

The reference is in [`benchmarks/semanticer_reference/`](../benchmarks/semanticer_reference/). A large model, Claude Fable 5.2, read each document and wrote two things: a summary, and a **checklist** of 9 to 12 facts that any good summary of that document must contain. The facts include four points that describe any document: publishing unit, audience, kind of document and study level.

The time is that of the real `semanticer --tags-only` command. A run counts only when every document is read, in French, with enough facts (70% on average, 30% in the worst), at most 4 invented numbers, and enough right tags.

**The tags** are judged against [`tags.json`](../benchmarks/semanticer_reference/tags.json): for each document and axis, the tags it needs and those it may have. *Recall* is the share of the needed tags found. *Precision* is the share of the tags that are needed or allowed; subjects are not judged for precision, since many are right. One check is fragile with Haiku: the organisation chart, a list of names, was once in three runs counted as not French.

### Taxonomy

```bash
.venv/bin/python benchmarks/semanticer_taxonomy.py --runs 2
.venv/bin/python benchmarks/semanticer_taxonomy.py --sites mnf,students   # did anything break?
```

The input is fixed: the intra tags of 120 pages of each site, in [`semanticer_taxonomy/`](../benchmarks/semanticer_taxonomy/). [`gold.json`](../benchmarks/semanticer_taxonomy/gold.json) holds about 680 expectations of a reader who knows the University:

| Measure | Question | Example |
| --- | --- | --- |
| `same` | Do these labels lead to one node? | "Prix Mercator", "Mercator Awards" |
| `different` | Are these two not names of one node? | "Admission", "Exmatriculation" |
| `under` | Is this label below the right concept? | "Immunothérapie" is under medicine, health or immunology |
| `own` | Does a term used by 3 documents name a node? | Without it, filing everything under ten nodes would score well |

The score is the mean of the four.

**What this does not prove.** The scaffold was written after reading the tags of `mnf` and `students`, so they score 0.99 and only show that nothing broke. `grc` and `int` are the measure: about 70% to 80% of their subjects were unknown to the scaffold. Two concepts (refugees, visas) were added after seeing their errors, which makes 0.92 a little optimistic. Expectations and scaffold come from the same author. `same` is the weakest measure, 0.74: some of its pairs can be argued ("Orientation universitaire" and "Orientation académique").

## The iterations

### Documents

Each row is the median of 3 runs. Rows 1 to 8 use `gemma4:e2b`, 4 at a time; the others `claude-haiku-5-5`.

| # | Idea | Time | Facts | Tags: recall | precision | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | One call: the summary, then five `TAG` lines | 32.5 s | 80% | 69% | 70% | Start |
| 2 | Read `TAG` lines glued on one line | 32.2 s | 80% | 86% | 86% | **Kept** |
| 3 | A narrower instruction per axis, unit names not translated | 38.6 s | 85% | 87% | 77% | **Kept**, needs row 4 |
| 4 | Drop bare words; keep only the study levels the text names | 35.2 s | 82% | 86% | 82% | **Kept** |
| 5 | One example of the five lines | 34.4 s | 84% | 86% | 87% | Replaced by row 7: the faculty of the example leaks |
| 6 | Tag lines before the summary | 33.7 s | 78% | 86% | 83% | Dropped: 1 to 3 summaries missing |
| 7 | An invented example, its words filtered | 33.8 s | 87% | 92% | 89% | **Kept** |
| 8 | A comma separates only when nothing else does | 34.0 s | 86% | 91% | 88% | **Kept** |
| 9 | Haiku, 4 at a time | 25.1 s | 95% | 84% | 83% | Faster and better summaries |
| 10 | Haiku, 8 at a time | 13.6 s | 95% | 86% | 87% | |
| 11 | Haiku, 13 at a time | 7.8 s | 95% | 85% | 85% | |
| 12 | The four lines other than the units always translated | 8.3 s | 97% | 87% | 89% | **Kept** |
| 13 | Haiku, 16 at a time | 7.9 s | 97% | 88% | 88% | **Kept** |
| 14 | Examples of translated key words | 8.4 s | 97% | 90% | 89% | **Kept** |
| 15 | The unit of the site, read in the page title, as the first choice for the `TAG organisation` line | not this test | | | | Dropped: the model then names fewer of the other units (175 → 168 tags on 70 pages) and copies what surrounds the name |
| 16 | The same, but the code adds the unit; the host hidden from the model | 8.9 s | 96% | 91% | 91% | Better tags, but the organisation chart was refused twice as not French |
| 17 | Row 16, "titles and functions of persons" named in the language rule | 8.4 s | 96% | 89% | 89% | **Kept**: the code today. Old code in the same session, 5 runs each: 8.3 s, 97%, 88%, 88%, one run refused |

Rows 15 to 17 are about a fault that the 13 documents of the benchmark do not show. On `studiverse` (1,105 documents) 14 were tagged "Faculté de droit" and 13 of them wrongly, because the model read the host `df.uzh.ch`.

| On `studiverse` | Before | After |
| --- | --- | --- |
| Documents that carry the unit of their site | 943 | 1,105 |
| Organisation tags whose words are not in the document | 255 of 3,308 | 89 of 3,216 |
| Wrongly tagged "Faculté de droit" | 13 | 1 |

Part of the 89 are right: a name that the text inflects ("Philosophischen Fakultät") or cuts over two lines. 319 pages were read again for this table.

Pages with the same text also share one call now. It does not show here; on `students` it spares 15% of the calls.

### Taxonomy

Times are for two sites. Rows 1 and 2 are `mnf` and `students`, the others `grc` and `int`.

| # | Idea | Model | Time | Score | Verdict |
| --- | --- | --- | --- | --- | --- |
| 1 | Free placement in a numbered tree, then merge and group | qwen | 232 s | 0.60 | Start. "Astrophysique = Biologie" |
| 2 | Scaffold: known names first, the rest in a closed list of concepts | qwen | 51 s | 0.99 | **Kept**. The score means nothing here |
| 3 | The same, on sites the scaffold does not know | qwen | 115 s | 0.79 | The honest start; 100 concepts at the top |
| 4 | No new top-level concept; a hint per axis | qwen | 129 s | 0.79 | **Kept**: 12 at the top |
| 5 | "Another name" only when a distinctive word is shared | qwen | 118 s | 0.76 | **Kept**: stops false names |
| 6 | Twins: terms written alike are put together first | qwen | 105 s | 0.79 | **Kept** |
| 7 | Reject only persons, dates and nonsense | qwen | 129 s | 0.80 | **Kept** |
| 8 | The model copies the key word in its answer | qwen | 189 s | 0.83 | Best local result, much slower |
| 9 | Haiku as it is, low effort | Haiku | 49 s | 0.78 | Miscounts in the numbered list |
| 10 | Answer with the name of the concept; synonyms among new terms | Haiku | 57 s | 0.79 | **Kept** |
| 11 | The same | qwen | 244 s | 0.73 | Dropped: worse, and one answer looped |
| 12 | Medium effort; answers that name a key word are read | Haiku | 112 s | 0.88 | **Kept** |
| 13 | A pass unites the members of a node that are the same; 12 calls at once | Haiku | 84 s | 0.87 | **Kept** with row 14 |
| 14 | What was left out or rejected is asked again | Haiku | 113 s | 0.90 | **Kept**: rejections become sensible |
| 15 | 20 terms per call, 16 at once; refugees and visas in the scaffold | Haiku | 96 s | 0.92 | **Kept** |
| 16 | Low effort | Haiku | 72 s | 0.87 | Dropped |
| 17 | A name is held by one node only (a fault row 16 showed) | Haiku | 113 s | 0.92 | **Kept** |
| 18 | A node from 3 documents instead of 2 | Haiku | 97 s | 0.92 | **Kept**: 474 nodes instead of 621, 286 instead of 445 on `oec-studies` |
| 19 | A later growth compares only what is new | Haiku | not this test | | **Kept**: adding 25 pages to a run of 1,100 takes 21 s instead of 49 s, and no node that was there is lost (4 of 768 were) |

Row 1 is the mean of three measures only: `own` came with row 2. The two passes of row 17 took 128 and 97 s; the score of one run varies by about 0.02. A third round of questions was added last, for the one term in six hundred that two rounds left out; it was not measured.

## Not tried

- The API used directly, or batches: no credits on the key that day.
- An embedding model to find synonyms.
- Larger Claude models, for the taxonomy.
- Growing the taxonomy while the documents are still being read.

## The local past

Until this change the summary was a stage of its own, `summarize`, on local models. Its fifty iterations follow, unchanged, for whoever goes back to a local model. "Now" and "kept" in this part speak of that stage, and the command names are those of that time.

| | Before | After fifty iterations |
| --- | --- | --- |
| Time, 13 documents (median) | 381 s | 30 s |
| Documents that fail | 3 or 4 of 13 | 0 |
| Facts of the checklist found | 37% | 85% |
| Model | `qwen3.5:9b` | `gemma4:e2b` |

### Judged blind

Claude Fable 5.2 also graded three sets of summaries against the documents, without knowing which system wrote which. Means out of 5 over the 13 documents, a missing summary counting 0.

| System | Fidelity | Coverage | French | Serious errors | Missing |
| --- | --- | --- | --- | --- | --- |
| Before (`qwen3.5:9b`, JSON) | 2.3 | 1.8 | 1.8 | 5 | 3 |
| `qwen3.5:9b`, free text, whole input (row 11) | 3.5 | 4.6 | 4.6 | 5 | 0 |
| `gemma4:e2b` | **4.1** | **4.1** | **3.7** | **0** | 0 |

A serious error is a wrong unit, audience, kind or level, or invented content. The trade was this: `gemma4:e2b` makes no serious error and is the most faithful, but it covers less and writes a weaker French than the best setting of the larger model, which is five times slower. Its minor errors are real: mistranslated German terms, and in 6 of 13 summaries the publishing unit is vague or missing.

### Where the time went

Before any change, most of the time was wasted rather than spent:

- The model had to answer with JSON that follows a schema, with a repeat penalty of 1.25. It then wrote a summary on a single line, or stopped after one sentence, or looped until the ceiling of 4,096 tokens. A loop cost 86 s, and the call was tried twice.
- So 3 or 4 documents of 13 failed, and the others were poor.

Once that was fixed, the time of the model split into two halves of about the same size: **reading** the documents (about 90 s) and **writing** the summaries (about 100 s). Reading fewer characters and using a smaller model are what moved the number. Asking for shorter summaries, or sending more calls at once to the large model, did much less.

### The fifty iterations

Times are one run, except rows 49 and 50 (median of 3). A single run varies by about 20% on this machine, so only differences larger than that mean something. "Facts" is the mean share of the checklist found.

Rows 1 to 21 use `qwen3.5:9b`, whole input, unless stated. "Rejected by the guard" means the run does not count, whatever its time.

| # | Idea | Time | Facts | Verdict |
| --- | --- | --- | --- | --- |
| 1 | Free text instead of JSON with a schema | 204 s | 94% | **Kept**. One summary in German |
| 2 | Keep the schema, repeat penalty 1.0 | 369 s | 59% | Dropped: still loops, 3 documents fail |
| 3 | Free text and repeat penalty 1.0 | 186 s | 93% | **Kept** |
| 4 | Ask for 250 words at most | 172 s | 91% | **Kept** |
| 5 | Remove images and link targets before sending | 163 s | 90% | **Kept** |
| 6 | Also remove table rules, repeated lines, bold marks | 159 s | 94% | **Kept** |
| 7 | State in the system prompt that the summary is in French | 165 s | 91% | Kept, not enough alone |
| 8 | Cut the input at 32,000 characters (was 80,000) | 127 s | 93% | **Kept** |
| 9 | Cut at 16,000 | 103 s | 90% | Not kept with this model |
| 10 | Cut at 8,000 | 80 s | 88% | Not kept: loses the middle of long documents |
| 11 | Repeat the language request **after** the document | 154 s | 89% | **Kept**: ends the German answers |
| 12 | 150 words at most | 149 s | 85% | Dropped: no real gain, worst document falls to 56% |
| 13 | 100 words at most | 123 s | 81% | Dropped: loses substance |
| 14 | 1 call at a time | 187 s | 94% | Dropped |
| 15 | 4 calls at a time | 150 s | 88% | Same as 2 for this model |
| 16 | 8 calls at a time | 166 s | 91% | Same |
| 17 | 13 calls at a time | 157 s | 92% | Same |
| 18 | `num_ctx` 16,384 | 149 s | 91% | Dropped: no gain |
| 19 | Short documents first | 191 s | 92% | Dropped |
| 20 | Long documents first | 189 s | 91% | Dropped |
| 21 | Temperature 0 | 185 s | 89% | Dropped |
| 22 | `qwen3.5:9b-mlx` | 174 s | 85% | Dropped: the plain tag already runs on MLX |
| 23 | `qwen3.5:4b` | 93 s | 84% | Beaten by row 28 |
| 24 | `qwen3.5:4b-mlx` | 95 s | 88% | Beaten by row 28 |
| 25 | `qwen3.5:2b` | 68 s | 73% | Dropped: poor |
| 26 | `qwen3.5:2b-mlx` | 65 s | 76% | Dropped: poor |
| 27 | `qwen3.5:0.8b` | 67 s | 79% | Dropped: writes twice too much |
| 28 | `gemma4:e2b` | 44 s | 84% | **Kept** |
| 29 | `gemma4:e2b-mlx` | 45 s | 86% | Same as row 28 |
| 30 | `gemma4:e4b` | 87 s | 92% | Not kept: twice slower. The choice if coverage matters more |
| 31 | `ministral-3:3b` | 205 s | 92% | Dropped: slow |
| 32 | `ministral-3:8b` | 379 s | 94% | Dropped: very slow |
| 33 | `granite4.1:3b` | 150 s | 65% | Rejected by the guard |
| 34 | `nemotron-3-nano:4b` | 80 s | 79% | Dropped |
| 35 | `gemma4`, input cut at 32,000 | 35 s | 85% | **Kept** |
| 36 | `gemma4`, cut at 16,000 | 35 s | 87% | Not kept: no faster than 32,000 |
| 37 | `gemma4`, cut at 8,000 | 28 s | 79% | Dropped: loses substance |
| 38 | `gemma4`, 150 words | 35 s | 80% | Dropped: worst document at 50% |
| 39 | `gemma4`, 1 call at a time | 58 s | 85% | Dropped |
| 40 | `gemma4`, 4 calls at a time | 36 s | 87% | **Kept**, see row 49 |
| 41 | `gemma4`, 8 calls at a time | 30 s | 87% | See row 50 |
| 42 | `gemma4` without the Markdown cleaning | 43 s | 80% | Rejected by the guard: cleaning confirmed |
| 43 | `gemma4`, repeat penalty 1.25 | 43 s | 86% | Dropped: slower |
| 44 | `gemma4`, `num_ctx` 16,384 | 38 s | 87% | Dropped |
| 45 | `gemma4`, temperature 0 | 43 s | 84% | Dropped |
| 46 | `gemma4:e2b-it-qat` | 70 s | 87% | Dropped: slower |
| 47 | `gemma4:e2b-nvfp4` | 42 s | 86% | Dropped: no gain |
| 48 | `qwen3.5:4b-mtp-q4_K_M` (speculative decoding) | 151 s | 87% | Dropped: slower |
| 49 | `gemma4`, cut at 32,000, 4 at a time, 3 runs | 29 s | 84% | **The setting kept** |
| 50 | The same with 8 at a time, 3 runs | 28 s | 86% | Dropped: within the noise, and Ollama only serves 4 at once |

Two things were found about the measurement itself.

**Ollama caches prompts.** A document sent twice is not read the second time. The first version of the benchmark let this happen between runs, and rows 4 to 6 looked twice as fast as they are. The benchmark then unloaded the model before each run, and the rows above were all measured after that correction.

**The cleaning as first measured damaged tables.** It could join the rows of a table into one line. The code in the package keeps rows apart; the "final" figures come from that code.
