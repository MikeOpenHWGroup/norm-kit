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
"""Regression tests for norm rules with parts (D1, norm-rules 0.18): a lead-in and its list as one norm rule,
checked by check_rules.py, matched one to one with a lead-in-and-list norm rule tag by compare_tags.py, and drawn by
traceview.py.

Run from the project directory:  python3 -m unittest discover -v tests
Uses a small generated tree in tmp/tests/parts/ (a build record, so no git is needed).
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
import buildrecord  # noqa: E402
import traceview  # noqa: E402

SCRATCH = ROOT / "tmp" / "tests" / "parts"
TREE = SCRATCH / "tree"
SOURCE = "docs/source/s.adoc"
COMPARE = ROOT / ".claude/skills/tag-compare/scripts/compare_tags.py"
CHECK_RULES = ROOT / ".claude/skills/norm-rules/scripts/check_rules.py"
TAGS_RB = support.tags_rb()

ADOC = """\
[[wake]]
== Wake

[[norm:s_wake_up]]
--
Upon wake-up:

* `a_o` is set to 0
* `b_i` must not be gated
--

Unrelated text.
"""

RULES = """\
run:
  spec_tree:
    build_record: "tmp/tests/parts/tree/build-record.yaml"
    base_commit: null
    base_tree_clean: false
    edits: []
  source: "docs/source/s.adoc"
  source_format: "asciidoc"
  date: "2026-11-12"
  skill_version: "0.18"
  skill_sha256: "x"
  profile: "cv32e40p"
  profile_version: "1.2"
  profile_sha256: "x"
norm_rules:
- norm_rule_id: T-wake-01
  text: "Upon wake-up:"
  text_rendered: "Upon wake-up:"
  location: "docs/source/s.adoc § wake (Wake)"
  strength: required
  keyword: "Upon wake-up"
  derivation: inferred
  subject: "wake-up"
  parts:
  - text: "`a_o` is set to 0"
    text_rendered: "`a_o` is set to 0"
  - text: "`b_i` must not be gated"
    text_rendered: "`b_i` must not be gated"
    strength: prohibited
    applies_to: integrator
"""


def make_tree(rules_text=RULES):
    shutil.rmtree(SCRATCH, ignore_errors=True)
    (SCRATCH / "rst").mkdir(parents=True)
    (TREE / "docs/source").mkdir(parents=True)
    (TREE / SOURCE).write_text(ADOC)
    buildrecord.start(TREE, SCRATCH / "rst")
    rules = SCRATCH / "rules.yaml"
    rules.write_text(rules_text)
    return rules


def run(*args):
    env = dict(os.environ, TAGS_RB=str(TAGS_RB))
    p = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=env, cwd=ROOT)
    return p.returncode, p.stdout + p.stderr


class TestCheckRules(unittest.TestCase):
    def errors(self, rules_text):
        code, out = run(CHECK_RULES, make_tree(rules_text), TREE)
        return code, [line for line in out.splitlines() if line.startswith("ERROR")]

    def test_parts_ok(self):
        self.assertEqual(self.errors(RULES), (0, []))

    def test_part_quote_checked(self):
        code, errors = self.errors(RULES.replace('- text: "`a_o` is set to 0"', '- text: "`a_o` is set to 1"'))
        self.assertEqual(code, 1)
        self.assertIn("ERROR: T-wake-01 part 1: text not verbatim in source", errors)

    def test_part_fields(self):
        bad = RULES.replace("    applies_to: integrator\n", "    applies_to: system\n    keyword: x\n")
        code, errors = self.errors(bad)
        self.assertTrue(any("part 2: applies_to must be one of" in e for e in errors))
        self.assertTrue(any("part 2: unknown field 'keyword'" in e for e in errors))

    def test_every_part_out_of_config(self):
        bad = RULES.replace("    text_rendered: \"`a_o` is set to 0\"\n",
                            "    text_rendered: \"`a_o` is set to 0\"\n    configs: []\n") \
                   .replace("    applies_to: integrator\n", "    applies_to: integrator\n    configs: []\n")
        code, errors = self.errors(bad)
        self.assertIn("ERROR: T-wake-01: every part has configs: [] (exclude the norm rule as unverified-config instead)",
                      errors)

    def test_kept_software_rule(self):
        """Profile cv32e40p (1.3) keeps software norm rules (keeps_applies_to): a kept one is not warned about (H1)."""
        software = RULES.replace('  subject: "wake-up"\n', '  subject: "wake-up"\n  applies_to: software\n')
        _, out = run(CHECK_RULES, make_tree(software), TREE)
        self.assertNotIn("norm rule is not excluded", out)
        _, out = run(CHECK_RULES, make_tree(software.replace('  profile: "cv32e40p"\n', "")
                                             .replace('  profile_version: "1.2"\n', "")
                                             .replace('  profile_sha256: "x"\n', "")), TREE)
        self.assertIn("T-wake-01: required/software norm rule is not excluded", out)


class TestCompareTags(unittest.TestCase):
    def test_lead_in_and_list_is_same(self):
        rules = make_tree()
        out_path = SCRATCH / "cmp.yaml"
        code, out = run(COMPARE, "generate", SOURCE, rules, TREE, out_path)
        self.assertEqual(code, 0, out)
        doc = yaml.safe_load(out_path.read_text())
        self.assertEqual([(t["norm_rule_tag"], t["norm_rule_ids"], t["relation"]) for t in doc["norm_rule_tags"]],
                         [("s_wake_up", ["T-wake-01"], "same")])
        self.assertEqual(doc["norm_rules_without_norm_rule_tags"], [])

    def test_without_parts_is_partial(self):
        rules = make_tree(RULES.split("  parts:\n")[0])                   # the lead-in alone
        out_path = SCRATCH / "cmp.yaml"
        run(COMPARE, "generate", SOURCE, rules, TREE, out_path)
        doc = yaml.safe_load(out_path.read_text())
        self.assertEqual(doc["norm_rule_tags"][0]["relation"], "partial")


class TestTraceview(unittest.TestCase):
    def test_parts_marked_and_listed(self):
        doc = yaml.safe_load(RULES)
        blocks = [{"kind": k, "anchor": "wake", "informative": False, "source": s, "text": s.replace("`", "`"),
                   "display": s, "cells": None}
                  for k, s in (("paragraph", "Upon wake-up:"), ("list_item", "`a_o` is set to 0"),
                               ("list_item", "`b_i` must not be gated"))]
        page = traceview.page(doc, blocks, "rules.yaml", Path("."), {})
        self.assertIn('title="required">T-wake-01 #1</a>', page)
        self.assertIn('title="prohibited">T-wake-01 #2</a>', page)
        self.assertEqual(page.count('<div class="card '), 1)                          # one card for the norm rule
        self.assertIn("<tr><th>parts</th>", page)
        self.assertIn("applies_to: integrator", page)


if __name__ == "__main__":
    unittest.main()
