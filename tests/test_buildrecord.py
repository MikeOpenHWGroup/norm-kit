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
"""Regression tests for generated spec trees (C6): tools/buildrecord.py, and how compare_tags.py and check_rules.py
record and check a tree that is not a git repository.

Run from the project directory:  python3 -m unittest discover -v tests
Uses a small tree in tmp/tests/buildrecord/.
"""
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / ".claude/skills/tag-compare/scripts"))
import buildrecord  # noqa: E402
import compare_tags  # noqa: E402
import reanchor  # noqa: E402

SCRATCH = ROOT / "tmp" / "tests" / "buildrecord"
TREE = SCRATCH / "tree"
SOURCE = "docs/source/s.adoc"
COMPARE = ROOT / ".claude/skills/tag-compare/scripts/compare_tags.py"
CHECK_RULES = ROOT / ".claude/skills/norm-rules/scripts/check_rules.py"
TAGS_RB = support.tags_rb()

ADOC = """\
[[alpha]]
== Alpha

[#norm:s_x_reset]#The unit resets `x` to 0.# Not a rule.
"""

RULES = """\
run:
  source: "docs/source/s.adoc"
  source_format: "asciidoc"
  spec_tree:
    build_record: "tmp/tests/buildrecord/tree/build-record.yaml"
    base_commit: null
    base_tree_clean: false
    edits: []
  source_sha256: "{sha}"
  date: "2026-11-11"
  skill_version: "0.17"
  skill_sha256: "x"
norm_rules:
- norm_rule_id: T-alpha-01
  text: "The unit resets `x` to 0."
  text_rendered: "The unit resets `x` to 0."
  location: "docs/source/s.adoc § alpha (Alpha)"
  strength: required
  keyword: "resets"
  derivation: inferred
  subject: "x"
"""


def make_tree():
    shutil.rmtree(SCRATCH, ignore_errors=True)
    (SCRATCH / "rst").mkdir(parents=True)
    (SCRATCH / "rst/s.rst").write_text("Alpha\n=====\n")
    (TREE / "docs/source").mkdir(parents=True)
    (TREE / SOURCE).write_text(ADOC)
    buildrecord.start(TREE, SCRATCH / "rst")
    edits = SCRATCH / "e.edits.yaml"
    edits.write_text("format: 1\n")
    buildrecord.add_edits(TREE, edits)
    return edits


class TestBuildRecord(unittest.TestCase):
    def setUp(self):
        self.edits = make_tree()

    def test_record(self):
        rec = buildrecord.load(TREE)
        self.assertEqual(rec["base"]["path"], "tmp/tests/buildrecord/rst")
        self.assertEqual([e["file"] for e in rec["edits"]], ["tmp/tests/buildrecord/e.edits.yaml"])
        self.assertEqual(list(rec["files"]), [SOURCE])
        self.assertEqual(buildrecord.check(TREE), [])

    def test_changed_file_and_edits(self):
        (TREE / SOURCE).write_text(ADOC + "\nMore.\n")
        (TREE / "docs/source/new.adoc").write_text("New.\n")
        self.edits.write_text("format: 1\nfiles: {}\n")
        self.assertEqual(buildrecord.check(TREE), [
            "docs/source/new.adoc: added since the record was written",
            f"{SOURCE}: changed since the record was written",
            "tmp/tests/buildrecord/e.edits.yaml: edit file changed since it was applied"])

    def test_no_record(self):
        self.assertIsNone(buildrecord.load(SCRATCH))
        self.assertIsNone(buildrecord.add_edits(SCRATCH, self.edits))


