"""Two rules that use no model, as answer rows for the development split's H- items.

``always-draft`` answers Draft to every item. ``latest-message`` reads the commit messages that
H- keeps, through the message-cues file that ``asofbench stream --arm H-`` writes beside the
stream: for the item's proposal it takes the latest message recorded by the end of the item's
date that names a status, and answers that status when the message names exactly one; when no
message names one by then, or the latest names several, it answers Draft. Neither reads a
proposal's text, and neither reads gold.

    uv run python examples/rule_baselines.py --data data/dev-v0.1 \
        --message-cues streams/h-minus.jsonl.message_cues.json --out ../asofbench-runs/dev-rules

It writes ``answers.jsonl``, with each rule's one answer repeated as runs 1, 2 and 3, since the
scorer averages three runs, and ``entries.json``, which declares both as outside entries in H-
F1 alone. A rule reads an item's ``proposal`` and ``as_of`` fields and the cues file, not the
question's words or the stream. It refuses a build that holds a registered file of data/v0.1 or
an item with a v0.1 item's id: the registration forbids a configuration to answer a v0.1 item
before the commit that fixes it, and these rules are no entrant.
"""

from __future__ import annotations

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

from asofbench.scoring import REGISTERED_DATA

REGISTERED_QUESTIONS = Path(__file__).resolve().parent.parent / "data" / "v0.1" / "questions.jsonl"
DEFAULT = "Draft"
SYSTEMS = ("always-draft", "latest-message")
RUNS = (1, 2, 3)
ARM = "H-"


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as lines:
        return [json.loads(line) for line in lines if line.strip()]


def latest_message(question: dict, cues: dict[str, list]) -> str:
    """The one status that the latest kept message by the end of the item's date names for its
    proposal; Draft when no message names a status by then, or the latest names several."""
    until = f"{question['as_of']}T23:59:59Z"
    seen = [(when, status) for when, status in cues.get(question["proposal"], [])
            if when <= until]
    if not seen:
        return DEFAULT
    last = max(when for when, _ in seen)
    named = {status for when, status in seen if when == last}
    return named.pop() if len(named) == 1 else DEFAULT


def answers(questions: list[dict], cues: dict[str, list]) -> list[dict]:
    """One row per rule, H- F1 item and run, in the questions' order."""
    rows = []
    for question in questions:
        if question["family"] != "F1" or ARM not in question["arms"]:
            continue
        given = {"always-draft": DEFAULT, "latest-message": latest_message(question, cues)}
        for system in SYSTEMS:
            for run in RUNS:
                rows.append({"id": question["id"], "system": system, "arm": ARM, "run": run,
                             "answer": given[system], "tokens_in": 0, "tokens_out": 0,
                             "wall_s": 0, "tool_calls": 0})
    return rows


def refusal(data: Path, registered: Path = REGISTERED_QUESTIONS) -> str | None:
    """Why ``data`` is not answered: it holds a registered file, or an item with the id of a
    v0.1 item (the ids of ``registered``, data/v0.1's questions), however its bytes differ."""
    for name, digest in REGISTERED_DATA.items():
        path = data / name
        if path.is_file() and sha256(path.read_bytes()).hexdigest() == digest:
            return (f"{path} is a registered file of data/v0.1: no rule answers a v0.1 item "
                    "(section 11); give the development split or a toy build")
    questions = data / "questions.jsonl"
    if not questions.is_file():
        return None
    if not registered.is_file():
        return f"{registered} is not there, so the items cannot be checked against v0.1's"
    shared = {q["id"] for q in read_jsonl(registered)} & {q["id"] for q in read_jsonl(questions)}
    if shared:
        return (f"{questions} holds {len(shared)} of v0.1's items, {min(shared)} among them: no "
                "rule answers a v0.1 item (section 11); give the development split or a toy "
                "build")
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--data", type=Path, required=True,
                        help="a build that is not the registered one, such as data/dev-v0.1")
    parser.add_argument("--message-cues", type=Path, required=True,
                        help="the H- stream's message-cues file")
    parser.add_argument("--out", type=Path, required=True, help="a directory for the rows")
    args = parser.parse_args(argv)
    refused = refusal(args.data)
    if refused is None:
        for path in (args.data / "questions.jsonl", args.message_cues):
            if not path.is_file():
                refused = f"{path} is not a file"
                break
    if refused is not None:
        print(f"rule_baselines: {refused}", file=sys.stderr)
        return 2
    rows = answers(read_jsonl(args.data / "questions.jsonl"),
                   json.loads(args.message_cues.read_text(encoding="utf-8")))
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "answers.jsonl", "w", encoding="utf-8", newline="\n") as lines:
        for row in rows:
            lines.write(json.dumps(row) + "\n")
    entries = {system: {"arms": [ARM], "families": ["F1"]} for system in SYSTEMS}
    (args.out / "entries.json").write_text(json.dumps(entries) + "\n", encoding="utf-8")
    print(f"rule_baselines: {len(rows)} rows for {len(rows) // (len(SYSTEMS) * len(RUNS))} "
          f"items written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
