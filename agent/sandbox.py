"""
Run shell commands for the agent, with guard rails.

Two backends:
  * DockerSandbox - the repo is mounted into a throwaway container with no network,
                    capped memory/CPU, and a hard timeout. Use this for untrusted repos.
  * LocalSandbox  - runs on the host in the workspace copy, with a timeout, CPU/memory
                    rlimits (Linux/macOS), a scrubbed environment and a command denylist.
                    Convenient for development; NOT a security boundary.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DENYLIST = [
    r"\bsudo\b", r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)", r"\bmkfs\b", r"\bdd\s+if=",
    r"\bcurl\b", r"\bwget\b", r"\bssh\b", r"\bscp\b", r"\bgit\s+push\b",
    r":\(\)\s*\{", r"\bshutdown\b", r"\breboot\b", r"\bchmod\s+-R\s+777\s+/",
]
_DENY_RE = [re.compile(p) for p in DENYLIST]


@dataclass
class CommandResult:
    exit_code: int
    output: str
    timed_out: bool = False

    def render(self) -> str:
        status = "TIMED OUT" if self.timed_out else f"exit code {self.exit_code}"
        return f"[{status}]\n{self.output}".rstrip()


def check_command(cmd: str) -> str | None:
    """Return a reason string if the command is blocked, else None."""
    for pat in _DENY_RE:
        if pat.search(cmd):
            return f"command blocked by sandbox policy (matched {pat.pattern!r})"
    return None


class LocalSandbox:
    def __init__(self, root: Path, timeout: int = 60, memory_mb: int = 2048):
        self.root = Path(root)
        self.timeout = timeout
        self.memory_mb = memory_mb

    def _limits(self):  # runs in the child process before exec (POSIX only)
        try:
            import resource

            mem = self.memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
            resource.setrlimit(resource.RLIMIT_CPU, (self.timeout, self.timeout))
        except Exception:
            pass

    def run(self, cmd: str) -> CommandResult:
        blocked = check_command(cmd)
        if blocked:
            return CommandResult(126, blocked)
        env = {k: v for k, v in os.environ.items()
               if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "PYTHONPATH")}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        # make `python` resolve to the interpreter running the agent
        env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
        try:
            proc = subprocess.run(
                cmd, shell=True, cwd=self.root, env=env, capture_output=True, text=True,
                timeout=self.timeout, preexec_fn=self._limits if os.name == "posix" else None,
            )
            return CommandResult(proc.returncode, (proc.stdout or "") + (proc.stderr or ""))
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            return CommandResult(124, out + f"\n... killed after {self.timeout}s", timed_out=True)


class DockerSandbox:
    def __init__(self, root: Path, image: str = "coding-agent-sandbox", timeout: int = 60, memory_mb: int = 2048):
        if not shutil.which("docker"):
            raise RuntimeError("docker not found; use --sandbox local")
        self.root = Path(root).resolve()
        self.image, self.timeout, self.memory_mb = image, timeout, memory_mb

    def run(self, cmd: str) -> CommandResult:
        blocked = check_command(cmd)
        if blocked:
            return CommandResult(126, blocked)
        docker_cmd = [
            "docker", "run", "--rm", "--network", "none",
            "--memory", f"{self.memory_mb}m", "--cpus", "1", "--pids-limit", "256",
            "-v", f"{self.root}:/workspace", "-w", "/workspace", self.image,
            "timeout", str(self.timeout), "sh", "-c", cmd,
        ]
        try:
            proc = subprocess.run(docker_cmd, capture_output=True, text=True, timeout=self.timeout + 30)
        except subprocess.TimeoutExpired:
            return CommandResult(124, f"killed after {self.timeout}s", timed_out=True)
        return CommandResult(proc.returncode, (proc.stdout or "") + (proc.stderr or ""), timed_out=proc.returncode == 124)


def make_sandbox(kind: str, root: Path, timeout: int = 60):
    if kind == "docker":
        return DockerSandbox(root, timeout=timeout)
    return LocalSandbox(root, timeout=timeout)


def quote(s: str) -> str:
    return shlex.quote(s)
