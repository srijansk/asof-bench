# The development split

data/dev-v0.1 holds 300 status questions built as v0.1's headline items are built, about 300 other proposals: 150 PEPs and 150 Ethereum proposals. It is for developing a system, and checking it on real proposals, before a scored run. **It is not part of the registration.** None of its items is a v0.1 item, a run on it is no scored run of v0.1, and nothing that the registration's gates or headline read comes from it ([section 13](../../PREREGISTRATION.md#13-gates)).

**Keep it away from the systems you test**, as [data/v0.1](../README.md) says of its own files: a system receives each item's `question` text and nothing else from this directory. Every record carries the same canary string, and the same request: keep it out of training corpora.

## How it was drawn

For its headline, v0.1 takes the first 150 F1-change candidates of each corpus in its registered hash order ([section 7](../../PREREGISTRATION.md#7-question-families)) and leaves the rest of each eligible pool unasked. [examples/dev_split.py](../../examples/dev_split.py) goes on down that same order and takes the next 150 candidates of each corpus, passing over two kinds: a candidate whose proposal a v0.1 question asks about (some v0.1 item's `proposal` field names it), and a candidate whose proposal is in the closure of a v0.1 F4 item, since an F4 answer says which members of a closure were Final on a date.

| Corpus | Eligible candidates | v0.1's headline items | Passed over: a v0.1 question asks about the proposal | Passed over: in an F4 closure only | Taken here | After the last one taken |
|---|---:|---:|---:|---:|---:|---:|
| PEPs | 635 | 150 | 59 | 0 | 150 | 276 |
| Ethereum | 477 | 150 | 75 | 37 | 150 | 65 |

Each item is built by the frozen generator's own code, as it builds a v0.1 F1-change item: the same eligible days, the same registered day choice, the same question template, and the same gold, source and flags. Only its id differs, the generator's with `dev-` in front, so that no development row can be read as a v0.1 row. The script refuses a `--registered` directory that is not the registered build, a checkout whose generator is not the one that built it, and clones whose pins differ from the registered ones. It writes no report of the kind data/v0.1's REPORT.md is, so the generator's notes on same-day reversions are not written out for these items.

So no development question asks about a proposal that a v0.1 question asks about, and no v0.1 F4 closure holds a development proposal. Three things that does not mean:

- **F5 counts every proposal.** Each of v0.1's 50 F5 items asks how many proposals of a series had a status on a date, so it turns on the status of every proposal then, a development proposal's included.
- **Some v0.1 answer lists name a development proposal.** The gold of 42 set questions holds the number of one: 7 of F2's, as a PEP that superseded the one asked about, and 35 of F3's, as a proposal that the one asked about requires. Neither asks for that proposal's status on a date.
- **The streams hold every proposal.** A development item is asked over the registered streams, so a system that ingests a stream ingests the development proposals as it would without this split. One registered entrant does not ingest a whole stream: see [Graphiti](#graphiti-holds-fewer-than-half-of-these-proposals) below.

The draw was made twice on 2026-12-24 (UTC). The first passed over only the proposals that a v0.1 question asks about. A review then found that 26 of its Ethereum proposals were in the closure of a v0.1 F4 item, in 91 of the 120 closures, so the draw was repeated with those passed over too. It changed 26 Ethereum items and no PEP item. Two rules that use no model had been scored on the first draw by then, and no model had answered an item of either; [DEVIATIONS.md](../../DEVIATIONS.md#after-the-prereg-v012-tag) records it.

## How it differs from the headline

The items are built like the headline's and are not a sample of it: they come later in the hash order, after two kinds of candidate are passed over. Per corpus, since the headline is read per corpus:

| | v0.1's headline: PEPs | Here: PEPs | v0.1's headline: Ethereum | Here: Ethereum |
|---|---:|---:|---:|---:|
| Answer is Draft | 91 | 95 | 98 | 85 |
| Not Draft, and a kept message names the answer by the date | 24 | 21 | 42 | 56 |
| Neither | 35 | 34 | 10 | 9 |
| The date is in 2025 or later | 14 | 1 | 39 | 22 |
| Median date | 2015-01 | 2013-04 | 2023-07 | 2023-03 |
| A header-only episode is recorded after the date | 71 | 79 | 127 | 124 |

- **Fewer recent dates.** 23 of these items are dated 2025 or later, against 53 of the headline's, and one PEP item against 14.
- **Ethereum's default answer is right less often, and a message names the answer more often.** Draft is the answer to 85 of the 150 Ethereum items here (57%) and to 98 of the headline's (65%).
- **Who was passed over.** The 59 PEPs passed over are ones that v0.1's F2 (27), F1-current (15), F1-recent (15) and CF (6) questions ask about, a PEP counted once for each, so the PEPs that v0.1's supersession, present-day and recent-change questions are about are absent here. Of the 112 Ethereum proposals passed over, 75 are ones that v0.1's F1-recent (30), F3 (26), F4 (24), F1-current (9) and CF (6) questions ask about, and 37 are in an F4 closure only, so proposals that other proposals require are scarcer here.
- **Ten Ethereum answers that the headline never has.** The Ethereum headline's answers are Draft, Review and Last Call. Here 10 Ethereum items have another: Accepted (3), Deferred (2), Superseded (2), Final, Active and Abandoned (1 each).

## What it holds

The count of the README's [What a default answer and the kept messages give](../../README.md#what-a-default-answer-and-the-kept-messages-give), on these 300 items (`uv run python examples/headline_breakdown.py --data data/dev-v0.1 --message-cues streams/h-minus.jsonl.message_cues.json --stream streams/h-minus.jsonl`):

| Development items | Answer is Draft | Not Draft, and a kept message names the answer by the date | Neither |
|---|---:|---:|---:|
| PEPs (150) | 95 | 21 | 34 |
| Ethereum (150) | 85 | 56 | 9 |
| Both (300) | 180 | 77 | 43 |

v0.1's 300 headline items split 189, 66 and 45. As there, "names" is [section 7](../../PREREGISTRATION.md#7-question-families)'s message rule, which needs the message to mention the proposal by number, so the last column is an upper count of the items that the messages do not answer: for 15 of the 43 (9 PEP, 6 Ethereum), a message on one of the proposal's own episodes holds the status word by the date. For 23 of the Draft items a message names another status by the date, and for 28 of the 77 the messages name more than one status other than Draft. A header-only episode recorded after the date marks 203 of the development items (79 PEP, 124 Ethereum), against 198 of v0.1's.

- `questions.jsonl` and `gold.jsonl`: the 300 items and their answer keys, with the fields [docs/data-format.md](../../docs/data-format.md) describes for data/v0.1. An item's `meta.rank` is its place in the registered order of its corpus's pool, so it starts at 150.
- `first-50.json`: the ids of the first 50 items of each corpus, for a run the size of the pilot's headline part. They split 62, 28 and 10: 33, 8 and 9 PEP, and 29, 20 and 1 Ethereum. The pilot's 100 headline items split 63, 19 and 18.
- `graphiti-reduced.json`: the ids of the 145 items whose proposal the reduced Graphiti store holds ([below](#graphiti-holds-fewer-than-half-of-these-proposals)).
- `MANIFEST.json`: the SHA-256s of those four files, the draw's rule and counts, the SHA-256s of the registered files it was drawn beside, and the registered pins and H+ and H- streams, which are the same, since a development item is asked over the registered streams in those two arms. It marks the build `"registered": false`. The script that drew it is outside the generator's source digest; the test that rebuilds the split from the clones is what ties these files to it.

There is no pilot.json here, so `asofbench score` writes no gates for a development run. The report's title still reads "asof-bench v0.1 results", which is the scorer's fixed title; its Headline comparison section says that the build is not the registered one, and `headline.registered` is false in results.json.

## Graphiti holds fewer than half of these proposals

Under [M0's projection](../../results/m0/README.md), Graphiti is entered as `graphiti-reduced`: its store holds the 529 proposals that v0.1's F1, F2 and CF questions name and 728 others. No development proposal is among the 529, since the draw passes those over, and 145 are among the 728 (78 PEP, 67 Ethereum), 51 of them in the first 100 items (29 PEP, 22 Ethereum). All 300 of the headline's proposals are in its store. So on this split Graphiti is read on the items of `graphiti-reduced.json` alone, and a comparison between it and a system that ingests a whole stream is made on those items alone (`--items data/dev-v0.1/graphiti-reduced.json`). Those 145 split 94, 29 and 22.

## Running a system on it

Give `--data data/dev-v0.1` wherever the commands of [systems/README.md](../../systems/README.md) and [docs/scoring.md](../../docs/scoring.md) give `--data data/v0.1`, and `--items data/dev-v0.1/first-50.json` for the smaller run. The streams are the registered ones ([docs/rebuilding.md](../../docs/rebuilding.md#building-the-streams)).

```bash
RUN="$PWD/../asofbench-runs/dev-closed-book"
uv run python systems/harness.py requests --system closed-book --data data/dev-v0.1 --out-dir "$RUN" \
    --items data/dev-v0.1/first-50.json
```

## Rebuilding it

With the three clones of the README's quick start, the script reproduces every file here but this page, byte for byte:

```bash
uv run python examples/dev_split.py --clones ../asofbench-clones --registered data/v0.1 \
    --m0-projection results/m0/projection.json --out ../asofbench-dev-rebuild
for f in questions.jsonl gold.jsonl first-50.json graphiti-reduced.json MANIFEST.json; do
    cmp data/dev-v0.1/$f ../asofbench-dev-rebuild/$f && echo "$f is identical"
done
```

## The first baseline run, and how it will be read

Fixed on 2026-12-24 (UTC), before any model had answered a development item. What was known then: the answer key's counts above, and the scores of two rules that use no model on these same items ([results/dev-baselines](../../results/dev-baselines/README.md)). The readings below use those scores as their boundaries, which is why they are stated.

- **What will run.** The four entrants whose adapters are in this repository: closed book, long context, grep at D and the oracle. One model, claude-haiku-5-5, with the registered answering settings ([section 11](../../PREREGISTRATION.md#11-systems-model-and-runs)), three runs of each item, in both arms, on the 100 items of first-50.json. The entry that records the run will name each adapter's commit.
- **What is read.** Each system's accuracy on the 100 H- items, averaged over the three runs with the two corpora pooled by item count, which is how section 13 reads the pilot's F1-change items. Three levels mark the readings: 85%, the level at which section 13's gates read the pilot; 77%, what the rule `latest-message` scores on these 100 items with no model, from the commit messages alone; and 62%, what answering Draft to every item scores.
- **The oracle is read first.** It is handed the evidence for each answer. If it scores below 85%, what holds a reader back is not finding the evidence: it is the items, the answering path, or reading the decision out of the evidence, and nothing else from the run is read until it is known which.
- **Then grep at D, the headline's comparator, in one of five ways.**
    1. *85% or more, and long context too.* The first condition of the saturation gate would be met if the pilot went the same way. The gate also needs Graphiti not to differ significantly from the better of the two, which this run cannot show.
    2. *85% or more, and long context below 85%.* The gate's first condition is not met on these numbers, and a system has to beat a comparator that is already at the level the gates read at.
    3. *Above 77% and below 85%.* Grep at D gets more from the repository than the rule gets from the messages, and there is room above it on questions built like the headline's. If long context is at 85% or more here, the gate's first condition is still not met.
    4. *Above 62%, and 77% or less.* Grep at D does no better than a rule with no model over the log it can read. The agent is the first thing checked, before anything is said about the questions.
    5. *62% or less.* It does no better than answering Draft. The agent and the items' wording are both checked before anything else is run.
- **Noise.** With 100 items, one standard error of a score is about 4 to 5 points, so a score within 5 points of a level is reported as at that level, with both readings given.
- **If an adapter is changed after this run.** Readings 4 and 5 lead to changing grep at D, and section 11 fixes an adapter only at the commit before its first scored run, so the baselines can still change after their development scores are seen. Every such change is listed in results/dev-baselines with the commit and the score before and after it.
- **What it cannot show.** It is an indication, not a gate. The gates decide only in the registered pilot run: all six pilot systems, on pilot.json's items, on data/v0.1. Four baselines on other proposals decide nothing.
- **What it discloses.** After this run, how the baselines behave on questions built like the headline's is known while six adapters are still unwritten, the author's own `ppr` among them. [DEVIATIONS.md](../../DEVIATIONS.md#after-the-prereg-v012-tag) records that.

The run was made on 2026-12-24 (UTC), after this section was fixed, and the section has not been changed since. Its results, read by these rules, are in [results/dev-baselines](../../results/dev-baselines/README.md#the-four-model-baselines).

## Licence

The data files here, `questions.jsonl`, `gold.jsonl`, `first-50.json`, `graphiti-reduced.json` and `MANIFEST.json`, are released under CC0 1.0 ([LICENSE-DATA](../../LICENSE-DATA)), on the same terms as data/v0.1. This page is a document, under the MIT licence ([LICENSE](../../LICENSE)). [docs/data-and-licences.md](../../docs/data-and-licences.md) gives the terms of the sources.
