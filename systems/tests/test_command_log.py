"""Grep at D's command log (grep-at-d/command_log.py), without the model or the SDK: what a line
holds for a command that ran, one cut or killed, one that was not run and one that never came back;
which of the question's statuses an output showed and which commands showed the answer; the two
files and what is kept out of the one that may be published; and its own failures, which are
counted and never raised. What the log leaves unchanged, that the requests, the commands and the
answers are the same with it and without it, is checked through the pinned SDK in
test_grep_agent.py. The proposals, commits and paths here are made up."""

from __future__ import annotations

import json
import subprocess
from hashlib import sha256
from pathlib import Path

import grep_modules
import pytest
from asofbench_systems import llm, usage

command_log = grep_modules.command_log()
agent = grep_modules.agent()

ROOT = Path(__file__).resolve().parents[2]
# Inside grep at D's image the tests are given systems/ alone, and no git.
needs_checkout = pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs the checkout")
KEY = "sk-ant-api00-made-up-for-tests-" + "0123456789" * 4
QUESTION = ("What was the status of PEP 1 (\"Proposal 1\") as of the end of 2001-06-30 (UTC)? "
            "Answer with exactly one value from: Draft, Final, Last Call, April Fool!.")
REQUEST = "0c5a8f0e-8a53-4d0e-9d6b-1f1f2a3b4c5d"
COMMIT = "a1b2" * 10
# A sentence that stands for a proposal's text.
PROSE = "This made-up proposal describes how a toy should be painted blue on alternate days."


def result(stdout="", stderr="", exit_code=0, truncated=False, timed_out=False) -> dict:
    return {"exit_code": exit_code, "stdout": stdout, "stderr": stderr, "truncated": truncated,
            "timed_out": timed_out}


@pytest.fixture
def log(tmp_path):
    key_file = tmp_path / "key"
    key_file.write_text(KEY + "\n", encoding="ascii")
    (tmp_path / "output").mkdir()
    found = command_log.CommandLog(str(key_file))
    found.open(tmp_path / "output")
    return found


def lines(log, name=command_log.COMMANDS) -> list[dict]:
    return [json.loads(line) for line in
            (log.directory / name).read_text(encoding="ascii").splitlines()]


def ran(record, command: str, printed: dict, turn: int = 1) -> None:
    record.ran(turn, command, printed, agent.render(printed))


def test_a_command_s_line_says_what_it_ran_and_what_its_output_showed(log):
    printed = result(f"commit {COMMIT}\nFile: peps/pep-0001\n\n    Mark PEP 1 as Final\n",
                     "grep: EIPs/eip-20: draft\n", exit_code=2)
    with usage.attributed(REQUEST, 3, 1):
        record = log.answer(QUESTION)
        ran(record, "grep -B3 'PEP 1' git-log.txt peps/pep-0001 pep-0001", printed, turn=2)
    (line,) = lines(log)
    assert list(line) == list(command_log.COMMAND_FIELDS)
    assert line.pop("ts").endswith("Z")
    assert line == {
        "kind": "command", "key": REQUEST, "invocation": 3, "turn": 2, "n": 1, "outcome": "ran",
        "error": None, "command": "grep -B3 'PEP 1' git-log.txt peps/pep-0001 pep-0001",
        "command_withheld": False, "exit_code": 2, "timed_out": False, "truncated": False,
        "stdout_chars": len(printed["stdout"]), "stderr_chars": len(printed["stderr"]),
        "omitted_chars": 0,
        "output_sha256": sha256(agent.render(printed).encode()).hexdigest(),
        "files_in_command": ["git-log.txt", "peps/pep-0001", "pep-0001"],
        "files_in_output": ["peps/pep-0001", "EIPs/eip-20"], "commits_in_output": [COMMIT],
        "choices_in_output": ["Final"], "choices_in_output_any_case": ["Draft", "Final"]}
    (kept,) = lines(log, command_log.OUTPUTS)
    assert kept == {"key": REQUEST, "invocation": 3, "n": 1, "command": line["command"],
                    "stdout": printed["stdout"], "stderr": printed["stderr"]}


def test_a_status_is_shown_only_as_a_whole_word():
    choices = command_log.choices_of(QUESTION)
    assert choices == ("Draft", "Final", "Last Call", "April Fool!")
    assert command_log.held(choices, "Finalize the Drafts; Last  Call") == []
    assert command_log.held(choices, "Status: Last Call\nApril Fool!\n") == ["Last Call",
                                                                          "April Fool!"]
    assert command_log.choices_of("How many? Answer with one integer.") is None
    assert command_log.held(None, "Final") is None


