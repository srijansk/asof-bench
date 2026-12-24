# Baselines on the development split

These are results on [data/dev-v0.1](../../data/dev-v0.1/README.md), the development split: 300 status questions built like the headline's, about proposals that no v0.1 question asks about. **They are not results of v0.1.** No system has answered a v0.1 item, the split is outside the registration, and nothing here decides a gate ([section 13](../../PREREGISTRATION.md#13-gates)).

## Two rules that use no model

Run on 2026-12-23. [examples/rule_baselines.py](../../examples/rule_baselines.py) answers every development item in the H- arm, where the status headers are withheld, with two rules. Neither reads a proposal's text.

- `always-draft` answers Draft to every item.
- `latest-message` reads the commit messages that H- keeps. For the item's proposal it takes the latest message recorded by the end of the item's date that names a status, and answers that status when the message names exactly one. When no message names a status by then, or the latest names several, it answers Draft.

Scored by `asofbench score`, as outside entries:

| Items | `always-draft` | `latest-message` |
|---|---:|---:|
| All 300 | 178 (59.3%) | 224 (74.7%) |
| PEPs (150) | 95 (63.3%) | 110 (73.3%) |
| Ethereum (150) | 83 (55.3%) | 114 (76.0%) |
| The first 100 ([first-50.json](../../data/dev-v0.1/first-50.json)) | 59 (59.0%) | 78 (78.0%) |
| PEPs (50) | 33 (66.0%) | 38 (76.0%) |
| Ethereum (50) | 26 (52.0%) | 40 (80.0%) |

Where `latest-message` is right, on all 300 items, by what the answer key says would answer each item (the split of [data/dev-v0.1's README](../../data/dev-v0.1/README.md#what-it-holds)):

| | Answer is Draft | Not Draft, and a kept message names the answer by the date | Neither |
|---|---:|---:|---:|
| Items | 178 | 76 | 46 |
| `latest-message` right | 162 | 62 | 0 |

What this shows, and what it does not:

- A rule that never opens a proposal answers three in four of these questions. The 85% at which [section 13](../../PREREGISTRATION.md#13-gates)'s ceiling and saturation gates read the pilot is 10 points above it on all 300 items and 7 points above it on the first 100.
- The answer key bounds what any use of the kept messages with Draft as the default can reach at 254 of 300. This rule reaches 224: it loses 16 Draft items, where the latest message names another status, and 14 of the 76 items whose answer a message names, where a later message names another status or several.
- The 46 items that neither a default nor a message answers are the ones a reader has to work out from the text of the proposal as it stood on the date. No rule here gets one of them. They are 15% of the split, as 45 of 300 are of v0.1's headline.
- These are two rules on a development split. They say what is cheap on questions like the headline's, not how any registered system does on v0.1.

For most items no kept message names a status by the date (192 of 300), so the rule answers Draft; for 91 the latest such message names one status, and for 17 it names several.

## The four model baselines

Closed book, long context, grep at D and the oracle have not run on the split. How their run will be read was fixed before it, in [data/dev-v0.1's README](../../data/dev-v0.1/README.md#the-first-baseline-run-and-how-it-will-be-read). The rule above adds one line to that reading, written on 2026-12-23 after the rules ran and before any model answered a development item: a reader of the repository at the date that scores under `latest-message` on the same items is doing worse than a rule over the commit log it can read.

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

Add `--items data/dev-v0.1/first-50.json` and another `--out` for the first 100. The script refuses data/v0.1.
