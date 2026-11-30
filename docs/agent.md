# Taxon and its skills

Opening this repository in Claude Code gives you **Taxon**, the agent of this project: [`CLAUDE.md`](../CLAUDE.md) at the root is loaded at the start of every session and tells Claude its name and its mission, which is to keep [`taxonomy.json`](../taxonomy.json) true to the UZH web it describes. Taxon has six skills. Three are the instructions for one stage each, and each stage is one command of the `uzh_crawler` package. `faq_explorer` finds the pages of a domain that contain an FAQ. `taxon-gate` keeps the taxonomy itself: it reads, checks, changes and exports it through the `taxonomy` command. `uzh-optimize` is about the code: how to make a stage faster.

| File | Role |
| --- | --- |
| [`CLAUDE.md`](../CLAUDE.md) | Taxon: name, mission, how the stages fit together, how to propose taxonomy changes. Loaded automatically |
| [`AGENTS.md`](../AGENTS.md) | The same instructions for Codex: it tells Codex to load and follow `CLAUDE.md`, which wins on any conflict |
| [`.claude/skills/uzh-crawl/SKILL.md`](../.claude/skills/uzh-crawl/SKILL.md) | Listing the URLs of a domain |
| [`.claude/skills/uzh-scrape/SKILL.md`](../.claude/skills/uzh-scrape/SKILL.md) | Downloading and storing documents |
| [`.claude/skills/semanticer/SKILL.md`](../.claude/skills/semanticer/SKILL.md) | Summaries, tags, and the taxonomy of a run |
| [`.claude/skills/faq_explorer/SKILL.md`](../.claude/skills/faq_explorer/SKILL.md) | Finding the pages of a domain that contain an FAQ |
| [`.claude/skills/taxon-gate/SKILL.md`](../.claude/skills/taxon-gate/SKILL.md) | Reading, checking, changing and exporting the taxonomy |
| [`.claude/skills/uzh-optimize/`](../.claude/skills/uzh-optimize/SKILL.md) | Making a stage faster: the method, and what was already tried for `crawl`, `scrape` and `semanticer` |
| [`.claude/agents/taxon.md`](../.claude/agents/taxon.md) | Taxon as a subagent, for a task delegated to the background. It follows `CLAUDE.md` |

## Who does what

Four actors are involved, and the split between them is deliberate.

- **The Python package** does everything that must be exact and repeatable: HTTP, scope rules, file storage, hashes, caches, the rules of the taxonomies, validation.
- **The models** read documents. Claude Haiku writes each summary and its tags, and says where a new tag belongs in the taxonomy of the run; the package decides what is written. A local model (Ollama) judges the FAQ pages.
- **Taxon** (Claude) decides what to run and in which order, reads the results, reports, corrects the taxonomy of a run through `infered apply`, and proposes changes of `taxonomy.json` through the `taxonomy` command. The commands write the files; Taxon never edits them by hand.
- **You** decide which proposals enter `taxonomy.json`. Taxon accepts a proposal only when you name its id.

## Two standing duties

Whatever it is asked to do, Taxon keeps two things true. Both are rules in [`CLAUDE.md`](../CLAUDE.md).

**The documentation describes Taxon as it is.** Whenever Taxon changes how the project behaves, it updates the pages and diagrams that describe that behaviour in the same piece of work, and keeps them simple, built on examples, and visual.

**Taxon's state is on GitHub.** The state is everything git tracks: `CLAUDE.md`, the skills, the code, the tests, the documentation and the taxonomy. Crawl data under `runs/` is not part of it.

The first thing Taxon does in a session is compare the local copy with GitHub and align them. The diagram reads from top to bottom: one check, then one action per situation.

```mermaid
flowchart TD
    start["Session opens"] --> fetch["git fetch origin<br/>git status -sb"]
    fetch --> state{"Local copy<br/>compared with GitHub"}
    state -- "identical" --> ready["Go on with the request"]
    state -- "GitHub is ahead" --> pull["git pull --ff-only"]
    state -- "local is ahead" --> push["git push"]
    state -- "both moved" --> rebase["git pull --rebase<br/>then git push"]
    state -- "uncommitted changes" --> commit["Run the tests,<br/>commit, push"]
    pull --> ready
    push --> ready
    rebase --> ready
    commit --> ready
    rebase -. "conflict" .-> ask["Stop and ask"]
    commit -. "tests fail" .-> ask
```

During the session, each finished piece of work ends the same way: tests pass, documentation updated, commit, push. Taxon stops and asks instead of pushing when a pull hits a conflict, when tests fail on changes it did not make, or when GitHub refuses the push. It never rewrites history on GitHub.

## Using Taxon

Open Claude Code in the repository and ask. There is nothing to select: the session is Taxon.

```text
List all the URLs of oec.uzh.ch.
Survey phil.uzh.ch end to end.
Infer the taxonomy of runs/phil and show me its themes.
Which units of runs/phil have no node in taxonomy.json?
Which pages of int.uzh.ch contain an FAQ?
```

For a long survey that should not occupy the session, ask for it to be delegated to the `taxon` subagent.

## The three stage skills

| Skill | Input | Output | Needs |
| --- | --- | --- | --- |
| `uzh-crawl` | A domain or a section URL | `urls.txt`, the list of all URLs, and `crawl.json` | Network |
| `uzh-scrape` | URLs, or the list of a crawl | `files/` (originals) and `raw/` (Markdown text) | Network |
| `semanticer` | Scraped documents | `summaries/` (summary and tags), `infered_taxonomy.json` | `claude` |

