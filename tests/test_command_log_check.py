"""The spend stop and the items of results/dev-baselines/command-log-check, fixed before its run."""

from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "results" / "dev-baselines" / "command-log-check"
spec = importlib.util.spec_from_file_location("run_capped", CHECK / "run_capped.py")
capped = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capped)


def call(plain=0, write=0, read=0, out=0, error=None) -> str:
    return json.dumps({"input_tokens": plain, "cache_creation_input_tokens": write,
                       "cache_read_input_tokens": read, "output_tokens": out, "error": error})


def usage(run: Path, *lines: str, end: str = "\n") -> None:
    (run / "output" / "h-minus-2001-01-01").mkdir(parents=True, exist_ok=True)
    (run / "output" / "h-minus-2001-01-01" / "usage.jsonl").write_text("\n".join(lines) + end)


def test_the_stop_counts_more_than_the_list_price(tmp_path):
    usage(tmp_path, call(1_000, 10_000, 80_000, 1_000), call(error="BadRequestError"))
    assert capped.spent(tmp_path, high=False) == pytest.approx(
        (100 + 1_250 + 800 + 500) / 1e6)
    assert capped.spent(tmp_path, high=True) == pytest.approx(
        (100 + 1_250 + 8_000 + 500) / 1e6 + capped.ERROR_USD)
    usage(tmp_path, call(write=100_001))
    assert capped.spent(tmp_path, high=False) == pytest.approx(100_001 * 0.625 / 1e6)
    usage(tmp_path, call(out=1_000_000), call(out=1_000_000), end="")  # the last unfinished
    assert capped.spent(tmp_path, high=True) == pytest.approx(0.5)


def test_a_run_is_stopped_at_the_stop_and_not_started_again(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "made-up")
    usage(tmp_path, call())
    spend = (f"import os,sys,time; assert 'ANTHROPIC_API_KEY' not in os.environ; "
             f"open({str(tmp_path / 'output/h-minus-2001-01-01/usage.jsonl')!r}, 'a').write("
             f"{call(out=1_700_000)!r} + chr(10)); time.sleep(60)")
    begun = time.monotonic()
    assert capped.supervise([sys.executable, "-c", spend], tmp_path, poll_s=0.05) < 0
    assert time.monotonic() - begun < 30
    assert capped.supervise([sys.executable, "-c", "raise SystemExit(0)"], tmp_path) == 2
    usage(tmp_path, call())
    assert capped.supervise([sys.executable, "-c", "raise SystemExit(0)"], tmp_path) == 0


def test_the_items_are_the_ones_the_plan_s_rule_picks():
    def rows(path: Path) -> list[dict]:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    split = ROOT / "data" / "dev-v0.1"
    order = [i for i in json.loads((split / "first-50.json").read_text())["ids"] if "-PEP-" in i]
    gold = {g["id"]: g["gold"] for g in rows(split / "gold.jsonl")}
    right = dict.fromkeys(((i, arm) for i in order for arm in ("H-", "H+")), 0)
    for row in rows(ROOT / "results/dev-baselines/models/answers/grep-at-d.jsonl"):
        if row["id"] in order:
            right[row["id"], row["arm"]] += row["answer"] == gold[row["id"]]
    picked = json.loads((CHECK / "items.json").read_text())
    assert picked["past_wrong"] == [i for i in order if right[i, "H-"] < 3]
    assert picked["past_right"] == [i for i in order
                                    if right[i, "H-"] == right[i, "H+"] == 3][:10]
    assert picked["ids"] == picked["past_wrong"] + picked["past_right"]
    assert len(set(picked["ids"])) == 20
    page = (CHECK / "README.md").read_text(encoding="utf-8")
    assert all(f"`{i}`" in page for i in picked["ids"])


def test_the_results_are_the_ones_in_the_outcomes_and_the_readings():
    """The table recounted from outcomes.jsonl, each row's gold and score from the split, and the
    readings by hand: whom they cover, by the plan's rule, and their counts."""
    def rows(name: str) -> list[dict]:
        return [json.loads(line) for line in (CHECK / name).read_text("utf-8").splitlines()]

    items = json.loads((CHECK / "items.json").read_text())
    outcomes, page = rows("outcomes.jsonl"), (CHECK / "README.md").read_text(encoding="utf-8")
    gold = {g["id"]: g["gold"] for g in map(json.loads, (
        ROOT / "data/dev-v0.1/gold.jsonl").read_text(encoding="utf-8").splitlines())}
    assert {(r["id"], r["arm"], r["run"]) for r in outcomes} == {
        (i, arm, run) for i in items["ids"] for arm in ("H-", "H+") for run in (1, 2, 3)}
    assert all(r["gold"] == gold[r["id"]] and r["correct"] == (r["answer"] == r["gold"])
               and r["error"] is None and r["log_matches_response"] for r in outcomes)
    for arm in ("H-", "H+"):
        for group in ("past-wrong", "past-right"):
            for right in (True, False):
                part = [r for r in outcomes if (r["arm"], r["group"], r["correct"])
                        == (arm, group, right)]
                cells = [len(part), *(sum(r[name] for r in part) for name in (
                    "answer_shown", "answer_shown_any_case", "gold_shown",
                    "gold_shown_any_case")),
                    sum(r["answer"] == r["closed_book_most"] for r in part)]
                assert (f"| {arm} | {group} | {'right' if right else 'wrong'} | "
                        + " | ".join(map(str, cells)) + " |") in page
    assert sum(r["commands"] for r in outcomes) == 510 and sum(r["cut"] for r in outcomes) == 6
    assert not any(r["lost"] or r["timed_out"] or r["not_run"] for r in outcomes)

    first = items["past_wrong"][:5] + items["past_right"][:5]
    read = {(r["id"], r["arm"], r["run"]): r for r in rows("readings.jsonl")}
    assert set(read) == {(r["id"], r["arm"], r["run"]) for r in outcomes if not r["correct"]
                         or r["run"] == 1 and (r["arm"] == "H-" or r["id"] in first)}
    count: dict = {}
    for r in read.values():
        kind = (r["arm"], r["correct"], r["reading"])
        count[kind] = count.get(kind, 0) + 1
    other = "another proposal or other text"
    assert count == {("H-", False, "not shown"): 8, ("H-", False, other): 13,
                     ("H-", True, "yes"): 1, ("H-", True, other): 5, ("H-", True, "not shown"): 8,
                     ("H+", True, "yes"): 10}
