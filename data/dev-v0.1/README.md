# The development split

data/dev-v0.1 holds 300 status questions of the same kind as v0.1's headline items, about 300 other proposals: 150 PEPs and 150 Ethereum proposals. It is for developing a system, and checking it on real proposals, before a scored run. **It is not part of the registration.** None of its items is a v0.1 item, a run on it is no scored run of v0.1, and nothing that the registration's gates or headline read comes from it ([section 13](../../PREREGISTRATION.md#13-gates)).

**Keep it away from the systems you test**, as [data/v0.1](../README.md) says of its own files: a system receives each item's `question` text and nothing else from this directory. Every record carries the same canary string, and the same request: keep it out of training corpora.

## How it was drawn

For its headline, v0.1 takes the first 150 F1-change candidates of each corpus in its registered hash order ([section 7](../../PREREGISTRATION.md#7-question-families)) and leaves the rest of each eligible pool unasked. [examples/dev_split.py](../../examples/dev_split.py) goes on down that same order and takes, for each corpus, the next 150 candidates whose proposal no v0.1 question asks about.

| Corpus | Eligible candidates | v0.1's headline items | Left out: another v0.1 question asks about the proposal | Taken here | Not taken |
|---|---:|---:|---:|---:|---:|
| PEPs | 635 | 150 | 127 | 150 | 208 |
| Ethereum | 477 | 150 | 93 | 150 | 84 |

Each item is built by the frozen generator's own code, as it builds a v0.1 F1-change item: the same eligible days, the same registered day choice, the same question template, and the same gold, source and flags. Only its id differs, the generator's with `dev-` in front, so that no development row can be read as a v0.1 row. The script refuses a checkout whose generator is not the one that built data/v0.1, and clones whose pins differ from the registered ones.

So no development question asks about a proposal that a v0.1 question asks about (no v0.1 item's `proposal` field names one). Two things it does not mean. The answer lists of v0.1's set questions (F2, F3 and F4) hold proposal numbers, and 195 of those lists hold the number of a development proposal; no v0.1 question asks that proposal's status on a date. And every system that ingests a stream ingests every proposal, development proposals included, as it would without this split.

The proposals left out are the ones that v0.1's F1-current, F1-recent, F2, F3, F4 and CF questions ask about, so the split has fewer recently changed and widely cited proposals than a draw without that rule would have.

## What it holds

The same count as the README's [What a default answer and the kept messages give](../../README.md#what-a-default-answer-and-the-kept-messages-give), on these 300 items (`uv run python examples/headline_breakdown.py --data data/dev-v0.1 --message-cues streams/h-minus.jsonl.message_cues.json`):

| Development items | Answer is Draft | Not Draft, and a kept message names the answer by the date | Neither |
|---|---:|---:|---:|
| PEPs (150) | 95 | 21 | 34 |
| Ethereum (150) | 83 | 55 | 12 |
| Both (300) | 178 | 76 | 46 |

v0.1's 300 headline items split 189, 66 and 45. A header-only episode recorded after the date marks 206 of the development items (79 PEP, 127 Ethereum), against 198 of v0.1's.

- `questions.jsonl` and `gold.jsonl`: the 300 items and their answer keys, with the fields [docs/data-format.md](../../docs/data-format.md) describes for data/v0.1. An item's `meta.rank` is its place in the registered order of its corpus's pool, so it starts at 150.
- `first-50.json`: the ids of the first 50 items of each corpus, for a run the size of the pilot's headline part. Draft is the answer to 59 of those 100 (33 PEP, 26 Ethereum).
- `MANIFEST.json`: the two data files' SHA-256s, the draw's rule and counts, the SHA-256s of the registered files it was drawn beside, and the registered streams and pins, which are the same, since a development item is asked over the registered streams.

There is no pilot.json here, so `asofbench score` writes no gates for a development run, and its report says that the build is not the registered one.

## Running a system on it

Give `--data data/dev-v0.1` wherever the commands of [systems/README.md](../../systems/README.md) and [docs/scoring.md](../../docs/scoring.md) give `--data data/v0.1`, and `--items data/dev-v0.1/first-50.json` for the smaller run. The streams are the registered ones ([docs/rebuilding.md](../../docs/rebuilding.md#building-the-streams)).

```bash
RUN="$PWD/../asofbench-runs/dev-closed-book"
uv run python systems/harness.py requests --system closed-book --data data/dev-v0.1 --out-dir "$RUN" \
    --items data/dev-v0.1/first-50.json
```

## Rebuilding it

With the three clones of the README's quick start, each file but MANIFEST.json's own bytes is reproduced byte for byte, and so is the manifest:

```bash
uv run python examples/dev_split.py --clones ../asofbench-clones --registered data/v0.1 --out ../asofbench-dev-rebuild
for f in questions.jsonl gold.jsonl first-50.json MANIFEST.json; do
    cmp data/dev-v0.1/$f ../asofbench-dev-rebuild/$f && echo "$f is identical"
done
```

## The first baseline run, and how it will be read

Written on 2026-12-23, in the commit that adds this split, before any system had answered a development item.

- **What runs.** The four entrants whose adapters are in this repository at this commit: closed book, long context, grep at D and the oracle. One model, claude-haiku-5-5, with the registered answering settings ([section 11](../../PREREGISTRATION.md#11-systems-model-and-runs)), three runs of each item, in both arms, on the 100 items of first-50.json.
- **What is read.** Each system's accuracy on the 100 H- items, averaged over the three runs with the two corpora pooled by item count, which is how section 13 reads the pilot's F1-change items. The floor, Draft on every item, is 59%.
- **Three readings, fixed now.** (1) If grep at D and long context both score 85% or more, a reader of the repository at the date already answers these questions, and the registered pilot's saturation gate would be likely to stop the headline comparison. (2) If grep at D scores below 85% and above 64%, there is room above the plain reader on questions like the headline's. (3) If grep at D scores 64% or less, within five points of the floor, while the oracle scores 95% or more, a plain reader is not recovering the decision from the prose and the messages, and the items and the agent are checked before anything else is run. If only one of grep at D and long context reaches 85%, the saturation gate's condition is not met on these numbers.
- **What it cannot show.** It is an indication, not a gate. The gates decide only in the registered pilot run: all six pilot systems, on pilot.json's items, on data/v0.1. Four baselines on other proposals decide nothing.
- **What it discloses.** After this run, how the baselines behave on questions like the headline's is known while six adapters are still unwritten, the author's own `ppr` among them. [DEVIATIONS.md](../../DEVIATIONS.md#after-the-prereg-v012-tag) records that.

The run's results, once it has been made, go in [results/dev-baselines](../../results/dev-baselines/README.md), which already holds two rules that use no model.
