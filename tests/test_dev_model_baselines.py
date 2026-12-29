"""results/dev-baselines/models: four baselines on the development split's first 100 items.

The document tests need no clone, no Docker and no model. They check that the committed rows are
three runs of the first 100 items in both arms, that scoring them again gives the committed
results, and that the scores, the counts and the reading that results/dev-baselines/README.md
gives are those results' or the rows'. What the page says of the run itself is checked against
models/runs.json, the record made from the run directories, which are not in the repository.
The corpus test, which needs the clones, rebuilds the H- stream's message cues and checks the
page's table by the three groups and its weighting to the pilot's mix.

Not checked by any test: the two quotations, that the images were compared before the run, and
the order of events, which rests on local commit times.
"""

from __future__ import annotations

import importlib.util
import json
import re
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean

import pytest

from asofbench import cli, scoring

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "v0.1"
DEV = ROOT / "data" / "dev-v0.1"
RESULTS = ROOT / "results" / "dev-baselines"
MODELS = RESULTS / "models"
SYSTEMS = {"oracle": "Oracle", "long-context": "Long context", "grep-at-d": "Grep at D",
           "closed-book": "Closed book"}
SETTINGS = ["--answering-model", "claude-haiku-5-5", "--answering-settings",
            "effort medium, adaptive thinking, default temperature",
            "--construction-model", "none", "--embedding-model", "none"]
GATE = 85  # the level at which section 13's gates read the pilot
MARGIN = 5  # the margin for noise that the split's page set before the run
# SHA-256 of the split page's section on the first baseline run as commit 0e81276 held it,
# before any model answered an item: from its heading to its closing pointer line.
READING = "a7de291583e339b069f5dec9184c79a249a29a7bca381546a0c15ec660c7b362"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "examples" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hb = load("headline_breakdown")


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def page() -> str:
    return text(RESULTS / "README.md")


def rows(system: str) -> list[dict]:
    return hb.read_jsonl(MODELS / "answers" / f"{system}.jsonl")


def first_ids() -> list[str]:
    return json.loads(text(DEV / "first-50.json"))["ids"]


def committed() -> dict:
    return json.loads(text(MODELS / "first-50" / "results.json"))


def scores() -> dict[tuple[str, str], dict[str, float]]:
    """``{(system, arm): {"pep" | "eth" | "all": accuracy}}`` from the committed results, the
    corpora pooled by item count."""
    found: dict = {}
    for r in committed()["results"]:
        assert (r["family"], r["stratum"], r["n_items"], r["runs"]) == ("F1", "change", 50, 3)
        found.setdefault((r["system"], r["arm"]), {})[r["corpus"]] = r["accuracy_mean_over_runs"]
    for cell in found.values():
        cell["all"] = (cell["pep"] + cell["eth"]) / 2
    return found


def pct(share: float) -> str:
    return f"{100 * share:.1f}%"


def runs_right(system: str, arm: str = "H-") -> dict[str, int]:
    """The number of the item's three runs that the scorer counts right, by item id."""
    questions = {q["id"]: q for q in hb.read_jsonl(DEV / "questions.jsonl")}
    gold = {g["id"]: g for g in hb.read_jsonl(DEV / "gold.jsonl")}
    right = dict.fromkeys(first_ids(), 0)
    for r in rows(system):
        if r["arm"] == arm:
            right[r["id"]] += bool(
                scoring.score_answer(questions[r["id"]], gold[r["id"]], r["answer"])["correct"])
    return right


def number(item_id: str) -> int:
    return int(item_id.split("-")[4])


def listed(numbers: list[int]) -> str:
    names = [str(n) for n in sorted(numbers)]
    return ", ".join(names[:-1]) + " and " + names[-1]


# --- the rows and the results -------------------------------------------------------------------


