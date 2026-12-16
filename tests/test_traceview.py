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
"""Regression tests for tools/traceview.py (a source file's text with its norm rules marked on it).

Run from the project directory:  python3 -m unittest discover -v tests
Uses a small RST fixture in tmp/tests/traceview/.
"""
import re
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
import reanchor  # noqa: E402
import traceview  # noqa: E402

SCRATCH = ROOT / "tmp" / "tests" / "traceview"
SOURCE = "docs/source/s.rst"

RST = """\
.. _alpha_sec:

Alpha
=====

The unit **must** reset ``x`` to 0. Nobody quotes this sentence.

Nor this paragraph.

.. note::

   A note is never listed as uncovered.
"""

RULES = """\
run:
  spec_commit: "0123456789abcdef0123456789abcdef01234567"
  spec_tree_clean: true
  source: "docs/source/s.rst"
norm_rules:
- norm_rule_id: T-alpha_sec-01
  text: "The unit **must** reset ``x`` to 0."
  text_rendered: "The unit must reset `x` to 0."
  location: "docs/source/s.rst § alpha_sec (Alpha)"
  strength: required
- norm_rule_id: T-alpha_sec-02
  text: "Not in the source."
  text_rendered: "Not in the source."
  location: "docs/source/s.rst § alpha_sec (Alpha)"
  strength: required
  excluded: untestable
"""


class TestTraceview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        (SCRATCH / "docs/source").mkdir(parents=True)
        (SCRATCH / SOURCE).write_text(RST)
        doc = yaml.safe_load(RULES)
        blocks = reanchor.read_blocks(SCRATCH, SOURCE, None)
        for b in blocks:
            b["display"] = reanchor.flat(b["text"])
        cls.html = traceview.page(doc, blocks, "rules.yaml", SCRATCH, {
            "repo": "owner/name", "published": "https://example.org/{stem}.html#{id}"})

    def test_quote_marked_with_code(self):
        self.assertIn('<span class="q rule">The unit must reset </span><span class="q rule"><code>x</code></span>',
                      self.html)
        self.assertIn('href="#T-alpha_sec-01"', self.html)

    def test_links(self):
        self.assertIn("https://example.org/s.html#alpha-sec", self.html)                 # docutils ID of the label
        self.assertIn("https://github.com/owner/name/blob/0123456789abcdef0123456789abcdef01234567/"
                      "docs/source/s.rst#L6", self.html)

    def test_missing_quote_listed(self):
        self.assertIn("Quotes not found in the source", self.html)
        self.assertIn("not found in the source", self.html)

    def test_uncovered(self):
        listed = re.search(r'<h2 id="uncovered">.*', self.html, re.S).group(0)
        self.assertIn("Nor this paragraph.", listed)
        self.assertNotIn("A note is never listed", listed)
        self.assertNotIn("Nobody quotes", listed)        # its block holds a quote

    def test_overlapping_quotes_are_nested_top_kind_innermost(self):
        """T1: a piece a kept norm rule and a restatement both cover is wrapped by both, the kept norm rule inside."""
        rule = {"kind": "rule", "id": "T-a-01", "start": 0, "end": 9, "rule": {}, "q": {}}
        rest = {"kind": "restatement", "id": "T-a-02", "start": 4, "end": 14, "rule": {}, "q": {}}
        out = traceview.render_text("abcd efgh ijkl", [rule, rest])
        self.assertIn('<span class="q rule">abcd</span>', out)
        self.assertIn('<span class="q restatement"><span class="q rule"> efgh</span></span>', out)
        self.assertIn('<span class="q restatement"> ijkl</span>', out)

    def test_legend_switches(self):
        """T1: one labelled checkbox per kind, checked by default, and the CSS that hides each kind."""
        for kind in ("rule", "excluded", "restatement", "clause", "tag"):
            self.assertRegex(self.html, rf'<label><input type="checkbox" id="show-{kind}" data-kind="{kind}" '
                                        rf'checked> <span class="swatch {kind}">')
            self.assertIn(f"main.off-{kind} ", self.html)
        self.assertIn('data-show="all"', self.html)
        self.assertIn('data-show="none"', self.html)
        self.assertIn('main.off-excluded .card.excluded', self.html)
        self.assertIn('<div class="card excluded" id="T-alpha_sec-02">', self.html)    # the card the switch hides
        self.assertIn("<script>", self.html)

    def test_help_box(self):
        self.assertIn('<details class="help" id="help" open><summary>How to read this page</summary>', self.html)


ADOC = """\
== Alpha

[#norm:a_unused]#`x` is not used.# Not tagged.

[[norm:a_list]]
--
Upon reset:

* `y` is 0
--

[cols="1,2"]
|===
|`z` |`C` = 0: [#norm:a_tie]#Tie to 0.#
|===
"""


def adoc_blocks():
    """Blocks as tools/adocblocks.py gives them for ADOC (written by hand: the adapter needs Docker)."""
    def b(kind, source, text, cells=None):
        return {"kind": kind, "anchor": "_alpha", "informative": False, "source": source, "text": text,
                "display": text, "cells": cells}
    return [b("heading", "Alpha", "Alpha"),
            b("paragraph", "[#norm:a_unused]#`x` is not used.# Not tagged.", "`x` is not used. Not tagged."),
            b("paragraph", "Upon reset:", "Upon reset:"),
            b("list_item", "`y` is 0", "`y` is 0"),
            b("table_row", "`z` | `C` = 0: [#norm:a_tie]#Tie to 0.#", "`z` | `C` = 0: Tie to 0.",
              ["`z`", "`C` = 0: [#norm:a_tie]#Tie to 0.#"])]


