"""examples/dev_split.py and data/dev-v0.1: the development split.

The unit tests check the draw's own rule on hand-made pools. The document tests, which need no
clone, check the committed split against data/v0.1, against M0's projection and against what
its README, the front page and DEVIATIONS.md say of it. The corpus test, which needs the clones,
draws the split again, checks that every committed file is reproduced byte for byte, and
recomputes from a rebuilt H- stream the counts that need the commit messages.
"""

from __future__ import annotations

import collections
import importlib.util
import json
import re
import types
from hashlib import sha256
from pathlib import Path

import pytest

from asofbench import cli, scoring
from asofbench.corpora import CANARY
from asofbench.manifest import read_manifest, registered_stream

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "v0.1"
DEV = ROOT / "data" / "dev-v0.1"
PROJECTION = ROOT / "results" / "m0" / "projection.json"
LISTS = ("first-50.json", "graphiti-reduced.json")
FILES = ("questions.jsonl", "gold.jsonl", *LISTS, "MANIFEST.json")
CORPORA = ("pep", "eth")
KEYS = ("default", "named", "neither")


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "examples" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ds = load("dev_split")
hb = load("headline_breakdown")


def records(path: Path) -> list[dict]:
    return ds.read_jsonl(path)


def ids(name: str) -> set[str]:
    return set(json.loads((DEV / name).read_text(encoding="utf-8"))["ids"])


def readme() -> str:
    return (DEV / "README.md").read_text(encoding="utf-8")


def ints(pattern: str, text: str) -> list[int]:
    match = re.search(pattern, text, re.M)
    assert match, pattern
    return [int(n) for n in match.groups()]


# --- the rule, on hand-made pools ---------------------------------------------------------------


def test_take_goes_on_after_the_registered_items_and_passes_over_both_kinds():
    ordered = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
    taken, counts = ds.take(ordered, ["a", "b"], {"d", "zz"}, {"d", "f", "i"}, 3)
    assert taken == [(2, "c"), (4, "e"), (6, "g")]  # ranks are places in the whole order
    # d is asked about and in a closure: counted once, as asked; i comes after the last taken
    assert counts == {"eligible": 9, "v0.1": 2, "taken": 3,
                      "passed_over_asked_by_a_v0.1_question": 1,
                      "passed_over_in_an_f4_closure": 1, "after_the_last_taken": 2}
    assert counts["eligible"] == sum(counts.values()) - counts["eligible"]


def test_take_refuses_a_pool_that_does_not_begin_with_the_registered_items():
    with pytest.raises(ds.Refused, match="not v0.1's items in their order"):
        ds.take(["a", "b", "c"], ["b", "a"], set(), set(), 1)
    with pytest.raises(ds.Refused, match="not v0.1's items in their order"):
        ds.take(["a", "c"], ["a", "b"], set(), set(), 1)


def test_take_refuses_to_take_more_than_are_left():
    with pytest.raises(ds.Refused, match="only 1 candidates are left"):
        ds.take(["a", "b", "c"], ["a"], {"b"}, set(), 2)
    with pytest.raises(ds.Refused, match="only 1 candidates are left"):
        ds.take(["a", "b", "c"], ["a"], set(), {"b"}, 2)


def test_excluded_gives_the_asked_proposals_and_the_members_of_f4_closures():
    proposal = collections.namedtuple("proposal", "family number")
    corpus = types.SimpleNamespace(proposals={
        "EIP-1": proposal("eth", 1), "ERC-20": proposal("eth", 20), "PEP-20": proposal("pep", 20),
        "EIP-7": proposal("eth", 7)})
    questions = [
        {"id": "a", "family": "F4", "stratum": "past", "corpus": "eth", "proposal": "EIP-7"},
        {"id": "b", "family": "F5", "stratum": "past", "corpus": "pep", "proposal": None},
        {"id": "c", "family": "F1", "stratum": "current", "corpus": "eth", "proposal": "EIP-1"},
        {"id": "d", "family": "F3", "stratum": "current", "corpus": "eth", "proposal": "EIP-1"}]
    gold = [{"id": "a", "meta": {"closure": [20]}}, {"id": "b", "meta": {}},
            {"id": "c", "meta": {}}, {"id": "d", "meta": {"size": 1}}]
    asked, closures = ds.excluded(corpus, questions, gold)
    assert asked == {"EIP-7", "EIP-1"}
    assert closures == {"ERC-20"}  # the PEP numbered 20 is another proposal; F3 has no closure
    assert ds.families_of(questions) == {"EIP-7": {"F4"}, "EIP-1": {"F1-current", "F3"}}


