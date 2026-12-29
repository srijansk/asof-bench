"""examples/headline_breakdown.py: what the headline items need, counted on the answer key.

The unit tests build a handful of items by hand. The document tests, which need no clone, check
what data/v0.1 alone gives (the items, the Draft column, the pilot's Draft count), that every
count adds up, and that the README states the same counts as docs/limitations.md. The corpus
test, which needs the clones, rebuilds the H- stream and recomputes every count that the two
pages give.
"""

from __future__ import annotations

import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from asofbench import cli, scoring

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "v0.1"
SECTION = "What a default answer and the kept messages give"
# The eight PEPs of docs/limitations.md's reading by hand: a message on the proposal's own
# episodes states the decision in a form that holds no status word.
HAND_READ = ("PEP-424", "PEP-682", "PEP-699", "PEP-734", "PEP-3108", "PEP-3119", "PEP-3121",
             "PEP-3150")
STEMS = {"Accepted": "accept", "Withdrawn": "withdr", "Deferred": "defer"}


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


def cell(**counts: int) -> dict:
    return {**dict.fromkeys(("items", *hb.COLUMNS, *hb.EXTRA), 0), **counts}


# --- the script ---------------------------------------------------------------------------------


def test_an_item_is_counted_once_by_what_would_answer_it():
    items = [
        item(1, "pep", "Draft"),                       # the default answer
        item(2, "pep", "Draft"),                       # the default, and a message names it too
        item(3, "pep", "Accepted"),                    # a message names it by the date
        item(4, "pep", "Accepted"),                    # a message names it, a day too late
        item(5, "pep", "Rejected"),                    # a message names another status
        item(6, "eth", "Review"),                      # no message at all
        item(7, "eth", "Last Call", header_only=True),  # named, and out of the first reading
        item(8, "pep", "Draft"),                       # Draft, and a message names another status
        item(9, "pep", "Final"),                       # named, and another status is named too
    ]
    cues = {
        "PEP-2": [["2020-01-01T00:00:00Z", "Draft"]],
        "PEP-3": [["2020-06-15T23:59:59Z", "Accepted"]],
        "PEP-4": [["2020-06-16T00:00:00Z", "Accepted"]],
        "PEP-5": [["2020-01-01T00:00:00Z", "Withdrawn"]],
        "EIP-7": [["2019-01-01T00:00:00Z", "Last Call"]],
        "PEP-8": [["2020-01-01T00:00:00Z", "Final"], ["2020-07-01T00:00:00Z", "Rejected"]],
        "PEP-9": [["2019-01-01T00:00:00Z", "Accepted"], ["2020-01-01T00:00:00Z", "Final"],
                  ["2020-01-01T00:00:00Z", "Draft"]],
    }
    found = hb.breakdown(*split(items), cues)
    assert found["all"]["pep"] == cell(items=7, default=3, named=2, neither=2, named_default=1,
                                       default_other=1, named_several=1)
    assert found["all"]["eth"] == cell(items=2, named=1, neither=1)
    assert found["first_reading"]["eth"] == cell(items=1, neither=1)
    assert found["first_reading"]["pep"] == found["all"]["pep"]


def test_only_the_h_minus_f1_change_items_are_counted_and_items_narrows_them():
    items = [
        item(1, "pep", "Draft"),
        item(2, "pep", "Final", stratum="current"),
        item(3, "pep", "Final", stratum="recent"),
        item(4, "pep", "Draft", arms=("H+",)),
        item(5, "pep", "Draft", family="CF", stratum="counterfactual", arms=("CF",)),
        item(6, "eth", "Draft"),
    ]
    questions, gold = split(items)
    found = hb.breakdown(questions, gold, {})
    assert found["all"]["pep"]["items"] == 1 and found["all"]["eth"]["items"] == 1
    narrowed = hb.breakdown(questions, gold, {}, items={questions[5]["id"], questions[1]["id"]})
    assert narrowed["all"]["pep"]["items"] == 0 and narrowed["all"]["eth"]["items"] == 1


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


