# Copyright 2026 Eclipse Foundation
#
# This repository and the accompanying materials are made available under
# the terms of the Eclipse Public License 2.0 which accompanies this
# distribution, and is available at https://www.eclipse.org/legal/epl-2.0/
#
# AI Disclosure: This repository was largely AI-generated. The AI-generated
# portions are made available under CC0-1.0 and not subject to the
# repository's licence. The human contributor has reviewed and verified
# that the content is correct.
#
# SPDX-License-Identifier: EPL-2.0 AND CC0-1.0
# Assisted-by: Anthropic CLAUDE
"""Shared by the tests: the project directory, and small git repositories to stand in for clones.

Importing this module makes this repository the project directory, whatever NORMKIT_ROOT says and wherever the tests
are run from. Import it before any norm-kit module. Everything is written under tmp/tests/, which git ignores.
"""
import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["NORMKIT_ROOT"] = str(ROOT)
SCRATCH = ROOT / "tmp" / "tests"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def write(repo, files):
    for rel, text in files.items():
        path = Path(repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def commit(repo, message="test"):
    """Commit everything in a repository made by make_repo, without the user's identity, signing or hooks."""
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
        "-c", "core.hooksPath=/dev/null", "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def make_repo(dest, files):
    """A new git repository at dest, with one commit on main that holds files {path: text}."""
    dest = Path(dest)
    assert SCRATCH in dest.parents, dest
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    git(dest, "init", "-q")
    git(dest, "symbolic-ref", "HEAD", "refs/heads/main")
    write(dest, files)
    commit(dest)
    return dest


def has_commit(repo, rev):
    return (Path(repo) / ".git").exists() and subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{rev}^{{commit}}"], capture_output=True).returncode == 0


def need_commit(repo, rev):
    """Skip the test unless the clone `repo` is there and has the commit `rev`."""
    if not has_commit(repo, rev):
        raise unittest.SkipTest(f"needs the clone {Path(repo).relative_to(ROOT)} with commit {rev[:8]}")


def tags_rb():
    """A stand-in for the docs-resources clone that $TAGS_RB points into: the tools record its commit, and do not run
    tags.rb."""
    return make_repo(SCRATCH / "docs-resources", {"normative-rules/tags.rb": "# stand-in\n"}) / "normative-rules/tags.rb"
