"""Runs grep at D's run_dates.py under a hard stop on spend, which the runner does not have:

    python results/dev-baselines/command-log-check/run_capped.py --run-dir <run> \\
        <run_dates.py's other flags>

Twice a second it prices every line of the run's usage logs, those of an earlier invocation too, and
at STOP_AT_USD it sends run_dates.py a SIGTERM, which takes the date under way down. It refuses to
start at or past that. The count is meant to be too high: a cache read is priced as plain input
(it costs a tenth of that) and a call that raised, whose tokens the log does not have, at
ERROR_USD. STOP_AT_USD is below CAP_USD by more than the calls under way can cost: at most three
requests share a date, and a call's 32,000 output tokens cost $0.016. ``--price`` prints both counts
of a run and starts nothing. The model API's variables are taken out of the environment, so the key
is only ever the file that ASOFBENCH_ANTHROPIC_KEY_FILE names. Standard library only."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CAP_USD, STOP_AT_USD, ERROR_USD = 1.00, 0.80, 0.02
# claude-haiku-5-5's list prices on 2026-12-29, dollars per million tokens: plain input, 5-minute
# cache write, cache read and output, for a prompt up to LONG tokens and for a longer one.
LONG = 100_000
PRICES = {False: (0.10, 0.125, 0.01, 0.50), True: (0.50, 0.625, 0.05, 2.50)}


def cost(line: dict, *, high: bool) -> float:
    """The price of one call: the list price, or with ``high`` the count that the stop reads."""
    if line["error"]:
        return ERROR_USD if high else 0.0
    counts = [line[name] for name in ("input_tokens", "cache_creation_input_tokens",
                                      "cache_read_input_tokens", "output_tokens")]
    plain, write, read, out = PRICES[sum(counts[:3]) > LONG]
    rates = (plain, write, plain if high else read, out)
    return sum(n * rate for n, rate in zip(counts, rates, strict=True)) / 1e6


def spent(run_dir: Path, *, high: bool) -> float:
    """What the run's usage logs come to; a last line still being written is left for later."""
    return sum(cost(json.loads(raw), high=high)
               for path in run_dir.glob("output/*/usage.jsonl")
               for raw in path.read_bytes().splitlines(keepends=True) if raw.endswith(b"\n"))


def supervise(command: list[str], run_dir: Path, poll_s: float = 0.5) -> int:
    """Runs ``command`` and stops it at STOP_AT_USD; its exit status. However this ends, the
    command does not outlive it."""
    if spent(run_dir, high=True) >= STOP_AT_USD:
        print(f"run_capped.py: the run is already at the ${STOP_AT_USD:.2f} stop", file=sys.stderr)
        return 2
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}
    child, stopped = subprocess.Popen(command, env=env), False
    try:
        while child.poll() is None:
            if not stopped and spent(run_dir, high=True) >= STOP_AT_USD:
                stopped = True
                print(f"run_capped.py: at the ${STOP_AT_USD:.2f} stop; stopping", file=sys.stderr)
                child.terminate()
            time.sleep(poll_s)
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait()
    print(f"run_capped.py: ${spent(run_dir, high=False):.4f} at list prices, "
          f"${spent(run_dir, high=True):.4f} as the stop counts")
    return child.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--price", action="store_true")
    args, rest = parser.parse_known_args(argv)
    if args.price:
        print(f"list ${spent(args.run_dir, high=False):.4f}, "
              f"counted ${spent(args.run_dir, high=True):.4f}")
        return 0
    return supervise([sys.executable, str(ROOT / "systems" / "grep-at-d" / "run_dates.py"),
                      "--run-dir", str(args.run_dir), *rest], args.run_dir)


if __name__ == "__main__":
    sys.exit(main())