@needs_checkout
def test_the_choices_are_read_from_the_registered_status_template():
    questions = (ROOT / "src" / "asofbench" / "questions.py").read_text(encoding="utf-8")
    assert '"Answer with exactly one value from: {choices}."' in questions
    asked = [json.loads(line)["question"] for line in
             (ROOT / "data" / "dev-v0.1" / "questions.jsonl").read_text("utf-8").splitlines()]
    offered = {command_log.choices_of(question) for question in asked}
    assert None not in offered
    assert all("Final" in choices and "Draft" in choices for choices in offered)
    assert all(choice == choice.strip() for choices in offered for choice in choices)


def test_an_answer_s_line_names_the_commands_that_showed_it_or_none(log):
    with usage.attributed(REQUEST, 1, 1):
        record = log.answer(QUESTION)
        ran(record, "ls", result("peps\n"))
        ran(record, "grep -i final git-log.txt", result("mark it final\n"))
        ran(record, "grep Final git-log.txt", result("mark it Final\n"))
        record.ended(" final ", None)
        # An answer that no output showed, one from no command at all, one that is no choice.
        shown_nothing = log.answer(QUESTION)
        ran(shown_nothing, "ls", result("peps\n"))
        shown_nothing.ended("Draft", None)
        log.answer(QUESTION).ended("Draft", None)
        log.answer(QUESTION).ended("Pending", None)
        log.answer(QUESTION).ended(None, "command_cap")
        log.answer("How many? Answer with one integer.").ended(3, None)
    found = [line for line in lines(log) if line["kind"] == "answer"]
    assert all(list(line) == list(command_log.ANSWER_FIELDS) for line in found)
    assert [(line["calls"], line["ran"], line["lost"], line["error"], line["answer_in_output"],
             line["answer_in_output_any_case"]) for line in found] == [
        (3, 3, 0, None, [3], [2, 3]), (1, 1, 0, None, [], []), (0, 0, 0, None, [], []),
        (0, 0, 0, None, None, None), (0, 0, 0, "command_cap", None, None),
        (0, 0, 0, None, None, None)]


def test_a_cut_output_a_killed_command_and_calls_without_a_result(log):
    record = log.answer(QUESTION)
    cut = "x" * 20_000 + "\n[cut: 1234 characters omitted]\n"
    ran(record, "cat git-log.txt", result(cut, cut, truncated=True))
    ran(record, "yes", result("y\n", exit_code=-9, timed_out=True))
    # An output that only quotes the cut's line was not cut.
    ran(record, "cat x", result("[cut: 7 characters omitted]\n"))
    record.without_result(2, "not_run", None)
    record.without_result(2, "past_cap", "ls")
    record.without_result(3, "stopped", "ls", agent.SandboxUnavailable("at /Users/someone"))
    record.ended(None, None)
    found = lines(log)
    assert [(x["truncated"], x["omitted_chars"], x["timed_out"], x["exit_code"])
            for x in found[:3]] == [(True, 2468, False, 0), (False, 0, True, -9),
                                    (False, 0, False, 0)]
    assert found[0]["stdout_chars"] == len(cut)
    assert [(x["n"], x["turn"], x["outcome"], x["command"], x["error"], x["exit_code"],
             x["choices_in_output"]) for x in found[3:6]] == [
        (4, 2, "not_run", None, None, None, None), (5, 2, "past_cap", "ls", None, None, None),
        (6, 3, "stopped", "ls", "SandboxUnavailable", None, None)]
    assert (found[6]["calls"], found[6]["ran"]) == (6, 3)


def test_the_file_without_outputs_holds_no_text_that_an_output_showed(log):
    record = log.answer(QUESTION)
    ran(record, "cat peps/pep-0001", result(PROSE + "\n"))
    # A search for a few words is the model's own; a command that repeats a sentence is not.
    ran(record, "grep -rl 'toy should be painted' peps", result("peps/pep-0001\n"))
    ran(record, f"python3 -c \"print('''{PROSE.upper()}''')\"", result(PROSE + "\n"))
    record.without_result(2, "past_cap", f"echo {PROSE}")
    long = "echo " + "z" * command_log.MAX_COMMAND_CHARS
    ran(record, long, result("z\n"))
    # Names that an ls printed can be listed again.
    names = " ".join(f"peps/pep-{n:04d}" for n in range(1, 12))
    ran(record, "ls peps", result(names.replace(" ", "\n") + "\n"))
    ran(record, f"wc -l {names}", result("0\n"))
    found = lines(log)
    assert [line["command_withheld"] for line in found] == [False, False, True, True, True, False,
                                                          False]
    assert [line["command"] is None for line in found] == [line["command_withheld"]
                                                           for line in found]
    published = (log.directory / command_log.COMMANDS).read_text().lower()
    assert "painted blue" not in published and "alternate days" not in published
    # The local file has each command in full.
    assert [line["command"] for line in lines(log, command_log.OUTPUTS)][4] == long


