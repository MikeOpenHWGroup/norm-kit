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
"""Regression tests for norm-rules's table_rows.py: the keys of docs/terminology.md, and the location's path.

Run from the project directory:  python3 -m unittest discover -v tests

The skeletons use norm_rule_id, derivation and note (not the old id, source and notes), and their location names
the source file by its path in the spec tree (below the directory holding .git or build-record.yaml).
"""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
TOOL = ROOT / ".claude" / "skills" / "norm-rules" / "scripts" / "table_rows.py"
SCRATCH = ROOT / "tmp" / "tests" / "table_rows"
ADOC = """= Test

[[things]]
== Things

[[thing-table]]
.Things
[options="header"]
|===
|Code |Name
|1 |One
|2 |Two +
Deux
|===
"""


def run(source, *extra):
    p = subprocess.run([sys.executable, "-I", str(TOOL), str(source), "thing-table", "--heading-id", "things",
                        "--heading", "Things", *extra], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


class TestTableRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)

    def tree(self, name, marker):
        """A spec tree tmp/tests/table_rows/<name> with its marker (.git directory or build-record.yaml), holding
        docs/source/things.adoc."""
        top = SCRATCH / name
        src = top / "docs" / "source" / "things.adoc"
        src.parent.mkdir(parents=True)
        src.write_text(ADOC)
        if marker == ".git":
            (top / ".git").mkdir()
        elif marker:
            (top / marker).write_text("generated: test\n")
        return src

    def skeletons(self, source, *extra):
        status, out, err = run(source, *extra)
        self.assertEqual(status, 0, err)
        return yaml.safe_load(out)

    def test_terminology_keys(self):
        rules = self.skeletons(self.tree("keys", "build-record.yaml"))
        self.assertEqual([r["text_rendered"] for r in rules], ["1 | One", "2 | Two Deux"])
        for r in rules:
            self.assertEqual(r["norm_rule_id"], "TODO")
            self.assertEqual(r["derivation"], "table")
            self.assertNotIn("id", r)
            self.assertNotIn("source", r)
            self.assertNotIn("notes", r)

    def test_location_in_generated_tree(self):
        rules = self.skeletons(self.tree("generated", "build-record.yaml"))
        self.assertEqual(rules[0]["location"], "docs/source/things.adoc § things (Things), table thing-table")

    def test_location_in_clone(self):
        rules = self.skeletons(self.tree("clone", ".git"))
        self.assertTrue(rules[0]["location"].startswith("docs/source/things.adoc § "), rules[0]["location"])

    def test_source_path_wins(self):
        rules = self.skeletons(self.tree("override", "build-record.yaml"), "--source-path", "src/x.adoc")
        self.assertTrue(rules[0]["location"].startswith("src/x.adoc § "), rules[0]["location"])

    def test_note_key_on_stacked_rows(self):
        src = self.tree("stacked", "build-record.yaml")
        src.write_text(ADOC.replace("|2 |Two +\nDeux", "|2 +\n3 |Two +\nThree"))
        rules = self.skeletons(src)
        stacked = [r for r in rules if "note" in r]
        self.assertEqual(len(stacked), 2)
        self.assertTrue(stacked[0]["note"].startswith("Stacked row: value line 1 of 2"))

    @unittest.skipUnless((ROOT / "adoc-out" / "cv32e40p" / "build-record.yaml").is_file(), "needs adoc-out/cv32e40p")
    def test_cv32e40p_conversion(self):
        src = ROOT / "adoc-out" / "cv32e40p" / "docs" / "source" / "exceptions_interrupts.adoc"
        p = subprocess.run([sys.executable, "-I", str(TOOL), str(src), "exceptions-1", "--heading-id", "exceptions",
                            "--heading", "Exceptions"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        rules = yaml.safe_load(p.stdout)
        self.assertTrue(rules)
        self.assertTrue(rules[0]["location"].startswith("docs/source/exceptions_interrupts.adoc § exceptions"))


if __name__ == "__main__":
    unittest.main()