def test_first_takes_the_leading_items_of_each_corpus_in_order():
    class Item:
        def __init__(self, ident, corpus):
            self.id, self.corpus = ident, corpus

    items = [Item("p1", "pep"), Item("p2", "pep"), Item("p3", "pep"), Item("e1", "eth")]
    assert ds.first(items, 2) == ["p1", "p2", "e1"]


def test_reduced_distractors_reads_m0s_projection_and_refuses_anything_else(tmp_path):
    good = tmp_path / "projection.json"
    good.write_text(json.dumps({"reduced": {"distractors": ["PEP-1", "EIP-2"]}}), encoding="utf-8")
    assert ds.reduced_distractors(good) == {"PEP-1", "EIP-2"}
    for content in ('{"decision": "graphiti"}', '{"reduced": {"k": null}}', "[1]"):
        bad = tmp_path / "bad.json"
        bad.write_text(content, encoding="utf-8")
        with pytest.raises(ds.Refused, match="not an M0 projection"):
            ds.reduced_distractors(bad)


def command(tmp_path, **changed) -> list[str]:
    args = {"--clones": tmp_path, "--registered": DATA, "--m0-projection": PROJECTION,
            "--out": tmp_path / "out", **changed}
    return [str(part) for pair in args.items() for part in pair]


def test_the_command_refuses_a_directory_that_holds_a_manifest(tmp_path, capsys):
    (tmp_path / "MANIFEST.json").write_text("{}", encoding="utf-8")
    assert ds.main(command(tmp_path, **{"--out": tmp_path})) == 2
    assert "already holds a MANIFEST.json" in capsys.readouterr().err


def test_the_command_refuses_a_build_that_is_not_the_registered_one(tmp_path, capsys):
    assert ds.main(command(tmp_path, **{"--registered": DEV})) == 2
    assert "is not the registered build" in capsys.readouterr().err
    assert ds.main(command(tmp_path, **{"--m0-projection": tmp_path / "none.json"})) == 2
    assert "none.json" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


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


def test_no_v01_f4_closure_holds_a_development_proposal_and_the_lists_that_do_are_counted():
    """An F4 answer turns on its closure's statuses on a date, so the draw passes its members
    over; F2's and F3's lists, which ask for no status on a date, are counted as the README
    says."""
    dev = records(DEV / "questions.jsonl")
    named = {(q["corpus"], int(q["proposal"].split("-")[1])) for q in dev}
    gold = {g["id"]: g for g in records(DATA / "gold.jsonl")}
    holding = collections.Counter()
    for q in records(DATA / "questions.jsonl"):
        record = gold[q["id"]]
        if q["family"] == "F4":
            assert not any((q["corpus"], n) in named for n in record["meta"]["closure"]), q["id"]
            assert set(record["gold"]) <= set(record["meta"]["closure"])
        if isinstance(record["gold"], list):
            holding[q["family"]] += any((q["corpus"], n) in named for n in record["gold"])
    assert holding["F4"] == 0
    assert (f"The gold of {holding['F2'] + holding['F3']} set questions holds the number of "
            f"one: {holding['F2']} of F2's") in readme()
    assert f"and {holding['F3']} of F3's" in readme()
    deviations = (ROOT / "DEVIATIONS.md").read_text(encoding="utf-8")
    assert f"The gold of {holding['F2'] + holding['F3']} of v0.1's F2 and F3 items" in deviations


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
    assert sorted(manifest["files"]) == sorted(set(FILES) - {"MANIFEST.json"})
    for name in manifest["files"]:
        raw = (DEV / name).read_bytes()
        assert manifest["files"][name]["sha256"] == sha256(raw).hexdigest()
        assert manifest["files"][name]["bytes"] == len(raw)
    for name in LISTS:
        assert manifest["files"][name]["items"] == len(ids(name))
    # a development item is asked in H+ and H-, over the registered streams; none is asked in CF
    assert manifest["streams"] == {arm: registered["streams"][arm] for arm in ("H+", "H-")}
    assert manifest["pins"] == registered["pins"]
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
    wanted = [q["id"] for corpus in CORPORA
              for q in [q for q in dev if q["corpus"] == corpus][:50]]
    assert listed["ids"] == wanted and listed["canary"] == CANARY


