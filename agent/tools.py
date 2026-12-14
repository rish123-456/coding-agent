"""
The agent's tools. Each tool has a JSON schema (sent to the LLM) and a Python implementation.

Design choices that matter in practice:
  * every path is resolved inside the workspace root - the agent cannot touch files outside it
  * edit_file uses exact string replacement and requires a UNIQUE match, so edits are
    unambiguous (line-number edits break as soon as the file changes)
  * a Python edit that introduces a SyntaxError is rejected and rolled back ("lint guard")
  * outputs are truncated, keeping the head and the tail, so one huge log can't flood the context
"""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List

from .sandbox import LocalSandbox

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".mypy_cache", ".pytest_cache", ".tox", "dist", "build"}
MAX_OUTPUT_CHARS = 8000
MAX_READ_LINES = 300


class ToolError(Exception):
    pass


def truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    head, tail = text[: limit // 2], text[-limit // 2:]
    omitted = text[limit // 2: -limit // 2].count("\n")
    return f"{head}\n\n... [{omitted} lines omitted] ...\n\n{tail}"


def _numbered(lines: List[str], start: int) -> str:
    width = len(str(start + len(lines)))
    return "\n".join(f"{i:>{width}} | {line}" for i, line in enumerate(lines, start))


class Workspace:
    def __init__(self, root: str | Path, sandbox=None, test_cmd: str = "python -m pytest -q"):
        self.root = Path(root).resolve()
        self.sandbox = sandbox or LocalSandbox(self.root)
        self.test_cmd = test_cmd
        self.files_changed: set[str] = set()

    # ------------------------------------------------------------------ helpers

    def resolve(self, path: str) -> Path:
        p = (self.root / path).resolve()
        if p != self.root and self.root not in p.parents:
            raise ToolError(f"path {path!r} is outside the repository")
        return p

    def rel(self, p: Path) -> str:
        return str(p.relative_to(self.root)) or "."

    def iter_files(self, base: Path):
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
            for f in sorted(filenames):
                yield Path(dirpath) / f

    # ------------------------------------------------------------------ tools

    def list_dir(self, path: str = ".", depth: int = 2) -> str:
        base = self.resolve(path)
        if not base.is_dir():
            raise ToolError(f"{path} is not a directory")
        lines = []

        def walk(d: Path, level: int):
            entries = sorted(d.iterdir(), key=lambda p: (p.is_file(), p.name))
            for e in entries:
                if e.name in SKIP_DIRS or e.name.startswith("."):
                    continue
                lines.append("  " * level + e.name + ("/" if e.is_dir() else ""))
                if e.is_dir() and level + 1 < depth:
                    walk(e, level + 1)

        walk(base, 0)
        return truncate("\n".join(lines) or "(empty)")

    def read_file(self, path: str, start_line: int = 1, end_line: int | None = None) -> str:
        p = self.resolve(path)
        if not p.is_file():
            raise ToolError(f"file not found: {path}")
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(1, start_line)
        end = min(len(lines), end_line or start + MAX_READ_LINES - 1, start + MAX_READ_LINES - 1)
        body = _numbered(lines[start - 1:end], start)
        more = f"\n... ({len(lines) - end} more lines; use start_line={end + 1})" if end < len(lines) else ""
        return f"{path} (lines {start}-{end} of {len(lines)})\n{body}{more}"

    def search(self, pattern: str, path: str = ".", file_glob: str | None = None) -> str:
        base = self.resolve(path)
        try:
            rx = re.compile(pattern)
        except re.error:
            rx = re.compile(re.escape(pattern))
        hits: List[str] = []
        files = [base] if base.is_file() else self.iter_files(base)
        for f in files:
            if file_glob and not fnmatch.fnmatch(f.name, file_glob):
                continue
            try:
                text = f.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{self.rel(f)}:{i}: {line.strip()[:200]}")
                    if len(hits) >= 60:
                        return "\n".join(hits) + "\n... (stopped after 60 matches; narrow the search)"
        return "\n".join(hits) if hits else f"no matches for {pattern!r}"

    def edit_file(self, path: str, old_str: str, new_str: str) -> str:
        p = self.resolve(path)
        if not p.is_file():
            raise ToolError(f"file not found: {path} (use create_file for new files)")
        text = p.read_text(encoding="utf-8")
        count = text.count(old_str)
        if count == 0:
            raise ToolError("old_str not found. It must match the file exactly, including indentation. "
                            "Re-read the file and copy the exact text.")
        if count > 1:
            raise ToolError(f"old_str appears {count} times; include more surrounding lines so it is unique.")
        edit_pos = text.index(old_str)
        new_text = text.replace(old_str, new_str, 1)
        if p.suffix == ".py":
            try:
                compile(new_text, str(p), "exec")
            except SyntaxError as e:
                raise ToolError(f"edit rejected: it would introduce a SyntaxError at line {e.lineno}: {e.msg}. "
                                "The file was NOT changed.")
        p.write_text(new_text, encoding="utf-8")
        self.files_changed.add(path)
        # show the edited region so the model can check its work
        line_no = new_text[:edit_pos].count("\n") + 1
        lines = new_text.splitlines()
        lo, hi = max(1, line_no - 3), min(len(lines), line_no + new_str.count("\n") + 3)
        return f"edited {path}. Lines {lo}-{hi} now:\n{_numbered(lines[lo - 1:hi], lo)}"

    def create_file(self, path: str, content: str) -> str:
        p = self.resolve(path)
        existed = p.exists()
        if p.suffix == ".py":
            try:
                compile(content, str(p), "exec")
            except SyntaxError as e:
                raise ToolError(f"file rejected: SyntaxError at line {e.lineno}: {e.msg}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        self.files_changed.add(path)
        return f"{'overwrote' if existed else 'created'} {path} ({content.count(chr(10)) + 1} lines)"

    def run_tests(self, target: str = "") -> str:
        cmd = self.test_cmd + (f" {target}" if target else "")
        return truncate(self.sandbox.run(cmd).render())

    def run_command(self, command: str) -> str:
        return truncate(self.sandbox.run(command).render())


# ---------------------------------------------------------------------- schemas

def _fn(name: str, description: str, properties: Dict[str, Any], required: List[str]) -> Dict[str, Any]:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required},
    }}


