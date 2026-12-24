"""Draw the development split: status questions like the headline's, about other proposals.

v0.1 takes the first 150 F1-change candidates of each corpus in its registered hash order
(``asofbench.select.order``) and leaves the rest of the eligible pool unasked. This script goes
on down that same order and takes, for each corpus, the next candidates whose proposal no v0.1
question asks about, until it has ``--size`` of them. Each becomes an item exactly as the
generator would have built it: the same eligible days, the same day choice
(``asofbench.select.pick_day``), the same question template, gold, source and flags
(``asofbench.questions._status_item``). Its id is the generator's with ``dev-`` in front, so
that no development row can be read as a v0.1 row.

    uv run python examples/dev_split.py --clones ../asofbench-clones --registered data/v0.1 \
        --out ../asofbench-dev-rebuild

It writes ``questions.jsonl``, ``gold.jsonl``, ``first-50.json`` (the first 50 items of each
corpus, for a pilot-sized run) and ``MANIFEST.json``. The manifest registers the two data files
and carries the registered build's streams and pins, which are the same: a development item is
asked over the registered streams. It writes no pilot.json, so ``asofbench score`` writes no
gates for a development run, and says in its report that the build is not the registered one.

None of this is part of the registration. No development item is a v0.1 item, a development
run is no scored run of v0.1, and its results say nothing that the registration's gates or
headline read.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from hashlib import sha256
from pathlib import Path

from asofbench import questions as generator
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
RULE = (
    "For each corpus, the F1-change candidates in v0.1's registered hash order, after the 150 "
    "that v0.1 takes, leaving out every candidate whose proposal a v0.1 question asks about, "
    "until {size} are taken; each item is built as the generator builds a v0.1 F1-change item, "
    "with the registered day choice, and its id is the generator's with 'dev-' in front."
)


class Refused(Exception):
    """A draw that cannot be made as asked; the command reports it and exits 2."""


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def take(ordered: list[str], registered: list[str], asked: set[str], size: int
         ) -> tuple[list[tuple[int, str]], dict[str, int]]:
    """The next ``size`` candidates of ``ordered`` after the registered ones, as (rank, id), that
    are not in ``asked``; with the counts of the pool, of v0.1's items, of the candidates left
    out because a v0.1 question asks about them (counted over the whole remainder), of those
    taken, and of those left after the last one taken.

    ``ordered`` is the eligible pool in registered order and ``registered`` v0.1's items of the
    same family, stratum and corpus in rank order: they must be the pool's first, in that order,
    or the pool is not the one v0.1 was drawn from.
    """
    if ordered[: len(registered)] != registered:
        raise Refused("the eligible pool's first candidates are not v0.1's items in their order: "
                      "the clones or the generator are not the registered ones")
    rest = list(enumerate(ordered))[len(registered):]
    free = [(rank, pid) for rank, pid in rest if pid not in asked]
    if len(free) < size:
        raise Refused(f"only {len(free)} candidates are left that no v0.1 question asks about, "
                      f"and {size} were asked for")
    taken = free[:size]
    return taken, {"eligible": len(ordered), "v0.1": len(registered),
                   "asked_by_a_v0.1_question": len(rest) - len(free), "taken": len(taken),
                   "left": len(free) - len(taken)}


def draw(corpus, readers, registered_questions: list[dict], registered_gold: list[dict],
         size: int = SIZE) -> tuple[list, dict[str, dict[str, int]]]:
    """The development items, in corpus order then registered order, and each corpus's counts."""
    asked = {q["proposal"] for q in registered_questions if q["proposal"] is not None}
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
        taken, counts[family] = take(ordered, registered, asked, size)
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


def write(items: list, counts: dict, registered: Path, out: Path, size: int) -> dict:
    """Write the split into ``out`` (which must not hold one) and return its manifest."""
    manifest = read_manifest(registered / "MANIFEST.json")
    out.mkdir(parents=True, exist_ok=True)
    for name, record in (("questions.jsonl", generator._question_record),
                         ("gold.jsonl", generator._gold_record)):
        with open(out / name, "w", encoding="utf-8", newline="\n") as lines:
            for item in items:
                lines.write(generator.dumps(record(item)) + "\n")
    ids = first(items)
    (out / FIRST_FILE).write_text(
        generator.dumps({"canary": CANARY, "ids": ids}) + "\n", encoding="utf-8")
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
                  FIRST_FILE: {"bytes": (out / FIRST_FILE).stat().st_size, "items": len(ids),
                               "sha256": sha256((out / FIRST_FILE).read_bytes()).hexdigest()}},
        "generator": {"name": "asofbench", "version": manifest["generator"]["version"],
                      "source_sha256": digest_of(source_files(
                          Path(generator.__file__).resolve().parent))},
        "item_counts": per_corpus,
        "items": len(items),
        "streams": manifest["streams"],
    }
    (out / "MANIFEST.json").write_text(
        json.dumps(content, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return content


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--clones", type=Path, required=True,
                        help="directory holding the peps, EIPs and ERCs clones")
    parser.add_argument("--registered", type=Path, required=True,
                        help="the registered build, data/v0.1")
    parser.add_argument("--out", type=Path, required=True,
                        help="a directory that holds no MANIFEST.json yet")
    parser.add_argument("--size", type=int, default=SIZE, help="items per corpus (default 150)")
    args = parser.parse_args(argv)
    try:
        if (args.out / "MANIFEST.json").exists():
            raise Refused(f"{args.out} already holds a MANIFEST.json: give a fresh directory")
        if args.size < 1:
            raise Refused("--size must be at least 1")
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
        content = write(items, counts, args.registered, args.out, args.size)
    except (Refused, CloneError, ManifestError) as error:
        print(f"dev_split: {error}", file=sys.stderr)
        return 2
    print(f"dev_split: {content['items']} items written to {args.out}")
    for key, pool in content["draw"]["pools"].items():
        print(f"  {key}: " + ", ".join(f"{name} {n}" for name, n in pool.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
