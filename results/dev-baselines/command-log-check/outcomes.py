"""The outcomes that this directory's plan counts, from a run directory of grep at D:

    python <this file> --run-dir <run> --out <outcomes.jsonl>

One row per request, in the items' order: the answer, the gold, whether the scorer counts it right,
whether an output showed the answer's status and the gold one, and closed book's answer of
2026-12-24 to the same item, arm and run. A request's commands are those of the invocation of its
last answer line. It holds no output and no command."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from asofbench import scoring

ROOT = Path(__file__).resolve().parents[3]
SPLIT = ROOT / "data" / "dev-v0.1"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def outcomes(run_dir: Path) -> list[dict]:
    items = json.loads((Path(__file__).parent / "items.json").read_text(encoding="utf-8"))
    questions = {q["id"]: q for q in rows(SPLIT / "questions.jsonl")}
    gold = {g["id"]: g for g in rows(SPLIT / "gold.jsonl")}
    closed: dict = {}
    for r in rows(ROOT / "results/dev-baselines/models/answers/closed-book.jsonl"):
        closed.setdefault((r["id"], r["arm"]), {})[r["run"]] = r["answer"]
    responses, ends, commands = {}, {}, {}
    for path in run_dir.glob("output/*/responses.jsonl"):
        responses |= {r["key"]: r for r in rows(path)}
    for path in run_dir.glob("output/*/commands.jsonl"):
        for line in rows(path):
            if line["kind"] == "answer":
                ends[line["key"]] = line
            else:
                commands.setdefault((line["key"], line["invocation"]), []).append(line)
    found = []
    for k in rows(run_dir / "keys.jsonl"):
        key, item = k["key"], k["id"]
        base = {"id": item, "arm": k["arm"], "run": k["run"],
                "group": "past-wrong" if item in items["past_wrong"] else "past-right"}
        if key not in responses:
            found.append({**base, "answered": False})
            continue
        r, end = responses[key], ends[key]
        ran = commands.get((key, end["invocation"]), [])
        status, before = gold[item]["gold"], closed[item, k["arm"]]
        found.append({
            **base, "answered": True, "answer": r["answer"], "error": r["error"], "gold": status,
            "correct": bool(scoring.score_answer(questions[item], gold[item],
                                                 r["answer"])["correct"]),
            "answer_shown": None if end["answer_in_output"] is None
            else bool(end["answer_in_output"]),
            "answer_shown_any_case": None if end["answer_in_output_any_case"] is None
            else bool(end["answer_in_output_any_case"]),
            "gold_shown": any(status in (c["choices_in_output"] or []) for c in ran),
            "gold_shown_any_case": any(status in (c["choices_in_output_any_case"] or [])
                                       for c in ran),
            "commands": end["ran"], "lost": end["lost"],
            "cut": sum(bool(c["truncated"]) for c in ran),
            "timed_out": sum(bool(c["timed_out"]) for c in ran),
            "not_run": sum(c["outcome"] != "ran" for c in ran),
            "withheld": sum(c["command_withheld"] for c in ran),
            "log_matches_response": end["ran"] == r["tool_calls"] and len(ran) == end["calls"],
            "closed_book": before[k["run"]],
            "closed_book_most": Counter(before.values()).most_common(1)[0][0]})
    return found


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    found = outcomes(args.run_dir)
    args.out.write_text("".join(json.dumps(row) + "\n" for row in found), encoding="utf-8")
    for arm in ("H-", "H+"):
        for group in ("past-wrong", "past-right"):
            mine = [r for r in found if (r["arm"], r["group"]) == (arm, group) and r["answered"]]
            print(f"{arm} {group}: {len(mine)} answered")
            for right in (True, False):
                part = [r for r in mine if r["correct"] is right]
                print(f"  {'right' if right else 'wrong'} {len(part)}:", ", ".join(
                    f"{name} {sum(bool(r[name]) for r in part)}" for name in (
                        "answer_shown", "answer_shown_any_case", "gold_shown",
                        "gold_shown_any_case")) + ", same as closed book's run "
                    f"{sum(r['answer'] == r['closed_book'] for r in part)}, as its most frequent "
                    f"{sum(r['answer'] == r['closed_book_most'] for r in part)}")
            print("  " + ", ".join(f"{name} {sum(r[name] for r in mine)}" for name in (
                "commands", "lost", "cut", "timed_out", "not_run", "withheld")),
                f"; log and response disagree {sum(not r['log_matches_response'] for r in mine)}")


if __name__ == "__main__":
    main()
