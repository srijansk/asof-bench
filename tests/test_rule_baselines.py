"""examples/rule_baselines.py and results/dev-baselines: two rules that use no model.

The unit tests check the rules on hand-made cues and that the script refuses the registered
build and any build that holds one of its items. The document tests, which need no clone, score
the committed rows again and check the committed results and every count that
results/dev-baselines/README.md gives. The corpus test, which needs the clones, rebuilds the H-
stream's message cues and checks that the script writes the committed rows byte for byte.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from asofbench import cli

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "v0.1"
DEV = ROOT / "data" / "dev-v0.1"
RESULTS = ROOT / "results" / "dev-baselines"
MODELS = ["--answering-model", "none (a rule)", "--answering-settings", "no model: a fixed rule",
          "--construction-model", "none", "--embedding-model", "none"]


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "examples" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rb = load("rule_baselines")
hb = load("headline_breakdown")


def question(as_of: str = "2020-06-15", proposal: str = "PEP-1", family: str = "F1",
             arms: tuple[str, ...] = ("H+", "H-")) -> dict:
    return {"id": f"x-{proposal}-{as_of}", "family": family, "proposal": proposal,
            "as_of": as_of, "arms": list(arms)}


# --- the rules ----------------------------------------------------------------------------------


def test_latest_message_answers_the_one_status_of_the_latest_message_by_the_date():
    cues = {"PEP-1": [["2019-01-01T00:00:00Z", "Accepted"], ["2020-06-15T23:59:59Z", "Final"],
                      ["2020-06-16T00:00:00Z", "Withdrawn"]]}
    assert rb.latest_message(question(), cues) == "Final"  # the day's last second is in
    assert rb.latest_message(question("2019-06-01"), cues) == "Accepted"
    assert rb.latest_message(question("2018-06-01"), cues) == "Draft"  # none by then
    assert rb.latest_message(question(proposal="PEP-2"), cues) == "Draft"  # none at all


def test_latest_message_answers_draft_when_the_latest_message_names_several():
    cues = {"PEP-1": [["2019-01-01T00:00:00Z", "Accepted"], ["2020-01-01T00:00:00Z", "Final"],
                      ["2020-01-01T00:00:00Z", "Active"]]}
    assert rb.latest_message(question(), cues) == "Draft"
    assert rb.latest_message(question("2019-06-01"), cues) == "Accepted"
    # one status named twice by one message is one status
    twice = {"PEP-1": [["2020-01-01T00:00:00Z", "Final"], ["2020-01-01T00:00:00Z", "Final"]]}
    assert rb.latest_message(question(), twice) == "Final"


def test_answers_holds_three_runs_of_each_rule_for_the_h_minus_f1_items_alone():
    questions = [question(), question(proposal="PEP-2", arms=("H+",)),
                 question(proposal="PEP-3", family="F2")]
    rows = rb.answers(questions, {"PEP-1": [["2020-01-01T00:00:00Z", "Final"]]})
    assert [(r["system"], r["run"], r["answer"]) for r in rows] == [
        ("always-draft", 1, "Draft"), ("always-draft", 2, "Draft"), ("always-draft", 3, "Draft"),
        ("latest-message", 1, "Final"), ("latest-message", 2, "Final"),
        ("latest-message", 3, "Final")]
    assert {r["id"] for r in rows} == {questions[0]["id"]} and {r["arm"] for r in rows} == {"H-"}


def test_the_script_refuses_the_registered_build(tmp_path, capsys):
    cues = tmp_path / "cues.json"
    cues.write_text("{}", encoding="utf-8")
    out = tmp_path / "out"
    assert rb.main(["--data", str(DATA), "--message-cues", str(cues), "--out", str(out)]) == 2
    assert "no rule answers a v0.1 item" in capsys.readouterr().err
    assert not out.exists()
    # a copy of the registered questions under another name of directory is refused too
    copy = tmp_path / "copy"
    copy.mkdir()
    (copy / "questions.jsonl").write_bytes((DATA / "questions.jsonl").read_bytes())
    assert rb.main(["--data", str(copy), "--message-cues", str(cues), "--out", str(out)]) == 2
    assert not out.exists()


def test_the_script_refuses_any_build_that_holds_a_v01_item(tmp_path, capsys):
    """Not the bytes of the registered file: its items, by id, however few and however the file
    around them is changed."""
    cues = tmp_path / "cues.json"
    cues.write_text("{}", encoding="utf-8")
    out = tmp_path / "out"
    lines = (DATA / "questions.jsonl").read_text(encoding="utf-8").splitlines(keepends=True)
    rest = [line for line in lines
            if (json.loads(line)["family"], json.loads(line)["stratum"]) != ("F1", "change")]
    one = json.dumps({**json.loads(lines[0]), "question": "another wording"}) + "\n"
    with open(DEV / "questions.jsonl", encoding="utf-8") as dev:
        dev_line = dev.readline()
    for name, content in (("a-newline-more", "".join(lines) + "\n"),
                          ("the-headline-left-out", "".join(rest)),
                          ("one-item-reworded-among-others", dev_line + one)):
        data = tmp_path / name
        data.mkdir()
        (data / "questions.jsonl").write_text(content, encoding="utf-8")
        assert rb.main(["--data", str(data), "--message-cues", str(cues), "--out",
                        str(out)]) == 2, name
        assert "of v0.1's items" in capsys.readouterr().err
        assert not out.exists()
    assert len(lines) - len(rest) == 300
    # with nothing to check the items against, it refuses too
    data = tmp_path / "dev-copy"
    data.mkdir()
    (data / "questions.jsonl").write_text(dev_line, encoding="utf-8")
    assert "cannot be checked" in rb.refusal(data, tmp_path / "none.jsonl")
    assert rb.refusal(data) is None and rb.refusal(DEV) is None


def test_the_script_refuses_a_missing_file(tmp_path, capsys):
    out = tmp_path / "out"
    assert rb.main(["--data", str(DEV), "--message-cues", str(tmp_path / "none.json"),
                    "--out", str(out)]) == 2
    assert "is not a file" in capsys.readouterr().err and not out.exists()


# --- the committed results, with no clone -------------------------------------------------------


def committed_rows() -> list[dict]:
    return rb.read_jsonl(RESULTS / "rules" / "answers.jsonl")


def right(scope: str) -> dict[tuple[str, str], int]:
    """The committed results' items that each rule has right, by (system, corpus)."""
    results = json.loads((RESULTS / "rules" / scope / "results.json").read_text("utf-8"))
    return {(r["system"], r["corpus"]): round(r["accuracy_mean_over_runs"] * r["n_items"])
            for r in results["results"]}


