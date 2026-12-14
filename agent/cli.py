"""
Run the agent on a repository.

    python -m agent.cli --repo ./my_project --issue "word_count counts empty strings when there are double spaces"
    python -m agent.cli --repo https://github.com/user/project --github_issue user/project#12
    python -m agent.cli --repo ./my_project --issue_file issue.md --sandbox docker --max_steps 40

The agent works on a temporary copy. At the end it prints the diff and saves
`runs/<timestamp>/patch.diff` and `trajectory.json`. Apply the patch yourself
after reviewing it:  git apply runs/<timestamp>/patch.diff
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from .agent import Agent, Step
from .llm import OpenAICompatibleLLM
from .repo import fetch_github_issue, prepare_workspace
from .sandbox import make_sandbox
from .tools import Workspace

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.syntax import Syntax

    console = Console()
except ImportError:  # rich is optional
    console = None


def show_step(step: Step) -> None:
    args = ", ".join(f"{k}={str(v)[:60]!r}" for k, v in step.arguments.items())
    obs = step.observation if len(step.observation) < 600 else step.observation[:600] + " ..."
    if console:
        if step.thought:
            console.print(f"[dim]💭 {step.thought.strip()[:400]}[/dim]")
        color = "green" if step.ok else "red"
        console.print(f"[bold {color}]#{step.index} {step.tool}[/]({args})  [dim]{step.seconds:.1f}s[/dim]")
        console.print(Panel(obs, border_style="dim", expand=False))
    else:
        print(f"\n#{step.index} {step.tool}({args})\n{obs}")


def main() -> None:
    ap = argparse.ArgumentParser(prog="agent")
    ap.add_argument("--repo", required=True, help="local folder or git URL")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--issue")
    src.add_argument("--issue_file")
    src.add_argument("--github_issue", help="owner/repo#number")
    ap.add_argument("--test_cmd", default="python -m pytest -q")
    ap.add_argument("--sandbox", choices=["local", "docker"], default="local")
    ap.add_argument("--max_steps", type=int, default=30)
    ap.add_argument("--model", default=None, help="overrides LLM_MODEL")
    ap.add_argument("--out_dir", default="runs")
    args = ap.parse_args()

    issue = args.issue or (Path(args.issue_file).read_text() if args.issue_file else fetch_github_issue(args.github_issue))
    root = prepare_workspace(args.repo)
    ws = Workspace(root, make_sandbox(args.sandbox, root), test_cmd=args.test_cmd)
    llm = OpenAICompatibleLLM(model=args.model)
    print(f"workspace: {root}\nmodel: {llm.model}\n")

    agent = Agent(llm, ws, max_steps=args.max_steps, on_step=show_step)
    result = agent.run(issue)

    run_dir = Path(args.out_dir) / time.strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "patch.diff").write_text(result.diff)
    (run_dir / "trajectory.json").write_text(result.to_json())

    print(f"\nstatus: {result.status} | steps: {len(result.steps)} | tokens: "
          f"{result.prompt_tokens:,} in / {result.completion_tokens:,} out | "
          f"cost: ${result.cost_usd:.4f} | time: {result.seconds:.0f}s")
    print(f"summary: {result.summary}\n")
    if result.diff:
        if console:
            console.print(Syntax(result.diff, "diff", theme="ansi_dark"))
        else:
            print(result.diff)
    print(f"\nsaved {run_dir}/patch.diff and trajectory.json")


if __name__ == "__main__":
    main()
