"""Offline tests: no API key needed. A ScriptedLLM replays tool calls like a real model would."""

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent.agent import Agent  # noqa: E402
from agent.context import STUB_PREFIX, compress_history  # noqa: E402
from agent.llm import AssistantTurn, ToolCall  # noqa: E402
from agent.sandbox import LocalSandbox, check_command  # noqa: E402
from agent.tools import ToolError, Workspace, truncate  # noqa: E402
from bench.run_bench import TASKS_DIR, fresh_copy, grade  # noqa: E402


@pytest.fixture
def ws():
    d = Path(tempfile.mkdtemp())
    (d / "pkg").mkdir()
    (d / "pkg" / "mod.py").write_text("def add(a, b):\n    return a - b\n\n\ndef sub(a, b):\n    return a - b\n")
    yield Workspace(d)
    shutil.rmtree(d)


# ----------------------------------------------------------------- tools --- #

def test_paths_cannot_escape_repo(ws):
    with pytest.raises(ToolError):
        ws.read_file("../../etc/passwd")
    with pytest.raises(ToolError):
        ws.create_file("/tmp/evil.py", "x = 1")


def test_read_file_numbers_lines(ws):
    out = ws.read_file("pkg/mod.py", 1, 2)
    assert "1 | def add(a, b):" in out and "2 |     return a - b" in out


def test_search(ws):
    out = ws.search(r"def \w+", file_glob="*.py")
    assert "pkg/mod.py:1: def add(a, b):" in out
    assert "pkg/mod.py:5: def sub(a, b):" in out


def test_edit_requires_unique_match(ws):
    with pytest.raises(ToolError, match="appears 2 times"):
        ws.edit_file("pkg/mod.py", "return a - b", "return a + b")
    out = ws.edit_file("pkg/mod.py", "def add(a, b):\n    return a - b", "def add(a, b):\n    return a + b")
    assert "return a + b" in out
    assert "a + b" in (ws.root / "pkg/mod.py").read_text()


def test_edit_not_found(ws):
    with pytest.raises(ToolError, match="not found"):
        ws.edit_file("pkg/mod.py", "return a * b", "x")


def test_lint_guard_rejects_syntax_errors(ws):
    before = (ws.root / "pkg/mod.py").read_text()
    with pytest.raises(ToolError, match="SyntaxError"):
        ws.edit_file("pkg/mod.py", "def add(a, b):", "def add(a, b)")
    assert (ws.root / "pkg/mod.py").read_text() == before     # rolled back


def test_truncate_keeps_head_and_tail():
    text = "\n".join(f"line {i}" for i in range(5000))
    out = truncate(text, 1000)
    assert out.startswith("line 0") and out.rstrip().endswith("line 4999")
    assert "lines omitted" in out and len(out) < 1200


# --------------------------------------------------------------- sandbox --- #

@pytest.mark.parametrize("cmd", ["curl http://x.com", "sudo ls", "rm -rf /", "git push origin main",
                                 "wget http://x"])
def test_denylist(cmd):
    assert check_command(cmd) is not None


def test_allowed_and_timeout(tmp_path):
    sb = LocalSandbox(tmp_path, timeout=2)
    assert sb.run("python -c 'print(41 + 1)'").output.strip() == "42"
    r = sb.run("python -c 'import time; time.sleep(10)'")
    assert r.timed_out


# --------------------------------------------------------------- context --- #

def test_compress_history_keeps_recent_outputs():
    msgs = [{"role": "system", "content": "s"}]
    for i in range(10):
        msgs.append({"role": "assistant", "content": f"thinking {i}"})
        msgs.append({"role": "tool", "tool_call_id": str(i), "content": f"output {i}\n" + "x" * 4000})
    n = compress_history(msgs, max_tokens=5000, keep_recent=3)
    assert n > 0
    tools = [m for m in msgs if m["role"] == "tool"]
    assert all(not t["content"].startswith(STUB_PREFIX) for t in tools[-3:])
    assert tools[0]["content"].startswith(STUB_PREFIX)
    assert all(m["content"].startswith("thinking") for m in msgs if m["role"] == "assistant")  # reasoning kept