def test_the_committed_rows_answer_every_development_item_and_no_other():
    rows = committed_rows()
    dev = [q["id"] for q in rb.read_jsonl(DEV / "questions.jsonl")]
    assert len(rows) == len(dev) * 6
    for system in rb.SYSTEMS:
        for run in rb.RUNS:
            assert [r["id"] for r in rows if (r["system"], r["run"]) == (system, run)] == dev
    assert {r["answer"] for r in rows if r["system"] == "always-draft"} == {"Draft"}
    by_item = {}
    for r in rows:
        by_item.setdefault((r["system"], r["id"]), set()).add(r["answer"])
    assert all(len(given) == 1 for given in by_item.values())  # the three runs are one answer


@pytest.mark.parametrize("scope,items", [("all", None), ("first-50", "first-50.json")])
def test_scoring_the_committed_rows_again_gives_the_committed_results(scope, items, tmp_path):
    args = ["score", "--data", str(DEV), "--answers", str(RESULTS / "rules" / "answers.jsonl"),
            "--entries", str(RESULTS / "rules" / "entries.json"), "--out", str(tmp_path / "out"),
            *MODELS]
    if items is not None:
        args += ["--items", str(DEV / items)]
    assert cli.main(args) == 0
    again = json.loads((tmp_path / "out" / "results.json").read_text("utf-8"))
    committed = json.loads((RESULTS / "rules" / scope / "results.json").read_text("utf-8"))
    assert again["results"] == committed["results"]  # every score; the cue split needs the cues
    assert committed["message_cues"]["checked_against_manifest"] is True
    assert committed["pilot"] == {"evaluable": False, "reasons": ["no pilot.json"]}


