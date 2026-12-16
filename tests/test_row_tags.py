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
"""Regression tests for row norm rule tags: an anchor in the first cell of a table row covers the whole row.

Run from the project directory:  python3 -m unittest discover -v tests

The cases follow what docs-resources' normative-rules/tags.rb accepts and refuses (commit 3972b0fd, December 2026).
They need no clone: TestModel covers normtags.py, TestCompare compare_tags.py, TestEdits apply_edits.py, TestBuildText
the text comparison of build_check.py, and TestTree the source files that pr_check.py reads.
"""
import contextlib
import io
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
sys.path.insert(0, str(ROOT / "tools"))
import normtags  # noqa: E402

sys.path.insert(0, str(ROOT / ".claude" / "skills" / "tag-pr" / "scripts"))
import apply_edits  # noqa: E402
import build_check  # noqa: E402
import pr_check  # noqa: E402

sys.path.insert(0, str(ROOT / ".claude" / "skills" / "tag-compare" / "scripts"))
import compare_tags  # noqa: E402

SCRATCH = ROOT / "tmp" / "tests" / "row_tags"
FIELDS = """== Section

[cols="1,3,1,1",options="header"]
|===
|Field |Description |Access |Reset
|[[norm:r_en_acc_rst]]en |[#norm:r_en_op]#If 1, it is on.# |WARL |0
// a comment between rows | with a bar
|[[norm:r_mode_acc_rst]]mode
a|The mode.

A second paragraph.
|R |1
|===
"""


def table(body, cols=None):
    return "== S\n\n" + (f'[cols="{cols}"]\n' if cols else "") + f"|===\n{body}\n|===\n"


def scratch(name):
    d = SCRATCH / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    return d


class TestModel(unittest.TestCase):
    def rows(self, raw):
        return {t["name"]: t["text"] for t in normtags.Source(raw).tags if t["form"] == "row"}

    def problem(self, raw):
        src = normtags.Source(raw)
        self.assertEqual(src.row_tags, [])
        return {n: reason for n, (_, reason) in src.row_problems.items()}

    def test_text_is_the_row(self):
        self.assertEqual(self.rows(FIELDS), {
            "norm:r_en_acc_rst": "|en |If 1, it is on. |WARL |0",
            "norm:r_mode_acc_rst": "|mode a|The mode. A second paragraph. |R |1"})
        self.assertEqual(normtags.midline_anchors(FIELDS), [])

    def test_without_cols_the_first_line_gives_the_columns(self):
        self.assertEqual(self.rows(table("|A |B\n\n|[[norm:x]]a |b\n|c |d")), {"norm:x": "|a |b"})

    def test_repeated_columns_and_escaped_bar(self):
        self.assertEqual(self.rows(table("|[[norm:x]]a \\| b |c |d\n|e |f |g", "3*")), {"norm:x": "|a \\| b |c |d"})

    def test_not_in_the_first_cell(self):
        self.assertIn("first cell", self.problem(table("|a |[[norm:x]]b", "1,1"))["norm:x"])

    def test_row_spans(self):
        self.assertIn("row span", self.problem(table(".2+|[[norm:x]]span |one\n|two", "1,1"))["norm:x"])
        self.assertIn("row span", self.problem(table(".2+|span |one\n|[[norm:x]]two", "1,1"))["norm:x"])

    def test_rows_that_share_a_line(self):
        self.assertIn("new line", self.problem(table("|[[norm:x]]a |b |c |d", "1,1"))["norm:x"])

    def test_row_after_a_finished_row_span(self):
        raw = table(".2+|span |one\n|two\n|[[norm:x]]a |b", "1,1")
        self.assertEqual(self.rows(raw), {"norm:x": "|a |b"})

    def test_anchor_line_in_an_asciidoc_cell_is_not_a_row_tag(self):
        src = normtags.Source(table("a|[[norm:x]]\nText.\n|b", "1,1"))
        self.assertEqual((src.row_tags, src.row_problems), ([], {}))

    def test_list_item_anchor_is_still_midline(self):
        self.assertEqual(normtags.midline_anchors("* [[norm:x]] item\n"), [("norm:x", 1)])

    def test_an_anchor_before_an_existing_one_hides_it(self):
        def hidden(cell):
            return normtags.hidden_ids(table(f"|{cell} |b", "1,1"))
        self.assertEqual(hidden("[[norm:x]][[old]] a"), [("norm:x", "old", 5)])
        self.assertEqual(hidden("[[norm:x]] [[old,Old]] a"), [("norm:x", "old", 5)])
        self.assertEqual(hidden("[[old]][[norm:x]] a"), [])
        self.assertEqual(self.rows(table("|[[old]][[norm:x]] a |b", "1,1")), {"norm:x": "|[[old]] a |b"})

    def test_prose_is_unchanged_by_row_tags(self):
        bare = FIELDS.replace("[[norm:r_en_acc_rst]]", "").replace("[[norm:r_mode_acc_rst]]", "")
        self.assertEqual(normtags.prose(FIELDS), normtags.prose(bare))


