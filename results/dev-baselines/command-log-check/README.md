# A small run to read grep at D's command log

This is a run of grep at D on 20 questions of [the development split](../../../data/dev-v0.1/README.md), to see whether the agent's answers had been shown to it by its commands. The adapter is the one at commit 60b0f68, which added the [command log](../../../systems/README.md#grep-at-d). No v0.1 item is asked.

**The items were picked on past results. Accuracy on them is not an estimate of anything, and it must not be compared with the 92.0% that grep at D scored on the first 100 items.**

## The plan, fixed before any request

**Items**, listed in [items.json](items.json), all PEPs from the first 100 of the split, in that list's order:

- Past-wrong, the 10 that grep at D answered wrong in at least one of its three H- runs on 2026-12-24: `dev-F1-change-PEP-3112-2007-03-18`, `dev-F1-change-PEP-286-2010-04-22`, `dev-F1-change-PEP-429-2017-10-26`, `dev-F1-change-PEP-230-2004-04-11`, `dev-F1-change-PEP-586-2023-09-24`, `dev-F1-change-PEP-3114-2007-03-31`, `dev-F1-change-PEP-302-2006-06-24`, `dev-F1-change-PEP-227-2004-03-17`, `dev-F1-change-PEP-351-2006-01-09`, `dev-F1-change-PEP-436-2016-07-30`.
- Past-right, the first 10 that it answered right in all three runs of both arms: `dev-F1-change-PEP-332-2005-06-04`, `dev-F1-change-PEP-425-2017-06-07`, `dev-F1-change-PEP-260-2001-07-25`, `dev-F1-change-PEP-384-2010-02-27`, `dev-F1-change-PEP-621-2021-01-15`, `dev-F1-change-PEP-330-2004-06-29`, `dev-F1-change-PEP-616-2022-07-23`, `dev-F1-change-PEP-224-2000-09-01`, `dev-F1-change-PEP-368-2007-08-02`, `dev-F1-change-PEP-675-2022-03-03`.
- PEP 251 is in neither group: it was right in every H- run and wrong in one H+ run.

**Runs.** Both arms, three runs each, 120 requests, with claude-haiku-5-5 at the registered settings.

**Spend.** [run_capped.py](run_capped.py) stops the run at $0.80, counting cache reads at ten times their price, so that the calls under way cannot take it past $1. A run stopped there is not resumed, and what it answered is reported as incomplete.

