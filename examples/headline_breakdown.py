"""What the headline items need: a count over the answer key, with no system run.

The headline is read on the H- F1-change items (README, "What it measures"). This script sorts
them by what would answer each one: the default answer, Draft; a commit message that H- keeps and
that names the item's gold status at or before the end of its date (the scorer's own rule,
``asofbench.scoring._cue_items``, read from the ``<stream>.message_cues.json`` file that
``asofbench stream --arm H-`` writes beside the stream); or neither. It prints the counts for
every headline item and for the first reading, which leaves out the items that a header-only
episode recorded after the date marks (docs/limitations.md).

    uv run python examples/headline_breakdown.py --data data/v0.1 \
        --message-cues streams/h-minus.jsonl.message_cues.json

The counts are read off the answer key. They bound what a reader could score that answers Draft
unless a kept message names another status; they are not a score, and no system is run.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CORPORA = (("pep", "PEPs"), ("eth", "Ethereum"))
DEFAULT = "Draft"
COLUMNS = ("default", "named", "neither")


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def named(question: dict, gold: str, cues: dict) -> bool:
    """Whether a kept message names the proposal with its gold status by the end of the date."""
    until = f"{question['as_of']}T23:59:59Z"
    return any(when <= until and status == gold
               for when, status in cues.get(question["proposal"], []))


def breakdown(questions: list[dict], gold: dict[str, dict], cues: dict) -> dict:
    """``{"all" | "first_reading": {corpus: {"items", "default", "named", "neither",
    "named_default"}}}`` over the H- F1-change items of ``questions``.

    ``default`` counts the items whose gold is Draft; ``named`` those whose gold is another
    status that a kept message names by the date; ``neither`` the rest; ``named_default`` the
    Draft items that a message names too, which ``default`` already counts.
    """
    found: dict = {reading: {corpus: dict.fromkeys(("items", *COLUMNS, "named_default"), 0)
                             for corpus, _ in CORPORA} for reading in ("all", "first_reading")}
    for q in questions:
        if q["family"] != "F1" or q["stratum"] != "change" or "H-" not in q["arms"]:
            continue
        record = gold[q["id"]]
        is_named = named(q, record["gold"], cues)
        if record["gold"] == DEFAULT:
            column = "default"
        elif is_named:
            column = "named"
        else:
            column = "neither"
        readings = ["all"]
        if not record["meta"]["h_minus_header_only_after_d"]:
            readings.append("first_reading")
        for reading in readings:
            cell = found[reading][q["corpus"]]
            cell["items"] += 1
            cell[column] += 1
            cell["named_default"] += is_named and column == "default"
    return found


def table(cells: dict, heading: str) -> str:
    """One reading's counts as a Markdown table, with a row for both corpora together."""
    total = {key: sum(cells[corpus][key] for corpus, _ in CORPORA) for key in ("items", *COLUMNS)}
    lines = [f"| {heading} | Answer is {DEFAULT} | Not {DEFAULT}, and a kept message names the "
             "answer by the date | Neither |", "|---|---:|---:|---:|"]
    for corpus, name in CORPORA:
        c = cells[corpus]
        lines.append(f"| {name} ({c['items']}) | {c['default']} | {c['named']} | {c['neither']} |")
    lines.append(f"| Both ({total['items']}) | {total['default']} | {total['named']} "
                 f"| {total['neither']} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--data", type=Path, required=True, help="the build, such as data/v0.1")
    parser.add_argument("--message-cues", type=Path, required=True, dest="message_cues",
                        help="the <stream>.message_cues.json written beside the H- stream")
    parser.add_argument("--json", action="store_true", help="print the counts as JSON")
    args = parser.parse_args(argv)
    for path in (args.data / "questions.jsonl", args.data / "gold.jsonl", args.message_cues):
        if not path.is_file():
            print(f"{path} not found", file=sys.stderr)
            return 2
    questions = read_jsonl(args.data / "questions.jsonl")
    gold = {record["id"]: record for record in read_jsonl(args.data / "gold.jsonl")}
    cues = json.loads(args.message_cues.read_text(encoding="utf-8"))
    found = breakdown(questions, gold, cues)
    if args.json:
        print(json.dumps(found, indent=2, sort_keys=True))
        return 0
    print(table(found["all"], "Headline items"))
    print()
    print(table(found["first_reading"], "First reading"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
