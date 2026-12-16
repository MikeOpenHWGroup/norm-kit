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
"""Regression tests for tools/normtags.py and the tag-pr scripts, built from the hypervisor PR history.

Run from the project directory:  python3 -m unittest discover -v tests

Most tests make a small specification in a git repository under tmp/tests/. The tests on the history itself read clones
under GitHubRepos/MikeOpenHWGroup/riscv-isa-manual/ at pinned commits (with --rev and --base), so a later commit on a
branch does not change their result; each is skipped if its clone or commit is not there. No test calls GitHub or Docker.
"""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
SCRIPTS = ROOT / ".claude" / "skills" / "tag-pr" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tools"))
import normtags  # noqa: E402
import pr_check  # noqa: E402

CLONES = ROOT / "GitHubRepos" / "MikeOpenHWGroup" / "riscv-isa-manual"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCRATCH = ROOT / "tmp" / "tests"
MAIN_8FB = "8fb3965fe4b501a6bfa00c34affffcdbdb2c552c"    # main before #3479
MAIN_418 = "418bdc4990ae"                                  # main after #3479 (#3487 too)

# (PR, clone, commit, base, extra options, expected exit status, text the output must contain)
PRS = [
    (3479, "hyp-missing-csr-fields", "9091d302", MAIN_8FB, [], 0, "253 -> 258 norm rule tags (5 added"),
    (3482, "Missing-Normative-rules-in-Tables", "5b6e3157", MAIN_418, [], 1, "IDs removed or renamed: HPrivModes"),
    (3482, "Missing-Normative-rules-in-Tables", "5b6e3157", MAIN_418, ["--allow-remove"], 0, "258 -> 268 norm rule tags"),
    (3495, "hyp-htval-paragraphs", "707890df", MAIN_418, [], 0, "258 -> 260 norm rule tags (2 added"),
    (3497, "hyp-hgatp-vsatp-active", "7fbbce73", MAIN_418, [], 0, "~ norm:vs_stage_speculative_a_bit"),
    (3498, "hyp-mtinst-htinst", "9470a182", MAIN_418, [], 0, "blank lines added or removed"),
    (3506, "hyp-hlvx-mstatush-hfence", "61ec01c4", MAIN_418, [], 0, "258 -> 263 norm rule tags (5 added"),
    (3509, "hyp-lead-in-lists", "84338b0f", MAIN_418, [], 0, "258 -> 262 norm rule tags (4 added"),
    (3510, "hyp-typos", "3b93d7f1", MAIN_418, [], 1, "the wording changed"),
    (3510, "hyp-typos", "3b93d7f1", MAIN_418, ["--allow-text"], 0, "bit in `henvcfg`"),
]


def pr_check_main(args):
    """Run pr_check.py with args; return (exit status, output)."""
    out = io.StringIO()
    old = sys.argv
    sys.argv = ["pr_check.py", *args]
    try:
        with contextlib.redirect_stdout(out):
            try:
                status = pr_check.main()
            except SystemExit as e:
                status = e.code if isinstance(e.code, int) else 2
                print(e.code)
    finally:
        sys.argv = old
    return status, out.getvalue()


def scratch_clone(name, source, rev):
    """A --shared clone of one of the fork's clones, checked out at rev (the branches move)."""
    support.need_commit(CLONES / source, rev)
    dest = SCRATCH / name
    if dest.exists():
        shutil.rmtree(dest)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "-q", "--shared", str(CLONES / source), str(dest)], check=True)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", "--detach", rev], check=True)
    return dest


CHAPTER = "src/priv/a.adoc"
SPEC = {CHAPTER: """\
[[alpha]]
== Alpha

[[norm:a_lead_in]]
The following rules apply:

* The first bit is read-only.
* The second bit is writable.

[[fig-load]]
.Load format
image::load.svg[]

<<fig-load>> shows the format. The hart must hold the `X` bit.

[#norm:a_wr_exception]#Implementations may raise an exception# on an illegal write.

[#norm:a_rd_op]#A read returns the value# last written.

[NOTE]
====
The field always returns the value when read.
====

. The value is copied to a register.
. The upper bits are set to zeros.
""", "src/priv/b.adoc": "[[beta]]\n== Beta\n\n[[norm:b_sz]]\nThe register is 32 bits wide.\n",
        "tagging_normative_rules.adoc": "= Naming rules\n"}


