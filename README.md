# 🤖 Coding Agent: an autonomous agent that fixes issues in real repos

An LLM agent that takes a repository and an issue description, then **explores the code, reproduces the
bug, edits files, runs the tests, reads the failures, and retries** until the fix is verified. It
returns a reviewable `git diff`.

The agent loop, tools, sandbox, context management and benchmark harness are **written from scratch**, with no
LangChain, LangGraph or CrewAI, so every design decision is visible in about 800 lines of Python.

```mermaid
flowchart TD
    I[Issue + repo] --> P[Copy repo to a temp workspace<br/>git snapshot]
    P --> L{LLM<br/>reason + choose tool}
    L -->|list_dir / search / read_file| E[Explore]
    L -->|run_command| R[Reproduce bug]
    L -->|edit_file / create_file| F[Edit<br/>unique-match + lint guard]
    L -->|run_tests| T[Verify in sandbox]
    E & R & F & T --> O[Observation<br/>truncated head+tail]
    O --> C[Context manager<br/>compress old outputs]
    C --> S{Loop detector<br/>step budget}
    S --> L
    L -->|finish| D[git diff + trajectory.json]
```

## Why this is interesting

| Problem every coding agent hits | How this agent handles it |
|---|---|
| Model edits the wrong place or breaks indentation | `edit_file` needs an **exact, unique** match of the old text; ambiguous edits are rejected with a hint |
| Model writes code that doesn't even parse | **Lint guard:** a Python edit that introduces a `SyntaxError` is rolled back and the error is returned to the model |
| A 10,000-line test log floods the context | Every observation is **truncated to head + tail**; old observations are **compressed to stubs** when the history grows, while the agent's own reasoning is kept |
| Agent gets stuck repeating the same action | **Loop detection** injects a "step back and try another hypothesis" message after 3 identical calls |
| Agent says "done" without doing anything | Text-only replies get a nudge; 3 in a row ends the run as `no_progress` |
| Runaway cost | Hard **step budget** with a "wrap up" warning 3 steps before the end; token + cost accounting |
| Running untrusted code | **Sandbox:** Docker (no network, memory/CPU/PID limits, timeout) or local (timeout, rlimits, scrubbed env, command denylist) |
| Agent damaging your repo | Works on a **temporary copy**; you get a `patch.diff` to review and apply yourself |
| "Does it actually work?" | A **SWE-bench-style benchmark** with hidden tests the agent never sees |

## Quickstart

```bash
git clone https://github.com/rish123-456/coding-agent && cd coding-agent
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # any OpenAI-compatible API: OpenAI, Groq, OpenRouter, Ollama ...

# fix a bug in one of the benchmark repos
python -m agent.cli --repo bench/tasks/05-pagination/repo --issue_file bench/tasks/05-pagination/issue.md

# or in your own project / a GitHub issue
python -m agent.cli --repo ./my_project --issue "parse_date fails for ISO strings with a Z suffix"
python -m agent.cli --repo https://github.com/user/project --github_issue user/project#42

# safer: run all commands inside a container with no network
docker build -t coding-agent-sandbox -f sandbox.Dockerfile .
python -m agent.cli --repo ./my_project --issue_file issue.md --sandbox docker
```

Every run saves `runs/<timestamp>/patch.diff` and `trajectory.json` (every thought, tool call and
observation), so you can see exactly why the agent did what it did.

## Tools the agent can use

| Tool | Purpose |
|---|---|
| `list_dir(path, depth)` | Repository layout |
| `search(pattern, path, file_glob)` | Regex search → `file:line: text` |
| `read_file(path, start_line, end_line)` | Numbered lines, 300 per call |
| `edit_file(path, old_str, new_str)` | Exact unique-match replacement + lint guard |
| `create_file(path, content)` | New files (e.g. a regression test) |
| `run_tests(target)` | Project test command, optionally one test |
| `run_command(command)` | Reproduce bugs with `python -c ...` (sandboxed, no network) |
| `finish(summary)` | End the run with a root-cause summary |

## Benchmark

`bench/tasks/` holds 10 small Python projects, each with a realistic issue: off-by-one pagination,
an LRU cache that evicts the wrong key, a non-atomic bank transfer that loses money, Unicode
slugs, a config parser that breaks on `=` in values, plus one feature request. Each task has:

- `repo/`: the buggy project with its own visible tests (which pass, so the bug is not obvious from them)
- `issue.md`: the only thing the agent is told
- `hidden_tests/`: grading tests the agent **never sees**
- `gold/`: a reference fix, used only to validate the task