class TestTags(unittest.TestCase):
    """Norm rule tags drawn on the text, placed by position, with the comparison's relation and the norm rules'
    norm rule tags."""

    @classmethod
    def setUpClass(cls):
        cls.blocks = adoc_blocks()
        cls.marks, cls.unplaced, cls.tags = traceview.place_tags(cls.blocks, ADOC)

    def span(self, i, name):
        m = [t for t in self.marks.get(i, []) if t["tag"] == name]
        return self.blocks[i]["display"][m[0]["start"]:m[0]["end"]] if m else None

    def test_inline_tag_covers_its_sentence_only(self):
        self.assertEqual(self.span(1, "a_unused"), "`x` is not used.")

    def test_open_block_tag_covers_lead_in_and_list(self):
        self.assertEqual(self.span(2, "a_list"), "Upon reset:")
        self.assertEqual(self.span(3, "a_list"), "`y` is 0")
        self.assertEqual([t["first"] for t in self.marks[2] + self.marks[3]], [True, False])

    def test_tag_in_table_cell_leaves_the_condition_out(self):
        self.assertEqual(self.span(4, "a_tie"), "Tie to 0.")
        self.assertEqual(self.unplaced, [])

    def test_page_with_comparison(self):
        doc = {"run": {"source": "s.adoc"}, "norm_rules": [
            {"norm_rule_id": "T-a-01", "text": "`x` is not used.", "text_rendered": "`x` is not used.",
             "location": "s.adoc § _alpha (Alpha)", "strength": "required"},
            {"norm_rule_id": "T-a-02", "text": "Not tagged.", "text_rendered": "Not tagged.",
             "location": "s.adoc § _alpha (Alpha)", "strength": "required"}]}
        comparison = {"norm_rule_tags": [{"norm_rule_tag": "a_unused", "form": "inline", "norm_rule_ids": ["T-a-01"],
                                    "relation": "same",
                                "note": "one to one"}],
                      "norm_rules_without_norm_rule_tags": [{"norm_rule_id": "T-a-02", "note": "a gap"}]}
        page = traceview.page(doc, adoc_blocks(), "rules.yaml", Path("."), {}, ADOC, comparison)
        self.assertIn('title="norm:a_unused (same)"', page)
        self.assertIn('<th>Norm rule IDs</th>', page)                                    # as in the DV plans
        self.assertIn('<a href="#tag-a_unused">norm:a_unused</a> (same)', page)        # on T-a-01's card
        self.assertIn('<span class="missing">no norm rule tag</span>', page)            # on T-a-02's card
        untagged = re.search(r'<h2 id="untagged">.*?</ul>', page, re.S).group(0)
        self.assertIn("T-a-02", untagged)
        self.assertNotIn("T-a-01", untagged)

    def test_table_rows_link_back_to_the_text(self):
        """Each placed norm rule tag's row links to its label in the text (id src-<name>), once per norm rule tag."""
        doc = {"run": {"source": "s.adoc"}, "norm_rules": []}
        page = traceview.page(doc, adoc_blocks(), "rules.yaml", Path("."), {}, ADOC)
        table = re.search(r'<table class="tagtable">.*?</table>', page, re.S).group(0)
        for t in self.tags:
            self.assertIn(f'<a href="#src-{t["name"]}"', table)
            self.assertEqual(page.count(f'id="src-{t["name"]}"'), 1, t["name"])

    def test_unplaced_tag_row_has_no_link(self):
        unplaced = [{"name": "gone", "form": "inline"}]
        out = traceview.tags_section(unplaced, unplaced, {}, None)
        self.assertIn("not placed on the text", out)
        self.assertNotIn('href="#src-gone"', out)


class TestAdapterText(unittest.TestCase):
    """The text that tools/adocblocks.py gives, on which the trace view looks for the quotes."""

    def test_zero_width_joiners_are_dropped(self):
        import adocblocks
        self.assertEqual(adocblocks.text_of("<code>x0</code>&#8205;&#8211;&#8205;<code>x15</code>"), "`x0`\u2013`x15`")

    def test_attributes_defined_in_the_body(self):
        """As the RISC-V ISA manual defines endash: in an included file, after the document's header."""
        import adocblocks
        if not shutil.which("docker") or subprocess.run(["docker", "image", "inspect", adocblocks.IMAGE],
                                                        capture_output=True).returncode:
            self.skipTest(f"needs Docker with the image {adocblocks.IMAGE}")
        spec = support.SCRATCH / "body_attributes"
        support.write(spec, {
            "src/book.adoc": "= Book\n\ninclude::symbols.adoc[]\n\ninclude::a.adoc[]\n",
            "src/symbols.adoc": ":endash: &#8205;&#8211;&#8205;\n:later: one\n",
            "src/a.adoc": "[[a]]\n== A\n\nRegisters `x0`{endash}``x15``.\n\n* Item {later}.\n\n:later: two\n\n"
                          "Then {later}.\n\n|===\n|Cell {later}\n|===\n"})
        texts = [b["text"] for b in adocblocks.read(spec, "src/a.adoc", "src/book.adoc")["blocks"]]
        self.assertEqual(texts, ["A", "Registers `x0`\u2013`x15`.", "Item one.", "Then two.", "Cell two"])


if __name__ == "__main__":
    unittest.main()
