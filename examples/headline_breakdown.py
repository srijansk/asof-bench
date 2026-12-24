"""What the headline items need: a count over the answer key, with no system run.

The headline is read on the H- F1-change items (README, "What it measures"). This script sorts
them by what would answer each one: the default answer, Draft; a commit message that H- keeps and
that names the item's gold status at or before the end of its date (the scorer's own rule,
``asofbench.scoring._cue_items``, read from the ``<stream>.message_cues.json`` file that
``asofbench stream --arm H-`` writes beside the stream); or neither. It prints the counts for
every headline item and for the first reading, which leaves out the items that a header-only
episode recorded after the date marks (docs/limitations.md).

    uv run python examples/headline_breakdown.py --data data/v0.1 \
        --message-cues streams/h-minus.jsonl.message_cues.json [--stream streams/h-minus.jsonl] \
        [--items data/v0.1/pilot.json]

The counts are read off the answer key; they are not a score, and no system is run. The first
two columns bound what a reader can score whose answers are only Draft or a status that a kept
message names by the date. A fixed rule scores less, and the script counts why: the Draft items
for which a message names another status by the date, and the named items for which messages
name more than one status other than Draft.

The last column is an upper count of the items that need a proposal's text. The message rule
(section 7) counts a message only when it mentions the proposal by number, and a commit that
changes one proposal often does not. With ``--stream``, the script also counts the items of the
last column for which a message on one of the proposal's own episodes, recorded by the end of
the date, holds the gold status as a whole word in any letter case: the message rule's test of
the status, without its test of the mention.
"""

from __future__ import annotations

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

CORPORA = (("pep", "PEPs"), ("eth", "Ethereum"))
DEFAULT = "Draft"
COLUMNS = ("default", "named", "neither")
EXTRA = ("named_default", "default_other", "named_several", "neither_own_word")


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def named(question: dict, gold: str, cues: dict) -> bool:
    """Whether a kept message names the proposal with its gold status by the end of the date."""
    until = f"{question['as_of']}T23:59:59Z"
    return any(when <= until and status == gold
               for when, status in cues.get(question["proposal"], []))


def others_named(question: dict, cues: dict) -> set[str]:
    """The statuses other than Draft that kept messages name for the proposal by the date."""
    until = f"{question['as_of']}T23:59:59Z"
    return {status for when, status in cues.get(question["proposal"], [])
            if when <= until and status != DEFAULT}


def own_messages(stream: Path, proposals: set[str]) -> dict[str, list[tuple[str, str]]]:
    """``(recorded_at, message)`` of every episode of each of ``proposals`` in the stream."""
    found: dict[str, list[tuple[str, str]]] = {pid: [] for pid in proposals}
    with open(stream, encoding="utf-8") as lines:
        for line in lines:
            episode = json.loads(line)
            if episode["proposal"] in found:
                found[episode["proposal"]].append((episode["recorded_at"], episode["message"]))
    return found


def own_word(question: dict, gold: str, messages: dict[str, list[tuple[str, str]]]) -> bool:
    """Whether a message on one of the proposal's own episodes, recorded by the end of the date,
    holds the gold status as the message rule reads a status (``stream._status_pattern``)."""
    from asofbench.stream import _matched_status, _status_pattern

    pattern = _status_pattern(question["corpus"])
    until = f"{question['as_of']}T23:59:59Z"
    return any(when <= until and any(_matched_status(question["corpus"], m) == gold
                                     for m in pattern.finditer(message))
               for when, message in messages.get(question["proposal"], []))


def headline(questions: list[dict], items: set[str] | None = None) -> list[dict]:
    """The H- F1-change items of ``questions``, those in ``items`` alone when it is given."""
    return [q for q in questions
            if q["family"] == "F1" and q["stratum"] == "change" and "H-" in q["arms"]
            and (items is None or q["id"] in items)]