def small_spec(name):
    """A small specification with one commit on main; return (repository, chapter)."""
    repo = support.make_repo(SCRATCH / "pr_check" / name, SPEC)
    return repo, repo / CHAPTER


def edit(path, old, new):
    text = path.read_text()
    assert text.count(old) == 1, f"{old!r} occurs {text.count(old)} times in {path}"
    path.write_text(text.replace(old, new))


class TestNormtags(unittest.TestCase):
    def test_spans_unchanged_by_refactor(self):
        """normtags.Source gives the spans compare_tags.py gave before the code moved (main at 8fb3965f)."""
        support.need_commit(CLONES / "main", MAIN_8FB)
        raw = subprocess.run(["git", "-C", str(CLONES / "main"), "show", f"{MAIN_8FB}:src/priv/hypervisor.adoc"],
                             capture_output=True, text=True, check=True).stdout
        got = {t["name"]: t["text"] for t in normtags.Source(raw).tags}
        want = json.loads((FIXTURES / "hypervisor-8fb3965f-normtags.json").read_text())
        self.assertEqual(got, want)

    def test_prose_ignores_only_tag_markup(self):
        tagged = "Intro.\n\n[[norm:a_op]]\nThe hart does X.\n\nSome [#norm:b_op]#tagged text# here.\n"
        plain = "Intro.\n\nThe hart does X.\n\nSome tagged text here.\n"
        self.assertEqual(normtags.prose(tagged), normtags.prose(plain))
        self.assertNotEqual(normtags.prose(tagged), normtags.prose(plain.replace("does", "did")))

    def test_anchors_and_xrefs(self):
        raw = ("[[fig-a]]\n.Title\nimage::x.svg[]\n\n== A Section\n\nSee <<fig-a>>, <<A Section>>,\n"
               "<<norm:t_op,the rule>> and xref:other.adoc#far[there].\n\n[#norm:t_op]\nText.\n")
        ids = normtags.anchors(raw)
        for i in ("fig-a", "_a_section", "A Section", "norm:t_op"):
            self.assertIn(i, ids)
        self.assertEqual([r for r, _ in normtags.xrefs(raw)], ["fig-a", "A Section", "norm:t_op", "far"])


    def test_midline_anchor(self):
        """[[norm:x]] inside a list item tags nothing (tags.rb gives cbo-inval_h_mode_flush_enc empty text)."""
        raw = "Intro:\n\n* [[norm:a_enc]]`0b01` -- flush.\n* plain\n\n[[norm:b_op]]\nPara.\n"
        self.assertEqual(normtags.midline_anchors(raw), [("norm:a_enc", 3)])
        fixed = raw.replace("* [[norm:a_enc]]`0b01` -- flush.", "* [#norm:a_enc]#`0b01` -- flush.#")
        self.assertEqual(normtags.prose(raw), normtags.prose(fixed))


