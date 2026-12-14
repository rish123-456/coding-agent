"""
Benchmark the agent on bench/tasks (SWE-bench style, in miniature).

Each task has:
    repo/           the buggy project (with its own visible tests)
    issue.md        what the agent is told
    hidden_tests/   tests the agent never sees, used only for grading
    gold/           a reference fix, used only by --validate

A task counts as RESOLVED when, after the agent finishes, the hidden tests pass AND
the repo's visible tests still pass (no regressions).

    python -m bench.run_bench --validate            # check every task is valid (no LLM needed)
    python -m bench.run_bench                       # run the agent on all tasks
    python -m bench.run_bench --tasks 05-pagination 08-bank-transfer --max_steps 20
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from pathlib import Path
from statistics import mean
from typing import Callable, Dict, List

from agent.agent import Agent
from agent.sandbox import LocalSandbox, make_sandbox
from agent.tools import Workspace

TASKS_DIR = Path(__file__).parent / "tasks"


def load_tasks(ids: List[str] | None = None) -> List[Path]:
    dirs = sorted(d for d in TASKS_DIR.iterdir() if (d / "task.json").exists())
    if ids:
        dirs = [d for d in dirs if d.name in ids]
    return dirs


def grade(root: Path, task_dir: Path, test_cmd: str) -> Dict:
    """Copy the hidden tests in and run them together with the visible ones."""
    hidden_dst = root / "_hidden_tests"
    shutil.rmtree(hidden_dst, ignore_errors=True)
    shutil.copytree(task_dir / "hidden_tests", hidden_dst)
    sb = LocalSandbox(root, timeout=120)
    hidden = sb.run(f"{test_cmd} _hidden_tests")
    visible = sb.run(f"{test_cmd} tests")
    shutil.rmtree(hidden_dst, ignore_errors=True)
    return {"hidden_pass": hidden.exit_code == 0, "visible_pass": visible.exit_code == 0,
            "hidden_output": hidden.output[-2000:], "visible_output": visible.output[-1000:]}


def fresh_copy(task_dir: Path) -> Path:
    root = Path(tempfile.mkdtemp(prefix=f"bench_{task_dir.name}_")) / "repo"
    shutil.copytree(task_dir / "repo", root)
    return root


def validate(task_dir: Path) -> bool:
    """A valid task: hidden tests FAIL on the original repo and PASS with the gold fix."""
    cfg = json.loads((task_dir / "task.json").read_text())
    before = grade(fresh_copy(task_dir), task_dir, cfg["test_cmd"])
    root = fresh_copy(task_dir)
    shutil.copytree(task_dir / "gold", root, dirs_exist_ok=True)
    after = grade(root, task_dir, cfg["test_cmd"])
    ok = before["visible_pass"] and not before["hidden_pass"] and after["hidden_pass"] and after["visible_pass"]
    print(f"{'OK  ' if ok else 'FAIL'} {task_dir.name}: before hidden={before['hidden_pass']} "
          f"visible={before['visible_pass']} | gold hidden={after['hidden_pass']} visible={after['visible_pass']}")
    return ok


def run_task(task_dir: Path, make_llm: Callable[[], object], max_steps: int, sandbox: str,
             traj_dir: Path | None = None) -> Dict:
    cfg = json.loads((task_dir / "task.json").read_text())
    root = fresh_copy(task_dir)
    ws = Workspace(root, make_sandbox(sandbox, root), test_cmd=cfg["test_cmd"])
    agent = Agent(make_llm(), ws, max_steps=max_steps)
    t0 = time.time()
    result = agent.run((task_dir / "issue.md").read_text())
    g = grade(root, task_dir, cfg["test_cmd"])
    row = {
        "task": cfg["id"], "category": cfg["category"], "difficulty": cfg["difficulty"],
        "resolved": g["hidden_pass"] and g["visible_pass"], **{k: g[k] for k in ("hidden_pass", "visible_pass")},
        "status": result.status, "steps": len(result.steps),
        "failed_tool_calls": sum(not s.ok for s in result.steps),
        "prompt_tokens": result.prompt_tokens, "completion_tokens": result.completion_tokens,
        "cost_usd": result.cost_usd, "seconds": round(time.time() - t0, 1),
    }
    if traj_dir:
        traj_dir.mkdir(parents=True, exist_ok=True)
        (traj_dir / f"{cfg['id']}.json").write_text(json.dumps(
            {"result": row, "summary": result.summary, "diff": result.diff,
             "grading": g, "steps": json.loads(result.to_json())["steps"]}, indent=2))
    shutil.rmtree(root.parent, ignore_errors=True)
    return row


def to_markdown(rows: List[Dict], model: str) -> str:
    resolved = sum(r["resolved"] for r in rows)
    lines = [
        f"**Model:** `{model}` - **resolved {resolved}/{len(rows)} ({100 * resolved / len(rows):.0f}%)**, "
        f"avg {mean(r['steps'] for r in rows):.1f} steps, "
        f"avg {mean(r['prompt_tokens'] + r['completion_tokens'] for r in rows):,.0f} tokens, "
        f"total cost ${sum(r['cost_usd'] for r in rows):.3f}\n",
        "| task | type | difficulty | resolved | status | steps | failed calls | tokens | time (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['task']} | {r['category']} | {r['difficulty']} | {'✅' if r['resolved'] else '❌'} | "
                     f"{r['status']} | {r['steps']} | {r['failed_tool_calls']} | "
                     f"{r['prompt_tokens'] + r['completion_tokens']:,} | {r['seconds']} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", nargs="*", default=None)
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--max_steps", type=int, default=30)
    ap.add_argument("--sandbox", choices=["local", "docker"], default="local")
    ap.add_argument("--model", default=None)
    ap.add_argument("--out_dir", default="bench/results")
    args = ap.parse_args()

    tasks = load_tasks(args.tasks)
    if args.validate:
        ok = [validate(t) for t in tasks]
        print(f"\n{sum(ok)}/{len(ok)} tasks valid")
        raise SystemExit(0 if all(ok) else 1)

    from agent.llm import OpenAICompatibleLLM

    model_name = OpenAICompatibleLLM(model=args.model).model
    out = Path(args.out_dir)
    traj_dir = out / "trajectories" / model_name.replace("/", "_")
    rows = []
    for t in tasks:
        row = run_task(t, lambda: OpenAICompatibleLLM(model=args.model), args.max_steps, args.sandbox, traj_dir)
        rows.append(row)
        print(f"{'✅' if row['resolved'] else '❌'} {row['task']:<22} status={row['status']:<10} "
              f"steps={row['steps']:<3} tokens={row['prompt_tokens'] + row['completion_tokens']:,}")

    md = to_markdown(rows, model_name)
    out.mkdir(parents=True, exist_ok=True)
    safe = model_name.replace("/", "_")
    (out / f"results_{safe}.md").write_text(md + "\n")
    (out / f"results_{safe}.json").write_text(json.dumps(rows, indent=2))
    print("\n" + md)


if __name__ == "__main__":
    main()