TOOL_SCHEMAS: List[Dict[str, Any]] = [
    _fn("list_dir", "List files and folders (recursively up to `depth`).",
        {"path": {"type": "string", "description": "folder relative to repo root", "default": "."},
         "depth": {"type": "integer", "default": 2}}, []),
    _fn("read_file", f"Read a file with line numbers (at most {MAX_READ_LINES} lines per call).",
        {"path": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}}, ["path"]),
    _fn("search", "Regex search across the repo; returns path:line: text for each match.",
        {"pattern": {"type": "string"}, "path": {"type": "string", "default": "."},
         "file_glob": {"type": "string", "description": "e.g. *.py"}}, ["pattern"]),
    _fn("edit_file", "Replace an exact, unique snippet of a file. old_str must match exactly once, "
                     "including whitespace. Include a few surrounding lines to make it unique.",
        {"path": {"type": "string"}, "old_str": {"type": "string"}, "new_str": {"type": "string"}},
        ["path", "old_str", "new_str"]),
    _fn("create_file", "Create a new file (or overwrite one) with the given content.",
        {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
    _fn("run_tests", "Run the project's test suite (optionally a single file or test id).",
        {"target": {"type": "string", "description": "e.g. tests/test_cart.py::test_discount"}}, []),
    _fn("run_command", "Run a shell command in the repo root (e.g. a python one-liner to reproduce a bug). "
                       "No network access.",
        {"command": {"type": "string"}}, ["command"]),
    _fn("finish", "Call when the issue is fixed and verified, with a short summary of the root cause and the change.",
        {"summary": {"type": "string"}}, ["summary"]),
]


def dispatch(ws: Workspace) -> Dict[str, Callable[..., str]]:
    return {
        "list_dir": ws.list_dir,
        "read_file": ws.read_file,
        "search": ws.search,
        "edit_file": ws.edit_file,
        "create_file": ws.create_file,
        "run_tests": ws.run_tests,
        "run_command": ws.run_command,
    }