class TestLocal(unittest.TestCase):
    def test_hypervisor_prs(self):
        for pr, clone, rev, base, opts, want, text in PRS:
            with self.subTest(pr=pr, opts=opts):
                support.need_commit(CLONES / clone, rev)
                support.need_commit(CLONES / clone, base)
                status, out = pr_check_main(["local", str(CLONES / clone), "--rev", rev, "--base", base, *opts])
                self.assertEqual(status, want, out)
                self.assertIn(text, out)

    def test_broken_merge_commit(self):
        """b47a3fd9, the merge of main into #3482 that left <<henvcfg-pmm-values>> dangling, must fail."""
        support.need_commit(CLONES / "Missing-Normative-rules-in-Tables", "b47a3fd9")
        status, out = pr_check_main(["local", str(CLONES / "Missing-Normative-rules-in-Tables"),
                                     "--rev", "b47a3fd9", "--base", MAIN_418, "--allow-remove"])
        self.assertEqual(status, 1, out)
        self.assertIn("<<henvcfg-pmm-values>> does not resolve", out)

    def local(self, name, *edits, opts=()):
        """pr_check.py local on a small specification after `edits` [(old, new)] to its chapter."""
        repo, adoc = small_spec(name)
        for old, new in edits:
            edit(adoc, old, new)
        return pr_check_main(["local", str(repo), "--base", "main", *opts])

    def test_no_change(self):
        status, out = self.local("none")
        self.assertEqual(status, 0, out)
        self.assertIn("no .adoc file changed", out)

    def test_tags_added(self):
        status, out = self.local("added", ("* The first bit", "[[norm:a_lead_in_list]]\n* The first bit"),
                                 ("The hart must hold the `X` bit.", "[#norm:a_x_op]#The hart must hold the `X` bit.#"))
        self.assertEqual(status, 0, out)
        self.assertIn("3 -> 5 norm rule tags (2 added, 0 removed, 0 changed)", out)
        self.assertIn("+ norm:a_lead_in_list (paragraph", out)
        self.assertIn("+ norm:a_x_op (inline", out)
        self.assertNotIn("WARNING", out)

    def test_committed_change(self):
        """The same check of a commit on a branch, given with --rev."""
        repo, adoc = small_spec("committed")
        support.git(repo, "checkout", "-q", "-b", "topic")
        edit(adoc, "* The first bit", "[[norm:a_lead_in_list]]\n* The first bit")
        rev = support.commit(repo)
        edit(adoc, "The hart must", "The hart shall")                   # not committed, so not looked at
        status, out = pr_check_main(["local", str(repo), "--rev", rev])
        self.assertEqual(status, 0, out)
        self.assertIn("3 -> 4 norm rule tags (1 added", out)

    def test_moved_boundary(self):
        status, out = self.local("moved", ("exception# on an illegal write.", "exception on an illegal write.#"))
        self.assertEqual(status, 0, out)
        self.assertIn("~ norm:a_wr_exception", out)
        self.assertIn("taken in: ' on an illegal write.'", out)

    def test_removed_tag(self):
        change = ("[#norm:a_rd_op]#A read returns the value# last", "A read returns the value last")
        status, out = self.local("removed", change)
        self.assertEqual(status, 1, out)
        self.assertIn("IDs removed or renamed: norm:a_rd_op", out)
        status, out = self.local("removed", change, opts=["--allow-remove"])
        self.assertEqual(status, 0, out)

    def test_changed_wording(self):
        change = ("The hart must hold", "The hart shall hold")
        status, out = self.local("wording", change)
        self.assertEqual(status, 1, out)
        self.assertIn("the wording changed", out)
        status, out = self.local("wording", change, opts=["--allow-text"])
        self.assertEqual(status, 0, out)

    def test_blank_line_is_a_warning(self):
        status, out = self.local("blank", ("read-only.\n", "read-only.\n\n"))
        self.assertEqual(status, 0, out)
        self.assertIn("blank lines added or removed", out)

    def test_figure_rename_fails(self):
        """Renaming a figure's ID must fail the ID check, and break the cross-reference to it."""
        status, out = self.local("rename", ("[[fig-load]]\n", "[[norm:a_load_fmt]]\n"))
        self.assertEqual(status, 1, out)
        self.assertIn("IDs removed or renamed: fig-load", out)
        self.assertIn("<<fig-load>> does not resolve", out)

    def test_new_id_clash(self):
        """A new ID that another file already defines."""
        status, out = self.local("clash", ("* The first bit", "[[norm:b_sz]]\n* The first bit"))
        self.assertEqual(status, 1, out)
        self.assertIn("ID norm:b_sz is defined more than once", out)

    def test_inline_tag_after_word_character(self):
        status, out = self.local("inline", ("set to zeros.", "set to[#norm:x_y]#zeros#."))
        self.assertIn("norm:x_y follows 'o', so Asciidoctor will not see the inline norm rule tag", out)

    def test_tag_in_a_note(self):
        status, out = self.local("note", ("The field always returns the value when read.",
                                          "[#norm:a_field_op]#The field always returns the value when read.#"))
        self.assertEqual(status, 1, out)
        self.assertIn("a_field_op is in or on an admonition", out)

    def test_anchor_in_the_middle_of_a_line(self):
        status, out = self.local("midline", (". The value is", ". [[norm:a_copy_op]]The value is"))
        self.assertEqual(status, 1, out)
        self.assertIn("[[norm:a_copy_op]] is not on a line of its own", out)

    def test_new_names(self):
        """The naming rules are applied only where the specification has tagging_normative_rules.adoc."""
        change = ("* The first bit", "[[norm:PMP_list]]\n* The first bit")
        _, out = self.local("names", change)
        self.assertIn("new name norm:PMP_list", out)
        repo, adoc = small_spec("names")
        (repo / "tagging_normative_rules.adoc").unlink()
        edit(adoc, *change)
        _, out = pr_check_main(["local", str(repo), "--base", "main"])
        self.assertNotIn("new name", out)