def test_own_word_reads_the_status_as_the_message_rule_does_without_the_mention():
    q, _ = item(1, "eth", "Last Call")
    def holds(message: str, when: str = "2020-06-15T23:59:59Z", gold: str = "Last Call") -> bool:
        return hb.own_word(q, gold, {"EIP-1": [(when, message)]})

    assert holds("Moves to last call.") and holds("set to LAST\n  CALL")  # any case, any space
    assert not holds("lastcall") and not holds("Last Calling")  # a whole word
    assert not holds("Moves to last call.", when="2020-06-16T00:00:00Z")  # after the date
    assert not holds("moved to Review")  # another status
    assert holds("moved to Review", gold="Review")
    assert not hb.own_word(q, "Last Call", {})  # no episode of the proposal


def test_neither_own_word_counts_the_last_column_alone(tmp_path):
    items = [item(1, "pep", "Accepted"), item(2, "pep", "Accepted"), item(3, "pep", "Draft")]
    stream = tmp_path / "h-minus.jsonl"
    stream.write_text("".join(json.dumps(e) + "\n" for e in [
        {"proposal": "PEP-1", "recorded_at": "2020-01-01T00:00:00Z", "message": "now accepted"},
        {"proposal": "PEP-2", "recorded_at": "2020-01-01T00:00:00Z", "message": "fix a typo"},
        {"proposal": "PEP-3", "recorded_at": "2020-01-01T00:00:00Z", "message": "a draft"},
        {"proposal": "PEP-9", "recorded_at": "2020-01-01T00:00:00Z", "message": "accepted"},
    ]), encoding="utf-8")
    questions, gold = split(items)
    messages = hb.own_messages(stream, {q["proposal"] for q in questions})
    assert set(messages) == {"PEP-1", "PEP-2", "PEP-3"}
    found = hb.breakdown(questions, gold, {}, messages)
    assert found["all"]["pep"] == cell(items=3, default=1, neither=2, neither_own_word=1)
    assert hb.breakdown(questions, gold, {})["all"]["pep"]["neither_own_word"] == 0


def test_the_table_and_the_notes_have_a_row_per_corpus_and_one_for_both():
    cells = {"pep": cell(items=5, default=2, named=1, neither=2, named_default=1,
                         neither_own_word=1),
             "eth": cell(items=2, named=1, neither=1, named_several=1)}
    assert hb.table(cells, "Headline items").splitlines()[2:] == [
        "| PEPs (5) | 2 | 1 | 2 |", "| Ethereum (2) | 0 | 1 | 1 |", "| Both (7) | 2 | 2 | 3 |"]
    assert [line.split(":")[0] for line in hb.notes(cells, True).splitlines()] == [
        "- 1 (1 PEP, 0 Ethereum)", "- 0 (0 PEP, 0 Ethereum)", "- 1 (0 PEP, 1 Ethereum)",
        "- 1 (1 PEP, 0 Ethereum)"]
    assert len(hb.notes(cells, False).splitlines()) == 3  # no stream, no own-episode count


def test_item_ids_reads_a_list_and_pilot_json(tmp_path):
    (tmp_path / "list.json").write_text('["a", "b"]', encoding="utf-8")
    assert hb.item_ids(tmp_path / "list.json") == {"a", "b"}
    pilot = json.loads((DATA / "pilot.json").read_text(encoding="utf-8"))
    assert hb.item_ids(DATA / "pilot.json") == set(pilot["ids"])


def test_the_command_refuses_a_missing_file(tmp_path, capsys):
    assert hb.main(["--data", str(DATA), "--message-cues", str(tmp_path / "none.json")]) == 2
    assert "not found" in capsys.readouterr().err


def test_the_command_refuses_a_file_the_manifest_does_not_register(tmp_path, capsys):
    cues = tmp_path / "h-minus.jsonl.message_cues.json"
    cues.write_text("{}", encoding="utf-8")
    assert hb.main(["--data", str(DATA), "--message-cues", str(cues)]) == 2
    assert "is not the file that" in capsys.readouterr().err
    # a build with no manifest, as a toy one may be, is counted with the file it is given
    toy = tmp_path / "toy"
    toy.mkdir()
    questions, gold = split([item(1, "pep", "Draft")])
    (toy / "questions.jsonl").write_text(json.dumps(questions[0]) + "\n", encoding="utf-8")
    (toy / "gold.jsonl").write_text(json.dumps(gold[questions[0]["id"]]) + "\n", encoding="utf-8")
    assert hb.main(["--data", str(toy), "--message-cues", str(cues)]) == 0
    assert "| PEPs (1) | 1 | 0 | 0 |" in capsys.readouterr().out


# --- the documents ------------------------------------------------------------------------------

