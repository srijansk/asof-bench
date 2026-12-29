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