class TestCommitOfAnEnclosingRepository(unittest.TestCase):
    """A directory inside a git repository that does not track it has no commit: it must not get that repository's."""

    def setUp(self):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        self.repo = SCRATCH / "repo"
        support.make_repo(self.repo, {"tracked/sub/s.rst": "Alpha\n=====\n"})
        support.write(self.repo, {"untracked/s.rst": "Alpha\n=====\n"})
        self.head = support.git(self.repo, "rev-parse", "HEAD")

    def test_git_commit(self):
        self.assertEqual(len(self.head), 40)
        for d in ("", "tracked", "tracked/sub"):
            self.assertEqual(buildrecord.git_commit(self.repo / d), self.head, d)
        self.assertIsNone(buildrecord.git_commit(self.repo / "untracked"))
        self.assertIsNone(buildrecord.git_commit(self.repo / "missing"))

    def test_start(self):
        for d, commit, clean in (("tracked", self.head, True), ("untracked", None, False)):
            tree = SCRATCH / f"tree-{d}"
            (tree / "docs").mkdir(parents=True)
            base = buildrecord.start(tree, self.repo / d)["base"]
            self.assertEqual((base["commit"], base["tree_clean"]), (commit, clean))

    def test_start_with_a_changed_source(self):
        (self.repo / "tracked/sub/s.rst").write_text("Beta\n====\n")
        (SCRATCH / "tree/docs").mkdir(parents=True)
        base = buildrecord.start(SCRATCH / "tree", self.repo / "tracked")["base"]
        self.assertEqual((base["commit"], base["tree_clean"]), (self.head, False))

    def test_reanchor(self):
        self.assertEqual(reanchor.git_state(self.repo / "untracked"), (None, None))
        self.assertEqual(reanchor.git_state(self.repo / "tracked"), (self.head, False))     # an untracked file counts
        shutil.rmtree(self.repo / "untracked")
        self.assertEqual(reanchor.git_state(self.repo / "tracked"), (self.head, True))

    def test_compare_tags(self):
        self.assertEqual(compare_tags.spec_state(self.repo / "tracked", "s.adoc"), {"spec_commit": self.head})
        self.assertEqual(compare_tags.spec_state(self.repo / "untracked", "s.adoc"), {"spec_commit": None})

    def test_docs_resources_of_the_enclosing_repository(self):
        """HEAD:docs-resources is looked up from the top of the repository, whatever directory git runs in."""
        support.git(self.repo, "update-index", "--add", "--cacheinfo", f"160000,{self.head},docs-resources")
        support.git(self.repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-q", "-m", "submodule")
        self.assertEqual(compare_tags.docs_resources_commit(self.repo), self.head)
        self.assertIsNone(compare_tags.docs_resources_commit(self.repo / "untracked"))


def run(*args, tags_rb=True):
    env = dict(os.environ)
    env.pop("TAGS_RB", None)
    if tags_rb:
        env["TAGS_RB"] = str(TAGS_RB)
    p = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=env, cwd=ROOT)
    return p.returncode, p.stdout + p.stderr


class TestGeneratedTree(unittest.TestCase):
    def setUp(self):
        make_tree()
        self.rules = SCRATCH / "rules.yaml"
        self.rules.write_text(RULES.format(sha=buildrecord.sha256_file(TREE / SOURCE)))
        self.cmp = SCRATCH / "cmp.yaml"
        code, out = run(COMPARE, "generate", SOURCE, self.rules, TREE, self.cmp)
        self.assertEqual(code, 0, out)
        doc = yaml.safe_load(self.cmp.read_text())
        for t in doc["norm_rule_tags"]:
            t["note"] = "n"
        self.cmp.write_text(yaml.safe_dump(doc, sort_keys=False))
        self.run_ = doc["run"]

    def test_records_the_tree(self):
        self.assertNotIn("spec_commit", self.run_)
        self.assertEqual(self.run_["spec_tree"]["build_record"], "tmp/tests/buildrecord/tree/build-record.yaml")
        self.assertEqual(self.run_["source_sha256"], buildrecord.sha256_file(TREE / SOURCE))
        self.assertEqual(len(self.run_["docs_resources_commit"]), 40)

    def test_check(self):
        code, out = run(COMPARE, "check", self.cmp, TREE)
        self.assertEqual(code, 0, out)
        (TREE / SOURCE).write_text(ADOC + "\nMore.\n")
        code, out = run(COMPARE, "check", self.cmp, TREE)
        self.assertEqual(code, 1)
        self.assertIn("run.source_sha256 does not match the source file", out)

    def test_generate_needs_tags_rb(self):
        code, out = run(COMPARE, "generate", SOURCE, self.rules, TREE, SCRATCH / "cmp2.yaml", tags_rb=False)
        self.assertNotEqual(code, 0)
        self.assertIn("set TAGS_RB", out)

    def test_check_rules_source_sha256(self):
        code, out = run(CHECK_RULES, self.rules, TREE)
        self.assertNotIn("source_sha256", out)
        (TREE / SOURCE).write_text(ADOC + "\nMore.\n")
        code, out = run(CHECK_RULES, self.rules, TREE)
        self.assertIn("run: source_sha256 does not match the source file", out)

    def test_check_rules_spec_tree(self):
        """The norm rules file records the generated tree as a comparison does (docs/terminology.md, The run record)."""
        code, out = run(CHECK_RULES, self.rules, TREE)
        self.assertEqual(code, 0, out)
        self.assertNotIn("spec_tree", out)
        self.rules.write_text(self.rules.read_text().replace("    base_commit: null\n", '    base_commit: "abc"\n')
                              .replace("    edits: []\n", '    edits:\n    - file: "x.edits.yaml"\n      sha256: "0"\n'))
        code, out = run(CHECK_RULES, self.rules, TREE)
        self.assertIn("run.spec_tree: base_commit differs from the build record's", out)
        self.assertIn("run.spec_tree: edits are not the first edits of the build record", out)
        doc = yaml.safe_load(self.rules.read_text())
        doc["run"]["spec_commit"] = doc["run"].pop("spec_tree")["base_commit"]
        self.rules.write_text(yaml.safe_dump(doc, sort_keys=False))
        code, out = run(CHECK_RULES, self.rules, TREE)
        self.assertEqual(code, 1, out)
        self.assertIn("run: missing spec_tree (the spec root is a generated tree", out)
        self.assertIn("run: spec_commit given, but the spec root is a generated tree", out)


if __name__ == "__main__":
    unittest.main()