class TestOverlap(unittest.TestCase):
    def overlap(self, first, second):
        one, one_adoc = small_spec("one")
        two, two_adoc = small_spec("two")
        subprocess.run(["git", "-C", str(two), "fetch", "-q", str(one), "main"], check=True)
        subprocess.run(["git", "-C", str(two), "reset", "-q", "--hard", "FETCH_HEAD"], check=True)
        edit(one_adoc, *first)
        edit(two_adoc, *second)
        status, out = pr_check_main(["overlap", str(one), str(two), "--base", "main", "--no-prs"])
        self.assertEqual(status, 0, out)
        return out

    def test_same_lines(self):
        line = SPEC[CHAPTER].split("\n").index("The following rules apply:") + 1
        out = self.overlap(("The following rules apply:", "[#norm:a_x]#The following rules apply:#"),
                           ("The following rules apply:", "The following rules apply here:"))
        self.assertIn(f"clone two lines {line}-{line}: same lines", out)

    def test_no_overlap(self):
        out = self.overlap(("The following rules apply:", "The following rules apply here:"),
                           ("set to zeros.", "set to zero."))
        self.assertIn("no overlap", out)


class TestPosted(unittest.TestCase):
    def test_truncated_body(self):
        """The #3498 description as first pasted, cut off at '@@@'."""
        body = (FIXTURES / "pr3498-truncated-body.md").read_text()
        problems = pr_check.body_problems(body)
        self.assertTrue(any("stray characters" in p for p in problems), problems)
        self.assertTrue(any("ends mid-sentence" in p for p in problems), problems)
        path = SCRATCH / "pr_check" / "draft.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<!--\nA licence header\n-->\nTitle: T\n\n---\n\n" + body.replace("@@@", " the figures stay untagged. ") +
                        "\n\nThe text of the specification is unchanged.\n" * 40)
        title, draft = pr_check.read_draft(path)
        self.assertEqual(title, "T")
        self.assertNotIn("licence header", draft)
        self.assertTrue(any(line.startswith("WARNING: the posted description is much shorter")
                            for line in pr_check.compare_body(draft, body)))

    def test_mismatched_quote(self):
        """The #3509 description as first posted had `src/priv/machine.adoc'."""
        problems = pr_check.body_problems("See `src/priv/machine.adoc' for the rule.")
        self.assertTrue(any("ends with '" in p for p in problems), problems)

    def test_mention(self):
        problems = pr_check.body_problems("Thanks @someone, and see `@types/node`.")
        self.assertEqual([p for p in problems if "@" in p], ["line 1: @someone will notify that GitHub user"])

    def test_names(self):
        self.assertEqual(pr_check.name_warnings("norm:henvcfg_lpe_op_list"), [])
        self.assertEqual(pr_check.name_warnings("norm:H_trans_compressed_list"), [])
        self.assertTrue(pr_check.name_warnings("norm:mip_stip_op2"))
        self.assertTrue(pr_check.name_warnings("norm:PMP_addr_match"))