def test_graphiti_reduced_lists_the_items_whose_proposal_the_reduced_store_holds():
    """M0's projection gives the store: the proposals that v0.1's F1, F2 and CF questions name,
    which no development proposal is among, and its distractors."""
    dev = records(DEV / "questions.jsonl")
    reduced = json.loads(PROJECTION.read_text(encoding="utf-8"))["reduced"]
    distractors = set(reduced["distractors"])
    named = {q["proposal"] for q in records(DATA / "questions.jsonl")
             if q["family"] in ("F1", "F2", "CF")}
    assert len(named) == reduced["named_proposals"] and len(distractors) == reduced["k"]
    assert not {q["proposal"] for q in dev} & named
    listed = json.loads((DEV / "graphiti-reduced.json").read_text(encoding="utf-8"))
    assert listed["ids"] == [q["id"] for q in dev if q["proposal"] in distractors]
    assert listed["canary"] == CANARY
    held, first = set(listed["ids"]), ids("first-50.json")
    by = {c: sum(q["id"] in held for q in dev if q["corpus"] == c) for c in CORPORA}
    early = {c: sum(q["id"] in held & first for q in dev if q["corpus"] == c) for c in CORPORA}
    headline = {q["proposal"] for q in records(DATA / "questions.jsonl")
                if (q["family"], q["stratum"]) == ("F1", "change")}
    assert headline <= named  # all 300 of the headline's proposals are in the store
    text = (f"its store holds the {len(named)} proposals that v0.1's F1, F2 and CF questions "
            f"name and {len(distractors)} others. No development proposal is among the "
            f"{len(named)}, since the draw passes those over, and {len(held)} are among the "
            f"{len(distractors)} ({by['pep']} PEP, {by['eth']} Ethereum), {sum(early.values())} "
            f"of them in the first 100 items ({early['pep']} PEP, {early['eth']} Ethereum). All "
            f"{len(headline)} of the headline's proposals are in its store.")
    assert text in readme()
    assert f"the ids of the {len(held)} items whose proposal the reduced Graphiti" in readme()
    deviations = (ROOT / "DEVIATIONS.md").read_text(encoding="utf-8")
    assert (f"holds {len(held)} of the 300 development proposals in its store ({by['pep']} PEP, "
            f"{by['eth']} Ethereum) and {sum(early.values())} of the first 100") in deviations


