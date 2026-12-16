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
"""Regression tests for tools/docblocks.py, the reStructuredText adapter of norm-rules.

Run from the project directory:  python3 -m unittest discover -v tests

The fixture tests write small .rst files into tmp/tests/docblocks/. The manual tests read the CV32E40P User Manual
checkout GitHubRepos/openhwfoundation/cv32e40p/master (read-only).
"""
import importlib.util
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
sys.path.insert(0, str(ROOT / "tools"))
import docblocks  # noqa: E402

SCRATCH = ROOT / "tmp" / "tests" / "docblocks"
MANUAL = ROOT / "GitHubRepos" / "openhwfoundation" / "cv32e40p" / "master"
MANUAL_COMMIT = "b353438ff469c030c89f6804f3b24a2852880e8b"      # the counts below are of this version
CHECK_RULES = ROOT / ".claude" / "skills" / "norm-rules" / "scripts" / "check_rules.py"

FIXTURE = """\
..
   A licence comment: not in the blocks.

.. _top_label:

Top Title
=========

Source File: :file:`rtl/top.sv`

See :ref:`second` and :numref:`Signals table`, or :ref:`the other one <second>`.

.. table:: Signals table
  :name: Signals table
  :widths: 30 70

  +-------------+-------------------------+
  | **Signal**  | **Description**         |
  +=============+=========================+
  | ``a_i``     | First case:             |
  |             |                         |
  |             | ``a_i`` must be 0.      |
  |             +-------------------------+
  |             | Second case: anything.  |
  +-------------+-------------------------+

.. note::

   This note is informative.

Unlabelled Section
------------------

 * a list item
   that continues
 * another item

.. only:: USER

   The core shall do something for user mode.

.. code-block:: c
   :linenos:

   int x = 0;

.. _second:

Second
------

The label matches the title.

.. figure:: ../images/x.svg
   :name: x-figure

   **x** caption
"""


def write_fixture(text=FIXTURE, name="fixture.rst"):
    folder = SCRATCH / "docs" / "source"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(text)
    docblocks._index_cache.clear()
    return docblocks.read(SCRATCH, f"docs/source/{name}")


class TestFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        cls.doc = write_fixture()
        cls.blocks = cls.doc["blocks"]

    def kinds(self, kind):
        return [b for b in self.blocks if b["kind"] == kind]

    def test_headings_and_anchors(self):
        self.assertEqual([(b["text"], b["anchor"]) for b in self.kinds("heading")],
                         [("Top Title", "top_label"), ("Unlabelled Section", "unlabelled-section"),
                          ("Second", "second")])

    def test_comments_and_only_blocks_are_not_in_the_blocks(self):
        sources = " ".join(b["source"] for b in self.blocks)
        self.assertNotIn("licence comment", sources)
        self.assertNotIn("user mode", sources)
        self.assertEqual([(d["directive"], d["argument"]) for d in self.doc["dropped"]], [("only", "USER")])

    def test_roles_are_rendered(self):
        para = next(b for b in self.blocks if b["source"].startswith("See "))
        self.assertEqual(para["text"], 'See Second and Table "Signals table", or the other one.')
        self.assertEqual(self.blocks[1]["text"], "Source File: `rtl/top.sv`")
        self.assertEqual(self.doc["messages"], [])

    def test_table_rows_repeat_row_spanning_cells(self):
        self.assertEqual(self.kinds("table_caption")[0]["text"], "Signals table")
        self.assertEqual(self.kinds("table_header")[0]["source"], "**Signal** | **Description**")
        rows = self.kinds("table_row")
        self.assertEqual([r["source"] for r in rows],
                         ["``a_i`` | First case: ``a_i`` must be 0.", "``a_i`` | Second case: anything."])
        self.assertEqual(rows[0]["text"], "`a_i` | First case: `a_i` must be 0.")
        self.assertEqual(rows[1]["cells"], ["``a_i``", "Second case: anything."])

    def test_note_is_informative(self):
        note = next(b for b in self.blocks if "informative." in b["text"])
        self.assertTrue(note["informative"])
        self.assertEqual(note["container"], "note")
        self.assertFalse(any(b["informative"] for b in self.blocks if b is not note))

    def test_list_items_code_and_figures(self):
        self.assertEqual([b["source"] for b in self.kinds("list_item")], ["a list item\nthat continues", "another item"])
        self.assertEqual(self.kinds("code")[0]["text"], "int x = 0;")
        self.assertEqual(self.kinds("figure_caption")[0]["text"], "x caption")


@unittest.skipUnless(support.has_commit(MANUAL, MANUAL_COMMIT) and support.git(MANUAL, "rev-parse", "HEAD") == MANUAL_COMMIT,
                     f"needs the clone GitHubRepos/openhwfoundation/cv32e40p/master at commit {MANUAL_COMMIT[:8]}")
class TestManual(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        docblocks._index_cache.clear()
        cls.docs = {p.name: docblocks.read(MANUAL, str(p.relative_to(MANUAL)))
                    for p in sorted((MANUAL / "docs" / "source").glob("*.rst"))}

    def test_every_file_parses_without_errors(self):
        self.assertEqual(len(self.docs), 19)
        for name, doc in self.docs.items():
            errors = [m for m in doc["messages"] if "ERROR" in m or "SEVERE" in m or "unresolved" in m]
            self.assertEqual(errors, [], name)

    def test_only_blocks_are_dropped(self):
        dropped = [(name, d["argument"]) for name, doc in self.docs.items() for d in doc["dropped"]
                   if d["directive"] == "only"]
        self.assertEqual(len(dropped), 9)
        self.assertEqual({a for _, a in dropped}, {"USER", "PMP", "SUPERVISOR"})
        csrs = " ".join(b["source"] for b in self.docs["control_status_registers.rst"]["blocks"])
        self.assertNotIn("ustatus", csrs)

    def test_sleep_counts(self):
        blocks = self.docs["sleep.rst"]["blocks"]
        self.assertEqual([b["anchor"] for b in blocks if b["kind"] == "heading"],
                         ["sleep_unit", "startup-behavior", "wfi", "pulp_cluster"])
        self.assertEqual(len([b for b in blocks if b["kind"] == "table_row"]), 4)
        self.assertEqual(len([b for b in blocks if b["kind"] == "list_item"]), 27)
        self.assertEqual(len([b for b in blocks if b["informative"]]), 1)

    def test_check_rules_reads_the_raw_sources(self):
        spec = importlib.util.spec_from_file_location("check_rules", CHECK_RULES)
        check_rules = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check_rules)
        flat = check_rules.flatten(check_rules.rst_sources(MANUAL, "docs/source/sleep.rst"))
        self.assertIn("If ``core_sleep_o`` = 0, then ``pulp_clock_en_i`` must be 1", flat)
        self.assertIn("``core_sleep_o`` | output | ``COREV_CLUSTER`` = 0: Core is sleeping", flat)
        self.assertNotIn("Licensed under", flat)


if __name__ == "__main__":
    unittest.main()
