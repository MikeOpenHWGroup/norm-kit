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
"""Regression tests for tools/reanchor.py (moving a norm rules file onto a new version of its source).

Run from the project directory:  python3 -m unittest discover -v tests

TestReanchor uses a small RST fixture in tmp/tests/reanchor/ with one quote of each status. TestSleepOnAdoc moves
the RST norm rules file (tests/data/cv32e40p-sleep-rst.yaml) onto the AsciiDoc conversion in adoc-out/cv32e40p/; it needs
Docker, the cv32e40p clone and adoc-out/, and is skipped without them.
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
sys.path.insert(0, str(ROOT / "tools"))
import reanchor  # noqa: E402

SCRATCH = ROOT / "tmp" / "tests" / "reanchor"
SOURCE = "docs/source/s.rst"

OLD = """\
.. _alpha:

Alpha
=====

The unit **must** reset ``x`` to 0.
The unit holds ``y`` stable.

.. _beta:

Beta
====

Signal ``z`` must be tied to 1.

This sentence will go away completely and leave nothing similar behind.
"""

NEW = """\
.. _alpha:

Alpha
=====

The unit **must** reset ``x`` to 0.

.. _beta:

Beta
====

The unit holds ``y`` stable.

Signal ``z`` must be tied to 0.

A brand new paragraph that says ``w`` must be 1.
"""

RULES = """\
run:
  spec_commit: "0000000000000000000000000000000000000000"
  spec_tree_clean: true
  source: "docs/source/s.rst"
  source_format: rst
  date: "2026-11-11"
norm_rules:
# -------------------------------------------------- § alpha
- norm_rule_id: T-alpha-01
  text: "The unit **must** reset ``x`` to 0."
  text_rendered: "The unit must reset `x` to 0."
  location: "docs/source/s.rst § alpha (Alpha)"
- norm_rule_id: T-alpha-02
  text: "The unit holds ``y`` stable."
  text_rendered: "The unit holds `y` stable."
  location: "docs/source/s.rst § alpha (Alpha)"
# -------------------------------------------------- § beta
- norm_rule_id: T-beta-01
  text: "Signal ``z`` must be tied to 1."
  text_rendered: "Signal `z` must be tied to 1."
  location: "docs/source/s.rst § beta (Beta)"
- norm_rule_id: T-beta-02
  text: "This sentence will go away completely and leave nothing similar behind."
  text_rendered: "This sentence will go away completely and leave nothing similar behind."
  location: "docs/source/s.rst § beta (Beta)"