ROW = re.compile(r"^\| (PEPs|Ethereum|Both) \((\d+)\) \| (\d+) \| (\d+) \| (\d+) \|$", re.MULTILINE)
KEYS = ("default", "named", "neither")


def records(name: str) -> list[dict]:
    with open(DATA / name, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines]


def readme_text() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def limits_text() -> str:
    return (ROOT / "docs" / "limitations.md").read_text(encoding="utf-8")


def readme_rows() -> dict[str, tuple[int, ...]]:
    section = readme_text().split(f"\n## {SECTION}\n", 1)[1].split("\n## ", 1)[0]
    return {name: tuple(int(n) for n in rest) for name, *rest in ROW.findall(section)}


def stated() -> dict:
    """The counts that docs/limitations.md states, read from its sentences."""
    text = limits_text()

    def ints(pattern: str) -> list[int]:
        match = re.search(pattern, text)
        assert match, pattern
        return [int(n) for n in match.groups()]

    n: dict = {}
    total, n["pep_default"], n["eth_default"] = ints(
        r"Draft is the gold of (\d+) of the 300 H- F1-change items, (\d+) PEP and (\d+) Ethereum")
    assert total == n["pep_default"] + n["eth_default"]
    (other, named, n["pep_named"], n["eth_named"], neither, n["pep_neither"],
     n["eth_neither"]) = ints(r"Of the other (\d+), a kept message names the gold status at or "
                              r"before the end of the item's date for (\d+), (\d+) PEP and (\d+) "
                              r"Ethereum, which leaves (\d+), (\d+) PEP and (\d+) Ethereum")
    assert other == 300 - total == named + neither
    assert named == n["pep_named"] + n["eth_named"]
    assert neither == n["pep_neither"] + n["eth_neither"]
    n["bound"] = ints(r"is right on more than (\d+) of the 300: (\d+) PEP items \((\d+)%\), "
                      r"(\d+) Ethereum items \((\d+)%\), (\d+)% of both")
    (n["default_other"], n["pep_default_other"], n["eth_default_other"], n["named_several"],
     of, n["pep_named_several"], n["eth_named_several"]) = ints(
        r"for (\d+) of the Draft items \((\d+) PEP, (\d+) Ethereum\) a message names another "
        r"status by the date, and for (\d+) of the (\d+) \((\d+) PEP, (\d+) Ethereum\)")
    assert of == named
    assert n["default_other"] == n["pep_default_other"] + n["eth_default_other"]
    assert n["named_several"] == n["pep_named_several"] + n["eth_named_several"]
    n["pilot"] = ints(r"the three groups hold (\d+), (\d+) and (\d+): (\d+), (\d+) and (\d+) PEP, "
                      r"and (\d+), (\d+) and (\d+) Ethereum")
    n["first"] = ints(r"they hold (\d+), (\d+) and (\d+) of the (\d+) PEP items and (\d+), (\d+) "
                      r"and (\d+) of the (\d+) Ethereum items")
    n["named_all"], n["named_default"], n["pep_named_default"], n["eth_named_default"] = ints(
        r"A message names the gold of (\d+) headline items in all, since it also names Draft for "
        r"(\d+) of the Draft items \((\d+) PEP, (\d+) Ethereum\)")
    assert n["named_all"] == named + n["named_default"]
    n["own"], of, n["pep_own"], n["eth_own"] = ints(
        r"for (\d+) of the (\d+) \((\d+) PEP, (\d+) Ethereum\) a message on one of the "
        r"proposal's own episodes")
    assert of == neither and n["own"] == n["pep_own"] + n["eth_own"]
    (n["hand"],) = ints(r"found (\d+) more, all PEPs \(")
    n["left"], n["pep_left"], n["eth_left"], n["left_active"], n["left_review"] = ints(
        r"That leaves (\d+), (\d+) PEP and (\d+) Ethereum: (\d+) PEPs whose gold is Active, "
        r"(\d+) Ethereum proposals whose gold is Review, and one PEP each")
    n["unnamed_among"] = ints(r"so it counts those (\d+) among the unnamed")[0]
    return n