class TestCompare(unittest.TestCase):
    def compare(self, quotes):
        work = scratch("compare")
        (work / "main.adoc").write_text(FIELDS)
        rules = [{"norm_rule_id": f"X-{n:02}", "text": q, "location": "main.adoc § _section (Section)",
                  "derivation": "table", "strength": "required"} for n, q in enumerate(quotes, 1)]
        (work / "rules.yaml").write_text(yaml.safe_dump({"run": {}, "norm_rules": rules}))
        tags, without, problems, _, _ = compare_tags.derive("main.adoc", work / "rules.yaml", work)
        self.assertEqual(problems, [])
        return {t["norm_rule_tag"]: (t["relation"], t["norm_rule_ids"]) for t in tags}, without

    def test_whole_row_is_same(self):
        tags, _ = self.compare(["|mode\na|The mode.\n\nA second paragraph.\n|R |1"])
        self.assertEqual(tags["r_mode_acc_rst"], ("same", ["X-01"]))

    def test_access_and_reset_are_split_and_the_tagged_sentence_is_not(self):
        tags, without = self.compare(["If 1, it is on.", "|WARL", "|0"])
        self.assertEqual(tags["r_en_op"], ("same", ["X-01"]))
        self.assertEqual(tags["r_en_acc_rst"], ("split", ["X-02", "X-03"]))
        self.assertEqual(without, [])

    def test_untagged_description_belongs_to_the_row(self):
        tags, _ = self.compare(["A second paragraph.", "|R |1"])
        self.assertEqual(tags["r_mode_acc_rst"], ("split", ["X-01", "X-02"]))


class TestEdits(unittest.TestCase):
    BARE = FIELDS.replace("[[norm:r_mode_acc_rst]]", "")

    def test_derive_then_apply(self):
        ops = apply_edits.derive(self.BARE, FIELDS)
        self.assertEqual([op.get("tag") for op in ops], ["r_mode_acc_rst"])
        self.assertIn("row", ops[0])
        self.assertEqual(apply_edits.apply_file(self.BARE, ops, "x"), FIELDS)

    def test_untag(self):
        self.assertEqual(apply_edits.apply_op(FIELDS, {"untag": "r_mode_acc_rst"}), self.BARE)

    def test_refused_where_it_cannot_cover_a_row(self):
        for text, reason in (("The mode.", "first cell"), ("Section", "not in a table cell")):
            with self.subTest(text=text), self.assertRaisesRegex(apply_edits.EditError, reason):
                apply_edits.apply_op(self.BARE, {"tag": "y", "row": text})

    def test_refused_before_an_existing_anchor(self):
        text = table("|[[old]] name |b", "1,1")
        with self.assertRaisesRegex(apply_edits.EditError, "hide the ID old"):
            apply_edits.apply_op(text, {"tag": "y", "row": "[[old]] name"})
        self.assertIn("|[[old]][[norm:y]] name |b", apply_edits.apply_op(text, {"tag": "y", "row": " name |b"}))


