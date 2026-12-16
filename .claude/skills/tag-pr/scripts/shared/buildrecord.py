#!/usr/bin/env python3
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
"""The record of what a generated spec tree (e.g. adoc-out/cv32e40p) was built from: <tree>/build-record.yaml.

    buildrecord.py start <tree> <rst_source_dir>     a new record: the conversion of <rst_source_dir> (tools/rst2adoc.py)
    buildrecord.py add-edits <tree> <edits.yaml>     an edit file applied to the tree (tag-pr apply_edits.py)
    buildrecord.py check <tree>                      the tree's files still match the record

A generated tree is not a git repository, so it has no commit to record. The record stands in for one:
  base:    the RST clone (project-relative path), its commit, and whether its working tree was clean;
  convert: the converter and its sha256;
  edits:   each edit file applied, in order, with its sha256;
  files:   the sha256 of every .adoc file under <tree>/docs, as left by the last step.
rst2adoc.py --record <tree> calls start; apply_edits.py apply calls add_edits when the tree has a record.
check (exit status 1) names each file that was changed, added or removed since, and each edit file that changed.
"""
import hashlib
import subprocess
import sys
from datetime import date
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from projectroot import ROOT  # noqa: E402

NAME = "build-record.yaml"
HEADER = "# What this tree was built from: written by tools/buildrecord.py, do not edit.\n"


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def project_path(path):
    p = Path(path).resolve()
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def from_project(path):
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def git(path, *args):
    try:
        r = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def git_commit(path):
    """The HEAD commit of the repository that holds `path`, or None if that repository tracks no file in `path`.

    Git looks for a repository in the parent directories too. A generated tree or an unpacked archive inside another
    repository (e.g. adoc-out/ in a norm-kit clone) would otherwise be given that repository's commit.
    """
    return git(path, "rev-parse", "HEAD") if git(path, "ls-files") else None


def files(tree):
    tree = Path(tree)
    return {str(p.relative_to(tree)): sha256_file(p) for p in sorted((tree / "docs").rglob("*.adoc"))}


def path_of(tree):
    return Path(tree) / NAME


def load(tree):
    """The record, or None if the tree has none."""
    p = path_of(tree)
    return yaml.safe_load(p.read_text()) if p.is_file() else None


def save(tree, rec):
    rec["files"] = files(tree)
    path_of(tree).write_text(HEADER + yaml.safe_dump(rec, sort_keys=False, allow_unicode=True, width=1000))


def start(tree, rst_source_dir):
    src = Path(rst_source_dir)
    commit = git_commit(src)
    rec = {
        "base": {
            "path": project_path(src),
            "commit": commit,
            "tree_clean": commit is not None and git(src, "status", "--porcelain", "--untracked-files=no") == "",
        },
        "convert": {"tool": "tools/rst2adoc.py", "sha256": sha256_file(Path(__file__).resolve().with_name("rst2adoc.py")),
                    "date": date.today().isoformat()},
        "edits": [],
    }
    save(tree, rec)
    return rec


def add_edits(tree, edits_path):
    rec = load(tree)
    if rec is None:
        return None
    rec["edits"].append({"file": project_path(edits_path), "sha256": sha256_file(edits_path),
                         "date": date.today().isoformat()})
    save(tree, rec)
    return rec


def summary(rec):
    """The part of a record that a norm rules file or a comparison copies: where the tree came from, not its files."""
    return {"base_commit": rec["base"]["commit"], "base_tree_clean": rec["base"]["tree_clean"],
            "edits": [{"file": e["file"], "sha256": e["sha256"]} for e in rec["edits"]]}


def check(tree):
    """Problems, as strings: files that differ from the record, and edit files that changed since they were applied."""
    rec = load(tree)
    if rec is None:
        return [f"{path_of(tree)}: no build record"]
    problems = []
    now, then = files(tree), rec.get("files") or {}
    for f in sorted(set(now) | set(then)):
        if f not in then:
            problems.append(f"{f}: added since the record was written")
        elif f not in now:
            problems.append(f"{f}: removed since the record was written")
        elif now[f] != then[f]:
            problems.append(f"{f}: changed since the record was written")
    for e in rec.get("edits") or []:
        p = from_project(e["file"])
        if not p.is_file():
            problems.append(f"{e['file']}: edit file is gone")
        elif sha256_file(p) != e["sha256"]:
            problems.append(f"{e['file']}: edit file changed since it was applied")
    return problems


def main():
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "start":
        start(a[1], a[2])
        print(f"{path_of(a[1])}: started")
        return 0
    if len(a) == 3 and a[0] == "add-edits":
        if add_edits(a[1], a[2]) is None:
            sys.exit(f"{path_of(a[1])}: no build record")
        print(f"{path_of(a[1])}: {a[2]} added")
        return 0
    if len(a) == 2 and a[0] == "check":
        problems = check(a[1])
        for p in problems:
            print(f"ERROR: {p}")
        print("OK" if not problems else f"{len(problems)} problems")
        return 1 if problems else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
