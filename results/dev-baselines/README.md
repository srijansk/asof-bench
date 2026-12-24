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

The scorer's report in `rules/*/results.md` opens "# asof-bench v0.1 results", which is its fixed title. These are results on the development build: the report's Headline comparison section says that the build is not the registered one, and `headline.registered` is false in results.json.

## The four model baselines

Closed book, long context, grep at D and the oracle have not run on the split. How their run will be read was fixed before it, in [data/dev-v0.1's README](../../data/dev-v0.1/README.md#the-first-baseline-run-and-how-it-will-be-read), with the two rules' scores on the first 100 items as two of its levels: grep at D at or below `latest-message`'s 77% is read as an agent that does no better than a rule over the log it can read.

## Every run of an entrant on the split

[DEVIATIONS.md](../../DEVIATIONS.md#after-the-prereg-v012-tag) promises a line here for every run of a registered entrant on the development split, with its date, the adapter's commit, the items and the score, and a line for every change made to an adapter after it has answered a development item. None has run yet.

| Date (UTC) | Entrant | Adapter's commit | Items | H- accuracy | Note |
|---|---|---|---|---:|---|

## Files, and running it again

- `rules/answers.jsonl` and `rules/entries.json`: the rows and the entries file that the script wrote.
- `rules/all/` and `rules/first-50/`: the scorer's results.md and results.json on every item and on the first 100.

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
