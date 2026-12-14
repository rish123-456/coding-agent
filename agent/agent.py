"""
The agent loop, written from scratch (no LangChain / LangGraph):

    messages = [system, task]
    repeat until finish or out of steps:
        reply = LLM(messages, tools)            # reasoning + tool calls
        for each tool call: observation = run tool
        append reply and observations to messages
        compress old observations if the context is getting long
        detect loops (same call repeated) and nudge the model

This is the ReAct pattern (reason -> act -> observe) with native tool calling.
"""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import prompts
from .context import compress_history, estimate_tokens
from .llm import ChatModel
from .tools import TOOL_SCHEMAS, ToolError, Workspace, dispatch


@dataclass
class Step:
    index: int
    thought: str
    tool: str
    arguments: Dict[str, Any]
    observation: str
    ok: bool
    seconds: float


@dataclass
class AgentResult:
    status: str                    # "finished" | "max_steps" | "no_progress" | "error"
    summary: str
    diff: str
    steps: List[Step] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)


def git_snapshot(root: Path) -> None:
    """Commit the starting state so the final change can be shown as a clean diff."""
    git = ["git", "-C", str(root), "-c", "user.name=agent", "-c", "user.email=agent@local"]
    if not (root / ".git").exists():
        subprocess.run(git + ["init", "-q"], check=True)
    exclude = root / ".git" / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with open(exclude, "a") as f:
        f.write("\n__pycache__/\n*.pyc\n.pytest_cache/\n")
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "agent: starting point"], check=True)


def git_diff(root: Path) -> str:
    subprocess.run(["git", "-C", str(root), "add", "-A"], capture_output=True)
    out = subprocess.run(["git", "-C", str(root), "diff", "--cached", "HEAD"], capture_output=True, text=True)
    return out.stdout


class Agent:
    def __init__(self, llm: ChatModel, workspace: Workspace, max_steps: int = 30,
                 max_context_tokens: int = 24000, on_step: Optional[Callable[[Step], None]] = None):
        self.llm = llm
        self.ws = workspace
        self.max_steps = max_steps
        self.max_context_tokens = max_context_tokens
        self.on_step = on_step
        self.tools = dispatch(workspace)

    def _execute(self, name: str, args: Dict[str, Any]) -> tuple[str, bool]:
        fn = self.tools.get(name)
        if fn is None:
            return f"error: unknown tool {name!r}. Available: {', '.join(self.tools)} and finish.", False
        try:
            return fn(**args), True
        except ToolError as e:
            return f"error: {e}", False
        except TypeError as e:  # wrong / missing arguments
            return f"error: bad arguments for {name}: {e}", False
        except Exception as e:  # never let a tool crash the loop
            return f"error: {type(e).__name__}: {e}", False

    def run(self, issue: str) -> AgentResult:
        t_start = time.time()
        git_snapshot(self.ws.root)
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": prompts.SYSTEM},
            {"role": "user", "content": prompts.TASK.format(issue=issue.strip(), tree=self.ws.list_dir(".", depth=3),
                                                            test_cmd=self.ws.test_cmd)},
        ]
        result = AgentResult(status="max_steps", summary="", diff="")
        recent_calls: List[str] = []
        idle_turns = 0
        step_no = 0

        while step_no < self.max_steps:
            try:
                turn = self.llm.chat(messages, TOOL_SCHEMAS)
            except Exception as e:
                result.status, result.summary = "error", f"LLM call failed: {e}"
                break
            result.prompt_tokens += turn.prompt_tokens
            result.completion_tokens += turn.completion_tokens
            messages.append(turn.to_message())

            if not turn.tool_calls:
                idle_turns += 1
                if idle_turns >= 3:
                    result.status, result.summary = "no_progress", turn.content
                    break
                messages.append({"role": "user", "content": prompts.NO_TOOL_NUDGE})
                continue
            idle_turns = 0

            finished = False
            for tc in turn.tool_calls:
                step_no += 1
                t0 = time.time()
                if tc.parse_error:
                    obs, ok = f"error: {tc.parse_error}. Send the arguments as a valid JSON object.", False
                elif tc.name == "finish":
                    obs, ok = "finished", True
                    result.status, result.summary = "finished", tc.arguments.get("summary", "")
                    finished = True
                else:
                    obs, ok = self._execute(tc.name, tc.arguments)
                step = Step(step_no, turn.content, tc.name, tc.arguments, obs, ok, time.time() - t0)
                result.steps.append(step)
                if self.on_step:
                    self.on_step(step)
                # every tool call must get a tool message, even after finish
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": obs})
                recent_calls.append(tc.name + json.dumps(tc.arguments, sort_keys=True))
            if finished:
                break

            # loop detection: the same call 3 times in a row will not give a new result
            if len(recent_calls) >= 3 and len(set(recent_calls[-3:])) == 1:
                messages.append({"role": "user", "content": prompts.STUCK_NUDGE.format(n=3)})
                recent_calls.clear()
            left = self.max_steps - step_no
            if left == 3:
                messages.append({"role": "user", "content": prompts.BUDGET_NUDGE.format(left=left)})
            compress_history(messages, self.max_context_tokens)

        result.diff = git_diff(self.ws.root)
        result.seconds = time.time() - t_start
        cost_fn = getattr(self.llm, "cost", None)
        if cost_fn:
            result.cost_usd = cost_fn(result.prompt_tokens, result.completion_tokens)
        self.final_context_tokens = estimate_tokens(messages)
        return result