def breakdown(questions: list[dict], gold: dict[str, dict], cues: dict,
              messages: dict[str, list[tuple[str, str]]] | None = None,
              items: set[str] | None = None) -> dict:
    """``{"all" | "first_reading": {corpus: {"items", "default", "named", "neither", and the
    counts of ``EXTRA``}}}`` over the H- F1-change items of ``questions`` (``headline``).

    ``default`` counts the items whose gold is Draft; ``named`` those whose gold is another
    status that a kept message names by the date; ``neither`` the rest. Beside them:
    ``named_default``, the Draft items that a message names too; ``default_other``, the Draft
    items for which a message names another status by the date; ``named_several``, the named
    items for which messages name more than one status other than Draft by the date; and, when
    ``messages`` is given (``own_messages``), ``neither_own_word``, the items of ``neither`` for
    which a message on one of the proposal's own episodes holds the gold status (``own_word``).
    """
    found: dict = {reading: {corpus: dict.fromkeys(("items", *COLUMNS, *EXTRA), 0)
                             for corpus, _ in CORPORA} for reading in ("all", "first_reading")}
    for q in headline(questions, items):
        record = gold[q["id"]]
        is_named = named(q, record["gold"], cues)
        others = others_named(q, cues)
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
            cell["default_other"] += column == "default" and bool(others)
            cell["named_several"] += column == "named" and len(others) > 1
            cell["neither_own_word"] += (column == "neither" and messages is not None
                                         and own_word(q, record["gold"], messages))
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


def notes(cells: dict, with_stream: bool) -> str:
    """The counts beside one reading's table, a line each, PEP and Ethereum in brackets."""
    def line(key: str, text: str) -> str:
        pep, eth = cells["pep"][key], cells["eth"][key]
        return f"- {pep + eth} ({pep} PEP, {eth} Ethereum): {text}"

    lines = [line("named_default", f"{DEFAULT} items that a kept message names too"),
             line("default_other", f"{DEFAULT} items for which a kept message names another "
                                   "status by the date"),
             line("named_several", f"named items for which kept messages name more than one "
                                   f"status other than {DEFAULT} by the date")]
    if with_stream:
        lines.append(line("neither_own_word", "items of the last column for which a message on "
                                              "one of the proposal's own episodes holds the "
                                              "status word by the date"))
    return "\n".join(lines)


def item_ids(path: Path) -> set[str]:
    """The ids of an items file: a list of ids, or an object with ``ids`` (pilot.json)."""
    content = json.loads(path.read_text(encoding="utf-8"))
    return set(content["ids"] if isinstance(content, dict) else content)


def unregistered(data: Path, arm_file: Path, sidecar: str | None) -> str | None:
    """Why ``arm_file`` is not the H- file that the build's manifest registers: the stream itself,
    or the file beside it named ``sidecar``. None when it is that file, or when the build has no
    manifest or registers no such file, as a toy build may not."""
    manifest_path = data / "MANIFEST.json"
    if not manifest_path.is_file():
        return None
    entry = (json.loads(manifest_path.read_text(encoding="utf-8")).get("streams") or {}).get("H-")
    if entry is not None and sidecar is not None:
        entry = (entry.get("sidecars") or {}).get(sidecar)
    if entry is None:
        return None
    digest = sha256()
    with open(arm_file, "rb") as raw:
        for block in iter(lambda: raw.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != entry["sha256"]:
        return (f"{arm_file} is not the file that {manifest_path} registers for H- "
                "(its SHA-256 differs)")
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--data", type=Path, required=True, help="the build, such as data/v0.1")
    parser.add_argument("--message-cues", type=Path, required=True, dest="message_cues",
                        help="the <stream>.message_cues.json written beside the H- stream")
    parser.add_argument("--stream", type=Path,
                        help="the H- stream, to count the own-episode messages too")
    parser.add_argument("--items", type=Path,
                        help="count these items alone: a list of ids, or pilot.json")
    parser.add_argument("--json", action="store_true", help="print the counts as JSON")
    args = parser.parse_args(argv)
    needed = [args.data / "questions.jsonl", args.data / "gold.jsonl", args.message_cues,
              *(path for path in (args.stream, args.items) if path is not None)]
    for path in needed:
        if not path.is_file():
            print(f"{path} not found", file=sys.stderr)
            return 2
    refused = unregistered(args.data, args.message_cues, "message_cues.json")
    if refused is None and args.stream is not None:
        refused = unregistered(args.data, args.stream, None)
    if refused is not None:
        print(refused, file=sys.stderr)
        return 2
    questions = read_jsonl(args.data / "questions.jsonl")
    gold = {record["id"]: record for record in read_jsonl(args.data / "gold.jsonl")}
    cues = json.loads(args.message_cues.read_text(encoding="utf-8"))
    items = None if args.items is None else item_ids(args.items)
    messages = None
    if args.stream is not None:
        messages = own_messages(args.stream, {q["proposal"] for q in headline(questions, items)})
    found = breakdown(questions, gold, cues, messages, items)
    if args.json:
        print(json.dumps(found, indent=2, sort_keys=True))
        return 0
    for reading, heading in (("all", "Headline items"), ("first_reading", "First reading")):
        print(table(found[reading], heading))
        print()
        print(notes(found[reading], messages is not None))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
