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
"""Regression tests for tools/termcheck.py: the short forms of docs/terminology.md, principle 2 (D4c).

Run from the project directory:  python3 -m unittest discover -v tests

The tests write small Markdown and Python files into tmp/tests/termcheck/ and check what is and is not reported,
and that the live prose files are clean.
"""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
TOOL = ROOT / "tools" / "termcheck.py"
SCRATCH = ROOT / "tmp" / "tests" / "termcheck"

sys.path.insert(0, str(ROOT / "tools"))
import termcheck  # noqa: E402


def findings(name, text):
    SCRATCH.mkdir(parents=True, exist_ok=True)
    path = SCRATCH / name
    path.write_text(text)
    return [(n, msg.split("'")[1]) for _, n, _, msg, _ in termcheck.check_file(path, termcheck.load_allow())]


class TestShortForms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)

    def test_each_short_form_is_reported(self):
        found = findings("short.md", "A rule.\nThe tags.\nA rules file.\nA norm tag.\nThe normative rules.\n")
        self.assertEqual(found, [(1, "rule"), (2, "tags"), (3, "rules file"), (4, "norm tag"),
                                 (5, "normative rules")])

    def test_full_terms_are_not_reported(self):
        text = "A norm rule, its norm rule tag, and the norm rules file; the norm rules and norm rule tags.\n"
        self.assertEqual(findings("full.md", text), [])

    def test_markdown_code_comments_links_quotes_and_names(self):
        text = ("```yaml\nrules: []\n```\n"
                "The `rules` key, [a link](rules/x.md), \"the following rules apply\", 'tag',\n"
                "<!-- a rule in a comment -->\n"
                "the tag-compare, tags.rb, rules/ and norm_rules/unpriv/rules.yaml.\n")
        self.assertEqual(findings("skipped.md", text), [])

    def test_markdown_link_text_is_checked(self):
        self.assertEqual(findings("link.md", "See [the rule](x.md).\n"), [(1, "rule")])

    def test_python_reads_comments_and_strings_only(self):
        text = ('rules = []  # every rule\n'
                'KEY = "tags"\n'
                'RX = r"\\brule\\b"\n'
                'msg = f"{rules}: one tag"\n'
                'html = f\'<a class="tag" href="#tag-{x}">x</a>\'\n'
                'css = ".q.rule { color: var(--rule); }"\n')
        self.assertEqual(findings("code.py", text), [(1, "rule"), (4, "tag")])

    def test_allowlist(self):
        text = "The standing rules. It tags nothing. A git tag. HTML tags.\n"
        self.assertEqual(findings("allowed.md", text), [])

    def test_allowlist_for_one_file_only(self):
        # allowed in tag-compare's SKILL.md only
        self.assertEqual(findings("other.md", "Compare the normative rules extracted\n"),
                         [(1, "normative rules")])

    def test_replaced_names_section_of_the_glossary_is_skipped(self):
        self.assertIn("docs/terminology.md", termcheck.SKIP_SECTION)


class TestLiveFiles(unittest.TestCase):
    def test_live_prose_is_clean(self):
        p = subprocess.run([sys.executable, "-I", str(TOOL)], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