@pytest.mark.parametrize("system", SYSTEMS)
def test_the_committed_rows_are_three_runs_of_the_first_100_items_in_both_arms(system):
    given = rows(system)
    assert {r["system"] for r in given} == {system}
    assert sorted((r["id"], r["arm"], r["run"]) for r in given) == sorted(
        product(first_ids(), ("H+", "H-"), (1, 2, 3)))
    assert all(isinstance(r["answer"], str) for r in given)  # every request was answered
    recorded = json.loads(text(MODELS / "runs.json"))["systems"][system]
    assert recorded["rows"] == recorded["requests"] == len(given) == 600
    path = MODELS / "answers" / f"{system}.jsonl"
    assert recorded["rows_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert "- `models/answers/`: the four systems' rows, one file a system" in page()


def test_scoring_the_committed_rows_again_gives_the_committed_results(tmp_path):
    answers = [str(MODELS / "answers" / f"{s}.jsonl") for s in sorted(SYSTEMS)]
    assert cli.main(["score", "--data", str(DEV), "--answers", *answers, "--out",
                     str(tmp_path / "out"), "--items", str(DEV / "first-50.json"),
                     *SETTINGS]) == 0
    again = json.loads(text(tmp_path / "out" / "results.json"))
    kept = committed()
    assert again["results"] == kept["results"]  # every score; the cue split needs the cues
    assert again["headline"]["comparisons"] == kept["headline"]["comparisons"]
    assert kept["message_cues"]["checked_against_manifest"] is True
    assert kept["headline"]["registered"] is False
    assert kept["pilot"] == {"evaluable": False, "reasons": ["no pilot.json"]}
    assert kept["answers"]["files"] == [f"{s}.jsonl" for s in sorted(SYSTEMS)]
    assert kept["warnings"] == []
    # the build is the development split, which holds no v0.1 item
    registered = {q["id"] for q in hb.read_jsonl(DATA / "questions.jsonl")}
    assert not registered & set(first_ids())


# --- the page -----------------------------------------------------------------------------------


def test_the_results_page_gives_the_committed_scores():
    found, said = scores(), page()
    for system, name in SYSTEMS.items():
        minus, plus = found[(system, "H-")], found[(system, "H+")]
        line = (f"| {name} | {pct(minus['all'])} | {pct(minus['pep'])} | {pct(minus['eth'])} | "
                f"{pct(plus['all'])} |")
        assert line in said, line
        logged = (f"| 2026-12-24 | `{system}` | 42298ad | the first 100, both arms, three runs "
                  f"| {pct(minus['all'])} |")
        assert logged in said, logged
    assert re.findall(r"^\| ([A-Z][a-z D]+) \| \d", said, re.M)[:4] == list(SYSTEMS.values())
    assert "Each system was sent 600 requests and answered every one" in said


def test_the_reading_the_page_gives_is_the_one_the_scores_select():
    """The oracle is read first; grep at D and long context then select one of the five readings
    that data/dev-v0.1's README fixed before the run."""
    found, said = scores(), page()
    oracle, grep, long = (100 * found[(s, "H-")]["all"]
                          for s in ("oracle", "grep-at-d", "long-context"))
    assert oracle >= GATE and grep >= GATE and long >= GATE  # the first reading, and no other
    assert f"**The oracle is at {oracle:.1f}%, above {GATE}%, so the rest is read.**" in said
    assert (f"**Grep at D is at {grep:.1f}% and long context at {long:.1f}%, which is the first "
            f"of the five readings: {GATE}% or more, and long context too.**") in said
    reading = text(DEV / "README.md")
    assert f"1. *{GATE}% or more, and long context too.*" in reading
    assert f"so a score within {MARGIN} points of a level is reported as at that level" in reading
    assert "The run was made on 2026-12-24 (UTC), after this section was fixed" in reading
    fixed = reading.split("## The first baseline run, and how it will be read", 1)[1]
    fixed = fixed.split("The run was made on 2026-12-24 (UTC)", 1)[0]
    assert sha256(fixed.encode("utf-8")).hexdigest() == READING  # unchanged since before the run
    # noise: neither pooled score is within the margin of a level; grep at D's PEP half is
    levels = (GATE, 77, 62)
    assert all(abs(score - level) > MARGIN for score in (grep, long) for level in levels)
    pep = 100 * found[("grep-at-d", "H-")]["pep"]
    assert abs(pep - GATE) <= MARGIN
    assert (f"Neither score is within {MARGIN} points of {GATE}%, the margin the page set; grep "
            f"at D's PEP half, {pep:.1f}% on 50 items, is.") in said
    right = runs_right("grep-at-d")
    wrong_rows = sum(3 - n for n in right.values())
    wrong_items = [i for i, n in right.items() if n < 3]
    never = [i for i, n in right.items() if n == 0]
    assert (f"grep at D's {wrong_rows} wrong rows are {len(wrong_items)} items, {len(never)} of "
            "them wrong in every run.") in said
    majority = sum(n >= 2 for n in right.values())
    low, high = scoring.wilson(majority, len(right))
    assert (f"On majority results it has {majority} of the 100, whose Wilson 95% interval is "
            f"{100 * low:.1f}% to {100 * high:.1f}%.") in said


def test_what_else_the_page_says_is_the_results_and_the_rows():
    found, said = scores(), page()
    cost = {s: 100 * (found[(s, "H+")]["all"] - found[(s, "H-")]["all"])
            for s in ("grep-at-d", "long-context")}
    assert (f"**Withholding the headers costs grep at D {cost['grep-at-d']:.1f} points and "
            f"long context {cost['long-context']:.1f}.**") in said
    rows_right = {arm: sum(runs_right("long-context", arm).values()) for arm in ("H-", "H+")}
    assert (f"Long context's is within noise: {rows_right['H-']} rows right of 300 against "
            f"{rows_right['H+']}.") in said
    given = [r["answer"] for r in rows("grep-at-d")
             if r["arm"] == "H-" and "-PEP-3114-" in r["id"]]
    assert sorted(given) == ["Accepted", "Draft", "Draft"]
    assert "grep at D answers Draft for PEP 3114 in two of its three runs" in said
    grep = 100 * found[("grep-at-d", "H-")]["all"]
    assert f"At {grep:.1f}% grep at D leaves {100 - grep:.0f} points." in said
    best = sum(n >= 2 for n in runs_right("long-context").values())
    assert best > sum(n >= 2 for n in runs_right("grep-at-d").values())
    room = 100 - best
    # the room above grep at D is in the PEPs alone, and there it is enough to test on
    pep, eth = (100 * found[("grep-at-d", "H-")][c] for c in ("pep", "eth"))
    missed = [i for i, n in runs_right("grep-at-d").items() if n < 2]
    assert eth == 100 and all("-PEP-" in i for i in missed)
    p = scoring.mcnemar_exact(len(missed), 0)
    assert p < 0.05
    assert (f"it scores {eth:.1f}% on Ethereum, where a system can only equal it or fall below, "
            f"and {pep:.1f}% on the PEPs, which leaves {100 - pep:.0f} points. On majority "
            f"results it misses {len(missed)} of the 50 PEPs, and {len(missed)} items to none "
            f"is p = {p:.4f} before any adjustment") in said
    limitations = text(ROOT / "docs" / "limitations.md")
    assert (f"it scores {pep:.1f}% on the 50 PEPs, which leaves {100 - pep:.0f} points, and "
            f"{eth:.1f}% on the 50 Ethereum items") in limitations
    assert f"Long context has {best} of the 100 right on majority results" in limitations
    assert (f"has {best} of the 100 right on majority results, so no system can test "
            f"significantly above it on these items: {room} items to none is p = "
            f"{scoring.mcnemar_exact(room, 0)} by the exact McNemar test") in said
    assert scoring.mcnemar_exact(room, 0) >= 0.05
    # closed book against answering Draft to every item, which the rules' results give
    rules = json.loads(text(RESULTS / "rules" / "first-50" / "results.json"))
    draft = sum(round(r["accuracy_mean_over_runs"] * r["n_items"]) for r in rules["results"]
                if r["system"] == "always-draft")
    closed = 100 * found[("closed-book", "H-")]["all"]
    assert closed < draft
    assert (f"**Closed book is below answering Draft to every item**: {closed:.1f}% against "
            f"{draft}%.") in said
    # long context against grep at D, as the scorer compares them
    by_corpus = {c["corpus"]: c for c in committed()["headline"]["comparisons"]
                 if c["system"] == "long-context"}
    pep, eth = by_corpus["pep"], by_corpus["eth"]
    assert (pep["only_baseline_right"], eth["only_system_right"]) == (0, 0)
    assert (f"On the PEPs long context has {pep['only_system_right']} items that grep at D does "
            f"not, and grep at D none (exact McNemar p = {pep['p']}, before any adjustment); on "
            f"Ethereum grep at D has {eth['only_baseline_right']} that long context does not.") \
        in said
    assert {pep["reading"], eth["reading"]} == {"no detectable difference"}


def test_the_page_s_account_of_what_grep_at_d_gets_wrong_is_the_rows_and_the_gold_s():
    said = page()
    gold = {g["id"]: g for g in hb.read_jsonl(DEV / "gold.jsonl")}
    right = runs_right("grep-at-d")
    never = [i for i, n in right.items() if n == 0]
    sometimes = [i for i, n in right.items() if 0 < n < 3]
    assert all("-PEP-" in i for i in never + sometimes)
    assert "**Every H- item that grep at D gets wrong is a PEP.**" in said
    given = {(r["id"], r["answer"]) for r in rows("grep-at-d") if r["arm"] == "H-"}
    final = [i for i in never if gold[i]["gold"] == "Draft"]
    assert all({a for j, a in given if j == i} == {"Final"} for i in final)
    assert all(gold[i]["meta"]["status_at_s"] == "Final" for i in final)
    active = [i for i in never if gold[i]["gold"] == "Active"]
    assert sorted(final + active) == sorted(never)
    assert (f"It is wrong in all three runs on six: PEPs {listed([number(i) for i in final])}, "
            "whose answer is Draft and which it answers Final, and PEPs "
            f"{listed([number(i) for i in active])}, whose answer is Active.") in said
    assert len(never) == 6 and len(sometimes) == 4
    assert (f"It is wrong in one or two runs on four more (PEPs "
            f"{listed([number(i) for i in sometimes])}).") in said
    # DEVIATIONS.md names the same items, and how many of their kind it gets right
    deviations = text(ROOT / "DEVIATIONS.md")
    turned = [i for i in right if "-PEP-" in i and gold[i]["gold"] == "Draft"
              and gold[i]["meta"]["status_at_s"] == "Final"]
    assert set(final) <= set(turned)
    assert all(right[i] == 3 for i in turned if i not in final)
    assert (f"both PEPs whose answer is Active (PEPs {listed([number(i) for i in active])}), and "
            f"on {len(final)} of the {len(turned)} whose header read Draft on the date and reads "
            f"Final at S (PEPs {listed([number(i) for i in final])}); it is right in every run "
            f"on the other {len(turned) - len(final)}.") in deviations
    assert {number(i): gold[i]["gold"] for i in sometimes} == {
        n: "Draft" if str(n) == "286" else "Accepted" for n in map(number, sometimes)}
    assert (f"in one or two of the three runs on PEPs {listed([number(i) for i in sometimes])}, "
            "whose answers are Draft (286) and Accepted.") in deviations
    # its wrong answers against closed book's, item by item and run by run
    closed = {(r["id"], r["run"]): r["answer"] for r in rows("closed-book") if r["arm"] == "H-"}
    grep = {(r["id"], r["run"]): r["answer"] for r in rows("grep-at-d") if r["arm"] == "H-"}
    questions = {q["id"]: q for q in hb.read_jsonl(DEV / "questions.jsonl")}
    wrong = [k for k, a in grep.items()
             if not scoring.score_answer(questions[k[0]], gold[k[0]], a)["correct"]]
    same = sum(grep[k] == closed[k] for k in wrong)
    assert all(grep[(i, run)] == closed[(i, run)] for i in never for run in (1, 2, 3))
    assert all(len({closed[(i, run)] for run in (1, 2, 3)}) == 1 for i in never)
    assert (f"and {same} of its {len(wrong)} wrong rows give closed book's answer for the same "
            "item and run.") in said
    split = {x["arm"]: x for x in committed()["closed_book_split"]
             if (x["system"], x["corpus"]) == ("grep-at-d", "pep")}
    minus, plus = split["H-"], split["H+"]
    assert (f"In H-, on the {minus['closed_book_right_items']} PEPs that closed book has right "
            f"on majority results it scores {pct(minus['closed_book_right_accuracy'])}, and on "
            f"the {minus['closed_book_wrong_items']} that closed book has wrong, "
            f"{pct(minus['closed_book_wrong_accuracy'])}; in H+ the same two figures are "
            f"{pct(plus['closed_book_right_accuracy'])} and "
            f"{pct(plus['closed_book_wrong_accuracy'])}") in said
    assert "The run kept no transcript of the agent's commands" in said
    # the Draft column of the table by the three groups needs only the gold
    drafts = [i for i in first_ids() if gold[i]["gold"] == "Draft"]
    for system, name in SYSTEMS.items():
        ok = runs_right(system)
        share = sum(ok[i] for i in drafts) / (3 * len(drafts))
        assert re.search(rf"^\| {name} \| {re.escape(pct(share))} \| [\d.]+% \| [\d.]+% \|$",
                         said, re.M), name
    assert f"| System | Answer is Draft ({len(drafts)}) |" in said


def test_the_page_s_account_of_the_run_is_what_the_run_directories_recorded():
    said = page()
    recorded = json.loads(text(MODELS / "runs.json"))["systems"]
    tokens_in = sum(s["tokens_in"] for s in recorded.values())
    tokens_out = sum(s["tokens_out"] for s in recorded.values())
    # the price basis that the manifest records: $0.10 and $0.50 a million tokens
    basis = json.loads(text(DATA / "MANIFEST.json"))["graphiti_budget_basis"]
    assert "$0.10 per million input tokens, $0.50 per million output tokens" in basis
    dollars = tokens_in * 0.10 / 1e6 + tokens_out * 0.50 / 1e6
    longer = sum(r["tokens_in"] > 100_000 for r in rows("long-context"))
    assert not any(r["tokens_in"] > 100_000 for s in SYSTEMS if s != "long-context"
                   for r in rows(s))
    longest = sum(r["tokens_in"] > 200_000 for r in rows("long-context"))
    cached = recorded["grep-at-d"]["tokens_in_split"]
    assert sum(cached.values()) == recorded["grep-at-d"]["tokens_in"]
    assert (f"The four systems used {tokens_in / 1e6:.1f} million input tokens and "
            f"{tokens_out / 1e6:.1f} million output tokens: about ${dollars:.2f} if every token "
            "is priced at the manifest's price basis.") in said
    assert (f"{longer} of long context's 600 prompts were longer ({longest} of them over "
            f"200,000), and all but {cached['input_tokens']:,} of grep at D's "
            f"{recorded['grep-at-d']['tokens_in'] / 1e6:.1f} million input tokens were cache "
            "writes and cache reads") in said
    for system in SYSTEMS:
        assert recorded[system]["responses"] == 600
        assert recorded[system]["responses_with_error_code"] == 0
    assert "answered every one, none with an error code" in said
    whole = json.loads(text(MODELS / "runs.json"))
    assert whole["earlier_attempts"] == [{
        "system": "closed-book", "draw": "the first draw of the split, which the second replaced",
        "started_at": "2026-12-24T06:58:25Z", "elapsed_s": 3.034, "exit": 2,
        "stop": "anthropic AuthenticationError", "answers": 0, "tokens": 0}]
    assert ("An earlier attempt at closed book, on the first draw of the split at 06:58 UTC on "
            "the same day, stopped at its first requests with an authentication error and "
            "answered nothing") in said
    assert ("| 2026-12-24 | `closed-book` | 42298ad | the first 100 of the split's first draw, "
            "both arms, three runs | none | an attempt at 06:58 UTC that stopped with an "
            "authentication error and answered nothing |") in said
    started = min(i["started_at"] for s in ("closed-book", "oracle", "long-context")
                  for i in recorded[s]["invocations"])
    assert whole["earlier_attempts"][0]["started_at"] < started
    assert "answer" in recorded["grep-at-d"]["response_fields"]
    assert not {"transcript", "messages", "commands"} & set(
        recorded["grep-at-d"]["response_fields"])
    grep = recorded["grep-at-d"]
    calls = {arm: [r["tool_calls"] for r in rows("grep-at-d") if r["arm"] == arm]
             for arm in ("H+", "H-")}
    assert (f"Grep at D made {grep['date_runs']} runs, one for each arm and date, and used a "
            f"mean of {mean(calls['H-']):.2f} commands an answer in H- and "
            f"{mean(calls['H+']):.2f} in H+, {max(calls['H+'] + calls['H-'])} at most, of the 40 "
            "it is allowed.") in said
    config = json.loads(text(ROOT / "systems" / "grep-at-d" / "config.json"))
    assert config["limits"]["max_tool_calls"] == 40
    stopped = grep["stopped_invocations"]
    assert [(s["date_run"], s["stop"], s["exit"]) for s in stopped] == [
        ("h-minus-2021-05-16", {"error": "network check"}, 2)]
    assert grep["invocations"] == grep["date_runs"] + len(stopped)
    assert "One of its runs (H-, 2021-05-16) stopped before it sent a request" in said
    for system in ("closed-book", "oracle", "long-context"):
        invocations = recorded[system]["invocations"]
        assert [(i["exit"], i["stop"], i["crash"]) for i in invocations] == [(0, None, None)]
        assert recorded[system]["calls"] == 600


def test_the_front_page_the_limitations_and_the_deviations_give_the_same_scores():
    found = scores()
    oracle, long, grep, closed = (pct(found[(s, "H-")]["all"]) for s in (
        "oracle", "long-context", "grep-at-d", "closed-book"))
    front = text(ROOT / "README.md")
    assert (f"grep at D is right on {grep} and long context on {long}, both above the {GATE}% at "
            f"which section 13's gates read the pilot; the oracle is at {oracle} and closed "
            f"book at {closed}.") in front
    assert (f"grep at D scores {grep} and long context {long}; weighted to the pilot's mix of "
            "items, grep at D comes to between ") in front
    assert "Four of the registered entrants then answered the first 100" in front
    assert "**Run on the development split; no v0.1 item answered.**" in front
    assert "No run has measured grep at D on a v0.1 item." in front
    limitations = text(ROOT / "docs" / "limitations.md")
    assert (f"in H-, grep at D scores {grep} and long context {long} (claude-haiku-5-5, three "
            f"runs;") in limitations
    assert f"the oracle scores {oracle} and closed book {closed}." in limitations
    deviations = text(ROOT / "DEVIATIONS.md")
    section = deviations.split("## After the prereg-v0.1.2 tag", 1)[1].split("\n## ", 1)[0]
    assert "### 2026-12-24: four baselines answered the first 100 development items" in section
    assert (f"the oracle {oracle}, long context {long}, grep at D {grep} and closed book "
            f"{closed}") in section
    assert "Each adapter ran as `systems/` stands at commit 42298ad" in section
    assert "No v0.1 item was answered" in section
    assert "stopped with an authentication error and answered nothing" in section
    assert "This order rests on local commit times" in section



def test_the_change_to_grep_at_d_since_the_run_is_listed_with_no_score_after_it():
    """What DEVIATIONS.md promises for a change made after an adapter answered: its commit and the
    score before and after it. Only picked items have been run since this one, and both pages say
    so."""
    said, before = page(), pct(scores()[("grep-at-d", "H-")]["all"])
    (row,) = re.findall(r"^\| 2026-12-29 \| `grep-at-d` \| (\w+) \| .+? \| ([\d.]+%) "
                        r"\| (.+) \|$", said, re.M)
    assert row == ("60b0f68", before, "none: only [20 items picked on past results]"
                   "(command-log-check/README.md) have been run since the change")
    assert "No adapter has been changed since" not in said
    deviations = text(ROOT / "DEVIATIONS.md")
    entry = deviations.split("### 2026-12-29: grep at D logs its agent's commands", 1)[1]
    entry = entry.split("\n## ", 1)[0]
    assert "at commit 60b0f68" in entry and f"the score before it, {before} in H-" in entry
    assert "No score exists after the change." in entry
    assert "20 development items picked on past results" in entry


def test_the_pilot_holds_more_of_the_items_whose_answer_is_active():
    """The count that needs no clone: the PEPs whose gold is Active, here, in the pilot's
    headline items and in the headline's."""
    said = page()
    dev = {g["id"]: g["gold"] for g in hb.read_jsonl(DEV / "gold.jsonl")}
    here = [i for i in first_ids() if dev[i] == "Active"]
    assert here and all("-PEP-" in i for i in here)
    right = runs_right("grep-at-d")
    assert all(right[i] == 0 for i in here)
    questions = {q["id"]: q for q in hb.read_jsonl(DATA / "questions.jsonl")}
    gold = {g["id"]: g["gold"] for g in hb.read_jsonl(DATA / "gold.jsonl")}
    headline = [q["id"] for q in hb.headline(list(questions.values()))]
    pilot = set(json.loads(text(DATA / "pilot.json"))["ids"]) & set(headline)
    assert (len(headline), len(pilot)) == (300, 100)
    active = [i for i in headline if gold[i] == "Active"]
    assert all(questions[i]["corpus"] == "pep" for i in active)
    assert (f"These 100 items hold {len(here)} PEPs whose answer is Active, and grep at D gets "
            f"both wrong in every run; the pilot's 100 headline items hold "
            f"{sum(i in pilot for i in active)}, and the headline's 300 hold {len(active)}.") \
        in said
    more = sum(i in pilot for i in active)
    limitations = text(ROOT / "docs" / "limitations.md")
    assert f"its 100 headline items hold {more} PEPs whose answer is Active" in limitations
    assert f"against {len(here)} and 10 here" in limitations
    assert f"({more} against {len(here)})" in text(ROOT / "DEVIATIONS.md")
    # this run's accuracy for each corpus and answer, weighted by the pilot's counts of them;
    # an answer that none of these items has is counted all wrong, then all right
    asked = {q["id"]: q for q in hb.read_jsonl(DEV / "questions.jsonl")}
    cells: dict = {}
    for i in first_ids():
        cells.setdefault((asked[i]["corpus"], dev[i]), []).append(i)
    absent = [i for i in pilot if (questions[i]["corpus"], gold[i]) not in cells]
    assert len(absent) == 2
    ranges = []
    for system in ("grep-at-d", "long-context"):
        ok = runs_right(system)
        held = sum(sum(ok[j] for j in cells[key]) / (3 * len(cells[key]))
                   for i in pilot if (key := (questions[i]["corpus"], gold[i])) in cells)
        ranges.append(f"{pct(held / len(pilot))} to {pct((held + len(absent)) / len(pilot))}")
    assert (f"by corpus and answer, {ranges[0]} and {ranges[1]}, a range because two of the "
            "pilot's items have an answer that none of these has.") in said
    assert (f"weighted by corpus and answer they give grep at D {ranges[0]} and long context "
            f"{ranges[1]}.") in limitations


# --- the table by the three groups, with the clones ---------------------------------------------


@pytest.mark.corpus
def test_the_table_by_the_three_groups_is_what_the_rows_and_a_rebuilt_stream_give(clones,
                                                                                  tmp_path):
    stream = tmp_path / "h-minus.jsonl"
    assert cli.main(["stream", "--clones", str(clones), "--data", str(DATA), "--arm", "H-",
                     "--out", str(stream)]) == 0
    cues = json.loads(text(Path(f"{stream}.message_cues.json")))
    questions = {q["id"]: q for q in hb.read_jsonl(DEV / "questions.jsonl")}
    gold = {g["id"]: g["gold"] for g in hb.read_jsonl(DEV / "gold.jsonl")}
    groups: dict[str, list[str]] = {"draft": [], "named": [], "neither": []}
    for item in first_ids():
        if gold[item] == hb.DEFAULT:
            groups["draft"].append(item)
        elif hb.named(questions[item], gold[item], cues):
            groups["named"].append(item)
        else:
            groups["neither"].append(item)
    said = page()
    sizes = [len(groups[g]) for g in ("draft", "named", "neither")]
    assert (f"| System | Answer is Draft ({sizes[0]}) | Not Draft, and a kept message names the "
            f"answer by the date ({sizes[1]}) | Neither ({sizes[2]}) |") in said
    for system, name in SYSTEMS.items():
        ok = runs_right(system)
        cells = [pct(sum(ok[i] for i in groups[g]) / (3 * len(groups[g])))
                 for g in ("draft", "named", "neither")]
        assert f"| {name} | {cells[0]} | {cells[1]} | {cells[2]} |" in said, name
    peps = sum("-PEP-" in i for i in groups["neither"])
    assert (sizes[2], peps) == (10, 9)
    assert "The last column is ten items, nine of them PEPs:" in said
    # this run's accuracy in each group, weighted by the pilot's group sizes
    registered = {q["id"]: q for q in hb.read_jsonl(DATA / "questions.jsonl")}
    answer = {g["id"]: g["gold"] for g in hb.read_jsonl(DATA / "gold.jsonl")}
    pilot = [i for i in json.loads(text(DATA / "pilot.json"))["ids"]
             if i in {q["id"] for q in hb.headline(list(registered.values()))}]

    def group(question: dict, status: str) -> str:
        if status == hb.DEFAULT:
            return "draft"
        return "named" if hb.named(question, status, cues) else "neither"

    def cells(ids: list[str], by: dict, value: dict, corpus: bool) -> dict:
        found: dict = {}
        for i in ids:
            key = group(by[i], value[i])
            found.setdefault((by[i]["corpus"], key) if corpus else key, []).append(i)
        return found

    assert len(cells(pilot, registered, answer, False)["neither"]) == 18
    assert (f"These 100 hold {sizes[2]} items of the third group below, and the pilot's hold "
            "18.") in said
    weighted = {}
    for corpus in (False, True):
        here = cells(first_ids(), questions, gold, corpus)
        there = cells(pilot, registered, answer, corpus)
        assert set(there) <= set(here)
        for system in ("grep-at-d", "long-context"):
            ok = runs_right(system)
            share = sum(len(there[k]) * sum(ok[i] for i in here[k]) / (3 * len(here[k]))
                        for k in there) / len(pilot)
            weighted[(system, corpus)] = pct(share)
    assert (f"gives grep at D {weighted[('grep-at-d', False)]} and long context "
            f"{weighted[('long-context', False)]}; by corpus and group, "
            f"{weighted[('grep-at-d', True)]} and {weighted[('long-context', True)]}; by corpus "
            "and answer, ") in said
    lowest = said.split("by corpus and answer, ", 1)[1].split("%", 1)[0]
    highest = max(float(weighted[("grep-at-d", c)].rstrip("%")) for c in (False, True))
    assert float(lowest) < 85 < highest
    # to one decimal place, since rounding to a whole number would hide which side of 85% it is
    span = f"between {float(lowest):.1f}% and {highest:.1f}%, on either side of the {GATE}% gate"
    active = sum(gold[i] == "Active" for i in first_ids())
    for sentence in ("weighted to that mix it comes to", "grep at D comes to"):
        assert (f"{sentence} {span}, depending on how the items are grouped. That rests on small "
                f"counts, {active} items whose answer is Active and {sizes[2]} that neither the "
                "default answer nor a kept message names") in text(ROOT / "README.md")
    limitations = text(ROOT / "docs" / "limitations.md")
    assert f"grep at D comes to {span}" in said
    assert f"grep at D comes to {span}" in limitations
    assert (f"give grep at D {weighted[('grep-at-d', False)]} and long context "
            f"{weighted[('long-context', False)]} ({weighted[('grep-at-d', True)]} and "
            f"{weighted[('long-context', True)]} by corpus and group)") in limitations