class TestBuildText(unittest.TestCase):
    def test_row_text_with_its_header(self):
        rb = '[cols="1,1",separator=|]\n|===\n|Field |Access\n\n|en |WARL\n|==='
        self.assertEqual(build_check.same_text("row", "|en |WARL", rb), 1.0)
        self.assertLess(build_check.same_text("row", "|mode |WARL", rb), 0.9)

    def test_attribute_lines_and_references_do_not_count(self):
        self.assertEqual(build_check.same_text("paragraph", "|a |{ge} 1", '[%header,cols="1,1"]\n|===\n|a |≥ 1\n|==='), 1.0)

    def compare(self, text):
        work = scratch("build")
        (work / "src").mkdir()
        (work / "build").mkdir()
        (work / "src" / "a.adoc").write_text(table("|[[norm:x]]a |b", "1,1"))
        (work / build_check.TAGS_JSON).write_text('{"tags": {"norm:x": "%s"}}' % text)
        return build_check.compare(work, None, io.StringIO())

    def test_a_converter_without_row_tags_is_an_error(self):
        self.assertEqual(self.compare("|a |b"), [])
        self.assertEqual(self.compare(""), ["tags.rb gives the row norm rule tag norm:x no text"])


class TestTree(unittest.TestCase):
    def local(self, files_old, files_new):
        """pr_check.py local over two sets of files, with git simulated."""
        work = scratch("tree")
        for name, text in files_new.items():
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            (work / name).write_text(text)
        new_tree, old_tree = pr_check.Tree(work), pr_check.Tree(work, "base")
        old_tree._all, old_tree._cache = sorted(files_old), dict(files_old)
        old_tree.read = files_old.get
        args = mock.Mock(clone=str(work), rev=None, base=None, allow_remove=False, allow_text=False)
        out = io.StringIO()
        with mock.patch.object(pr_check, "resolve_base", return_value="base"), \
                mock.patch.object(pr_check, "changed_files", return_value=sorted(files_new)), \
                mock.patch.object(pr_check, "Tree", side_effect=[old_tree, new_tree]), contextlib.redirect_stdout(out):
            status = pr_check.cmd_local(args)
        return status, out.getvalue()

    def test_a_row_tag_is_accepted_and_a_bad_one_is_an_error(self):
        old = {"docs/a.adoc": table("|a |b", "1,1")}
        status, out = self.local(old, {"docs/a.adoc": table("|[[norm:x]]a |b", "1,1")})
        self.assertEqual(status, 0, out)
        self.assertIn("+ norm:x (row, line 5): |a |b", out)
        status, out = self.local(old, {"docs/a.adoc": table("|a |[[norm:x]]b", "1,1")})
        self.assertEqual(status, 1, out)
        self.assertIn("cannot cover its table row: a row norm rule tag must be in the first cell", out)
        self.assertNotIn("is not on a line of its own", out)

    def test_hiding_an_existing_id_is_an_error(self):
        old = {"docs/a.adoc": table("|[[old]] a |b", "1,1")}
        status, out = self.local(old, {"docs/a.adoc": table("|[[norm:x]][[old]] a |b", "1,1")})
        self.assertEqual(status, 1, out)
        self.assertIn("hides the ID old", out)
        self.assertEqual(self.local(old, {"docs/a.adoc": table("|[[old]][[norm:x]] a |b", "1,1")})[0], 0)

    def test_a_spec_without_src_is_read_whole(self):
        work = scratch("whole")
        for name in ("docs/a.adoc", "b.adoc"):
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            (work / name).write_text("x\n")
        self.assertEqual(pr_check.Tree(work).files(), ["b.adoc", "docs/a.adoc"])
        (work / "src").mkdir()
        (work / "src" / "c.adoc").write_text("x\n")
        self.assertEqual(pr_check.Tree(work).files(), ["src/c.adoc"])

    def test_riscv_naming_rules_need_the_riscv_guide(self):
        old, new = {"docs/a.adoc": "Text.\n"}, {"docs/a.adoc": "[[norm:Bad__Name]]\nText.\n"}
        self.assertNotIn("new name", self.local(old, new)[1])
        guide = {"tagging_normative_rules.adoc": "= Guide\n"}
        self.assertIn("new name norm:Bad__Name", self.local({**old, **guide}, {**new, **guide})[1])


if __name__ == "__main__":
    unittest.main()