@needs_checkout
def test_the_repository_ignores_the_file_with_the_outputs_and_takes_the_other():
    def ignored(name: str) -> bool:
        return subprocess.run(["git", "check-ignore", "-q", "--no-index", f"results/any/{name}"],
                              cwd=ROOT, check=False).returncode == 0

    assert ignored(command_log.OUTPUTS) and not ignored(command_log.COMMANDS)


def test_neither_file_holds_a_key_or_a_home_path(log):
    other = "sk-ant-api03-another-made-up_key"
    record = log.answer(QUESTION)
    ran(record, f"echo {KEY} {other} /Users/someone/x '/home/someone'",
        result(f"{KEY}\n/Users/someone/trees/tree-x /repo\n", f"{other} /home/someone/y\n"))
    record.without_result(1, "stopped", f"cat /Users/someone/{KEY}", OSError("/Users/someone"))
    record.ended("Draft", None)
    for name in (command_log.COMMANDS, command_log.OUTPUTS):
        text = (log.directory / name).read_text()
        assert KEY not in text and other not in text and "someone" not in text, name
        assert llm.REDACTED in text and "/Users/<user>/x '/home/<user>'" in text, name


def test_a_line_that_cannot_be_written_is_counted_reported_once_and_never_raised(
        log, monkeypatch, capsys):
    record = log.answer(QUESTION)
    append = command_log.append

    def full(path, line):
        raise OSError(28, "No space left on device", "/Users/someone/output")

    monkeypatch.setattr(command_log, "append", full)
    ran(record, "grep Final git-log.txt", result("Final\n"))
    record.without_result(1, "not_run", None)
    monkeypatch.setattr(command_log, "append", append)
    # Something that is no result at all: the analysis fails, and that is no error either.
    record.ran(2, "ls", {}, "")
    record.ended("Final", None)
    (line,) = lines(log)
    # What the lost command showed still counts.
    assert (line["calls"], line["lost"], line["answer_in_output"]) == (3, 3, [1])
    said = capsys.readouterr().err
    assert said.count("the command log lost a line (OSError)") == 1 and "someone" not in said
    # A log that was never opened loses its lines in the same way.
    unopened = command_log.CommandLog().answer(QUESTION)
    ran(unopened, "ls", result())
    assert unopened.lost == 1


def test_a_write_that_fails_part_way_leaves_no_part_of_its_line(tmp_path, monkeypatch):
    path = tmp_path / "log.jsonl"
    command_log.append(path, {"n": 1})
    opened = open

    class Short:
        """A file on a disk with room for five more bytes."""

        def __init__(self, *args, **kwargs):
            self.handle = opened(*args, **kwargs)

        def __enter__(self):
            return self

        def __exit__(self, *raised):
            self.handle.close()

        def __getattr__(self, name):
            return getattr(self.handle, name)

        def write(self, data):
            return self.handle.write(data[:5])

    monkeypatch.setattr(command_log, "open", Short, raising=False)
    with pytest.raises(OSError, match="short write"):
        command_log.append(path, {"n": 2})
    monkeypatch.undo()
    command_log.append(path, {"n": 3})
    assert path.read_text() == '{"n": 1}\n{"n": 3}\n'


def test_a_reopened_log_drops_an_unfinished_line_and_goes_on(log):
    record = log.answer(QUESTION)
    ran(record, "ls", result("peps\n"))
    for name in (command_log.COMMANDS, command_log.OUTPUTS):
        with open(log.directory / name, "a", encoding="ascii") as handle:
            handle.write('{"kind": "comm')
    again = command_log.CommandLog()
    again.open(log.directory)
    ran(again.answer(QUESTION), "ls peps", result("pep-0001\n"))
    for name in (command_log.COMMANDS, command_log.OUTPUTS):
        assert [line["command"] for line in lines(log, name)] == ["ls", "ls peps"]


def test_a_log_that_cannot_be_opened_stops_the_run_before_any_answer(tmp_path):
    with pytest.raises(OSError):
        command_log.CommandLog().open(tmp_path / "missing")


def test_the_command_opens_the_log_before_the_network_check(tmp_path, monkeypatch):
    given, checked = {}, []

    def runner(argv, **settings):
        given.update(settings)
        return 0

    monkeypatch.setattr(agent.answer_requests, "main", runner)
    monkeypatch.setattr(agent, "netcheck_preflight",
                        lambda out_dir: checked.append(sorted(p.name for p in out_dir.iterdir()))
                        or 7)
    assert agent.main([]) == 0
    log = given["ask"].keywords["log"]
    assert isinstance(log, command_log.CommandLog) and log.directory is None
    assert given["preflight"](tmp_path) == 7
    assert checked == [sorted([command_log.COMMANDS, command_log.OUTPUTS])]
    assert log.directory == tmp_path


def test_an_answer_without_a_log_records_nothing():
    record = command_log.AnswerRecord(None, QUESTION)
    ran(record, "ls", result())
    record.without_result(1, "not_run", None)
    record.ended("Final", None)
    assert (record.n, record.lost) == (0, 0)
