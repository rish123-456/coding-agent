"""Prepare a working copy for the agent and fetch GitHub issues."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", ".venv", "venv", "node_modules")


def prepare_workspace(repo: str, workdir: str | None = None) -> Path:
    """Copy a local folder (or clone a git URL) into a fresh temp directory.
    The agent never edits your original files; you review and apply the diff."""
    dest = Path(workdir or tempfile.mkdtemp(prefix="agent_ws_")) / "repo"
    if re.match(r"^(https?://|git@)", repo):
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", repo, str(dest)], check=True)
    else:
        src = Path(repo).resolve()
        if not src.is_dir():
            raise FileNotFoundError(repo)
        shutil.copytree(src, dest, ignore=IGNORE, symlinks=True)
    return dest


def fetch_github_issue(ref: str) -> str:
    """ref like 'owner/repo#123' -> 'title + body' text. Set GITHUB_TOKEN to avoid rate limits."""
    m = re.match(r"^([\w.-]+)/([\w.-]+)#(\d+)$", ref)
    if not m:
        raise ValueError("expected owner/repo#number")
    owner, name, num = m.groups()
    req = urllib.request.Request(f"https://api.github.com/repos/{owner}/{name}/issues/{num}",
                                 headers={"Accept": "application/vnd.github+json"})
    if os.getenv("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    return f"{data['title']}\n\n{data.get('body') or ''}"