EXAMPLES = SCRIPTS.parent / "examples" / "hypervisor"


def apply_edits_main(args):
    import apply_edits
    out = io.StringIO()
    old = sys.argv
    sys.argv = ["apply_edits.py", *args]
    try:
        with contextlib.redirect_stdout(out):
            try:
                status = apply_edits.main()
            except SystemExit as e:
                status = e.code if isinstance(e.code, int) else 2
                print(e.code)
    finally:
        sys.argv = old
    return status, out.getvalue()


class TestEdits(unittest.TestCase):
    def test_committed_examples_reproduce_their_commit(self):
        import yaml
        for f in sorted(EXAMPLES.glob("*.edits.yaml")):
            doc = yaml.safe_load(f.read_text())
            if not doc.get("commit"):
                continue
            with self.subTest(edits=f.name):
                support.need_commit(CLONES / doc["branch"], doc["commit"])
                status, out = apply_edits_main(["check", str(f), str(CLONES / doc["branch"])])
                self.assertEqual(status, 0, out)
                self.assertIn("exactly", out)

    def test_every_example_can_be_read(self):
        """Every edit file in the examples has the keys apply_edits.py reads, and only kinds of op it knows."""
        import yaml
        files = sorted(EXAMPLES.glob("*.edits.yaml"))
        self.assertEqual(len(files), 11)
        for f in files:
            with self.subTest(edits=f.name):
                doc = yaml.safe_load(f.read_text())
                self.assertEqual(doc["format"], 1)
                for ops in doc["files"].values():
                    for op in ops:
                        self.assertEqual(len({"tag", "untag", "replace", "row"} & set(op)), 1, op)

    def test_from_diff_reproduces_the_commit(self):
        repo, adoc = small_spec("from-diff")
        base = support.git(repo, "rev-parse", "HEAD")
        support.git(repo, "checkout", "-q", "-b", "topic")
        edit(adoc, "* The first bit", "[[norm:a_lead_in_list]]\n* The first bit")
        edit(adoc, "The hart must hold the `X` bit.", "[#norm:a_x_op]#The hart must hold the `X` bit.#")
        edit(adoc, "exception# on an illegal write.", "exception on an illegal write.#")
        support.commit(repo)
        edits = SCRATCH / "pr_check" / "from-diff.edits.yaml"
        status, out = apply_edits_main(["from-diff", str(repo), "--rev", "HEAD", "--base", base, "-o", str(edits)])
        self.assertEqual(status, 0, out)
        status, out = apply_edits_main(["check", str(edits), str(repo)])
        self.assertEqual(status, 0, out)
        self.assertIn("exactly", out)
        want = adoc.read_text()
        support.git(repo, "checkout", "-q", "main")
        status, out = apply_edits_main(["apply", str(edits), str(repo)])
        self.assertEqual(status, 0, out)
        self.assertEqual(adoc.read_text(), want)

    def refused(self, name, ops, *expected):
        """An edit file that cannot be applied: an error, and nothing written."""
        repo, adoc = small_spec(name)
        bad = SCRATCH / "pr_check" / f"{name}.edits.yaml"
        bad.write_text(f"format: 1\nfiles:\n  {CHAPTER}:\n{ops}")
        status, out = apply_edits_main(["apply", str(bad), str(repo)])
        self.assertNotEqual(status, 0)
        for e in expected:
            self.assertIn(e, out)
        self.assertEqual(adoc.read_text(), SPEC[CHAPTER])

    def test_bad_anchor_writes_nothing(self):
        self.refused("bad-anchor", "  - tag: new_one\n    before: '* The first bit'\n"
                                   "  - tag: other\n    start: 'bit'\n    end: 'bit'\n", "op 2", "not once")

    def test_tag_op_refuses_a_name_in_use(self):
        self.refused("name-in-use", "  - tag: a_rd_op\n    before: '* The first bit'\n", "already tagged")


