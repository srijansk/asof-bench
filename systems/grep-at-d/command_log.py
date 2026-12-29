"""Grep at D's command log: what the agent ran for each answer and what the output showed, so that a
status that the agent read in its tree can be told from one that it answered without having been
shown it. It is a record beside the run and no part of the answer: the agent (agent.py) gives it
each command after its result is back, and nothing that it does reaches the model, the sandbox or
the response.

A run writes two files beside its responses, each a JSON line at a time, in one append, as each
command comes back, so that an invocation that stops or crashes keeps what it had logged:

- ``commands.jsonl`` (``COMMANDS``), which holds no output: a ``command`` line for each tool call
  and an ``answer`` line when an answer ends;
- ``command-outputs.local.jsonl`` (``OUTPUTS``), each command in full with its stdout and stderr as
  the agent received them. They are text of the proposals and of their repositories' commits,
  which the benchmark does not redistribute, so this file stays on the machine that ran it:
  .gitignore keeps ``*.local.jsonl`` out of the repository.

**A command line** (``COMMAND_FIELDS``). ``key`` is the request's, as in the responses file, and
``invocation`` the run's, as in the usage log; each date's run has files of its own. ``n`` numbers
an answer's tool calls from 1 and ``turn`` the reply that made the call. ``outcome`` is ``ran``;
``not_run``, a call that is not one command; ``past_cap``, a call past the cap, which is not run;
or ``stopped``, a command that came back with no result, ``error`` then being the exception's class
(the sandbox lost, or the invocation cancelled). For a command that ran: ``exit_code``,
``timed_out`` and ``truncated`` as the sandbox gave them; ``stdout_chars`` and ``stderr_chars``, the
characters that came back, a cut's final line included, and ``omitted_chars``, those cut;
``output_sha256``, of the text that the model was sent, so that running the command again on the
date's tree can be checked against it; ``files_in_command`` and ``files_in_output``, the tree's file
names that each holds; ``commits_in_output``, the commit ids; and ``choices_in_output`` and
``choices_in_output_any_case``, which of the statuses that the question offers the output holds as a
whole word, spelled as the question spells it and in any case. The last two are null for a question
that offers no choices.

**An answer line** (``ANSWER_FIELDS``) says how the answer ended: ``error``, its error code or null;
``calls``, its tool calls, and ``ran``, those run (none for an answer that ran no command);
``lost``, the log's own failures during it; and ``answer_in_output`` and
``answer_in_output_any_case``, the ``n`` of each command whose output holds the answer's status, or
null when the answer is not one of the question's choices. An empty list says that no output
showed the word. A list that is not empty says that the word was shown, not that it was said of the
proposal asked about: the local file settles that.

**A resumed run** answers a request again when it has no response, under a later invocation, so a
request can have the command lines of more than one. Its answer's are those of the invocation of
its last answer line; an invocation that was stopped during an answer leaves command lines and no
answer line.

**What is kept out.** ``commands.jsonl`` holds the command as the model wrote it, unless the command
is longer than MAX_COMMAND_CHARS characters or repeats QUOTED_WORDS words in a row of an output that
the answer had already been shown: ``command`` is then null and ``command_withheld`` true, and the
local file has it. A shorter quotation, or one that the model makes from memory, is not caught, so
the commands are to be read before the file is published. In both files the API key, anything of
the form of one, and the user's part of a home directory's path are replaced (``scrubbed``).

**Its own failures.** A line that cannot be written changes no answer: the failure is counted, the
first is reported on stderr, and what a failed write left of its line is removed. ``open`` is the
exception: it creates both files before anything is answered, and an error there stops the run.

It uses the standard library and the shared package's key file reader.
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

from asofbench_systems import llm, usage
from asofbench_systems.run import drop_unfinished_line

COMMANDS = "commands.jsonl"
OUTPUTS = "command-outputs.local.jsonl"
COMMAND_FIELDS = (
    "kind", "ts", "key", "invocation", "turn", "n", "outcome", "error", "command",
    "command_withheld", "exit_code", "timed_out", "truncated", "stdout_chars", "stderr_chars",
    "omitted_chars", "output_sha256", "files_in_command", "files_in_output", "commits_in_output",
    "choices_in_output", "choices_in_output_any_case")
ANSWER_FIELDS = ("kind", "ts", "key", "invocation", "error", "calls", "ran", "lost",
                 "answer_in_output", "answer_in_output_any_case")
OUTPUT_FIELDS = ("key", "invocation", "n", "command", "stdout", "stderr")
# A command longer than this, or that repeats this many words in a row of an earlier output, is
# kept in the local file alone.
MAX_COMMAND_CHARS = 2_000
QUOTED_WORDS = 8
# The tree's names, as asofbench materialize writes them, with or without their directory.
FILE = re.compile(r"(?<![\w-])(?:(?:peps|EIPs|ERCs)/)?(?:pep-[0-9]{4}|(?:eip|erc)-[0-9]+)(?![\w-])"
                  r"|(?<![\w-])git-log\.txt(?!\w)")
COMMIT = re.compile(r"(?<![0-9a-f])(?:[0-9a-f]{64}|[0-9a-f]{40})(?![0-9a-f])")
# The statuses that a status question offers, in the registered template's words.
CHOICES = re.compile(r"Answer with exactly one value from: (.+)\.\s*\Z")
# The command server's final line of an output that it cut.
CUT = re.compile(r"\[cut: ([0-9]+) characters omitted\]\n\Z")
WORD = re.compile(r"[^\W\d_]+")
API_KEY = re.compile(r"sk-ant-[A-Za-z0-9_-]+")
HOME = re.compile(r"(/Users|/home)/[^/\s'\":;,()]+")


def scrubbed(text: str, key_file: str = llm.KEY_FILE) -> str:
    """``text`` with the API key, anything of the form of one and the user's part of a home
    directory's path replaced."""
    return HOME.sub(r"\1/<user>", API_KEY.sub(llm.REDACTED, llm.redact(text, key_file)))


