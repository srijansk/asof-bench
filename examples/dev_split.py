"""Draw the development split: status questions built like the headline's, on other proposals.

v0.1 takes the first 150 F1-change candidates of each corpus in its registered hash order
(``asofbench.select.order``) and leaves the rest of the eligible pool unasked. This script goes
on down that same order and takes, for each corpus, the next candidates until it has ``--size``
of them, passing over two kinds: a candidate whose proposal a v0.1 question asks about (any
v0.1 item's ``proposal`` field), and one whose proposal is in the closure of a v0.1 F4 item
(its gold's ``meta.closure``), since an F4 answer turns on its closure's statuses on a date.
Each candidate taken becomes an item exactly as the generator would have built it: the same
eligible days, the same day choice (``asofbench.select.pick_day``), the same question template,
gold, source and flags (``asofbench.questions._status_item``). Its id is the generator's with
``dev-`` in front, so that no development row can be read as a v0.1 row.

    uv run python examples/dev_split.py --clones ../asofbench-clones --registered data/v0.1 \
        --m0-projection results/m0/projection.json --out ../asofbench-dev-rebuild

It writes ``questions.jsonl``, ``gold.jsonl``, ``first-50.json`` (the first 50 items of each
corpus, for a pilot-sized run), ``graphiti-reduced.json`` (the items whose proposal is among the
distractors that M0's projection gives ``graphiti-reduced``, the only ones its store holds) and
``MANIFEST.json``. The manifest registers those files and carries the registered build's pins
and its H+ and H- streams, which are the same: a development item is asked over the registered
streams, in those two arms. It writes no pilot.json, so ``asofbench score`` writes no gates for
a development run, and says in its report that the build is not the registered one.

None of this is part of the registration. No development item is a v0.1 item, a development
run is no scored run of v0.1, and its results say nothing that the registration's gates or
headline read.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import json
import sys
from hashlib import sha256
from pathlib import Path

from asofbench import questions as generator
from asofbench import scoring
from asofbench.corpora import CANARY, SEED, S
from asofbench.gitwalk import CloneError
from asofbench.manifest import ManifestError, read_manifest, registered_pins, source_files
from asofbench.manifest import source_sha256 as digest_of
from asofbench.select import order, pick_day
from asofbench.timeline import load_corpus

SPLIT = "dev-v0.1"
PREFIX = "dev-"
FAMILY, STRATUM = "F1", "change"
SIZE = 150  # per corpus, as many as v0.1's headline takes
FIRST = 50  # per corpus, as many as v0.1's pilot takes of the headline
DATA_FILES = ("questions.jsonl", "gold.jsonl")
FIRST_FILE = "first-50.json"
REDUCED_FILE = "graphiti-reduced.json"
ARMS = ("H+", "H-")  # the arms a development item is asked in
RULE = (
    "For each corpus, the F1-change candidates in v0.1's registered hash order, after the 150 "
    "that v0.1 takes, passing over every candidate whose proposal a v0.1 question asks about "
    "(an item's proposal field) or is in the closure of a v0.1 F4 item (its gold's "
    "meta.closure), until {size} are taken; each item is built as the generator builds a v0.1 "
    "F1-change item, with the registered day choice, and its id is the generator's with 'dev-' "
    "in front."
)


class Refused(Exception):
    """A draw that cannot be made as asked; the command reports it and exits 2."""


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def take(ordered: list[str], registered: list[str], asked: set[str], closures: set[str],
         size: int) -> tuple[list[tuple[int, str]], dict[str, int]]:
    """The next ``size`` candidates of ``ordered`` after the registered ones, as (rank, id), that
    are in neither ``asked`` nor ``closures``; with the counts of the pool, of v0.1's items, of
    those taken, of the candidates passed over before the last one taken (for a proposal that a
    v0.1 question asks about, or else for one in an F4 closure), and of those after it.

    ``ordered`` is the eligible pool in registered order and ``registered`` v0.1's items of the
    same family, stratum and corpus in rank order: they must be the pool's first, in that order,
    or the pool is not the one v0.1 was drawn from.
    """
    if ordered[: len(registered)] != registered:
        raise Refused("the eligible pool's first candidates are not v0.1's items in their order: "
                      "the clones or the generator are not the registered ones")
    taken: list[tuple[int, str]] = []
    passed = {"asked": 0, "closure": 0}
    for rank in range(len(registered), len(ordered)):
        if len(taken) == size:
            break
        pid = ordered[rank]
        if pid in asked:
            passed["asked"] += 1
        elif pid in closures:
            passed["closure"] += 1
        else:
            taken.append((rank, pid))
    if len(taken) < size:
        raise Refused(f"only {len(taken)} candidates are left that no v0.1 question asks about "
                      f"or holds in an F4 closure, and {size} were asked for")
    return taken, {"eligible": len(ordered), "v0.1": len(registered), "taken": len(taken),
                   "passed_over_asked_by_a_v0.1_question": passed["asked"],
                   "passed_over_in_an_f4_closure": passed["closure"],
                   "after_the_last_taken": len(ordered) - taken[-1][0] - 1}


def excluded(corpus, registered_questions: list[dict], registered_gold: list[dict]
             ) -> tuple[set[str], set[str]]:
    """The proposals that v0.1's questions ask about, and those in the closure of an F4 item."""
    asked = {q["proposal"] for q in registered_questions if q["proposal"] is not None}
    by_number = {(p.family, p.number): pid for pid, p in corpus.proposals.items()}
    family_of = {q["id"]: q["corpus"] for q in registered_questions if q["family"] == "F4"}
    closures = set()
    for record in registered_gold:
        if record["id"] in family_of:
            for number in record["meta"]["closure"]:
                closures.add(by_number[(family_of[record["id"]], number)])
    return asked, closures