Each stage only needs the output of the one before it, so they can be run on different days, on a subset of URLs, or redone alone.

The semanticer ends with Taxon's own work. The model places each tag with a view of one axis; Taxon then reads the whole tree, looks for doubles, overlaps and misplaced nodes, and corrects them with what it knows of the University ([Semanticer](semanticer.md#correcting-it)).

## The FAQ skill

`faq_explorer` takes a domain and returns the list of its pages that contain an FAQ, for example `int.uzh.ch`. It runs `crawl` and `scrape`, then the `faq` command, which answers yes or no for each scraped page. Taxon then reads the yes answers and the doubtful no answers, and reports them with the pages it could not read. How a page is judged is in [FAQ explorer](faq.md).

## The optimization skill

`uzh-optimize` is not a stage. It is what Taxon loads when the request is "make this faster", and it serves as a memory: `crawl` and `scrape` were each tuned in twenty measured attempts, the semanticer in close to eighty, and most attempts failed. Without a record, the next session would try the same dead ends again.

A skill is a folder, and Claude reads its files only when it needs them. This skill uses that to separate what is general from what is specific:

| File | Holds | Read |
| --- | --- | --- |
| [`SKILL.md`](../.claude/skills/uzh-optimize/SKILL.md) | The method, and the lessons that held for both stages | Every time the skill is loaded |
| [`crawl.md`](../.claude/skills/uzh-optimize/crawl.md) | For `crawl`: what is in the code and why, what failed, the traps, what limits the speed now | Only before work on the crawl |
| [`scrape.md`](../.claude/skills/uzh-optimize/scrape.md) | The same for `scrape` | Only before work on the scrape |
| [`semanticer.md`](../.claude/skills/uzh-optimize/semanticer.md) | The same for `semanticer` | Only before work on the semanticer |
| [`summarize.md`](../.claude/skills/uzh-optimize/summarize.md) | What summarizing with local models taught | Only to go back to a local model |

A stage skill such as `uzh-scrape` says how to *run* the stage and stays short. It points to `uzh-optimize` in one sentence, so a session that only scrapes a site never loads the history of the optimization.

The method is a loop. Read the diagram from the top: one idea goes round once, and it is written down whether it is kept or not.

```mermaid
flowchart TD
    read["Read the stage file:<br/>what was already tried"] --> base["Measure today's median<br/>with the benchmark"]
    base --> profile["Find where the time goes"]
    profile --> change["Make one change"]
    change --> test["Run the tests,<br/>then the benchmark"]
    test --> guard{"Same result<br/>as the reference?"}
    guard -- "no" --> revert["Revert the change"]
    guard -- "yes" --> faster{"Faster by more<br/>than the noise?"}
    faster -- "no" --> revert
    faster -- "yes" --> keep["Keep the change"]
    keep --> record["Record it: a row in the performance page,<br/>a lesson in the stage file"]
    revert --> record
    record --> profile
```

The two records have different readers. The pages [Crawl performance](crawl-performance.md) and [Scrape performance](scrape-performance.md) tell the whole story to a person, with every measurement. The stage files of the skill are the short version Taxon acts on: do this, do not retry that, watch out for this.

For example, asking "can the scrape read PDF files faster?" makes Taxon open `scrape.md`, where it finds that three other PDF readers were already measured and lost, and why, before it writes any code.

## The taxonomy skill

`taxon-gate` is how Taxon keeps the taxonomy. Its leading idea is a **gate**: the `taxonomy` command is the only way to read or change [`taxonomy.json`](../taxonomy.json), so that every change is checked against the rules, versioned, and recorded with its reason. The rules, their sources and every command are in [Taxonomy management](taxonomy.md).

The skeleton has no node for most institutes, departments and services. The inferred taxonomy of a run names them: its `organisation` axis is the bridge from a crawl to `taxonomy.json`. The diagram reads from left to right: Taxon prepares, the command checks, you decide.

```mermaid
flowchart LR
    inferred[("infered_taxonomy.json<br/>units of a run")] --> hints["taxonomy hints<br/>lists the units"]
    hints --> agent["Taxon checks the unit<br/>on its pages"]
    agent --> propose["taxonomy propose<br/>every rule checked"]
    propose --> file[("taxonomy.proposals.json")]
    file --> person{"You decide"}
    person -- "accept ID" --> accept["taxonomy accept<br/>new version, history line"]
    accept --> taxonomy[("taxonomy.json")]
    person -- "reject ID" --> reject["taxonomy reject<br/>reason kept in the history"]
```

1. `taxonomy hints --out runs/phil` lists each unit with its number of pages, its other names, example URLs, and any node that already has one of those names.
2. Taxon confirms on the unit's pages that it is a real unit, finds its official names and its parent, and submits a proposal with `taxonomy propose`. The command refuses a proposal that breaks a rule and says which.
3. Taxon shows you the pending proposals as a table. You name the ones to accept or reject.
4. `taxonomy accept ID…` applies them, raises the version and writes the history.

Proposals are not only new nodes. A node can also get new labels or alternative labels (`update`), a new parent (`move`), or be retired with the nodes that replace it (`deprecate`). A retired node stays in the file, so that what used it keeps its meaning.

The same command reads the taxonomy (`taxonomy tree`, `show`, `find`) and exports it as CSV, JSON, Markdown or SKOS Turtle (`taxonomy export`).