def check_the_arithmetic(n: dict) -> None:
    default = n["pep_default"] + n["eth_default"]
    named = n["pep_named"] + n["eth_named"]
    neither = n["pep_neither"] + n["eth_neither"]
    pep, eth = n["pep_default"] + n["pep_named"], n["eth_default"] + n["eth_named"]
    assert n["bound"] == [default + named, pep, round(100 * pep / 150), eth,
                          round(100 * eth / 150), round(100 * (default + named) / 300)]
    pilot = n["pilot"]
    assert sum(pilot[:3]) == 100 and sum(pilot[3:6]) == 50 and sum(pilot[6:]) == 50
    assert pilot[:3] == [pilot[k + 3] + pilot[k + 6] for k in range(3)]
    first = n["first"]
    assert sum(first[:3]) == first[3] and sum(first[4:7]) == first[7]
    assert n["hand"] == len(HAND_READ) and n["unnamed_among"] == n["own"] + n["hand"]
    assert n["left"] == neither - n["own"] - n["hand"] == n["pep_left"] + n["eth_left"]
    assert n["pep_left"] == n["pep_neither"] - n["pep_own"] - n["hand"]
    assert n["eth_left"] == n["eth_neither"] - n["eth_own"]
    assert n["left"] == n["left_active"] + n["left_review"] + 2


def check_the_readme(n: dict) -> None:
    """The README's section and its limitations bullet state the counts of ``n``."""
    readme, rows = readme_text(), readme_rows()
    for name, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        assert rows[name] == (150, *(n[f"{corpus}_{key}"] for key in KEYS))
    assert rows["Both"] == tuple(rows["PEPs"][k] + rows["Ethereum"][k] for k in range(4))
    default, named, neither = rows["Both"][1:]
    bound, pep, pep_pc, eth, eth_pc, both_pc = n["bound"]
    for sentence in (
        f"For {bound} of the 300, the answer is Draft or a status that a kept message names by "
        f"the date: {pep} of the PEP items ({pep_pc}%), {eth} of the Ethereum items ({eth_pc}%), "
        f"{both_pc}% of both.",
        f"is right on more than {bound}.",
        f"for {n['default_other']} of the Draft items a message names another status by the "
        f"date, and for {n['named_several']} of the {named} the messages name more than one "
        "status other than Draft.",
        f"the three groups hold {n['pilot'][0]}, {n['pilot'][1]} and {n['pilot'][2]}.",
        f"For {n['own']} of the {neither}, a message on one of the proposal's own commits",
        f"found {n['hand']} more whose message states the decision in another form",
        f"That leaves {n['left']}, {n['pep_left']} PEP and {n['eth_left']} Ethereum, and "
        f"{n['left_active']} of them are PEPs whose answer is Active.",
        f"On the {default} Draft items it has to answer Draft",
        f"A message names the answer for {n['named_all']} headline items in all",
        f"{n['named_default']} of those are Draft items",
        f"for {n['named_all']} of the 300 headline items a kept message names the answer",
        # the word match shows a word, not an answer: only the reading by hand found statements
        f"{n['own'] + n['hand']} more are left out by it: for {n['own']} a message on the "
        "proposal's own commits holds the status word, and for "
        f"{n['hand']} a reading by hand found a message that states the decision in another "
        "form",
    ):
        assert sentence in readme, sentence


def test_the_draft_column_and_the_pilots_draft_count_are_the_answer_keys():
    """Without a stream: the items and the Draft column of each corpus, on every headline item
    and on the pilot's, are data/v0.1's own, and the pilot's is the floor section 13 states."""
    questions = records("questions.jsonl")
    gold = {g["id"]: g for g in records("gold.jsonl")}
    n = stated()
    found = hb.breakdown(questions, gold, {})["all"]
    for corpus in ("pep", "eth"):
        assert found[corpus]["items"] == 150
        assert found[corpus]["default"] == n[f"{corpus}_default"]
    pilot = hb.breakdown(questions, gold, {}, items=hb.item_ids(DATA / "pilot.json"))["all"]
    assert [pilot["pep"]["items"], pilot["eth"]["items"]] == [50, 50]
    assert [pilot["pep"]["default"], pilot["eth"]["default"]] == [n["pilot"][3], n["pilot"][6]]
    registration = (ROOT / "PREREGISTRATION.md").read_text(encoding="utf-8")
    assert f"Draft on {n['pilot'][0]} of its 100 F1-change items" in registration


