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
"""Regression tests for tools/rst2adoc.py (RST -> AsciiDoc) and tools/compare_conversion.py.

Run from the project directory:  python3 -m unittest discover -v tests

The unit tests need nothing else. TestRoundTrip converts a small fixture manual in tmp/tests/rst2adoc/, builds it with
Asciidoctor in the upstream Docker image and compares the two block by block; it is skipped without Docker.
"""
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
sys.path.insert(0, str(ROOT / "tools"))
import rst2adoc  # noqa: E402

SCRATCH = ROOT / "tmp" / "tests" / "rst2adoc"

INDEX = """\
..
   Copyright 2024 Somebody
   SPDX-License-Identifier: Apache-2.0

Fixture Manual
==============

.. toctree::
   :maxdepth: 2

   chapter
   other
"""

CHAPTER = """\
..
   Copyright 2024 Somebody
   SPDX-License-Identifier: Apache-2.0

.. _chap:

Chapter One
===========

Plain text with ``core_sleep_o`` and **bold** and *emphasis* and `cite`, see :ref:`sub` and :numref:`Sig table`.
A formula: lpstart[L] = PC + (uimm << 2) when (a <= b) and x -> y, and rs1[0] * op2[0] + rs1[1] * op2[1] +
rs1[2] * op2[2]; also "\\*name\\*" and 6'b0 and ``irq_i[*]`` and ``a+b``.

.. only:: USER

   Text that is not built.

.. table:: Sig table
  :name: Sig table
  :widths: 30 70

  +-------------+-------------------------+
  | **Signal**  | **Description**         |
  +=============+=========================+
  | ``a_i``     | First case:             |
  |             |                         |
  |             | ``a_i`` must be 0.      |
  |             +-------------------------+
  |             | Second | case.          |
  +-------------+-------------------------+

.. _sub:

Sub Section
-----------

 * a list item
   that continues
 * another item

.. note::

   This note is informative.

Parameters
----------

1. first
2. second
"""

OTHER = """\
Other Chapter
=============

Parameters
----------

See the PULP site (<https://pulp-platform.org>).
"""


class TestEscaping(unittest.TestCase):
    def test_replacements_are_escaped(self):
        self.assertEqual(rst2adoc.escape_text("a <= b -> c ... (C)", False), "a \\<= b \\-> c \\... \\(C)")

    def test_apostrophe_between_letters(self):
        self.assertEqual(rst2adoc.escape_text("6'b0", False), "6\\'b0")

    def test_attribute_reference_is_escaped(self):
        self.assertEqual(rst2adoc.escape_text("{name} and {1, 0}", False), "\\{name} and {1, 0}")

    def test_only_xref_like_angle_brackets(self):
        self.assertEqual(rst2adoc.escape_text("(uimm << 2)", False), "(uimm << 2)")
        self.assertEqual(rst2adoc.escape_text("<<id>>", False), "\\<<id>>")

    def test_paired_marks(self):
        self.assertEqual(rst2adoc.escape_marks('"*name*"'), '"{asterisk}name*"')
        self.assertEqual(rst2adoc.escape_marks("a * b * c"), "a * b * c")      # spaces: never a pair

    def test_pipe_in_table(self):
        self.assertEqual(rst2adoc.escape_text("a | b", True), "a \\| b")

    def test_line_protection(self):
        self.assertEqual(rst2adoc.protect_lines("text\n- not a list"), "text\n{empty}- not a list")
        self.assertEqual(rst2adoc.protect_lines("x = a +\nb"), "x = a {plus}\nb")