def families_of(registered_questions: list[dict]) -> dict[str, set[str]]:
    """For each proposal that a v0.1 question asks about, the families that ask, F1's with their
    stratum (``F1-current``)."""
    families: dict[str, set[str]] = {}
    for q in registered_questions:
        if q["proposal"] is not None:
            label = f"{q['family']}-{q['stratum']}" if q["family"] == "F1" else q["family"]
            families.setdefault(q["proposal"], set()).add(label)
    return families


def draw(corpus, readers, registered_questions: list[dict], registered_gold: list[dict],
         size: int = SIZE) -> tuple[list, dict[str, dict]]:
    """The development items, in corpus order then registered order, and each corpus's counts:
    those of ``take``, and the proposals passed over for a v0.1 question by the family that asks
    about them, a proposal counted once for each."""
    asked, closures = excluded(corpus, registered_questions, registered_gold)
    families = families_of(registered_questions)
    rank_of = {g["id"]: g["meta"]["rank"] for g in registered_gold}
    runs = {p.pid: generator.day_runs(p) for p in corpus.proposals.values()}
    at_s = generator._AtS(corpus, readers)
    items, counts = [], {}
    for family in generator.CORPORA:
        eligible = {p.pid: found for p in at_s.present[family].values()
                    if (found := generator.f1_ranges(p, STRATUM, runs=runs[p.pid]))}
        ordered = order(eligible, FAMILY, STRATUM, str)
        registered = [q["proposal"] for q in sorted(
            (q for q in registered_questions
             if (q["family"], q["stratum"], q["corpus"]) == (FAMILY, STRATUM, family)),
            key=lambda q: rank_of[q["id"]])]
        taken, counts[family] = take(ordered, registered, asked, closures, size)
        by_family = collections.Counter(
            label for pid in ordered[len(registered):taken[-1][0]] if pid in asked
            for label in families[pid])
        counts[family]["passed_over_by_v0.1_family"] = dict(sorted(by_family.items()))
        for rank, pid in taken:
            day = pick_day(generator.expand(eligible[pid]), FAMILY, STRATUM, pid)
            item = generator._status_item(corpus, corpus.proposals[pid], FAMILY, STRATUM, day,
                                          rank, readers)
            items.append(dataclasses.replace(item, id=PREFIX + item.id))
    return items, counts


def first(items: list, per_corpus: int = FIRST) -> list[str]:
    """The ids of the first ``per_corpus`` items of each corpus, in the items' order."""
    seen: dict[str, int] = {}
    ids = []
    for item in items:
        seen[item.corpus] = seen.get(item.corpus, 0) + 1
        if seen[item.corpus] <= per_corpus:
            ids.append(item.id)
    return ids


def _file_entry(path: Path) -> dict:
    raw = path.read_bytes()
    lines = raw.count(b"\n")
    return {"bytes": len(raw), "lines": lines, "records": lines,
            "sha256": sha256(raw).hexdigest()}


def _ids_entry(path: Path, ids: list[str]) -> dict:
    raw = path.read_bytes()
    return {"bytes": len(raw), "items": len(ids), "sha256": sha256(raw).hexdigest()}