def choices_of(question: str) -> tuple[str, ...] | None:
    """The statuses that ``question`` offers, or None when it is no status question."""
    found = CHOICES.search(question)
    return tuple(found[1].split(", ")) if found else None


def held(choices: tuple[str, ...] | None, text: str, flags: int = 0) -> list[str] | None:
    """Which of ``choices`` ``text`` holds as whole words, in the question's order."""
    if choices is None:
        return None
    return [choice for choice in choices
            if re.search(rf"(?<!\w){re.escape(choice)}(?!\w)", text, flags)]


def distinct(pattern: re.Pattern, text: str) -> list[str]:
    """What ``pattern`` matches in ``text``, each once, in order of first appearance."""
    return list(dict.fromkeys(found[0] for found in pattern.finditer(text)))


def words(text: str) -> list[str]:
    """The words of ``text`` in lower case, the tree's file names and commit ids left out."""
    return WORD.findall(COMMIT.sub(" ", FILE.sub(" ", text)).lower())


def omitted(result: dict) -> int:
    """The characters that the sandbox cut from a command's outputs, as their last lines say."""
    if not result["truncated"]:
        return 0
    return sum(int(found[1]) for name in ("stdout", "stderr")
               if (found := CUT.search(result[name])))


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def append(path: Path, line: dict) -> None:
    """Appends ``line`` to ``path`` in one write; a write that fails part way is undone, so that
    the next line does not run on from it. ASCII, so that any string can be written."""
    data = (json.dumps(line) + "\n").encode("ascii")
    with open(path, "ab", buffering=0) as handle:
        before = handle.seek(0, 2)
        try:
            if handle.write(data) != len(data):
                raise OSError("a short write")
        except OSError:
            handle.truncate(before)
            raise


class CommandLog:
    """The two files of a run (the module's description). ``open`` says where they go, and
    ``answer`` begins the record of one answer."""

    def __init__(self, key_file: str = llm.KEY_FILE) -> None:
        self.key_file, self.directory, self.reported = key_file, None, False

    def open(self, out_dir: Path) -> None:
        """Puts the log in ``out_dir``, once the invocation holds its lock and before it answers
        anything: creates the files, and drops an unfinished last line of an earlier one."""
        for name in (COMMANDS, OUTPUTS):
            (out_dir / name).touch()
            drop_unfinished_line(out_dir / name)
        self.directory = out_dir

    def answer(self, question: str) -> AnswerRecord:
        return AnswerRecord(self, question)

    def write(self, name: str, line: dict) -> None:
        if self.directory is None:
            raise RuntimeError("the command log was not opened")
        append(self.directory / name, line)

    def failed(self, error: Exception) -> None:
        """Reports the first failure, by its class, since a message can hold a path."""
        if not self.reported:
            self.reported = True
            print(f"grep_at_d: the command log lost a line ({type(error).__name__}); the answers "
                  "go on, and each answer's line counts what it lost", file=sys.stderr)