def test_the_results_page_gives_the_committed_results_counts():
    page = (RESULTS / "README.md").read_text(encoding="utf-8")
    every, first = right("all"), right("first-50")

    def cell(found: dict, system: str, corpora: tuple[str, ...], items: int) -> str:
        n = sum(found[(system, c)] for c in corpora)
        return f"{n} ({100 * n / items:.1f}%)"

    def row(label: str, found: dict, corpora: tuple[str, ...], items: int) -> str:
        return (f"| {label} | {cell(found, 'always-draft', corpora, items)} | "
                f"{cell(found, 'latest-message', corpora, items)} |")

    for line in (row("All 300", every, ("pep", "eth"), 300),
                 row("PEPs (150)", every, ("pep",), 150),
                 row("Ethereum (150)", every, ("eth",), 150),
                 row("PEPs (50)", first, ("pep",), 50),
                 row("Ethereum (50)", first, ("eth",), 50)):
        assert line in page, line
    first_row = row("X", first, ("pep", "eth"), 100).split("|", 2)[2]
    assert re.search(r"^\| The first 100 \(\[first-50\.json\]\([^)]*\)\) \|"
                     + re.escape(first_row) + "$", page, re.M)
    total = sum(every[("latest-message", c)] for c in ("pep", "eth"))
    early = sum(first[("latest-message", c)] for c in ("pep", "eth"))
    assert f"This rule reaches {total} and {early}:" in page
    gap_all = 85 - round(100 * total / 300)
    assert f"is {gap_all} points above it on all 300 items and {85 - early} points" in page
    draft = sum(every[("always-draft", c)] for c in ("pep", "eth"))
    front = (ROOT / "README.md").read_text(encoding="utf-8")
    assert (f"is right on {total} ({round(100 * total / 300)}%), and Draft alone on {draft} "
            f"({round(100 * draft / 300)}%), with no model") in front
    deviations = (ROOT / "DEVIATIONS.md").read_text(encoding="utf-8")
    assert f"has the scores ({draft} and {total} of 300; on the first draw, " in deviations
    # the reading of the first model run names the rules' scores on the first 100 as its levels
    reading = (DEV / "README.md").read_text(encoding="utf-8")
    assert f"{early}%, what the rule `latest-message` scores on these 100 items" in reading
    floor = sum(first[("always-draft", c)] for c in ("pep", "eth"))
    assert f"{floor}%, what answering Draft to every item scores" in reading
    assert f"grep at D at or below `latest-message`'s {early}%" in page


def test_the_results_page_s_split_of_the_message_rule_is_the_rows_and_the_gold_s():
    """Draft items right, and the two other columns' sum, from the committed rows and gold, on
    every item and on the first 100; the split between the two other columns needs the cues,
    which the corpus test has."""
    page = (RESULTS / "README.md").read_text(encoding="utf-8")
    gold = {g["id"]: g["gold"] for g in rb.read_jsonl(DEV / "gold.jsonl")}
    given = {r["id"]: r["answer"] for r in committed_rows() if r["system"] == "latest-message"}
    first = set(json.loads((DEV / "first-50.json").read_text(encoding="utf-8"))["ids"])
    oks = re.findall(r"^\| `latest-message` right \| (\d+) \| (\d+) \| (\d+) \|$", page, re.M)
    assert len(oks) == 2
    for label, scope, ok in (("All 300 items", set(gold), oks[0]),
                             ("The first 100 items", first, oks[1])):
        items = re.search(rf"^\| {label} \| (\d+) \| (\d+) \| (\d+) \|$", page, re.M)
        drafts = [i for i in scope if gold[i] == "Draft"]
        assert int(items.group(1)) == len(drafts)
        assert sum(map(int, items.groups())) == len(scope)
        assert int(ok[0]) == sum(given[i] == "Draft" for i in drafts)
        assert int(ok[1]) + int(ok[2]) == sum(
            given[i] == gold[i] for i in scope if gold[i] != "Draft")
    drafts = [i for i in gold if gold[i] == "Draft"]
    assert f"it loses {len(drafts) - int(oks[0][0])} Draft items" in page
    answered_draft = sum(a == "Draft" for a in given.values())
    said = re.search(r"\((\d+) of 300\), so the rule answers Draft; for (\d+) the latest such "
                     r"message names one status, and for (\d+) it names several", page)
    assert sum(map(int, said.groups())) == 300
    # Draft is also what the rule answers when the one status the latest message names is Draft
    assert int(said.group(1)) + int(said.group(3)) <= answered_draft
    # on the items whose proposal the reduced Graphiti store holds
    held = json.loads((DEV / "graphiti-reduced.json").read_text(encoding="utf-8"))["ids"]
    ok = [sum(answer(i) == gold[i] for i in held)
          for answer in (lambda i: "Draft", lambda i: given[i])]
    assert (f"On the {len(held)} items whose proposal the reduced Graphiti store holds "
            in page)
    assert (f"the two rules are right on {ok[0]} ({100 * ok[0] / len(held):.1f}%) and {ok[1]} "
            f"({100 * ok[1] / len(held):.1f}%).") in page