A task is **resolved** only if the hidden tests pass **and** the original tests still pass (no regressions).

```bash
python -m bench.run_bench --validate     # sanity check: hidden tests fail before, pass with gold (no LLM)
python -m bench.run_bench                # run the agent on all 10 tasks
python -m bench.run_bench --model llama-3.3-70b-versatile --max_steps 20
```

`--validate` output (all tasks are well-formed):

```
OK   01-word-count     ...  OK   06-lru-cache
OK   02-leap-year      ...  OK   07-config-parser
OK   03-cart-discount  ...  OK   08-bank-transfer
OK   04-inventory-zero ...  OK   09-slugify
OK   05-pagination     ...  OK   10-moving-average
10/10 tasks valid
```

### Results

<!-- Paste bench/results/results_<model>.md here after running the benchmark -->
Run `python -m bench.run_bench` with your model to fill this in. The runner writes
`bench/results/results_<model>.md`, with resolve rate, steps, failed tool calls, tokens and time per
task, plus one trajectory file per task for error analysis.

## Project structure

```
agent/
  agent.py      the ReAct loop: LLM -> tool calls -> observations, loop detection, budget
  tools.py      tool implementations + JSON schemas (path safety, unique edits, lint guard)
  sandbox.py    Docker / local command execution with limits and a denylist
  context.py    token estimation and history compression
  llm.py        OpenAI-compatible tool-calling client, retries, cost tracking
  prompts.py    system prompt and nudges
  repo.py       temp workspace (copy or clone), GitHub issue fetching
  cli.py        command line interface with a live trace
bench/
  run_bench.py  benchmark runner + task validation
  tasks/        10 tasks (repo / issue / hidden tests / gold fix)
tests/          19 offline tests (scripted LLM, no API key needed)
```

## Design decisions

- **No framework.** An agent is a loop around a chat API. Writing it by hand makes every behaviour
  (retries, context compression, loop detection) explicit and testable, and it is easier to debug than a
  framework's abstractions.
- **String-replacement edits over line-number or whole-file edits.** Line numbers go stale after the
  first edit; rewriting whole files wastes tokens and silently drops code. A unique `old_str` is
  unambiguous and fails loudly.
- **Observations are the agent's eyes.** Most failures come from bad observations: unreadable
  output, missing line numbers, giant logs. A lot of effort goes into formatting tool results well.
- **Hidden tests for grading.** If the agent could see the grading tests, it could overfit to them.
  This is the same idea as SWE-bench's FAIL_TO_PASS / PASS_TO_PASS split.
- **Offline tests with a scripted LLM.** The loop, tools and grading are tested deterministically
  without spending tokens; `ScriptedLLM` replays tool calls the way a model would.

## Common interview questions this project answers

<details><summary>What is the ReAct pattern?</summary>
Reason + Act: the model alternates between reasoning about the current state and taking an action
(a tool call), then sees the observation and reasons again. Native tool calling is the modern
implementation: the model returns structured `tool_calls`, the program executes them and appends
the results as `tool` messages.
</details>

<details><summary>How do you stop an agent from looping forever?</summary>
Step budget, repeated-action detection, a nudge when it stops calling tools, and a final "wrap up"
warning. All of these are in <code>agent/agent.py</code>.
</details>

<details><summary>How do you manage the context window?</summary>
Truncate each observation (keep the head and the tail, where errors usually are), keep the most recent
observations in full, and replace older ones with short stubs while keeping the assistant's reasoning
messages. See <code>agent/context.py</code>.
</details>

<details><summary>How do you evaluate an agent?</summary>
On tasks with an objective, automatic success check that the agent cannot see (hidden tests), and track
resolve rate together with cost, steps and failure modes. Read the trajectories: aggregate
numbers tell you <i>that</i> it failed, trajectories tell you <i>why</i>.
</details>

<details><summary>How do you run model-generated code safely?</summary>
Isolation (a container with no network and resource limits), timeouts, a command denylist as defence in
depth, working on a copy, and a human reviewing the diff before it is applied.
</details>

## Limitations and next steps

- Python-focused tools (lint guard, default test command); other languages need their own checkers.
- Single agent. A planner/executor split or a separate reviewer agent are natural next steps.
- [ ] Run on a subset of real SWE-bench Lite issues
- [ ] Repository map (function/class signatures) in the first prompt to cut exploration steps
- [ ] Open a pull request automatically with the diff and the summary

## License

MIT
