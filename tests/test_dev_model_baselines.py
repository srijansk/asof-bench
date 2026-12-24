"""results/dev-baselines/models: four baselines on the development split's first 100 items.

The document tests need no clone, no Docker and no model. They check that the committed rows are
three runs of the first 100 items in both arms, that scoring them again gives the committed
results, and that every score, count and reading that results/dev-baselines/README.md gives for
the model baselines is those results' or the rows'. The corpus test, which needs the clones,
rebuilds the H- stream's message cues and checks the page's table by the three groups.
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
    # noise: neither pooled score is within the margin of a level; grep at D's PEP half is
    levels = (GATE, 77, 62)
    assert all(abs(score - level) > MARGIN for score in (grep, long) for level in levels)
    pep = 100 * found[("grep-at-d", "H-")]["pep"]
    assert abs(pep - GATE) <= MARGIN
    assert (f"Neither score is within {MARGIN} points of {GATE}%, the margin the page set. Grep "
            f"at D's PEP half is: {pep:.1f}%, on 50 items.") in said


def test_what_else_the_page_says_is_the_results_and_the_rows():
    found, said = scores(), page()
    cost = {s: 100 * (found[(s, "H+")]["all"] - found[(s, "H-")]["all"])
            for s in ("grep-at-d", "long-context")}
    assert (f"**Withholding the headers costs grep at D {cost['grep-at-d']:.1f} points and "
            f"long context {cost['long-context']:.1f}.**") in said
    grep = 100 * found[("grep-at-d", "H-")]["all"]
    assert f"At {grep:.1f}% it leaves {100 - grep:.0f} points" in said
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
    assert (f"The four systems used {tokens_in / 1e6:.1f} million input tokens and "
            f"{tokens_out / 1e6:.1f} million output tokens: about ${dollars:.2f} at the price "
            "basis the manifest records, which is for prompts of up to 100,000 tokens, and "
            f"{longer} of long context's 600 prompts were longer.") in said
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
    assert f"grep at D scores {grep} and long context {long}. If the registered pilot" in front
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