def harmless(method):
    """``method`` of an AnswerRecord, which does nothing without a log and whose failure is
    counted and reported, never raised."""
    @functools.wraps(method)
    def guarded(self, *args, **kwargs) -> None:
        if self.log is None:
            return
        try:
            method(self, *args, **kwargs)
        except Exception as error:  # noqa: BLE001 - the log never changes an answer
            self.lost += 1
            self.log.failed(error)

    return guarded


class AnswerRecord:
    """The record of one answer, under the request and the invocation that the usage log
    attributes its calls to; with ``log`` None it records nothing."""

    def __init__(self, log: CommandLog | None, question: str) -> None:
        self.log, self.n, self.commands_run, self.lost = log, 0, 0, 0
        self.choices = choices_of(question)
        self.earlier: list[str] = []  # the words of each output so far
        self.shown: dict[int, tuple[list[str], list[str]]] = {}

    @harmless
    def ran(self, turn: int, command: str, result: dict, sent: str) -> None:
        """A command that ran: ``result`` is the sandbox's, ``sent`` the text the model gets."""
        self.n += 1
        self.commands_run += 1
        output = f"{result['stdout']}\n{result['stderr']}"
        exact, any_case = held(self.choices, output), held(self.choices, output, re.IGNORECASE)
        if self.choices is not None:
            self.shown[self.n] = (exact, any_case)
        withheld = self.quotes(command)
        self.earlier.append(f" {' '.join(words(output))} ")
        self.local(command, result["stdout"], result["stderr"])
        self.line(turn, "ran", command, withheld=withheld,
                  exit_code=result["exit_code"], timed_out=result["timed_out"],
                  truncated=result["truncated"], stdout_chars=len(result["stdout"]),
                  stderr_chars=len(result["stderr"]), omitted_chars=omitted(result),
                  output_sha256=hashlib.sha256(sent.encode("utf-8", "surrogatepass")).hexdigest(),
                  files_in_output=distinct(FILE, output),
                  commits_in_output=distinct(COMMIT, output),
                  choices_in_output=exact, choices_in_output_any_case=any_case)

    @harmless
    def without_result(self, turn: int, outcome: str, command: str | None,
                       error: BaseException | None = None) -> None:
        """A call that gave no output: ``not_run``, ``past_cap`` or ``stopped``."""
        self.n += 1
        if command is not None:
            self.local(command, None, None)
        self.line(turn, outcome, command, withheld=command is not None and self.quotes(command),
                  error=None if error is None else type(error).__name__)

    @harmless
    def ended(self, answer, error: str | None) -> None:
        """The answer's end; its text is in the responses file."""
        named = None
        if self.choices is not None and isinstance(answer, str):
            said = answer.strip().casefold()
            named = next((c for c in self.choices if c.casefold() == said), None)
        exact, any_case = (None if named is None else
                           [n for n, held_by in self.shown.items() if named in held_by[case]]
                           for case in (0, 1))
        self.log.write(COMMANDS, dict(zip(ANSWER_FIELDS, (
            "answer", now(), *self.request(), error, self.n, self.commands_run, self.lost, exact,
            any_case), strict=True)))

    @staticmethod
    def request() -> tuple[str | None, int | None]:
        attribution = usage.attribution()
        return attribution["context"], attribution["invocation"]

    def quotes(self, command: str) -> bool:
        """Whether ``command`` is kept out of the log that holds no output."""
        if len(command) > MAX_COMMAND_CHARS:
            return True
        said = words(command)
        return any(f" {' '.join(said[i:i + QUOTED_WORDS])} " in output
                   for i in range(len(said) - QUOTED_WORDS + 1) for output in self.earlier)

    def local(self, command: str, stdout: str | None, stderr: str | None) -> None:
        texts = [None if text is None else scrubbed(text, self.log.key_file)
                 for text in (command, stdout, stderr)]
        self.log.write(OUTPUTS, dict(zip(OUTPUT_FIELDS, (*self.request(), self.n, *texts),
                                         strict=True)))

    def line(self, turn: int, outcome: str, command: str | None, *, withheld: bool,
             **fields) -> None:
        key, invocation = self.request()
        shown = None if command is None or withheld else scrubbed(command, self.log.key_file)
        line = {**dict.fromkeys(COMMAND_FIELDS), "kind": "command", "ts": now(), "key": key,
                "invocation": invocation, "turn": turn, "n": self.n, "outcome": outcome,
                "command": shown, "command_withheld": withheld,
                "files_in_command": None if command is None else distinct(FILE, command),
                **fields}
        self.log.write(COMMANDS, line)
