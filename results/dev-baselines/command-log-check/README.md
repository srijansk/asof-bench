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

The run has not been made.