"""


def write(root, text):
    path = root / SOURCE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


class TestSourceSpan(unittest.TestCase):
    def span(self, text, source, part):
        block = {"norm": text, "flat_source": source}
        start = text.index(part)
        return reanchor.source_span(block, start, start + len(part))

    def test_cross_reference(self):
        self.assertEqual(self.span("see Clock Gating Cell, then `x`", "see <<clock-gating-cell>>, then `x`",
                                   "see Clock Gating Cell, then `x`"), "see <<clock-gating-cell>>, then `x`")

    def test_part_of_block(self):
        self.assertEqual(self.span("see Clock Gating Cell, then `x`", "see <<clock-gating-cell>>, then `x`",
                                   "then `x`"), "then `x`")

    def test_markup_at_the_ends(self):
        self.assertEqual(self.span("A wfi is a nop.", "A *wfi* is a *nop*.", "wfi is a nop"), "*wfi* is a *nop*")

    def test_rst_literal(self):
        self.assertEqual(self.span("If `a` = 0, then `b` is 1.", "If ``a`` = 0, then ``b`` is 1.", "then `b` is 1"),
                         "then ``b`` is 1")


class TestNormTagsStripped(unittest.TestCase):
    """A quote taken from a tagged source never includes the norm rule tag markup (C5: '#' was taken as a closing
    mark)."""

    def test_inline_tag_not_in_quote(self):
        import docblocks
        source = "[#norm:x_unused]#`pulp_clock_en_i` is not used.# [#norm:x_tie]#Tie to 0.#"
        fake = {"blocks": [{"kind": "paragraph", "anchor": "a", "section": "A", "informative": False,
                            "source": source, "text": "`pulp_clock_en_i` is not used. Tie to 0."}]}
        real, docblocks.read = docblocks.read, lambda root, src: fake
        try:
            block = reanchor.read_blocks(Path("."), "x.rst", None)[0]
        finally:
            docblocks.read = real
        for part in ("`pulp_clock_en_i` is not used.", "Tie to 0."):
            start = block["norm"].index(part)
            self.assertEqual(reanchor.source_span(block, start, start + len(part)), part)


class TestTableRowParts(unittest.TestCase):
    """A part quoted by its table row's source lines keeps them (post-E1 (d)): the adapter's table_row block has the
    cells joined with " | " as its source, so source_span would give "2 | Illegal instruction", which check_rules
    does not find in the source."""

    BLOCKS = [
        {"kind": "paragraph", "anchor": "exceptions", "section": "Exceptions", "informative": False,
         "text": "CV32E40P can trigger an exception due to the following exception causes:",
         "source": "CV32E40P can trigger an exception due to the following exception causes:"},
        {"kind": "table_row", "anchor": "exceptions", "section": "Exceptions", "informative": False,
         "text": "2 | Illegal instruction", "source": "2 | Illegal instruction"},
    ]
    RAW = ("CV32E40P can trigger an exception due to the following exception causes:\n\n[cols=\"1,2\"]\n|===\n"
           "|Exception Code |Description\n|2 |Illegal instruction\n|===\n")
    DOC = {"norm_rules": [{
        "norm_rule_id": "T-exceptions-01",
        "text": "CV32E40P can trigger an exception due to the following exception causes:",
        "text_rendered": "CV32E40P can trigger an exception due to the following exception causes:",
        "location": "docs/source/e.adoc § exceptions (Exceptions)",
        "parts": [{"text": "|2 |Illegal instruction", "text_rendered": "2 | Illegal instruction"}]}]}

    def results(self, raw):
        blocks = [dict(b) for b in self.BLOCKS]
        for b in blocks:
            b["norm"] = reanchor.norm(b["text"])
            b["flat_source"] = reanchor.flat(b["source"])
        doc = yaml.safe_load(yaml.safe_dump(self.DOC))
        return {r["label"]: r for r in reanchor.reanchor(doc, blocks, blocks, "docs/source/e.adoc",
                                                         "docs/source/e.adoc", 0.75, reanchor.flat(raw))}

    def test_table_row_part_keeps_its_source_lines(self):
        r = self.results(self.RAW)["T-exceptions-01 part 1"]
        self.assertEqual(r["status"], "unchanged")
        self.assertEqual(r["new_text"], "|2 |Illegal instruction")

    def test_lead_in_still_from_source(self):
        r = self.results(self.RAW)["T-exceptions-01"]
        self.assertEqual(r["new_text"], "CV32E40P can trigger an exception due to the following exception causes:")

    def test_row_not_in_new_source(self):
        """When the row's source lines are not in the new source as written, the text comes from the block, as
        before, for review."""
        r = self.results(self.RAW.replace("|2 |Illegal", "| 2 | Illegal"))["T-exceptions-01 part 1"]
        self.assertEqual(r["new_text"], "2 | Illegal instruction")


class TestReanchor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        cls.old, cls.new = SCRATCH / "old", SCRATCH / "new"
        write(cls.old, OLD)
        write(cls.new, NEW)
        cls.rules = SCRATCH / "rules.yaml"
        cls.rules.write_text(RULES)
        cls.doc = yaml.safe_load(RULES)
        cls.old_blocks = reanchor.read_blocks(cls.old, SOURCE, None)
        cls.new_blocks = reanchor.read_blocks(cls.new, SOURCE, None)
        cls.results = reanchor.reanchor(cls.doc, cls.old_blocks, cls.new_blocks, SOURCE, SOURCE, 0.75)
        cls.status = {r["label"]: r for r in cls.results}

    def test_statuses(self):
        self.assertEqual({k: r["status"] for k, r in self.status.items()},
                         {"T-alpha-01": "unchanged", "T-alpha-02": "moved", "T-beta-01": "edited",
                          "T-beta-02": "gone"})

    def test_moved_location(self):
        self.assertEqual(self.status["T-alpha-02"]["new_location"], "docs/source/s.rst § beta (Beta)")

    def test_edited_proposal(self):
        r = self.status["T-beta-01"]
        self.assertEqual(r["new_rendered"], "Signal `z` must be tied to 0.")
        self.assertEqual(r["new_text"], "Signal ``z`` must be tied to 0.")

    def test_not_in_old(self):
        doc = yaml.safe_load(RULES)
        doc["norm_rules"][0]["text_rendered"] = "Nothing like this is in the source."
        results = reanchor.reanchor(doc, self.old_blocks, self.new_blocks, SOURCE, SOURCE, 0.75)
        self.assertEqual(results[0]["status"], "not-in-old")

    def test_uncovered(self):
        extra = reanchor.uncovered(self.old_blocks, self.new_blocks, self.results)
        texts = {self.new_blocks[j]["text"]: fragments for j, fragments in extra}
        self.assertEqual(texts, {"A brand new paragraph that says `w` must be 1.":
                                 ["A brand new paragraph that says `w` must be 1."]})

    def test_out(self):
        out = SCRATCH / "out.yaml"
        reanchor.write_out(self.rules, out, yaml.safe_load(RULES), self.results, self.new, SOURCE)
        text = out.read_text()
        self.assertIn("# -------------------------------------------------- § beta", text)    # comments kept
        self.assertIn("# Re-anchored by tools/reanchor.py", text)
        rules = {r["norm_rule_id"]: r for r in yaml.safe_load(text)["norm_rules"]}
        self.assertEqual(rules["T-alpha-02"]["location"], "docs/source/s.rst § beta (Beta)")
        self.assertEqual(rules["T-alpha-01"]["text"], "The unit **must** reset ``x`` to 0.")
        self.assertEqual(rules["T-beta-01"]["text"], "Signal ``z`` must be tied to 1.")      # edited: left alone
        run = yaml.safe_load(text)["run"]
        self.assertFalse(run["spec_tree_clean"])                                           # not a git repository
        self.assertEqual(run["spec_commit"], "0" * 40)                                    # kept from the old run
        self.assertEqual(list(run)[:4], ["source", "source_format", "spec_commit", "spec_tree_clean"])
        self.assertEqual(run["date"], "2026-11-11")                                       # other keys kept


def sleep_ok():
    try:
        docker = subprocess.run(["docker", "image", "inspect", "ghcr.io/riscv/riscv-docs-base-container-image:latest"],
                                capture_output=True).returncode == 0
    except FileNotFoundError:
        return False
    record = ROOT / "adoc-out/cv32e40p/build-record.yaml"
    return docker and record.is_file() and "sleep-pilot-tags.edits.yaml" in record.read_text() and \
        (ROOT / "GitHubRepos/openhwfoundation/cv32e40p/master/docs/source/sleep.rst").is_file()


@unittest.skipUnless(sleep_ok(), "needs Docker, the cv32e40p clone, and adoc-out/cv32e40p with the "
                     "norm rule tags of its sleep chapter (not published)")
class TestSleepOnAdoc(unittest.TestCase):
    def test_every_quote_unchanged(self):
        rules = ROOT / "tests/data/cv32e40p-sleep-rst.yaml"     # the RST norm rules file, before C6 moved to AsciiDoc
        doc = yaml.safe_load(rules.read_text())
        old = reanchor.read_blocks(ROOT / "GitHubRepos/openhwfoundation/cv32e40p/master", "docs/source/sleep.rst",
                                   None)
        new = reanchor.read_blocks(ROOT / "adoc-out/cv32e40p", "docs/source/sleep.adoc", "docs/source/index.adoc")
        results = reanchor.reanchor(doc, old, new, "docs/source/sleep.rst", "docs/source/sleep.adoc", 0.75)
        # adoc-out carries the C5 pilot rewording (prs/cv32e40p/sleep-pilot-tags.edits.yaml): only wfi-14's quote
        # ("Upon wake-up `core_sleep_o` is set to 0") is no longer in the text as written.
        self.assertEqual({r["label"] for r in results if r["status"] != "unchanged"}, {"CV32E40P-wfi-14"})
        self.assertEqual({r["status"] for r in results if r["status"] != "unchanged"}, {"edited"})
        out = SCRATCH / "sleep-adoc.yaml"
        reanchor.write_out(rules, out, doc, results, ROOT / "adoc-out/cv32e40p", "docs/source/sleep.adoc")
        written = yaml.safe_load(out.read_text())
        texts = [q.get("text", "") for _, q in reanchor.quotes(written)]
        self.assertEqual([t for t in texts if "#" in t or "norm:" in t], [])          # no norm rule tag markup
        run = written["run"]                                                         # a generated tree's record
        self.assertEqual(run["spec_tree"]["build_record"], "adoc-out/cv32e40p/build-record.yaml")
        self.assertEqual(run["spec_tree"]["base_commit"], "b353438ff469c030c89f6804f3b24a2852880e8b")
        self.assertIn("prs/cv32e40p/sleep-pilot-tags.edits.yaml", [e["file"] for e in run["spec_tree"]["edits"]])
        self.assertNotIn("spec_commit", run)
        self.assertNotIn("spec_tree_clean", run)
        self.assertEqual(len(run["source_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