class TestCsrsTrials(unittest.TestCase):
    """Phase E: the tag-pr tools on another chapter (csrs.adoc), from edit files applied to main at 418bdc49.

    Trial A is a valid change (CUI-csrs-2's list tag). Trial B plants six faults; the comments in
    tests/fixtures/csrs-trial-b.edits.yaml name them. The upstream build fails on faults 1 and 3 (tags.rb).
    Both need a clone of the RISC-V ISA manual that has that commit.
    """

    def trial_clone(self, name, edits):
        clone = scratch_clone(name, "hyp-htval-paragraphs", MAIN_418)
        status, out = apply_edits_main(["apply", str(FIXTURES / edits), str(clone)])
        self.assertEqual(status, 0, out)
        return clone

    def test_trial_a_valid_list_tag(self):
        clone = self.trial_clone("csrs-trial-a", "csrs-trial-a.edits.yaml")
        status, out = pr_check_main(["local", str(clone), "--base", MAIN_418])
        self.assertEqual(status, 0, out)
        self.assertIn("25 -> 26 norm rule tags (1 added, 0 removed, 0 changed)", out)
        self.assertIn("+ norm:Zicsr_width_modulation_list (paragraph", out)
        self.assertNotIn("WARNING", out)

    def test_trial_b_planted_faults(self):
        clone = self.trial_clone("csrs-trial-b", "csrs-trial-b.edits.yaml")
        status, out = pr_check_main(["local", str(clone), "--base", MAIN_418])
        self.assertEqual(status, 1, out)
        errors = [ln for ln in out.splitlines() if ln.startswith("ERROR:")]
        warnings = [ln for ln in out.splitlines() if ln.startswith("WARNING:")]
        # 1: a tag inside a NOTE is an error, as in tags.rb
        self.assertTrue(any("Zicsr_wlrl_read_full_encoding is in or on an admonition" in e for e in errors), out)
        self.assertFalse(any("admonition" in w for w in warnings), out)
        # 2: a [[norm:]] anchor in the middle of a list item
        self.assertTrue(any("[[norm:Zicsr_width_modulation_copy]] is not on a line of its own" in e for e in errors), out)
        # 3: a duplicate ID is an error, and is not also reported as a warning
        self.assertIn("ERROR: ID norm:Zicsr_wlrl is defined more than once: src/priv/csrs.adoc:636, src/priv/csrs.adoc:650", out)
        self.assertFalse(any("duplicate norm rule tag name" in w for w in warnings), out)
        # 4: an existing ID removed
        self.assertTrue(any("IDs removed or renamed: norm:Zicsr_wlrl_deterministic" in e for e in errors), out)
        # 5 (and 6, which also drops a space): the wording changed
        self.assertTrue(any("the wording changed" in e for e in errors), out)
        self.assertIn("+Hardware implementations only need to implement", out)
        # 6: an inline tag right after a letter
        self.assertTrue(any("Zicsr_width_modulation_zeros follows 'o'" in w for w in warnings), out)
        self.assertEqual(len(errors), 5, out)
        # the duplicate makes Zicsr_wlrl a changed tag whose text is mostly new: shown whole, not as fragments
        self.assertIn("~ norm:Zicsr_wlrl (inline -> paragraph, line 650)", out)
        self.assertIn("most of the text is different", out)
        self.assertNotIn("left out:", out)


class TestShowTextChange(unittest.TestCase):
    def show(self, old, new):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            pr_check.show_text_change(old, new)
        return out.getvalue()

    def test_moved_boundary_shows_fragments(self):
        out = self.show("The hart sets the bit.", "However, even then the hart sets the bit.")
        self.assertIn("taken in: 'However, even then t'", out)
        self.assertNotIn("was:", out)

    def test_unrelated_text_shown_whole(self):
        out = self.show("Software should not write illegal values.", "Implementations may raise an exception.")
        self.assertIn("was: Software should not write illegal values.", out)
        self.assertIn("now: Implementations may raise an exception.", out)
        self.assertNotIn("taken in:", out)


if __name__ == "__main__":
    unittest.main()