class TestConversion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        src = SCRATCH / "rst" / "docs" / "source"
        src.mkdir(parents=True)
        (src / "index.rst").write_text(INDEX)
        (src / "chapter.rst").write_text(CHAPTER)
        (src / "other.rst").write_text(OTHER)
        cls.out = SCRATCH / "adoc" / "docs" / "source"
        cls.report = rst2adoc.Converter(src, cls.out).convert_all()
        cls.chapter = (cls.out / "chapter.adoc").read_text()
        cls.index = (cls.out / "index.adoc").read_text()

    def test_master_includes_chapters(self):
        self.assertIn("= Fixture Manual", self.index)
        self.assertIn("include::chapter.adoc[]\n\ninclude::other.adoc[]", self.index)

    def test_licence_header_gets_copyright_line(self):
        self.assertIn(f"// Copyright 2024 Somebody\n// {rst2adoc.COPYRIGHT}\n// SPDX", self.chapter)

    def test_section_ids_and_levels(self):
        self.assertIn("[[chap]]\n== Chapter One", self.chapter)
        self.assertIn("[[sub]]\n=== Sub Section", self.chapter)

    def test_duplicate_auto_ids_are_prefixed(self):
        self.assertIn("[[chapter-parameters]]\n=== Parameters", self.chapter)
        self.assertTrue(any("auto section ID parameters" in r for r in self.report))

    def test_only_is_dropped_and_reported(self):
        self.assertNotIn("not built", self.chapter)
        self.assertTrue(any("dropped `.. only:: USER`" in r for r in self.report))

    def test_xrefs(self):
        self.assertIn("see <<sub>> and xref:sig-table[xrefstyle=short]", self.chapter)

    def test_inline_markup(self):
        self.assertIn("`core_sleep_o` and *bold* and _emphasis_ and _cite_", self.chapter)
        self.assertIn("`+irq_i[*]+`", self.chapter)
        self.assertIn("`pass:c[a+b]`", self.chapter)

    def test_table(self):
        self.assertIn('[[sig-table]]\n.Sig table\n[cols="30,70",options="header"]\n|===', self.chapter)
        self.assertIn(".2+|`a_i`", self.chapter)
        self.assertIn("|Second \\| case.", self.chapter)

    def test_list_note(self):
        self.assertIn("* a list item\nthat continues\n* another item", self.chapter)
        self.assertIn("[NOTE]\n====\nThis note is informative.\n====", self.chapter)

    def test_angle_bracket_url(self):
        self.assertIn("(&lt;link:https://pulp-platform.org[]>)", (self.out / "other.adoc").read_text())


def docker_ok():
    try:
        p = subprocess.run(["docker", "image", "inspect", "ghcr.io/riscv/riscv-docs-base-container-image:latest"],
                           capture_output=True)
        return p.returncode == 0
    except FileNotFoundError:
        return False


@unittest.skipUnless(docker_ok(), "needs Docker and ghcr.io/riscv/riscv-docs-base-container-image")
class TestRoundTrip(unittest.TestCase):
    def test_fixture_compares_equal(self):
        TestConversion.setUpClass()
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "compare_conversion.py"),
                            str(SCRATCH / "rst"), str(SCRATCH / "adoc")], capture_output=True, text=True)
        out = p.stdout + p.stderr
        # the book title is not a section in AsciiDoc: the only difference
        self.assertIn("- heading       fixture-manual: Fixture Manual", out)
        self.assertIn("total: 1 differing blocks", out)
        self.assertIn("chapter: ", out)
        self.assertIn("section ID renamed (explained): chapter: parameters -> chapter-parameters", out)


class TestAccept(unittest.TestCase):
    """An --accept entry with a text explains only the block with that text; without one, any block of its kind."""

    def setUp(self):
        import compare_conversion
        self.accept = compare_conversion.accept
        self.block = ("paragraph", "wfi", False, "Upon wake-up:")
        self.other = ("paragraph", "wfi", False, "An unrelated new paragraph.")

    def entry(self, **extra):
        return dict(op="+", file="sleep", kind="paragraph", anchor="wfi", reason="r", **extra)

    def test_text_matches_only_its_block(self):
        accepted = [self.entry(text="Upon   wake-up:")]                       # whitespace is normalized
        self.assertTrue(self.accept(accepted, "+", "sleep", self.block, []))
        self.assertFalse(self.accept(accepted, "+", "sleep", self.other, []))

    def test_without_text_matches_any_block_of_its_kind(self):
        accepted = [self.entry()]
        self.assertTrue(self.accept(accepted, "+", "sleep", self.other, []))


if __name__ == "__main__":
    unittest.main()