# ----------------------------------------------------------------- agent --- #

class ScriptedLLM:
    """Replays a fixed list of turns. Each item: (thought, [(tool, args), ...])."""

    def __init__(self, script):
        self.script = list(script)
        self.seen_messages = []

    def chat(self, messages, tools):
        self.seen_messages.append([dict(m) for m in messages])
        thought, calls = self.script.pop(0) if self.script else ("done?", [])
        return AssistantTurn(
            content=thought,
            tool_calls=[ToolCall(id=f"c{len(self.seen_messages)}_{i}", name=n, arguments=a)
                        for i, (n, a) in enumerate(calls)],
            prompt_tokens=1000, completion_tokens=50,
        )


def test_agent_solves_benchmark_task_end_to_end():
    task = TASKS_DIR / "01-word-count"
    root = fresh_copy(task)
    llm = ScriptedLLM([
        ("Let me find word_count.", [("search", {"pattern": "def word_count"})]),
        ("Read the implementation.", [("read_file", {"path": "textstats/core.py"})]),
        ("Reproduce the bug.", [("run_command", {"command": "python -c \"from textstats import word_count; print(word_count('hello   world'))\""})]),
        ("split(' ') keeps empty strings; split() splits on any whitespace run.",
         [("edit_file", {"path": "textstats/core.py", "old_str": 'text.split(" ")', "new_str": "text.split()"})]),
        ("Verify.", [("run_tests", {})]),
        ("Tests pass.", [("finish", {"summary": "split(' ') produced empty strings; use split()."})]),
    ])
    agent = Agent(llm, Workspace(root))
    result = agent.run((task / "issue.md").read_text())

    assert result.status == "finished"
    assert [s.tool for s in result.steps] == ["search", "read_file", "run_command", "edit_file", "run_tests", "finish"]
    assert "4" in result.steps[2].observation                    # bug reproduced
    assert "passed" in result.steps[4].observation
    assert "-    return len(text.split(\" \"))" in result.diff and "+    return len(text.split())" in result.diff
    assert result.prompt_tokens == 6000
    g = grade(root, task, "python -m pytest -q")
    assert g["hidden_pass"] and g["visible_pass"]
    shutil.rmtree(root.parent)


def test_agent_recovers_from_errors_and_detects_loops(ws):
    same = ("read_file", {"path": "pkg/mod.py"})
    llm = ScriptedLLM([
        ("bad tool", [("delete_everything", {})]),
        ("bad args", [("read_file", {"filename": "x"})]),
        ("loop", [same]), ("loop", [same]), ("loop", [same]),
        ("finish", [("finish", {"summary": "ok"})]),
    ])
    result = Agent(llm, ws).run("fix add")
    assert result.status == "finished"
    assert not result.steps[0].ok and "unknown tool" in result.steps[0].observation
    assert not result.steps[1].ok and "bad arguments" in result.steps[1].observation
    last_msgs = llm.seen_messages[-1]
    assert any(m["role"] == "user" and "same tool call" in m["content"] for m in last_msgs)


def test_agent_stops_without_progress(ws):
    llm = ScriptedLLM([("I think it's fine", []), ("still fine", []), ("yes", [])])
    result = Agent(llm, ws).run("fix add")
    assert result.status == "no_progress"


def test_agent_respects_step_budget(ws):
    llm = ScriptedLLM([("look", [("list_dir", {"path": "."})])] * 50)
    result = Agent(llm, ws, max_steps=5).run("fix add")
    assert result.status == "max_steps" and len(result.steps) == 5


def test_every_tool_call_gets_a_tool_message(ws):
    llm = ScriptedLLM([
        ("two at once", [("list_dir", {}), ("read_file", {"path": "pkg/mod.py"})]),
        ("done", [("finish", {"summary": "x"})]),
    ])
    Agent(llm, ws).run("x")
    msgs = llm.seen_messages[-1]
    call_ids = [tc["id"] for m in msgs if m["role"] == "assistant" for tc in m.get("tool_calls", [])]
    answered = [m["tool_call_id"] for m in msgs if m["role"] == "tool"]
    assert call_ids == answered
