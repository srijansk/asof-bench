# Baselines on the development split

These are results on [data/dev-v0.1](../../data/dev-v0.1/README.md), the development split: 300 status questions built like the headline's, about proposals that no v0.1 question asks about. **They are not results of v0.1.** No system has answered a v0.1 item, the split is outside the registration and is not a sample of the headline ([how it differs](../../data/dev-v0.1/README.md#how-it-differs-from-the-headline)), and nothing here decides a gate ([section 13](../../PREREGISTRATION.md#13-gates)).

## Two rules that use no model

Run on 2026-12-24 (UTC). [examples/rule_baselines.py](../../examples/rule_baselines.py) answers every development item in the H- arm, where the status headers are withheld, with two rules. Neither reads a proposal's text, the question's words or the stream: a rule is given the item's proposal and date, and the second reads the message-cues file that the stream builder writes beside H-.

- `always-draft` answers Draft to every item.
- `latest-message` reads the commit messages that H- keeps, as [section 7](../../PREREGISTRATION.md#7-question-families)'s message rule reads them: a message counts for a proposal when it mentions the proposal by number. For the item's proposal it takes the latest such message recorded by the end of the item's date that names a status, and answers that status when the message names exactly one; messages recorded in the same second are read as one. When no message names a status by then, or the latest names several, it answers Draft.

Scored by `asofbench score`, as outside entries. Each rule gives one answer to an item, written three times, since the scorer averages three runs:

| Items | `always-draft` | `latest-message` |
|---|---:|---:|
| All 300 | 180 (60.0%) | 228 (76.0%) |
| PEPs (150) | 95 (63.3%) | 110 (73.3%) |
| Ethereum (150) | 85 (56.7%) | 118 (78.7%) |
| The first 100 ([first-50.json](../../data/dev-v0.1/first-50.json)) | 62 (62.0%) | 77 (77.0%) |
| PEPs (50) | 33 (66.0%) | 38 (76.0%) |
| Ethereum (50) | 29 (58.0%) | 39 (78.0%) |

Where `latest-message` is right, by the three groups of [data/dev-v0.1's README](../../data/dev-v0.1/README.md#what-it-holds):

| | Answer is Draft | Not Draft, and a kept message names the answer by the date | Neither |
|---|---:|---:|---:|
| All 300 items | 180 | 77 | 43 |
| `latest-message` right | 165 | 63 | 0 |
| The first 100 items | 62 | 28 | 10 |
| `latest-message` right | 56 | 21 | 0 |

What this shows, and what it does not:

- **A rule that never opens a proposal answers three in four of these questions.** The 85% at which [section 13](../../PREREGISTRATION.md#13-gates)'s ceiling and saturation gates read the pilot is 9 points above it on all 300 items and 8 points above it on the first 100.
- **What the counts bound.** A reader whose answers are only Draft or a status that section 7's message rule finds named by the date is right on at most 257 of the 300 (86%), and on at most 90 of the first 100, which is above 85%. This rule reaches 228 and 77: it loses 15 Draft items, where the latest message names another status, and 14 of the 77, where the latest message names another status or more than one.
- **The last group is an upper count of what the messages leave unanswered.** Section 7's rule needs the proposal's number in the message, and a commit that changes one proposal often does not give it. For 15 of the 43, and 2 of the first 100's 10, a message on one of the proposal's own episodes holds the status word by the date. Grep at D and long context are given those messages, so these two rules are not the most that a reader of the log could do without opening a proposal.
- **Nothing here is about v0.1.** These are two rules on a development split. They say what is cheap on questions built like the headline's, not how any registered system does on v0.1.

For most items no kept message names a status by the date (191 of 300), so the rule answers Draft; for 92 the latest such message names one status, and for 17 it names several. On the 145 items whose proposal the reduced Graphiti store holds ([graphiti-reduced.json](../../data/dev-v0.1/graphiti-reduced.json)), the two rules are right on 94 (64.8%) and 114 (78.6%).

The scorer's reports, `rules/*/results.md` and `models/first-50/results.md`, open "# asof-bench v0.1 results", which is its fixed title. These are results on the development build: each report's Headline comparison section says that the run is not the registered one, and `headline.registered` is false in results.json.

## The four model baselines

Run on 2026-12-24 (UTC), after [data/dev-v0.1's README](../../data/dev-v0.1/README.md#the-first-baseline-run-and-how-it-will-be-read) had fixed how the run would be read, with the two rules' scores on the first 100 items as two of its levels: grep at D at or below `latest-message`'s 77% is read as an agent that does no better than a rule over the log it can read.

Closed book, long context and grep at D, three of the registration's four baselines, and the oracle, its ceiling, answered the first 100 items ([first-50.json](../../data/dev-v0.1/first-50.json)) in both arms, three runs each, with claude-haiku-5-5 at the registered answering settings ([section 11](../../PREREGISTRATION.md#11-systems-model-and-runs)). Each system was sent 600 requests and answered every one, none with an error code. Accuracy is exact match averaged over the three runs, as `asofbench score` gives it in [models/first-50/results.md](models/first-50/results.md). H- withholds the header lines that carry a status or a relation ([section 8](../../PREREGISTRATION.md#8-arms-and-the-dated-revision-stream)), and H+ keeps them:

| System | H-, all 100 | H-, PEPs (50) | H-, Ethereum (50) | H+, all 100 |
|---|---:|---:|---:|---:|
| Oracle | 98.7% | 100.0% | 97.3% | 99.0% |
| Long context | 95.0% | 92.0% | 98.0% | 96.0% |
| Grep at D | 92.0% | 84.0% | 100.0% | 99.7% |
| Closed book | 50.3% | 46.0% | 54.7% | 51.3% |

Read as that page fixed it:

- **The oracle is at 98.7%, above 85%, so the rest is read.** The oracle is given each proposal's recorded status as a statement, in H- as in H+, so its two columns answer the same input. It shows that the answering path works. It cannot show that what H- leaves of the record is enough to answer from. Three of its H- rows (PEP 251) answer Incomplete, an old name that [section 5](../../PREREGISTRATION.md#5-status-normalisation) reads as Draft.
- **Grep at D is at 92.0% and long context at 95.0%, which is the first of the five readings: 85% or more, and long context too.** The first condition of [section 13](../../PREREGISTRATION.md#13-gates)'s saturation gate would be met if the pilot went the same way. The gate also needs Graphiti not to differ significantly from the better of the two, which this run cannot show.
- **Noise.** Neither score is within 5 points of 85%, the margin the page set; grep at D's PEP half, 84.0% on 50 items, is. The three runs add little: grep at D's 24 wrong rows are 10 items, 6 of them wrong in every run. On majority results it has 92 of the 100, whose Wilson 95% interval is 85.0% to 95.9%.
- **The pilot's items are not this mix, and they differ where grep at D is weakest.** This was worked out after the run, and is no part of the reading fixed before it. These 100 items hold 2 PEPs whose answer is Active, and grep at D gets both wrong in every run; the pilot's 100 headline items hold 8, and the headline's 300 hold 20. These 100 hold 10 items of the third group below, and the pilot's hold 18. Weighting this run's H- accuracy in each of the three groups by the pilot's group sizes gives grep at D 89.4% and long context 93.7%; by corpus and group, 91.0% and 94.8%; by corpus and answer, 84.9% to 86.9% and 91.0% to 93.0%, a range because two of the pilot's items have an answer that none of these has. Across the three, grep at D comes to between 84.9% and 91.0%, on either side of the 85% gate, and two of the three put it within the margin of 85%: this run does not settle which side of 85% the pilot falls. The cells are small (2 Active items, 10 of the third group): it is a sensitivity, not an estimate.
- **It is an indication, not a gate.** The gates decide only in the registered pilot run: all six pilot systems, on pilot.json's items, on data/v0.1. Four baselines on other proposals decide nothing, and no system has answered a v0.1 item.

What else the run shows:

- **Withholding the headers costs grep at D 7.7 points and long context 1.0.** Long context's is within noise: 285 rows right of 300 against 288. What H- withholds is header lines. A proposal's text and the messages on its own commits often still say what was decided ("This PEP was accepted by Guido on March 6, 2007", in the text of PEP 3114; "PEPs 528 and 529 accepted!", the message of a commit to PEP 529), and both systems are given them. Not always, and being given it is not reading it: on the ten items of the third group below grep at D is at 66.7% and long context at 80.0%, and grep at D answers Draft for PEP 3114 in two of its three runs.
- **There is little room above long context, and none above grep at D on Ethereum; above grep at D on the PEPs there is room.** Long context, the better of the two, has 96 of the 100 right on majority results, so no system can test significantly above it on these items: 4 items to none is p = 0.125 by the exact McNemar test that the saturation gate uses. On numbers like these that gate, if the pilot reaches it, stops the comparison unless Graphiti is significantly worse. The headline's comparator is grep at D, read per corpus. At 92.0% grep at D leaves 8 points. They are all in the PEPs: it scores 100.0% on Ethereum, where a system can only equal it or fall below, and 84.0% on the PEPs, which leaves 16 points. On majority results it misses 8 of the 50 PEPs, and 8 items to none is p = 0.0078 before any adjustment, so on PEPs like these a system that keeps context could be shown to rise above it.
- **By the three groups** of [data/dev-v0.1's README](../../data/dev-v0.1/README.md#what-it-holds), in H-. The last column is ten items, nine of them PEPs:

| System | Answer is Draft (62) | Not Draft, and a kept message names the answer by the date (28) | Neither (10) |
|---|---:|---:|---:|
| Oracle | 100.0% | 95.2% | 100.0% |
| Long context | 96.8% | 96.4% | 80.0% |
| Grep at D | 93.0% | 98.8% | 66.7% |
| Closed book | 69.4% | 14.3% | 33.3% |

- **Every H- item that grep at D gets wrong is a PEP.** It is wrong in all three runs on six: PEPs 227, 230, 302 and 436, whose answer is Draft and which it answers Final, and PEPs 351 and 429, whose answer is Active. It is wrong in one or two runs on four more (PEPs 286, 586, 3112 and 3114). For the first four, the header read Draft on the item's date (PEP 230's also carried a second status line, Incomplete) and the proposal is Final at S. The answer key is the header as recorded ([section 4](../../PREREGISTRATION.md#4-reading-headers)), so they are scored as the registration scores them.
- **Why grep at D answers those items as it does is not known, and its wrong answers are the model's own.** On all six, its answer in every run is the answer closed book gives in every run, and 21 of its 24 wrong rows give closed book's answer for the same item and run. In H-, on the 21 PEPs that closed book has right on majority results it scores 96.8%, and on the 29 that closed book has wrong, 74.7%; in H+ the same two figures are 100.0% and 98.9% (the scorer's closed-book split, in results.json). The run kept no transcript of the agent's commands, so it cannot say whether the agent read those answers in the tree or recalled them.
- **Long context against grep at D**, as the scorer compares a system with the headline's comparator, on majority results. On the PEPs long context has 5 items that grep at D does not, and grep at D none (exact McNemar p = 0.0625, before any adjustment); on Ethereum grep at D has 1 that long context does not. Neither is a detectable difference on 50 items.
- **Closed book is below answering Draft to every item**: 50.3% against 62%. What the model recalls of these proposals answers fewer of the questions than the default answer does.

The run itself. [models/runs.json](models/runs.json) holds what each run directory recorded. The adapters ran as `systems/` stands at commit 42298ad, and the adapter files inside the images were compared with that tree's before the run, byte for byte. Grep at D made 198 runs, one for each arm and date, and used a mean of 4.63 commands an answer in H- and 3.08 in H+, 11 at most, of the 40 it is allowed. One of its runs (H-, 2021-05-16) stopped before it sent a request, when the network check that precedes every run timed out reading from the API, and was run again; no other invocation stopped. The four systems used 34.9 million input tokens and 0.8 million output tokens: about $3.90 if every token is priced at the manifest's price basis. That is not what was billed: the basis is for prompts of up to 100,000 tokens, 18 of long context's 600 prompts were longer (6 of them over 200,000), and all but 6,760 of grep at D's 10.4 million input tokens were cache writes and cache reads, which are priced otherwise.

What a reader should know about the order of events. An earlier attempt at closed book, on the first draw of the split at 06:58 UTC on the same day, stopped at its first requests with an authentication error and answered nothing; the reading then stood in a first version, with three readings where there are now five, and was revised after a review and before any answer. Under either version this outcome is the first reading. Closed book was scored alone before the oracle had run, to check the scoring path, and grep at D was started before the oracle's score had been computed, though the page says the oracle is read first; with the oracle above 85% the order changes no reading. The order of all of this rests on local commit times and on the run directories' own records: the branch had not been pushed when the run was made.

## Every run of an entrant on the split

[DEVIATIONS.md](../../DEVIATIONS.md#after-the-prereg-v012-tag) promises a line here for every run of a registered entrant on the development split, with its date, the adapter's commit, the items and the score, and a line for every change made to an adapter after it has answered a development item. Four entrants have answered, in one run each; closed book had one attempt before that, which answered nothing and has a line of its own. One adapter has been changed since, grep at D's, and no model has been run with the change ([below](#every-change-to-an-adapter-since-it-answered)).

| Date (UTC) | Entrant | Adapter's commit | Items | H- accuracy | Note |
|---|---|---|---|---:|---|
| 2026-12-24 | `closed-book` | 42298ad | the first 100 of the split's first draw, both arms, three runs | none | an attempt at 06:58 UTC that stopped with an authentication error and answered nothing |
| 2026-12-24 | `oracle` | 42298ad | the first 100, both arms, three runs | 98.7% | |
| 2026-12-24 | `long-context` | 42298ad | the first 100, both arms, three runs | 95.0% | |
| 2026-12-24 | `grep-at-d` | 42298ad | the first 100, both arms, three runs | 92.0% | one date's run stopped at the network check, before any request, and was run again |
| 2026-12-24 | `closed-book` | 42298ad | the first 100, both arms, three runs | 50.3% | |
| 2026-12-29 | `grep-at-d` | dee8671 | 20 of the first 100, picked on past results, both arms, three runs | not comparable | [a check of the command log](command-log-check/README.md), not a score |

### Every change to an adapter since it answered

| Date (UTC) | Entrant | Commit | What changed | H- accuracy before | H- accuracy after |
|---|---|---|---|---:|---|
| 2026-12-29 | `grep-at-d` | 60b0f68 | the agent logs each command and what its output showed | 92.0% | none: only [20 items picked on past results](command-log-check/README.md) have been run since the change |

The change to grep at D is a [command log](../../systems/README.md#grep-at-d), added because the run above kept no transcript. It is meant to change no answer: with a stand-in for the API, the agent sends the same requests, runs the same commands and returns the same answers with the log and without it, and the prompts, the tool, the limits and the settings are as they were. That is a test of the code and not a score. The scores on this page are those of the adapter at 42298ad, and the log cannot say anything about that run.

## Files, and running it again

- `rules/answers.jsonl` and `rules/entries.json`: the rows and the entries file that the script wrote.
- `rules/all/` and `rules/first-50/`: the scorer's results.md and results.json on every item and on the first 100.
- `models/answers/`: the four systems' rows, one file a system, as `harness.py rows` wrote them.
- `models/first-50/`: the scorer's results.md and results.json for the four together, on the first 100.
- `models/runs.json`: each run directory's record of its invocations, image ids, calls, tokens and responses with an error code (none), and the earlier attempt that answered nothing.

With the H- stream built ([docs/rebuilding.md](../../docs/rebuilding.md#building-the-streams)):

```bash
uv run python examples/rule_baselines.py --data data/dev-v0.1 \
    --message-cues streams/h-minus.jsonl.message_cues.json --out ../asofbench-runs/dev-rules
uv run asofbench score --data data/dev-v0.1 --answers ../asofbench-runs/dev-rules/answers.jsonl \
    --entries ../asofbench-runs/dev-rules/entries.json --out ../asofbench-runs/dev-rules/results-all \
    --answering-model "none (a rule)" --answering-settings "no model: a fixed rule" \
    --construction-model none --embedding-model none \
    --message-cues streams/h-minus.jsonl.message_cues.json
```

Add `--items data/dev-v0.1/first-50.json` and another `--out` for the first 100. The script refuses data/v0.1, and any build that holds an item with a v0.1 item's id.

The model baselines are run as [systems/README.md](../../systems/README.md) says, with the development build in place of data/v0.1: `--data data/dev-v0.1 --items data/dev-v0.1/first-50.json` to `harness.py requests`, and `--data data/dev-v0.1` to grep at D's `run_dates.py`. Their rows are scored with:

```bash
uv run asofbench score --data data/dev-v0.1 --items data/dev-v0.1/first-50.json \
    --answers results/dev-baselines/models/answers/closed-book.jsonl \
        results/dev-baselines/models/answers/oracle.jsonl \
        results/dev-baselines/models/answers/long-context.jsonl \
        results/dev-baselines/models/answers/grep-at-d.jsonl \
    --out ../asofbench-runs/dev-baselines-score \
    --answering-model claude-haiku-5-5 \
    --answering-settings "effort medium, adaptive thinking, default temperature" \
    --construction-model none --embedding-model none \
    --message-cues streams/h-minus.jsonl.message_cues.json
```

## Licence

The answer rows, the entries file, `models/runs.json` and the scorer's results.md and results.json files here are released under CC0 1.0 ([LICENSE-DATA](../../LICENSE-DATA)), on the same terms as data/v0.1. This page is a document, under the MIT licence ([LICENSE](../../LICENSE)). [docs/data-and-licences.md](../../docs/data-and-licences.md) gives the terms of the sources.