**What is counted**, for each arm and each group apart: answers right and wrong; answers whose status was in the output of a command (`answer_in_output`, in the question's spelling, with the any-case count beside it); answers for which the gold status was in the output of a command; commands lost, cut, killed or not run. Closed book's answers of 2026-12-24 to the same items are set beside them, by item and run.

**How each outcome is read:**

| Answer | Its status shown | Gold shown | Reading |
|---|---|---|---|
| wrong | no | no | the agent was shown neither: it inferred or recalled the answer |
| wrong | no | yes | it was shown the right word and answered another that it had not been shown |
| wrong | yes | either | undecided by the log: the output is read by hand |
| right | no | no | not read as a status: it inferred or recalled the answer |
| right | yes | yes | undecided by the log: the word may be about something else, so a sample is read by hand |

An answer that was not shown and equals closed book's most frequent answer to the item fits recall, and does not prove it: the agent can infer a status from evidence that does not name it, such as a draft's text or a commit that says only that a proposal was accepted.

**Reading by hand.** The outputs are read for every wrong answer, and for the right answers of run 1 to every item in H- and to the first five items of each group in H+. The question for each is whether an output gave the answered status as that of the proposal asked about, on or before the date: *yes*, *another proposal or other text*, *an earlier status that had since changed*, or *not shown*. One reader, Claude, does this knowing the gold, so it is a judgement and not a measurement.

**What the run cannot show.** What the agent read on 2026-12-24, which was not logged; how often grep at D recalls on the headline's items; or what the model relied on, as opposed to what it was shown.

Nothing below this line was written before the run.

---

## What came back

The run was made on 2026-12-29 from 02:14 UTC, at commit dee8671, with an image built from it. All 120 requests were answered in 614 calls, none with an error. It cost $0.16 at list prices, $0.33 as the stop counts, so the stop was not reached. [outcomes.jsonl](outcomes.jsonl) has a row per answer, written by [outcomes.py](outcomes.py), and [readings.jsonl](readings.jsonl) has the readings by hand. The commands' outputs are text of the proposals and stay local.

| Arm | Items | Answer | Answers | Answer's status shown | in any case | Gold shown | in any case | Equal to closed book's most frequent |
|---|---|---|---:|---:|---:|---:|---:|---:|
| H- | past-wrong | right | 9 | 6 | 8 | 6 | 8 | 1 |
| H- | past-wrong | wrong | 21 | 13 | 17 | 10 | 13 | 18 |
| H- | past-right | right | 30 | 13 | 21 | 13 | 21 | 15 |
| H- | past-right | wrong | 0 | 0 | 0 | 0 | 0 | 0 |
| H+ | past-wrong | right | 30 | 30 | 30 | 30 | 30 | 6 |
| H+ | past-wrong | wrong | 0 | 0 | 0 | 0 | 0 | 0 |
| H+ | past-right | right | 30 | 30 | 30 | 30 | 30 | 15 |
| H+ | past-right | wrong | 0 | 0 | 0 | 0 | 0 | 0 |

Against closed book's answer of the same run number, instead of its most frequent, the last column reads 1, 18, 16, 0, 5, 0, 15 and 0. Of the 510 commands, none was lost, killed or not run, and the outputs of 6 were cut: 2 and 1 in H- (past-wrong, past-right), 1 and 2 in H+.

**The wrong answers, read by hand.** All 21 are in H-, and in none did an output give the answered status as that of the proposal asked about.

- 8 had not been shown the word. 6 of them equal closed book's most frequent answer; the other 2 are PEP 3114's. One of the 8 had been shown the gold word.
- 13 had been shown the word in *another proposal or other text*: commit messages about other proposals, PEP 1's list of the statuses, a heading. In 2 of these, both PEP 227's, a commit message of 2001 about the right proposal asks whether its status should be Final, and does not say that it is. In 1, PEP 436's run 2, the only output with the word was the agent's own answer, which it had printed with `echo`.

**The sample of right answers, read by hand.**

- H+, 10 answers: all *yes*, from the proposal's own `Status:` line. A search of the outputs, not in the plan, finds that line with the answered status in all 60 H+ answers.
- H-, 14 answers: 1 *yes* (PEP 621, whose commit message records a provisional acceptance), 5 *another proposal or other text*, 8 *not shown*. In 5 of the 14 the outputs did say that the proposal was accepted, in another form of the word, which the exact match does not count (PEPs 3112, 586, 3114, 425 and 616). In the other 8 no output was found to give the status: all 8 were answered Draft, and Draft was right.

**Looked at after the run, and not in the plan.** PEPs 3112, 586 and 3114 were each answered both right and wrong in H-, and each has a sentence in the tree or the log that says that it was accepted. The 4 right answers had been shown that sentence, and the 5 wrong ones had not. Those 5 are failures to find evidence that was there.

## What this supports, and what it does not

- In H+, grep at D read the status from the file, on these items and in this run.
- In H-, a right answer is not proof that a status was read. Of the 14 read by hand, 6 had been shown evidence of the status and 8 had not. The 8 fit an inference (nothing says that it moved on, so it is a draft) or recall, and the log cannot tell which. In 2 of them, PEPs 384 and 436, closed book never answered Draft, so recall fits those less well.
- In H-, the wrong answers mostly agree with what the model says without any files: 18 of 21. That fits recall filling in where the outputs named no status. It does not prove it.
- `answer_in_output` alone is a poor sign that a status was read. In H- it was true of 13 wrong answers, none of which had been given that status for the proposal, and it was false for right answers whose evidence was in another form of the word. It also counts an answer that the agent printed itself: 4 answers did so, and for 1 of them nothing else held the word.
- It says nothing about how often any of this happens in the headline's items, since these were picked on past results, and nothing about what the agent read on 2026-12-24.