def shape(questions: list[dict], gold: dict, corpus: str) -> dict:
    """What the README's comparison gives of one corpus's items without the commit messages."""
    items = [q for q in questions if q["corpus"] == corpus]
    return {"default": sum(gold[q["id"]]["gold"] == "Draft" for q in items),
            "late": sum(q["as_of"] >= "2025" for q in items),
            "median": sorted(q["as_of"] for q in items)[len(items) // 2][:7],
            "header_only": sum(gold[q["id"]]["meta"]["h_minus_header_only_after_d"]
                               for q in items),
            "answers": collections.Counter(gold[q["id"]]["gold"] for q in items)}


def both_shapes() -> tuple[dict, dict]:
    v01_gold = {g["id"]: g for g in records(DATA / "gold.jsonl")}
    headline = [q for q in records(DATA / "questions.jsonl")
                if (q["family"], q["stratum"]) == ("F1", "change")]
    dev_gold = {g["id"]: g for g in records(DEV / "gold.jsonl")}
    dev = records(DEV / "questions.jsonl")
    return ({c: shape(headline, v01_gold, c) for c in CORPORA},
            {c: shape(dev, dev_gold, c) for c in CORPORA})


def test_the_split_readme_gives_the_manifests_and_the_answer_keys_counts():
    text = readme()
    manifest = json.loads((DEV / "MANIFEST.json").read_text(encoding="utf-8"))
    for label, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        pool = manifest["draw"]["pools"][f"F1/change/{corpus}"]
        asked, closure = (pool["passed_over_asked_by_a_v0.1_question"],
                          pool["passed_over_in_an_f4_closure"])
        assert ints(rf"^\| {label} \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|$",
                    text) == [pool["eligible"], pool["v0.1"], asked, closure, pool["taken"],
                              pool["after_the_last_taken"]]
        assert pool["eligible"] == (pool["v0.1"] + asked + closure + pool["taken"]
                                    + pool["after_the_last_taken"])
        families = pool["passed_over_by_v0.1_family"]
        who = text.split("- **Who was passed over.**", 1)[1].split("\n", 1)[0]
        sentence = who.split("Of the ", 1)[0 if corpus == "pep" else 1]
        assert sorted(re.findall(r"(F[1-5](?:-\w+)?|CF) \((\d+)\)", sentence)) == sorted(
            (name, str(n)) for name, n in families.items())
        if corpus == "pep":
            assert sentence.startswith(f" The {asked} PEPs passed over") and closure == 0
        else:
            assert sentence.startswith(f"{asked + closure} Ethereum proposals passed over, "
                                       f"{asked} are ones")
            assert f"and {closure} are in an F4 closure only" in sentence
    headline, dev = both_shapes()
    order = (headline["pep"], dev["pep"], headline["eth"], dev["eth"])
    for label, key in (("Answer is Draft", "default"), ("The date is in 2025 or later", "late"),
                       ("Median date", "median"),
                       ("A header-only episode is recorded after the date", "header_only")):
        assert f"| {label} | " + " | ".join(str(c[key]) for c in order) + " |" in text
    late = [sum(c[k]["late"] for k in CORPORA) for c in (dev, headline)]
    assert (f"{late[0]} of these items are dated 2025 or later, against {late[1]} of the "
            f"headline's, and one PEP item against {headline['pep']['late']}.") in text
    assert dev["pep"]["late"] == 1
    share = [round(100 * c["eth"]["default"] / 150) for c in (dev, headline)]
    assert (f"Draft is the answer to {dev['eth']['default']} of the 150 Ethereum items here "
            f"({share[0]}%) and to {headline['eth']['default']} of the headline's "
            f"({share[1]}%).") in text
    assert set(headline["eth"]["answers"]) == {"Draft", "Review", "Last Call"}
    other = {status: n for status, n in dev["eth"]["answers"].items()
             if status not in headline["eth"]["answers"]}
    assert set(dev["pep"]["answers"]) <= set(headline["pep"]["answers"])
    assert (f"Here {sum(other.values())} Ethereum items have another: Accepted "
            f"({other['Accepted']}), Deferred ({other['Deferred']}), Superseded "
            f"({other['Superseded']}), Final, Active and Abandoned (1 each).") in text
    assert [other[s] for s in ("Final", "Active", "Abandoned")] == [1, 1, 1] and len(other) == 6
    for label, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        row = ints(rf"^\| {label} \(150\) \| (\d+) \| (\d+) \| (\d+) \|$", text)
        assert row[0] == dev[corpus]["default"] and sum(row) == 150
    both = ints(r"^\| Both \(300\) \| (\d+) \| (\d+) \| (\d+) \|$", text)
    assert both[0] == dev["pep"]["default"] + dev["eth"]["default"] and sum(both) == 300
    said = ints(r"marks (\d+) of the development items \((\d+) PEP, (\d+) Ethereum\), "
                r"against (\d+) of v0.1's", text)
    assert said == [dev["pep"]["header_only"] + dev["eth"]["header_only"],
                    dev["pep"]["header_only"], dev["eth"]["header_only"],
                    headline["pep"]["header_only"] + headline["eth"]["header_only"]]


def test_the_first_hundred_items_floor_is_the_level_the_reading_names():
    dev = records(DEV / "questions.jsonl")
    gold = {g["id"]: g for g in records(DEV / "gold.jsonl")}
    first = ids("first-50.json")
    floor = {c: sum(gold[q["id"]]["gold"] == "Draft" for q in dev
                    if q["corpus"] == c and q["id"] in first) for c in CORPORA}
    said = ints(r"They split (\d+), (\d+) and (\d+): (\d+), (\d+) and (\d+) PEP, and (\d+), "
                r"(\d+) and (\d+) Ethereum\.", readme())
    assert [said[0], said[3], said[6]] == [sum(floor.values()), floor["pep"], floor["eth"]]
    assert sum(said[:3]) == 100 and sum(said[3:6]) == 50 and sum(said[6:]) == 50
    assert said[:3] == [said[k + 3] + said[k + 6] for k in range(3)]
    assert f"{sum(floor.values())}%, what answering Draft to every item scores" in readme()
    v01_gold = {g["id"]: g for g in records(DATA / "gold.jsonl")}
    pilot = set(json.loads((DATA / "pilot.json").read_text(encoding="utf-8"))["ids"])
    pilot_floor = sum(v01_gold[q["id"]]["gold"] == "Draft"
                      for q in records(DATA / "questions.jsonl")
                      if q["id"] in pilot and (q["family"], q["stratum"]) == ("F1", "change"))
    assert ints(r"The pilot's 100 headline items split (\d+), \d+ and \d+\.", readme()) == [
        pilot_floor]


def test_the_reading_covers_every_score_of_grep_at_d():
    """The five readings of grep at D are cut at the two rules' scores and the gates' level, and
    between them leave no score unread."""
    reading = readme().split("## The first baseline run, and how it will be read", 1)[1]
    read = reading.split("- **What is read.**", 1)[1].split("\n", 1)[0]
    levels = [int(n) for n in re.findall(r"(\d+)%, (?:the level|what)", read)]
    assert levels == sorted(levels, reverse=True) and len(levels) == 3
    gate, rule, floor = levels
    for text in (f"1. *{gate}% or more, and long context too.*",
                 f"2. *{gate}% or more, and long context below {gate}%.*",
                 f"3. *Above {rule}% and below {gate}%.*",
                 f"4. *Above {floor}%, and {rule}% or less.*",
                 f"5. *{floor}% or less.*",
                 f"If it scores below {gate}%, what holds a reader back is not finding"):
        assert text in reading, text
    registration = (ROOT / "PREREGISTRATION.md").read_text(encoding="utf-8")
    assert f"if grep at D and long context both score {gate}% or more" in registration


def test_deviations_names_the_split_and_data_v01_is_still_the_registered_build():
    deviations = (ROOT / "DEVIATIONS.md").read_text(encoding="utf-8")
    section = deviations.split("## After the prereg-v0.1.2 tag", 1)[1].split("\n## ", 1)[0]
    for text in ("data/dev-v0.1", "`ppr`", "It was drawn twice.", "`graphiti-reduced`",
                 "No system has answered a v0.1 item.", "will be logged in results/dev-baselines",
                 "will be listed in results/dev-baselines"):
        assert text in section, text
    assert scoring._build_reasons(DATA) == []  # data/v0.1 is still the registered build
    for name, digest in scoring.REGISTERED_DATA.items():
        assert sha256((DATA / name).read_bytes()).hexdigest() == digest


# --- the draw itself, with the clones -----------------------------------------------------------


@pytest.mark.corpus
def test_the_committed_split_is_what_the_draw_gives(clones, tmp_path, tmp_path_factory):
    out = tmp_path / "dev"
    assert ds.main(["--clones", str(clones), "--registered", str(DATA), "--m0-projection",
                    str(PROJECTION), "--out", str(out)]) == 0
    for name in FILES:
        assert (out / name).read_bytes() == (DEV / name).read_bytes(), name
    assert sorted(p.name for p in out.iterdir()) == sorted(FILES)
    # The counts that need the commit messages, from a rebuilt H- stream.
    stream = tmp_path_factory.mktemp("dev-stream") / "h-minus.jsonl"
    assert cli.main(["stream", "--clones", str(clones), "--data", str(DEV), "--arm", "H-",
                     "--out", str(stream)]) == 0
    registered = json.loads((DATA / "MANIFEST.json").read_text(encoding="utf-8"))
    assert sha256(stream.read_bytes()).hexdigest() == registered["streams"]["H-"]["sha256"]
    cues = json.loads(Path(f"{stream}.message_cues.json").read_text(encoding="utf-8"))
    dev = records(DEV / "questions.jsonl")
    gold = {g["id"]: g for g in records(DEV / "gold.jsonl")}
    messages = hb.own_messages(stream, {q["proposal"] for q in dev})
    text = readme()

    def cells(items=None) -> dict:
        return hb.breakdown(dev, gold, cues, messages, items=items)["all"]

    def total(found: dict, key: str) -> int:
        return found["pep"][key] + found["eth"][key]

    every = cells()
    for label, corpus in (("PEPs", "pep"), ("Ethereum", "eth")):
        assert ints(rf"^\| {label} \(150\) \| (\d+) \| (\d+) \| (\d+) \|$", text) == [
            every[corpus][key] for key in KEYS]
    v01_gold = {g["id"]: g for g in records(DATA / "gold.jsonl")}
    v01 = hb.breakdown(records(DATA / "questions.jsonl"), v01_gold, cues)["all"]
    for label, key in (("Not Draft, and a kept message names the answer by the date", "named"),
                       ("Neither", "neither")):
        row = [v01["pep"][key], every["pep"][key], v01["eth"][key], every["eth"][key]]
        assert f"| {label} | " + " | ".join(map(str, row)) + " |" in text
    assert (f"v0.1's 300 headline items split {total(v01, 'default')}, {total(v01, 'named')} "
            f"and {total(v01, 'neither')}.") in text
    assert (f"for {total(every, 'neither_own_word')} of the {total(every, 'neither')} "
            f"({every['pep']['neither_own_word']} PEP, {every['eth']['neither_own_word']} "
            "Ethereum), a message on one of the proposal's own episodes holds the status word "
            f"by the date. For {total(every, 'default_other')} of the Draft items a message "
            f"names another status by the date, and for {total(every, 'named_several')} of the "
            f"{total(every, 'named')} the messages name more than one status") in text
    first = cells(ids("first-50.json"))
    assert ints(r"They split (\d+), (\d+) and (\d+): (\d+), (\d+) and (\d+) PEP, and (\d+), "
                r"(\d+) and (\d+) Ethereum\.", text) == [
        *(total(first, key) for key in KEYS), *(first[c][key] for c in CORPORA for key in KEYS)]
    pilot = hb.breakdown(records(DATA / "questions.jsonl"), v01_gold, cues,
                         items=hb.item_ids(DATA / "pilot.json"))["all"]
    assert (f"The pilot's 100 headline items split {total(pilot, 'default')}, "
            f"{total(pilot, 'named')} and {total(pilot, 'neither')}.") in text
    reduced = cells(ids("graphiti-reduced.json"))
    assert (f"Those {total(reduced, 'items')} split {total(reduced, 'default')}, "
            f"{total(reduced, 'named')} and {total(reduced, 'neither')}.") in text