def write(items: list, counts: dict, registered: Path, distractors: set[str], out: Path,
          size: int) -> dict:
    """Write the split into ``out`` (which must not hold one) and return its manifest."""
    manifest = read_manifest(registered / "MANIFEST.json")
    out.mkdir(parents=True, exist_ok=True)
    for name, record in (("questions.jsonl", generator._question_record),
                         ("gold.jsonl", generator._gold_record)):
        with open(out / name, "w", encoding="utf-8", newline="\n") as lines:
            for item in items:
                lines.write(generator.dumps(record(item)) + "\n")
    lists = {FIRST_FILE: first(items),
             REDUCED_FILE: [item.id for item in items if item.proposal in distractors]}
    for name, ids in lists.items():
        (out / name).write_text(generator.dumps({"canary": CANARY, "ids": ids}) + "\n",
                                encoding="utf-8")
    per_corpus = {f"{FAMILY}/{STRATUM}/{corpus}": sum(i.corpus == corpus for i in items)
                  for corpus in generator.CORPORA}
    content = {
        "canary": CANARY,
        "split": SPLIT,
        "registered": False,
        "note": ("A development split of asof-bench v0.1: none of its items is a v0.1 item, and "
                 "a run on it is no scored run of v0.1."),
        "seed": SEED,
        "snapshot": S.isoformat(),
        "pins": manifest["pins"],
        "draw": {
            "rule": RULE.format(size=size),
            "script": "examples/dev_split.py",
            "from_registered": {name: sha256((registered / name).read_bytes()).hexdigest()
                                for name in ("MANIFEST.json", *DATA_FILES)},
            "pools": {f"{FAMILY}/{STRATUM}/{corpus}": counts[corpus]
                      for corpus in generator.CORPORA},
        },
        "files": {**{name: _file_entry(out / name) for name in DATA_FILES},
                  **{name: _ids_entry(out / name, ids) for name, ids in lists.items()}},
        "generator": {"name": "asofbench", "version": manifest["generator"]["version"],
                      "source_sha256": digest_of(source_files(
                          Path(generator.__file__).resolve().parent))},
        "item_counts": per_corpus,
        "items": len(items),
        "streams": {arm: manifest["streams"][arm] for arm in ARMS},
    }
    (out / "MANIFEST.json").write_text(
        json.dumps(content, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return content


def reduced_distractors(path: Path) -> set[str]:
    """The distractors of ``graphiti-reduced`` in M0's projection (results/m0/projection.json):
    with the proposals that v0.1's F1, F2 and CF questions name, all that its store holds."""
    projection = json.loads(path.read_text(encoding="utf-8"))
    reduced = projection.get("reduced") if isinstance(projection, dict) else None
    if not isinstance(reduced, dict) or not isinstance(reduced.get("distractors"), list):
        raise Refused(f"{path} is not an M0 projection that enters graphiti-reduced")
    return set(reduced["distractors"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--clones", type=Path, required=True,
                        help="directory holding the peps, EIPs and ERCs clones")
    parser.add_argument("--registered", type=Path, required=True,
                        help="the registered build, data/v0.1")
    parser.add_argument("--m0-projection", type=Path, required=True, dest="m0_projection",
                        help="M0's projection, results/m0/projection.json")
    parser.add_argument("--out", type=Path, required=True,
                        help="a directory that holds no MANIFEST.json yet")
    parser.add_argument("--size", type=int, default=SIZE, help="items per corpus (default 150)")
    args = parser.parse_args(argv)
    try:
        if (args.out / "MANIFEST.json").exists():
            raise Refused(f"{args.out} already holds a MANIFEST.json: give a fresh directory")
        if args.size < 1:
            raise Refused("--size must be at least 1")
        if reasons := scoring._build_reasons(args.registered):
            raise Refused(f"{args.registered} is not the registered build: {reasons[0]}")
        distractors = reduced_distractors(args.m0_projection)
        manifest = read_manifest(args.registered / "MANIFEST.json")
        if manifest["generator"]["source_sha256"] != digest_of(source_files(
                Path(generator.__file__).resolve().parent)):
            raise Refused("this checkout's generator is not the one that built the registered "
                          "data (its source digest differs)")
        corpus = load_corpus(args.clones, expect_pins=registered_pins(
            manifest, args.registered / "MANIFEST.json"))
        questions = read_jsonl(args.registered / "questions.jsonl")
        gold = read_jsonl(args.registered / "gold.jsonl")
        with corpus.readers() as readers:
            items, counts = draw(corpus, readers, questions, gold, args.size)
        content = write(items, counts, args.registered, distractors, args.out, args.size)
    except (Refused, CloneError, ManifestError, OSError, ValueError) as error:
        print(f"dev_split: {error}", file=sys.stderr)
        return 2
    print(f"dev_split: {content['items']} items written to {args.out}")
    for key, pool in content["draw"]["pools"].items():
        print(f"  {key}: " + ", ".join(f"{name} {n}" for name, n in pool.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