def test_the_two_pages_state_the_same_counts_and_every_count_adds_up():
    """Without a stream: docs/limitations.md's counts add up, and the README's table and
    sentences state the same ones, so neither page can change a count alone."""
    n = stated()
    check_the_arithmetic(n)
    check_the_readme(n)
    for name in HAND_READ:
        assert name.split("-")[1] in re.search(r"all PEPs \(([^)]*)\)", limits_text()).group(1)


@pytest.mark.corpus
def test_the_headline_breakdown_is_what_the_answer_key_and_the_message_cues_give(
        clones, tmp_path_factory, capsys):
    """With the clones: a rebuilt H- stream, its message cues and data/v0.1 give every count that
    docs/limitations.md states, and so the README's; the hand reading's eight PEPs are items of
    the last column whose own messages hold a form of the status and not the word."""
    root = tmp_path_factory.mktemp("breakdown")
    stream = root / "h-minus.jsonl"
    assert cli.main(["stream", "--clones", str(clones), "--data", str(DATA), "--arm", "H-",
                     "--out", str(stream)]) == 0
    cues_path = Path(f"{stream}.message_cues.json")
    cues = json.loads(cues_path.read_text(encoding="utf-8"))
    questions = records("questions.jsonl")
    gold = {g["id"]: g for g in records("gold.jsonl")}
    headline = hb.headline(questions)
    messages = hb.own_messages(stream, {q["proposal"] for q in headline})
    found = hb.breakdown(questions, gold, cues, messages)
    pilot = hb.breakdown(questions, gold, cues, messages,
                         items=hb.item_ids(DATA / "pilot.json"))["all"]
    every, first = found["all"], found["first_reading"]
    n = stated()
    for corpus in ("pep", "eth"):
        c = every[corpus]
        assert [c[key] for key in KEYS] == [n[f"{corpus}_{key}"] for key in KEYS]
        assert c["named_default"] == n[f"{corpus}_named_default"]
        assert c["default_other"] == n[f"{corpus}_default_other"]
        assert c["named_several"] == n[f"{corpus}_named_several"]
        assert c["neither_own_word"] == n[f"{corpus}_own"]
    assert n["pilot"] == [sum(pilot[c][key] for c in ("pep", "eth")) for key in KEYS] + [
        pilot[c][key] for c in ("pep", "eth") for key in KEYS]
    assert n["first"] == [first[c][key] for c in ("pep", "eth") for key in (*KEYS, "items")]
    check_the_arithmetic(n)
    check_the_readme(n)
    # The scorer's own count of the named items, per stratum and corpus, is the same.
    scope = scoring.Scope(("F1",))
    by_id = {q["id"]: q for q in questions}
    summary = scoring._cue_summary(scoring._cue_items(by_id, gold, cues, scope), cues_path.name)
    for corpus in ("pep", "eth"):
        assert (summary["by_stratum"][f"change/{corpus}"]["named"]
                == every[corpus]["named"] + every[corpus]["named_default"])
    # The hand reading, and what is left of the last column after it.
    last = [q for q in headline if gold[q["id"]]["gold"] != "Draft"
            and not hb.named(q, gold[q["id"]]["gold"], cues)]
    own = {q["proposal"] for q in last if hb.own_word(q, gold[q["id"]]["gold"], messages)}
    by_proposal = {q["proposal"]: q for q in last}
    for name in HAND_READ:
        q = by_proposal[name]  # an item of the last column
        assert name not in own
        until = f"{q['as_of']}T23:59:59Z"
        assert any(when <= until and re.search(STEMS[gold[q["id"]]["gold"]], message, re.I)
                   for when, message in messages[name]), name
    left = Counter((q["corpus"], gold[q["id"]]["gold"]) for q in last
                   if q["proposal"] not in own and q["proposal"] not in HAND_READ)
    assert sum(left.values()) == n["left"]
    assert left[("pep", "Active")] == n["left_active"]
    assert left[("eth", "Review")] == n["left_review"]
    assert left[("pep", "Accepted")] == left[("pep", "Rejected")] == 1
    # The command prints the README's table and the counts beside it.
    assert hb.main(["--data", str(DATA), "--message-cues", str(cues_path), "--stream",
                    str(stream)]) == 0
    printed = capsys.readouterr().out
    assert {name: tuple(int(k) for k in rest) for name, *rest in ROW.findall(
        printed.split("\n\n")[0])} == readme_rows()
    assert (f"- {n['own']} ({n['pep_own']} PEP, {n['eth_own']} Ethereum): items of the last "
            "column") in printed