# --- the rows themselves, with the clones -------------------------------------------------------


@pytest.mark.corpus
def test_the_committed_rows_are_what_the_rules_give_on_a_rebuilt_stream(clones, tmp_path):
    stream = tmp_path / "h-minus.jsonl"
    assert cli.main(["stream", "--clones", str(clones), "--data", str(DATA), "--arm", "H-",
                     "--out", str(stream)]) == 0
    cues_path = Path(f"{stream}.message_cues.json")
    out = tmp_path / "rules"
    assert rb.main(["--data", str(DEV), "--message-cues", str(cues_path), "--out",
                    str(out)]) == 0
    for name in ("answers.jsonl", "entries.json"):
        assert (out / name).read_bytes() == (RESULTS / "rules" / name).read_bytes(), name
    # The page's three columns and its counts of what the latest message names.
    page = (RESULTS / "README.md").read_text(encoding="utf-8")
    cues = json.loads(cues_path.read_text(encoding="utf-8"))
    questions = rb.read_jsonl(DEV / "questions.jsonl")
    gold = {g["id"]: g["gold"] for g in rb.read_jsonl(DEV / "gold.jsonl")}
    first = set(json.loads((DEV / "first-50.json").read_text(encoding="utf-8"))["ids"])
    bounds = []
    for label, scope in (("All 300 items", None), ("The first 100 items", first)):
        items, ok, kinds = [0, 0, 0], [0, 0, 0], [0, 0, 0]
        for q in questions:
            if scope is not None and q["id"] not in scope:
                continue
            until = f"{q['as_of']}T23:59:59Z"
            seen = [(when, status) for when, status in cues.get(q["proposal"], [])
                    if when <= until]
            named = any(status == gold[q["id"]] for _, status in seen)
            column = 0 if gold[q["id"]] == "Draft" else (1 if named else 2)
            items[column] += 1
            ok[column] += rb.latest_message(q, cues) == gold[q["id"]]
            if not seen:
                kinds[0] += 1
            else:
                last = max(when for when, _ in seen)
                kinds[1 if len({s for when, s in seen if when == last}) == 1 else 2] += 1
        assert f"| {label} | {items[0]} | {items[1]} | {items[2]} |" in page
        assert f"| {label} | {items[0]} | {items[1]} | {items[2]} |\n| `latest-message` right " \
               f"| {ok[0]} | {ok[1]} | {ok[2]} |" in page
        bounds.append(items[0] + items[1])
        if scope is None:
            assert (f"and {items[1] - ok[1]} of the {items[1]}, where the latest message names "
                    "another status or more than one") in page
            assert (f"({kinds[0]} of 300), so the rule answers Draft; for {kinds[1]} the latest "
                    f"such message names one status, and for {kinds[2]} it names several") in page
    assert (f"is right on at most {bounds[0]} of the 300 ({round(100 * bounds[0] / 300)}%), and "
            f"on at most {bounds[1]} of the first 100, which is above 85%") in page
    assert bounds[1] > 85
    # the last column's items whose own episodes hold the status word
    full_gold = {g["id"]: g for g in rb.read_jsonl(DEV / "gold.jsonl")}
    messages = hb.own_messages(stream, {q["proposal"] for q in questions})
    own = [hb.breakdown(questions, full_gold, cues, messages, items=scope)["all"]
           for scope in (None, first)]
    count = [sum(found[c][key] for c in ("pep", "eth")) for found in own
             for key in ("neither_own_word", "neither")]
    assert (f"For {count[0]} of the {count[1]}, and {count[2]} of the first 100's {count[3]}, a "
            "message on one of the proposal's own episodes holds the status word") in page
