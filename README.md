# asof-bench

**What did a project decide, as of a given date?** asof-bench is a [pre-registered](#status-and-roadmap) benchmark for the memory and retrieval systems that give language-model agents their context.

[![tests](https://github.com/srijansk/asof-bench/actions/workflows/tests.yml/badge.svg)](https://github.com/srijansk/asof-bench/actions/workflows/tests.yml) [![code: MIT](https://img.shields.io/badge/code-MIT-blue)](LICENSE) [![data: CC0 1.0](https://img.shields.io/badge/data-CC0%201.0-blue)](LICENSE-DATA) [![python: 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml) [![pre-registered: prereg-v0.1.2](https://img.shields.io/badge/pre--registered-prereg--v0.1.2-green)](PREREGISTRATION.md) [![Software Heritage](https://archive.softwareheritage.org/badge/swh:1:rel:aaa66b41004c349e2cb99a57c76b045e5da1ed5a/)](https://archive.softwareheritage.org/swh:1:rel:aaa66b41004c349e2cb99a57c76b045e5da1ed5a;origin=https://github.com/srijansk/asof-bench)

[Registration](PREREGISTRATION.md) · [Data](data/) · [Results so far: the cost pilot](results/m0/README.md) and [the baselines on the development split](results/dev-baselines/README.md) · [Documentation](#documentation) · [Citation](#citation)

Memory systems for agents promise to track how facts change. This benchmark tests that promise on real decision records: 905 questions about what the Python Enhancement Proposals (PEPs) and Ethereum's Improvement Proposals and Requests for Comments (EIPs, ERCs) had recorded as decided on a past date. Every answer key is computed from their git histories, not written by a model or annotator. Each of seven systems is compared with grep at D, the same model reading the repository at the question's date D.

**Status: frozen on 2026-11-01, before any system answered. No system has answered a v0.1 question yet.** The Graphiti cost pilot has run ([results/m0](results/m0/README.md)), and [the roadmap](#status-and-roadmap) says which steps are done. Today you can rebuild every answer key, see [what a default answer and the commit messages give on the headline](#what-a-default-answer-and-the-kept-messages-give), develop a system on [300 questions built like the headline's about other proposals](data/dev-v0.1/README.md), and score your own system ([quick start](#quick-start)).

## An example

An *as-of* query asks for the state of a record on a past date, not today; every status question asks one. PEP 695 is not one of the 905 items, so this page holds no answer key:

*What was the status of PEP 695 ("Type Parameter Syntax") as of the end of 2023-09-30 (UTC)? Answer with exactly one value from: Draft, Active, Accepted, Provisional, Deferred, Rejected, Withdrawn, Final, Superseded.*

The answer is the `Status:` header of the PEP's file as python/peps stood at the end of that day; a change's date is when it was recorded, entering the repository's history:

| Recorded (UTC) | Commit in python/peps | Status |
|---|---|---|
| 2022-07-03 | `3fe47842` PEP 695: Type Parameter Syntax (#2697) | Draft |
| 2023-04-13 | `39644631` PEP 695: Mark as accepted (#3103) | Accepted |
| 2024-02-17 | `16c8775b` PEP 695: Mark as Final (#3675) | Final |

So the answer is **Accepted**. A system that knows only today's status answers Final, and is wrong. In the headline comparison ([below](#what-it-measures)), every status header is withheld, so a system has to recover "Accepted" from the proposal's text, the commit messages (here, "Mark as accepted") and when each change was recorded.

## Quick start

You need Python 3.11 or later, [uv](https://docs.astral.sh/uv/) and git 2.32 or later; the commands write beside the checkout, into `../asofbench-*` directories. Look at an item:

```bash
git clone https://github.com/srijansk/asof-bench && cd asof-bench
head -n 1 data/v0.1/questions.jsonl
```

```text
{"answer_type":"status","arms":["H+","H-"],"as_of":"2021-09-03",...,"question":"What was the status of PEP 643 (\"Metadata for Package Source Distributions\") as of the end of 2021-09-03 (UTC)? Answer with exactly one value from: Draft, Active, ...","stratum":"change"}
```

Run the four pipeline commands, the scorer included, on a toy corpus of synthetic repositories in about two seconds. Develop a system there and on the [development split](data/dev-v0.1/README.md), never on a v0.1 item ([examples](examples/README.md)):

```bash
uv run python examples/toy_world.py ../asofbench-toy
```

Rebuild the questions and answer keys from the three public histories (about 450 MB), byte for byte:

```bash
git clone https://github.com/python/peps ../asofbench-clones/peps
git clone https://github.com/ethereum/EIPs ../asofbench-clones/EIPs
git clone https://github.com/ethereum/ERCs ../asofbench-clones/ERCs
uv run asofbench build --clones ../asofbench-clones --out ../asofbench-rebuild --expect-pins data/v0.1/MANIFEST.json
for f in questions.jsonl gold.jsonl pilot.json timelines.jsonl edges.jsonl labelling/mention_pairs.jsonl REPORT.md; do
    cmp data/v0.1/$f ../asofbench-rebuild/$f && echo "$f is identical"
done
```

Each prints `is identical`. Then build the [H- stream](docs/glossary.md), on which the headline is read, and the tree that grep at D reads on one date, where `peps/pep-0695` has no `Status:` line and `git-log.txt` holds the commit that accepted it:

```bash
uv run asofbench stream --clones ../asofbench-clones --data data/v0.1 --arm H- --out streams/h-minus.jsonl
uv run asofbench materialize --stream streams/h-minus.jsonl --as-of 2023-09-30 --arm H- --data data/v0.1 \
    --out ../asofbench-trees/h-minus-2023-09-30
```

[docs/rebuilding.md](docs/rebuilding.md) rebuilds the [manifest](docs/glossary.md) and the three streams as registered.

## What it measures

| Family | What it asks | Items |
|---|---|---|
| F1 | a proposal's status as of the end of date D | 503 |
| F2 | which PEPs superseded a PEP, at the snapshot date | 82 |
| F3 | which proposals an Ethereum proposal requires, directly or through others, at the snapshot date | 120 |
| F4 | which of the proposals an Ethereum proposal required, directly or through others, were Final as of D | 120 |
| F5 | how many proposals had a given status as of D | 50 |
| CF | F1's question over a stream whose statuses were permuted, so that an answer from what a model already knows about the real proposals is wrong | 30 |

The snapshot date S is 2026-10-27. Each item is asked in one or more arms, each with its own dated revision stream: every change to every proposal file, in recorded order, with its commit message. H+ shows the headers, H- withholds the status, decision and relation headers, and CF permutes the statuses of 30 proposals.

The headline compares seven systems with **grep at D**: BM25, dense and hybrid retrieval, a Personalized PageRank retriever, HippoRAG 2, Graphiti and long context. Grep at D is the same model with read-only shell tools over the proposal files and commit log as they stood at the end of the date. It is read on the 300 H- F1-change items, 150 per corpus, whose answer on the date differs from the proposal's status at S. (For a status no question offers, such as Stagnant, the last offered status before it counts.) Each choice has a reason:

- **Grep at D**, because checking the repository out at the date and reading it is the answer version control already gives; a system that keeps context is worth its machinery where it beats that reader.
- **F1-change**, because on these items today's status is never the answer, so knowing the present, from a store or from training, does not help.
- **H-**, because with the headers visible grep at D answers by reading the status line; with them withheld, a system has to recover the decision from the prose, the commit messages and when the changes were recorded.

A system is above or below grep at D on a corpus only when an exact McNemar test on per-item majority results over three runs gives p below 0.05, Holm-adjusted over the 14 comparisons (7 systems on 2 corpora). Only the [registered full run](docs/scoring.md#the-headline-comparison), one scoring run of every item with the registered entries, models and settings, makes that claim; any other run gives the same comparisons as readings. One model, claude-haiku-5-5, answers for every system and builds every store a language model builds, so the comparison holds the reader fixed; claude-sonnet-5-5 repeats the pilot items as a sensitivity check, scored in its own run. Draft is the answer to 61% of the PEP and 65% of the Ethereum headline items, the floor for every accuracy. The full rules are in [docs/design.md](docs/design.md), [docs/scoring.md](docs/scoring.md) and sections [7](PREREGISTRATION.md#7-question-families) and [12](PREREGISTRATION.md#12-answers-and-scoring) of the registration.

## What a default answer and the kept messages give

Counted on the answer key alone, before any system has run. The count was made after the freeze: it is no part of the registration and changes none of its rules, items or gates. Each of the 300 headline items falls into one of three groups: its answer is Draft, the default; its answer is another status, and a commit message that H- keeps names that status at or before the end of the item's date; or neither. A message names a status for a proposal by [section 7](PREREGISTRATION.md#7-question-families)'s message rule: it mentions the proposal by number and holds the status word.

| Headline items | Answer is Draft | Not Draft, and a kept message names the answer by the date | Neither |
|---|---:|---:|---:|
| PEPs (150) | 91 | 24 | 35 |
| Ethereum (150) | 98 | 42 | 10 |
| Both (300) | 189 | 66 | 45 |

For 255 of the 300, the answer is Draft or a status that a kept message names by the date: 115 of the PEP items (77%), 140 of the Ethereum items (93%), 85% of both. So no reader whose answers are only Draft or a status so named is right on more than 255. That is a bound read off the answer key, not a score, and a fixed rule gets fewer: for 30 of the Draft items a message names another status by the date, and for 20 of the 66 the messages name more than one status other than Draft. On the pilot's 100 headline items, which are the ones [section 13](PREREGISTRATION.md#13-gates)'s gates read, the three groups hold 63, 19 and 18.

The last column is an upper count of the items whose answer has to come from a proposal's text or from when its changes were recorded. The message rule counts a message only when it mentions the proposal by number, and a commit that changes one proposal often does not. For 14 of the 45, a message on one of the proposal's own commits, recorded by the date, holds the status word, such as "switch state to Accepted" or "change status to Review". A reading by hand on 2026-12-24 found 8 more whose message states the decision in another form, such as "Accept PEP 3108 (library reform)." That leaves 23, 19 PEP and 4 Ethereum, and 17 of them are PEPs whose answer is Active. Grep at D and long context are both given those messages.

The Draft items still test something. A store that has ingested the whole stream also holds what came after the date: later text, later commit messages such as "Mark as Final", and the episodes that mark a later header change. On the 189 Draft items it has to answer Draft about a proposal whose later history it holds; grep at D reads only what existed on the date. No run has measured grep at D on a v0.1 item. If it answers these items as the counts allow, the open question on most of the headline is whether a system that keeps context falls below it, not whether one rises above it. Section 13's ceiling gate stops the comparison if every pilot system scores 85% or more on the pilot's headline items, and its saturation gate stops it if grep at D and long context both do and Graphiti does not differ significantly from the better of the two.

A message names the answer for 90 headline items in all (the count under [Known limitations](#known-limitations)); 24 of those are Draft items, counted here in the first column. `uv run python examples/headline_breakdown.py --data data/v0.1 --message-cues streams/h-minus.jsonl.message_cues.json --stream streams/h-minus.jsonl` prints this table and the counts beside it, and the same on the headline's first reading, from the files the [quick start](#quick-start) builds; `--items data/v0.1/pilot.json` gives the pilot's. [docs/limitations.md](docs/limitations.md) has them all.

One such rule has been measured, on other proposals. On the [development split](data/dev-v0.1/README.md), 300 questions built like these about proposals that no v0.1 question asks about, answering the one status that the latest kept message names, else Draft, is right on 228 (76%), and Draft alone on 180 (60%), with no model ([results/dev-baselines](results/dev-baselines/README.md)). Four of the registered entrants then answered the first 100 of those questions with claude-haiku-5-5, three runs each. With the headers withheld, grep at D is right on 92.0% and long context on 95.0%, both above the 85% at which section 13's gates read the pilot; the oracle is at 98.7% and closed book at 50.3%. The pilot's 100 items look a harder mix for grep at D: weighted to that mix it comes to between 84.9% and 91.0%, on either side of the 85% gate, depending on how the items are grouped. That rests on small counts, 2 items whose answer is Active and 10 that neither the default answer nor a kept message names, so it is a sensitivity, not an estimate. The split is not a sample of the headline, and its page says how the two differ. No rule and no system has answered a v0.1 item.

## Status and roadmap

A benchmark's result depends on choices: which items count, which baseline, which test, when to stop. Made after the results are in, those choices can bend toward a result. So every one of them was fixed by the annotated tag `prereg-v0.1.2` on 2026-11-01 (UTC), before any system had answered a question; the author's own `ppr` (the Personalized PageRank retriever above) is an entrant, so the freeze binds the author too. Before this tag, v0.1 was frozen twice in private and revised after review; one revision redrew the Ethereum headline items (74 of the 150 proposals are new), because the first rule counted a move to Stagnant as a change. [DEVIATIONS.md](DEVIATIONS.md) lists every change with its reason, and records every change after the tag.

The steps ([section 13](PREREGISTRATION.md#13-gates)), and where each stands on 2026-12-24 (UTC):

1. The registered systems' adapters and configurations are committed here before any of them answers a v0.1 question, and their maintainers are invited to review them. **The adapters are partly done.** Four of the ten entrants can answer today: closed book, long context, the oracle and grep at D ([systems/](systems/README.md)). Graphiti's ingestion is here and its answering path is not; BM25, dense, hybrid, `ppr` and HippoRAG 2 are not written yet. Beside this step, and outside the registration, the four that can answer were run on 2026-12-24 on the first 100 items of the [development split](data/dev-v0.1/README.md), whose page fixed how the run is read before it was made. Grep at D and long context both score above 85% there with the headers withheld ([results/dev-baselines](results/dev-baselines/README.md)), which would meet the first condition of the pilot's saturation gate if the pilot went the same way, though its items look a harder mix for grep at D, on small counts; [DEVIATIONS.md](DEVIATIONS.md#after-the-prereg-v012-tag) says what the run lets the remaining adapters' author know. **Run on the development split; no v0.1 item answered.**
2. M0, the Graphiti cost pilot: Graphiti ingests 50 PEPs, and its measured cost projects whether all its ingestion fits the US$500 budget; if not, it is entered as `graphiti-reduced`, on part of each stream. **Done on 2026-11-02** ([results/m0](results/m0/README.md)), ahead of the other adapters, since it needs Graphiti's ingestion alone: the projection is $728.35, over the budget, so Graphiti is entered as `graphiti-reduced`, on the 529 proposals that the F1, F2 and CF items name and 728 of the 1,453 others.
3. M1, the pilot: 180 items, three runs each, answered by six systems: closed book, BM25, grep at D, long context, HippoRAG 2 and Graphiti (dense, hybrid and `ppr` are not piloted). Its gates stop the comparison if every one of them scores 85% or more on the pilot's headline items, if both graph-memory systems fail present-day questions about as often as past ones, or if grep at D and long context answer them and Graphiti does not differ significantly from the better of the two. If no two of the five other than closed book differ by 15 points or more with a Holm-adjusted McNemar p below 0.05, the null is reported and only section 14's measurements go ahead. **Not run.**
4. The full runs, and the results report. **Not run.** No date is set for the steps that remain.

This is asof-bench v0.1 (the package `asofbench` 0.1.0). A result is comparable with the registered ones when its system gets the same inputs under the same rules, the registered models and settings and three runs per item, and is scored on data/v0.1 ([section 11](PREREGISTRATION.md#11-systems-model-and-runs)).

## Enter a system

A system receives each item's question text and nothing else from data/v0.1. From the corpora it reads only what the registration gives it: most systems ingest their arm's whole stream; grep at D reads the files and log as of the date. It runs where the only routes out lead to the answering model's API and, for a store a language model builds, the construction model's. Each item is asked three times, and each answer is one JSON row, such as `{"id": ..., "system": "my-system", "arm": "H-", "run": 1, "answer": "Draft", ...}`, for `asofbench score`. Before any of that, a system can be developed on [data/dev-v0.1](data/dev-v0.1/README.md): 300 status questions built like the headline's, about proposals that no v0.1 question asks about, outside the registration. Any other system can be scored today as an outside entry, declared in an entries file such as `{"my-system": {}}`, and is never compared in the headline. [docs/entering-a-system.md](docs/entering-a-system.md) has the full rules, and [docs/data-format.md](docs/data-format.md) the answer rows. Maintainers of entered systems are invited to review their adapters before any scored run: open an issue.

## Documentation

| To | Read |
|---|---|
| learn the design: the families, the arms, the extraction track | [docs/design.md](docs/design.md) |
| rebuild the data, the manifest and the streams | [docs/rebuilding.md](docs/rebuilding.md) |
| enter a system: what it receives, the network rule, the answer rows | [docs/entering-a-system.md](docs/entering-a-system.md) |
| score answers, and read the pilot, the gates and the headline | [docs/scoring.md](docs/scoring.md) |
| read the data files field by field | [docs/data-format.md](docs/data-format.md) |
| find your way around the code | [docs/code-map.md](docs/code-map.md) |
| look up a term | [docs/glossary.md](docs/glossary.md) |
| check the licences of the data and its sources | [docs/data-and-licences.md](docs/data-and-licences.md) |
| read the rules themselves | [PREREGISTRATION.md](PREREGISTRATION.md), the rule wherever another document seems to differ; start with sections 1, 7 and 12 |
| see what changed, before and after the freeze | [DEVIATIONS.md](DEVIATIONS.md) |

The frozen registration is [PREREGISTRATION.md](PREREGISTRATION.md), [labelling/GUIDELINES.md](labelling/GUIDELINES.md), `src/asofbench` (the generator, stream builder, materialiser and scorer, in the standard library alone) and data/v0.1, which [data/](data/) describes, with how to keep it out of training corpora. Around it are [docs/](docs/), [examples/](examples/) and `tests/`.

## Known limitations

- Dates are recorded time, when a change entered the repository's first-parent chain, not when it was decided. In python/peps, 14 pull merges from 2016 to 2018 date the changes they bring in at the merge; no answer depends on them.
- H- keeps commit messages, and for 90 of the 300 headline items a kept message names the answer by the item's date; results report them apart. The rule that counts them needs the message to mention the proposal by number, and 22 more are left out by it: for 14 a message on the proposal's own commits holds the status word, and for 8 a reading by hand found a message that states the decision in another form ([above](#what-a-default-answer-and-the-kept-messages-give)).
- H- keeps, with an empty diff and its message, the episode of each commit that changed only withheld header lines. One recorded after the item's date marks 198 of the 300 headline items: a system reading the stream can see it, and grep at D cannot. The headline's first reading leaves those items out, which leaves 79 PEP and 23 Ethereum items, so on Ethereum it can show only a large difference: at least 6 more of the 23 right for one side than for the other.
- On one sample of other proposals, the headline's comparator scores above 85%. On the first 100 items of the development split, with the headers withheld, grep at D scores 92.0% and long context 95.0%; weighted to the pilot's mix of items, grep at D comes to between 84.9% and 91.0%, on either side of the 85% gate, depending on how the items are grouped. That rests on small counts, 2 items whose answer is Active and 10 that neither the default answer nor a kept message names, so it is a sensitivity, not an estimate. If the registered pilot puts both at 85% or more and passes the ceiling and loading gates, which come first, the saturation gate stops the time-travel comparison unless Graphiti differs significantly from the better of the two.

[docs/limitations.md](docs/limitations.md) gives each in full.

## Related work

LongMemEval ([arXiv:2410.10813](https://arxiv.org/abs/2410.10813)) and LoCoMo ([arXiv:2402.17753](https://arxiv.org/abs/2402.17753)) test memory over chat histories: curated questions over user-assistant sessions, and dialogues generated by language-model agents, verified by annotators. TimeQA ([arXiv:2108.06314](https://arxiv.org/abs/2108.06314)) asks what a fact was at a time, over Wikidata facts verified by crowd workers; TemporalWiki ([arXiv:2204.14211](https://arxiv.org/abs/2204.14211)) trains and evaluates language models on the differences between consecutive Wikipedia and Wikidata snapshots; CronQuestions ([arXiv:2106.01515](https://arxiv.org/abs/2106.01515)) asks questions over temporal knowledge graphs. Of the work the registration lists, the two closest, StateMemBench ([arXiv:2608.19652](https://arxiv.org/abs/2608.19652)) and FEB-30 ([arXiv:2610.22209](https://arxiv.org/abs/2610.22209)), construct their histories. This benchmark takes real, dated, public decision records, computes its answer keys from version control, and asks about past dates retrospectively, from a store that has already ingested what came later. Its headline is read where today's answer is wrong, with the headers that define the answer withheld.

Asking what held on a past date is not new, and neither is an answer key that no annotator wrote; this benchmark does not claim to be the first to do either. OrgMemBench ([JackCGardner/OrgMemBench](https://github.com/JackCGardner/OrgMemBench)) has a bi-temporal, as-of category over a synthetic organisational corpus whose ground truth is projected from a known graph, and scores four publicly available memory systems against a rubric, with one judge. asof-rag ([raihan-js/asof-rag](https://github.com/raihan-js/asof-rag)), a separate project despite the name, measures retrieval from a version of the US federal acquisition regulations that was not in force on the date, on 1,000 frozen test items over nine yearly revisions, with a pre-registration of its own. Two more date their evidence. NitiBench+ ([arXiv:2611.03576](https://arxiv.org/abs/2611.03576)) holds every dated version of each Thai statute section and the text in force on each decision's date. 3GPP-EvoCorp ([arXiv:2611.39386](https://arxiv.org/abs/2611.39386)) organises 198,553 parsed 3GPP change requests into a bitemporal graph with three expert-checked benchmarks, and its retriever reads the graph under a snapshot frozen at the query date. PULSE ([arXiv:2611.28374](https://arxiv.org/abs/2611.28374)) builds deterministic, time-indexed project state over 30 enterprise project histories, and StaleBench ([arXiv:2611.19752](https://arxiv.org/abs/2611.19752)) isolates stale retrieval on 892 real updating facts. Mem++ ([arXiv:2610.02002](https://arxiv.org/abs/2610.02002)) retrieves only documents dated up to the time a question asks about, and reports surpassing the strongest memory-system baseline on OrgMemBench: there the reader bounded by the date is the proposed system, and here it is the baseline. Plain retrieval matching heavier machinery is not new either: GrepMem ([arXiv:2611.25123](https://arxiv.org/abs/2611.25123)) recalls from a plain-text log with a regular-expression search, and an audit of five multi-hop benchmarks ([arXiv:2612.35738](https://arxiv.org/abs/2612.35738)) reports that on three of them HippoRAG 2 is indistinguishable from its own dense retriever.

What this benchmark puts together: decision records that people wrote for their own use, answer keys computed from version control, the headers that state the answer withheld, and named memory systems compared with the same model reading the repository as it stood on the date. The author had not found the four together elsewhere by 2026-12-24, going by what each work's abstract or README says, and will cite one that has them. [docs/design.md](docs/design.md#how-it-differs-from-related-work) lists the rest.

## Contributing

Open an issue at https://github.com/srijansk/asof-bench/issues. For a suspected wrong answer key, the [gold-error template](.github/ISSUE_TEMPLATE/gold-error.md) asks for the item id, the answer you expect, and the repository, path and commit that show it. [CONTRIBUTING.md](CONTRIBUTING.md) says how to find an item's commit, what is frozen and how to run the tests.

## Disclosures

### Competing interests

The benchmark's author develops and promotes [crewlore](https://github.com/srijansk/crewlore) outside this benchmark, so crewlore is not entered: a result for it would be a result for the author's own project. Systems developed using an unpublished benchmark the author co-wrote are not entered either. The Personalized PageRank retriever (`ppr`) is the author's too, but it is written for this benchmark as a reference implementation of a published pattern, is in this repository before any scored run, and every table of the results report labels it as the author's own ([section 11](PREREGISTRATION.md#11-systems-model-and-runs)).

The author works at a company that builds software that gives AI agents an organisation's knowledge. The company has no role in this benchmark: none of its systems is entered, it funds no part of the work, and it has no say in the design or the results. The author holds the rights in this work; the company claims none.

### Acknowledgements

Most of the code, the data pipeline and these documents were written by Claude (Anthropic's model) at the author's direction, and separate Claude instances reviewed each change. The author set the question and the design, approved the decisions that shape the results, and is responsible for the whole.

## Citation

[CITATION.cff](CITATION.cff) holds the citation, which GitHub's "Cite this repository" reads. In BibTeX:

```bibtex
@misc{saket2026asofbench,
  author       = {Saket, Srijan},
  title        = {asof-bench: What did a project decide, as of a given date?},
  year         = {2026},
  version      = {prereg-v0.1.2},
  howpublished = {\url{https://github.com/srijansk/asof-bench}}
}
```

## Licence

Code, tests and documents: MIT ([LICENSE](LICENSE)). The data in data/v0.1, the published results and every file published beside them, and the development split in data/dev-v0.1 and its results in results/dev-baselines, other than their README pages: CC0 1.0 ([LICENSE-DATA](LICENSE-DATA)); the facts come from the public git histories at the pinned commits, no proposal text is published beyond titles and short quotations in the documents, and [docs/data-and-licences.md](docs/data-and-licences.md) gives every source's terms. This project is not affiliated with or endorsed by the Python Software Foundation or the Ethereum Foundation.
