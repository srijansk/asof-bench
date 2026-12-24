"""examples/headline_breakdown.py: what the headline items need, counted on the answer key.

The unit tests build a handful of items by hand; the document tests check the README's table
against data/v0.1 where that needs no stream; and the corpus test, which needs the clones,
rebuilds the H- stream and checks every count that the README and docs/limitations.md give.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

from asofbench import cli, scoring

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "v0.1"


def load():
    spec = importlib.util.spec_from_file_location(
        "headline_breakdown", ROOT / "examples" / "headline_breakdown.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hb = load()


def item(number: int, corpus: str, gold: str, as_of: str = "2020-06-15", header_only: bool = False,
         stratum: str = "change", arms: tuple[str, ...] = ("H+", "H-"), family: str = "F1"):
    pid = f"{'PEP' if corpus == 'pep' else 'EIP'}-{number}"
    ident = f"{family}-{stratum}-{pid}-{as_of}"
    question = {"id": ident, "family": family, "stratum": stratum, "corpus": corpus,
                "proposal": pid, "as_of": as_of, "arms": list(arms)}
    record = {"id": ident, "gold": gold, "meta": {"h_minus_header_only_after_d": header_only}}
    return question, record


def split(items):
    return [q for q, _ in items], {g["id"]: g for _, g in items}


def test_an_item_is_counted_once_by_what_would_answer_it():
    items = [
        item(1, "pep", "Draft"),                       # the default answer
        item(2, "pep", "Draft"),                       # the default, and a message names it too
        item(3, "pep", "Accepted"),                    # a message names it by the date
        item(4, "pep", "Accepted"),                    # a message names it, a day too late
        item(5, "pep", "Rejected"),                    # a message names another status
        item(6, "eth", "Review"),                      # no message at all
        item(7, "eth", "Last Call", header_only=True),  # named, and out of the first reading
    ]
    cues = {
        "PEP-2": [["2020-01-01T00:00:00Z", "Draft"]],
        "PEP-3": [["2020-06-15T23:59:59Z", "Accepted"]],
        "PEP-4": [["2020-06-16T00:00:00Z", "Accepted"]],
        "PEP-5": [["2020-01-01T00:00:00Z", "Withdrawn"]],
        "EIP-7": [["2019-01-01T00:00:00Z", "Last Call"]],
    }
    found = hb.breakdown(*split(items), cues)
    assert found["all"]["pep"] == {"items": 5, "default": 2, "named": 1, "neither": 2,
                                   "named_default": 1}
    assert found["all"]["eth"] == {"items": 2, "default": 0, "named": 1, "neither": 1,
                                   "named_default": 0}
    assert found["first_reading"]["eth"] == {"items": 1, "default": 0, "named": 0, "neither": 1,
                                             "named_default": 0}
    assert found["first_reading"]["pep"] == found["all"]["pep"]


def test_only_the_h_minus_f1_change_items_are_counted():
    items = [
        item(1, "pep", "Draft"),
        item(2, "pep", "Final", stratum="current"),
        item(3, "pep", "Final", stratum="recent"),
        item(4, "pep", "Draft", arms=("H+",)),
        item(5, "pep", "Draft", family="CF", stratum="counterfactual", arms=("CF",)),
    ]
    found = hb.breakdown(*split(items), {})
    assert found["all"]["pep"]["items"] == 1 and found["all"]["eth"]["items"] == 0


def test_named_is_the_scorers_own_rule():
    """``named`` agrees with ``scoring._cue_items`` on every item, at the end-of-day boundary
    and for a message that names another status."""
    items = [item(n, "pep", "Accepted", as_of=day) for n, day in
             ((1, "2020-06-14"), (2, "2020-06-15"), (3, "2020-06-16"))]
    items.append(item(4, "pep", "Rejected"))
    cues = {f"PEP-{n}": [["2020-06-15T23:59:59Z", "Accepted"]] for n in (1, 2, 3, 4)}
    questions, gold = split(items)
    by_id = {q["id"]: q for q in questions}
    scope = scoring.Scope(("F1",))
    expected = {row["id"]: row["named"] for row in scoring._cue_items(by_id, gold, cues, scope)}
    assert {q["id"]: hb.named(q, gold[q["id"]]["gold"], cues) for q in questions} == expected
    assert sorted(expected.values()) == [False, False, True, True]


def test_the_table_has_a_row_per_corpus_and_one_for_both():
    cells = {"pep": {"items": 5, "default": 2, "named": 1, "neither": 2, "named_default": 1},
             "eth": {"items": 2, "default": 0, "named": 1, "neither": 1, "named_default": 0}}
    assert hb.table(cells, "Headline items").splitlines()[2:] == [
        "| PEPs (5) | 2 | 1 | 2 |", "| Ethereum (2) | 0 | 1 | 1 |", "| Both (7) | 2 | 2 | 3 |"]


def test_the_command_refuses_a_missing_file(tmp_path, capsys):
    assert hb.main(["--data", str(DATA), "--message-cues", str(tmp_path / "none.json")]) == 2
    assert "not found" in capsys.readouterr().err


# --- the documents --------------------------------------------------------------------------------

ROW = re.compile(r"^\| (PEPs|Ethereum|Both) \((\d+)\) \| (\d+) \| (\d+) \| (\d+) \|$", re.MULTILINE)


def readme_rows() -> dict[str, tuple[int, ...]]:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("\n## How much of the headline is easy\n", 1)[1].split("\n## ", 1)[0]
    return {name: tuple(int(n) for n in rest) for name, *rest in ROW.findall(section)}


def records(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines]


def test_the_readmes_draft_column_and_totals_are_the_answer_keys():
    """Without a stream: the items per corpus and the Draft column are data/v0.1's own, each row
    adds up, and the sentence under the table gives the bound those rows give."""
    rows = readme_rows()
    assert set(rows) == {"PEPs", "Ethereum", "Both"}
    found = hb.breakdown(records("questions.jsonl"),
                         {g["id"]: g for g in records("gold.jsonl")}, {})
    for name, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        items, default, named, neither = rows[name]
        assert (items, default) == (found["all"][corpus]["items"], found["all"][corpus]["default"])
        assert default + named + neither == items
    assert rows["Both"] == tuple(rows["PEPs"][k] + rows["Ethereum"][k] for k in range(4))
    items, default, named, neither = rows["Both"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    pep, eth = (rows[name][1] + rows[name][2] for name in ("PEPs", "Ethereum"))
    assert (f"at most {default + named} of the {items} right: {pep} of the PEP items "
            f"({round(100 * pep / rows['PEPs'][0])}%), {eth} of the Ethereum items "
            f"({round(100 * eth / rows['Ethereum'][0])}%), "
            f"{round(100 * (default + named) / items)}% of both") in readme
    assert (f"the {neither} items of the last column, {rows['PEPs'][3]} PEP and "
            f"{rows['Ethereum'][3]} Ethereum") in readme


@pytest.mark.corpus
def test_the_headline_breakdown_is_what_the_answer_key_and_the_message_cues_give(
        clones, tmp_path_factory, capsys):
    """With the clones: a rebuilt H- stream's message cues and data/v0.1 give every count of the
    README's table, the 90 named items of its limitations, and the counts of the two readings
    that docs/limitations.md states."""
    root = tmp_path_factory.mktemp("breakdown")
    stream = root / "h-minus.jsonl"
    assert cli.main(["stream", "--clones", str(clones), "--data", str(DATA), "--arm", "H-",
                     "--out", str(stream)]) == 0
    cues_path = Path(f"{stream}.message_cues.json")
    cues = json.loads(cues_path.read_text(encoding="utf-8"))
    questions = records("questions.jsonl")
    gold = {g["id"]: g for g in records("gold.jsonl")}
    found = hb.breakdown(questions, gold, cues)
    every, first = found["all"], found["first_reading"]
    rows = readme_rows()
    for name, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        assert rows[name] == tuple(every[corpus][k] for k in ("items", *hb.COLUMNS))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    named = sum(every[c]["named"] + every[c]["named_default"] for c in ("pep", "eth"))
    named_default = sum(every[c]["named_default"] for c in ("pep", "eth"))
    assert f"for {named} of the 300 headline items a kept message names the answer" in readme
    assert (f"A message names the answer for {named} headline items in all" in readme
            and f"{named_default} of those are Draft items" in readme)
    # The scorer's own count of the named items, per stratum and corpus, is the same.
    scope = scoring.Scope(("F1",))
    by_id = {q["id"]: q for q in questions}
    summary = scoring._cue_summary(scoring._cue_items(by_id, gold, cues, scope), cues_path.name)
    for corpus in ("pep", "eth"):
        assert (summary["by_stratum"][f"change/{corpus}"]["named"]
                == every[corpus]["named"] + every[corpus]["named_default"])
    limits = (ROOT / "docs" / "limitations.md").read_text(encoding="utf-8")
    p, e = every["pep"], every["eth"]
    assert (f"Draft is the gold of {p['default'] + e['default']} of the 300 H- F1-change items, "
            f"{p['default']} PEP and {e['default']} Ethereum") in limits
    assert (f"for {p['named'] + e['named']}, {p['named']} PEP and {e['named']} Ethereum, which "
            f"leaves {p['neither'] + e['neither']}, {p['neither']} PEP and {e['neither']} "
            "Ethereum") in limits
    p1, e1 = first["pep"], first["eth"]
    assert (f"hold {p1['default']}, {p1['named']} and {p1['neither']} of the {p1['items']} PEP "
            f"items and {e1['default']}, {e1['named']} and {e1['neither']} of the {e1['items']} "
            "Ethereum items") in limits
    assert (f"it also names Draft for {named_default} of the Draft items "
            f"({p['named_default']} PEP, {e['named_default']} Ethereum)") in limits
    # The command prints the README's table.
    assert hb.main(["--data", str(DATA), "--message-cues", str(cues_path)]) == 0
    printed = capsys.readouterr().out
    assert {name: tuple(int(n) for n in rest) for name, *rest in ROW.findall(
        printed.split("\n\n")[0])} == rows
