"""examples/dev_split.py and data/dev-v0.1: the development split.

The unit tests check the draw's own rule on hand-made pools. The document tests, which need no
clone, check the committed split against data/v0.1 and against what its README, the front page
and DEVIATIONS.md say of it. The corpus test, which needs the clones, draws the split again and
checks that every committed file is reproduced byte for byte.
"""

from __future__ import annotations

import importlib.util
import json
import re
from hashlib import sha256
from pathlib import Path

import pytest

from asofbench import scoring
from asofbench.corpora import CANARY
from asofbench.manifest import read_manifest, registered_stream

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "v0.1"
DEV = ROOT / "data" / "dev-v0.1"
FILES = ("questions.jsonl", "gold.jsonl", "first-50.json", "MANIFEST.json")


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "examples" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ds = load("dev_split")
hb = load("headline_breakdown")


def records(path: Path) -> list[dict]:
    return ds.read_jsonl(path)


# --- the rule, on hand-made pools ---------------------------------------------------------------


def test_take_goes_on_after_the_registered_items_and_skips_the_asked_proposals():
    ordered = ["a", "b", "c", "d", "e", "f", "g"]
    taken, counts = ds.take(ordered, ["a", "b"], {"d", "zz"}, 3)
    assert taken == [(2, "c"), (4, "e"), (5, "f")]  # ranks are places in the whole order
    assert counts == {"eligible": 7, "v0.1": 2, "asked_by_a_v0.1_question": 1, "taken": 3,
                      "left": 1}


def test_take_refuses_a_pool_that_does_not_begin_with_the_registered_items():
    with pytest.raises(ds.Refused, match="not v0.1's items in their order"):
        ds.take(["a", "b", "c"], ["b", "a"], set(), 1)
    with pytest.raises(ds.Refused, match="not v0.1's items in their order"):
        ds.take(["a", "c"], ["a", "b"], set(), 1)


def test_take_refuses_to_take_more_than_are_left():
    with pytest.raises(ds.Refused, match="only 1 candidates are left"):
        ds.take(["a", "b", "c"], ["a"], {"b"}, 2)


def test_first_takes_the_leading_items_of_each_corpus_in_order():
    class Item:
        def __init__(self, ident, corpus):
            self.id, self.corpus = ident, corpus

    items = [Item("p1", "pep"), Item("p2", "pep"), Item("p3", "pep"), Item("e1", "eth")]
    assert ds.first(items, 2) == ["p1", "p2", "e1"]


def test_the_command_refuses_a_directory_that_holds_a_manifest(tmp_path, capsys):
    (tmp_path / "MANIFEST.json").write_text("{}", encoding="utf-8")
    status = ds.main(["--clones", str(tmp_path), "--registered", str(DATA), "--out",
                      str(tmp_path)])
    assert status == 2
    assert "already holds a MANIFEST.json" in capsys.readouterr().err


# --- the committed split, with no clone ---------------------------------------------------------


def test_no_development_item_is_a_v01_item_or_asks_about_a_v01_proposal():
    dev, v01 = records(DEV / "questions.jsonl"), records(DATA / "questions.jsonl")
    assert len(dev) == 300 and len({q["id"] for q in dev}) == 300
    assert all(q["id"].startswith("dev-F1-change-") for q in dev)
    assert not {q["id"] for q in dev} & {q["id"] for q in v01}
    assert not any(q["id"].startswith("dev-") for q in v01)
    asked = {q["proposal"] for q in v01 if q["proposal"] is not None}
    assert not {q["proposal"] for q in dev} & asked
    assert len({q["proposal"] for q in dev}) == 300


def test_the_development_items_have_the_headline_items_shape():
    dev = records(DEV / "questions.jsonl")
    gold = {g["id"]: g for g in records(DEV / "gold.jsonl")}
    v01 = {q["id"]: q for q in records(DATA / "questions.jsonl")}
    model = next(q for q in v01.values() if (q["family"], q["stratum"]) == ("F1", "change"))
    assert [q["id"] for q in dev] == list(gold)
    for q in dev:
        assert set(q) == set(model)
        assert (q["family"], q["stratum"], q["arms"]) == ("F1", "change", ["H+", "H-"])
        assert q["answer_type"] == "status" and gold[q["id"]]["gold"] in q["choices"]
        assert q["canary"] == CANARY == gold[q["id"]]["canary"]
        assert q["id"] == f"dev-F1-change-{q['proposal']}-{q['as_of']}"
        assert gold[q["id"]]["meta"]["rank"] >= 150
    for corpus in ("pep", "eth"):
        ranks = [gold[q["id"]]["meta"]["rank"] for q in dev if q["corpus"] == corpus]
        assert len(ranks) == 150 and ranks == sorted(ranks) and len(set(ranks)) == 150


def test_the_manifest_registers_the_files_and_the_registered_streams():
    manifest = json.loads((DEV / "MANIFEST.json").read_text(encoding="utf-8"))
    registered = json.loads((DATA / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["registered"] is False and manifest["split"] == "dev-v0.1"
    for name in ("questions.jsonl", "gold.jsonl", "first-50.json"):
        raw = (DEV / name).read_bytes()
        assert manifest["files"][name]["sha256"] == sha256(raw).hexdigest()
        assert manifest["files"][name]["bytes"] == len(raw)
    assert manifest["streams"] == registered["streams"] and manifest["pins"] == registered["pins"]
    assert manifest["generator"]["source_sha256"] == registered["generator"]["source_sha256"]
    for name, digest in manifest["draw"]["from_registered"].items():
        assert digest == sha256((DATA / name).read_bytes()).hexdigest()
    # the readers the harness and the scorer use accept it
    read = read_manifest(DEV / "MANIFEST.json")
    for arm in ("H+", "H-"):
        assert registered_stream(read, arm, DEV / "MANIFEST.json") == registered["streams"][arm]
    assert not (DEV / "pilot.json").exists()
    reasons = scoring._build_reasons(DEV)  # the scorer says a run on it is not the registered one
    assert len(reasons) == 1 and reasons[0].startswith("the build is not the registered one")
    assert "pilot.json is absent" in reasons[0]


def test_first_50_is_the_first_fifty_items_of_each_corpus():
    dev = records(DEV / "questions.jsonl")
    listed = json.loads((DEV / "first-50.json").read_text(encoding="utf-8"))
    wanted = [q["id"] for corpus in ("pep", "eth")
              for q in [q for q in dev if q["corpus"] == corpus][:50]]
    assert listed["ids"] == wanted and listed["canary"] == CANARY


def numbers(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", text)]


def test_the_split_readme_gives_the_manifests_and_the_answer_keys_counts():
    readme = (DEV / "README.md").read_text(encoding="utf-8")
    manifest = json.loads((DEV / "MANIFEST.json").read_text(encoding="utf-8"))
    for label, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        pool = manifest["draw"]["pools"][f"F1/change/{corpus}"]
        row = re.search(rf"^\| {label} \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$", readme,
                        re.M)
        assert [int(n) for n in row.groups()] == [
            pool["eligible"], pool["v0.1"], pool["asked_by_a_v0.1_question"], pool["taken"],
            pool["left"]]
        assert pool["eligible"] == (pool["v0.1"] + pool["asked_by_a_v0.1_question"]
                                    + pool["taken"] + pool["left"])
    dev = records(DEV / "questions.jsonl")
    gold = {g["id"]: g for g in records(DEV / "gold.jsonl")}
    draft = {c: sum(gold[q["id"]]["gold"] == "Draft" for q in dev if q["corpus"] == c)
             for c in ("pep", "eth")}
    for label, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        row = re.search(rf"^\| {label} \(150\) \| (\d+) \| (\d+) \| (\d+) \|$", readme, re.M)
        assert int(row.group(1)) == draft[corpus] and sum(map(int, row.groups())) == 150
    both = re.search(r"^\| Both \(300\) \| (\d+) \| (\d+) \| (\d+) \|$", readme, re.M)
    assert int(both.group(1)) == sum(draft.values()) and sum(map(int, both.groups())) == 300
    first = set(json.loads((DEV / "first-50.json").read_text(encoding="utf-8"))["ids"])
    floor = {c: sum(gold[q["id"]]["gold"] == "Draft" for q in dev
                    if q["corpus"] == c and q["id"] in first) for c in ("pep", "eth")}
    said = re.search(r"Draft is the answer to (\d+) of those 100 \((\d+) PEP, (\d+) Ethereum\)",
                     readme)
    assert [int(n) for n in said.groups()] == [sum(floor.values()), floor["pep"], floor["eth"]]
    assert f"The floor, Draft on every item, is {sum(floor.values())}%." in readme
    header_only = {c: sum(gold[q["id"]]["meta"]["h_minus_header_only_after_d"] for q in dev
                          if q["corpus"] == c) for c in ("pep", "eth")}
    said = re.search(r"marks (\d+) of the development items \((\d+) PEP, (\d+) Ethereum\), "
                     r"against (\d+) of v0.1's", readme)
    v01 = {g["id"]: g for g in records(DATA / "gold.jsonl")}
    v01_marked = sum(v01[q["id"]]["meta"]["h_minus_header_only_after_d"]
                     for q in records(DATA / "questions.jsonl")
                     if (q["family"], q["stratum"]) == ("F1", "change"))
    assert [int(n) for n in said.groups()] == [
        sum(header_only.values()), header_only["pep"], header_only["eth"], v01_marked]


def test_the_set_answer_lists_that_hold_a_development_proposal_are_counted_as_the_readme_says():
    dev = records(DEV / "questions.jsonl")
    named = {(q["corpus"], int(q["proposal"].split("-")[1])) for q in dev}
    gold = {g["id"]: g for g in records(DATA / "gold.jsonl")}
    holding = sum(
        isinstance(gold[q["id"]]["gold"], list)
        and any((q["corpus"], n) in named for n in gold[q["id"]]["gold"])
        for q in records(DATA / "questions.jsonl"))
    readme = (DEV / "README.md").read_text(encoding="utf-8")
    assert f"and {holding} of those lists hold the number of a development proposal" in readme


def test_deviations_records_the_split_and_the_registered_files_are_untouched():
    deviations = (ROOT / "DEVIATIONS.md").read_text(encoding="utf-8")
    section = deviations.split("## After the prereg-v0.1.2 tag", 1)[1].split("\n## ", 1)[0]
    assert "data/dev-v0.1" in section and "`ppr`" in section
    assert "No system has answered a v0.1 item." in section
    assert scoring._build_reasons(DATA) == []  # data/v0.1 is still the registered build


# --- the draw itself, with the clones -----------------------------------------------------------


@pytest.mark.corpus
def test_the_committed_split_is_what_the_draw_gives(clones, tmp_path):
    out = tmp_path / "dev"
    assert ds.main(["--clones", str(clones), "--registered", str(DATA), "--out", str(out)]) == 0
    for name in FILES:
        assert (out / name).read_bytes() == (DEV / name).read_bytes(), name
    assert sorted(p.name for p in out.iterdir()) == sorted(FILES)
