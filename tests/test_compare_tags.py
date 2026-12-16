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
"""Regression tests for tag-compare's compare_tags.py.

Run from the project directory:  python3 -m unittest discover -v tests

TestSpans      the norm rule tag spans compare_tags.py extracts from docs-resources' test chapters against tags.rb's expected
               output (read with `git show` from a docs-resources clone; skipped without one).
TestCheck      one planted fault per `check` rule, in fresh comparisons of two small chapters.
TestPlacement  repeated quotes and repeated diagram fields are placed in document order (synthetic spec).
TestIncludes   paragraph norm rule tags on include:: lines cover the included file (synthetic spec).
TestExcluded   the `excluded` relation and the excluded fields (synthetic spec).
TestRunBlock   the run block: the pinned docs-resources commit, project-relative norm_rules_file, the skill.

The specifications are small git repositories that the tests make under tmp/tests/compare_tags/.
"""
import contextlib
import copy
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
TOOL = ROOT / ".claude" / "skills" / "tag-compare" / "scripts" / "compare_tags.py"
sys.path.insert(0, str(TOOL.parent))
import compare_tags  # noqa: E402

DOCS_RESOURCES_PIN = "1ba53de90df827246ac771e3cb8cc3cc124b0b1c"
DOCS_RESOURCES = next((d for d in (ROOT / "GitHubRepos" / org / "docs-resources" / "main" for org in ("riscv", "MikeOpenHWGroup"))
                       if support.has_commit(d, DOCS_RESOURCES_PIN)), None)
SCRATCH = ROOT / "tmp" / "tests" / "compare_tags"
SPEC = SCRATCH / "spec"

# One norm rule tag on a kept and an excluded norm rule, and no untagged norm rule.
SMALL = "src/n/small.adoc"
SMALL_RULES = [{"norm_rule_id": "N-sec-01", "text": "Beta two.", "location": f"{SMALL} § sec (Sec)"},
               {"norm_rule_id": "N-sec-02", "text": "Delta four.", "location": f"{SMALL} § sec (Sec)",
                "excluded": "reserved"}]
# A norm rule tag on an included diagram, and an untagged excluded norm rule.
LARGE = "src/n/large.adoc"
LARGE_RULES = [{"norm_rule_id": "L-fig-01", "text": "(draw-box \"F\" {:span 4})", "location": f"{LARGE} § fig (Fig)",
                "derivation": "schema"},
               {"norm_rule_id": "L-fig-02", "text": "Epsilon five.", "location": f"{LARGE} § fig (Fig)",
                "excluded": "software"}]
DOCS_COMMIT = "2" * 40


def make_spec():
    """The specification of TestCheck and TestRunBlock, with docs-resources as a submodule that is not checked out."""
    support.make_repo(SPEC, {
        SMALL: "[[sec]]\n== Sec\n\n[[norm:some]]\nBeta two. Delta four.\n\nZeta six.\n",
        LARGE: "[[fig]]\n== Fig\n\n[[norm:figa]]\n.Fig A.\ninclude::inc.adoc[]\n\nEpsilon five.\n",
        "src/n/inc.adoc": "[bytefield]\n----\n(draw-box \"F\" {:span 4})\n----\n"})
    support.git(SPEC, "update-index", "--add", "--cacheinfo", f"160000,{DOCS_COMMIT},docs-resources")
    support.git(SPEC, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                "commit", "-q", "-m", "submodule")


def run(*args):
    """Run compare_tags.py from the project root; return (exit status, stdout)."""
    p = subprocess.run([sys.executable, "-I", str(TOOL), *map(str, args)], capture_output=True, text=True, cwd=ROOT)
    return p.returncode, p.stdout


def dump(doc, path):
    path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
    return path


def scratch(name):
    d = SCRATCH / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    return d


def fresh_comparison(source, rules, work):
    """A comparison with every note filled in, so that `check` starts from OK."""
    stem = Path(source).stem
    out = work / f"{stem}.yaml"
    rules_path = dump({"run": {"spec_commit": "3" * 40}, "norm_rules": rules}, work / f"{stem}-rules.yaml")
    status, text = run("generate", source, rules_path, SPEC, out)
    assert status == 0, text
    doc = yaml.safe_load(out.read_text())
    for entry in doc["norm_rule_tags"] + doc["norm_rules_without_norm_rule_tags"]:
        entry["note"] = "n"
    return doc


@contextlib.contextmanager
def cwd(path):
    old = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def words(text):
    text = html.unescape(html.unescape(text))
    text = re.sub(r"\[\.underline\]#", " ", text)
    return re.findall(r"[a-z0-9]+", text.lower())


@unittest.skipUnless(DOCS_RESOURCES, f"needs the clone GitHubRepos/riscv/docs-resources/main with commit {DOCS_RESOURCES_PIN[:8]}")
class TestSpans(unittest.TestCase):
    # (chapter, tags, tags whose text equals tags.rb's as a word sequence: a floor, as measured on 2026-11-06).
    # The rest differ only by rendering, since compare_tags.py reports source text (in test-ch1: bold, italics,
    # macro_call, attribute_in_formatting, attribute_with_hyperlink).
    CHAPTERS = (("test-ch1", 73, 68), ("test-ch2", 14, 14))

    def show(self, path):
        return subprocess.run(["git", "-C", str(DOCS_RESOURCES), "show", f"{DOCS_RESOURCES_PIN}:tests/norm-rule/{path}"],
                              capture_output=True, text=True, check=True).stdout

    def test_tag_names_and_text_match_tags_rb(self):
        work = scratch("spans")
        for ch, n_tags, n_same in self.CHAPTERS:
            with self.subTest(chapter=ch):
                adoc = work / f"{ch}.adoc"
                adoc.write_text(self.show(f"{ch}.adoc"))
                status, out = run("tags", adoc)
                self.assertEqual(status, 0, out)
                got = json.loads(out)
                expected = json.loads(self.show(f"expected/{ch}-norm-tags.json"))["tags"]
                self.assertEqual(sorted(got), sorted(expected))
                self.assertEqual(len(got), n_tags)
                same = [n for n in expected if words(got[n]) == words(expected[n])]
                self.assertGreaterEqual(len(same), n_same, [n for n in expected if n not in same])


class TestCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = scratch("check")
        make_spec()
        cls.small = fresh_comparison(SMALL, SMALL_RULES, cls.work)
        cls.large = fresh_comparison(LARGE, LARGE_RULES, cls.work)

    def check(self, doc, name):
        return run("check", dump(doc, self.work / f"{name}.yaml"), SPEC)

    def planted(self, base, fault):
        d = copy.deepcopy(base)
        fault(d)
        return d

    def test_planted_faults(self):
        t0 = lambda d: d["norm_rule_tags"][0]  # noqa: E731
        large_img = next(t["norm_rule_tag"] for t in self.large["norm_rule_tags"] if t.get("included_file"))
        large_excluded = next(r["norm_rule_id"] for r in self.large["norm_rules_without_norm_rule_tags"] if r.get("excluded"))

        def large_tag(d):
            return next(t for t in d["norm_rule_tags"] if t["norm_rule_tag"] == large_img)

        def drop_reason(d):
            next(r for r in d["norm_rules_without_norm_rule_tags"] if r["norm_rule_id"] == large_excluded).pop("excluded")

        # (name, comparison, fault, expected exit status, text the output must contain)
        cases = [
            ("clean", self.small, lambda d: None, 0, "OK"),
            ("clean_large", self.large, lambda d: None, 0, "OK"),
            ("rules_sha", self.small, lambda d: d["run"].update(norm_rules_sha256="0" * 64), 1,
             "norm_rules_sha256 does not match"),
            ("spec_commit", self.small, lambda d: d["run"].update(spec_commit="abc"), 1, "spec_commit does not match"),
            ("missing_run_field", self.small, lambda d: d["run"].pop("script"), 1, "run: missing script"),
            ("docs_resources", self.small, lambda d: d["run"].update(docs_resources_commit="abc"), 0,
             "WARNING: run.docs_resources_commit"),
            ("script_sha", self.small, lambda d: d["run"].update(script_sha256="0" * 64), 0, "WARNING: run.script_sha256"),
            ("skill_sha", self.small, lambda d: d["run"].update(skill_sha256="0" * 64), 0, "WARNING: run.skill_sha256"),
            ("skill_newer", self.small, lambda d: d["run"].update(skill_version="99.0"), 1, "skill_version 99.0 is not valid"),
            ("no_skill_version", self.small, lambda d: [d["run"].pop(k) for k in ("skill_version", "skill_sha256")], 0,
             "WARNING: run: skill version not recorded"),
            ("normtags_sha", self.small, lambda d: d["run"].update(normtags_sha256="0" * 64), 0,
             "WARNING: run.normtags_sha256"),
            ("normtags_sha_missing", self.small, lambda d: d["run"].pop("normtags_sha256"), 0,
             "WARNING: run has no normtags_sha256"),
            ("tag_removed", self.small, lambda d: d["norm_rule_tags"].pop(), 1, "norm_rule_tags differ from the source"),
            ("tag_added", self.small, lambda d: d["norm_rule_tags"].append(dict(t0(d), norm_rule_tag="extra")), 1, "norm_rule_tags differ from the source"),
            ("text", self.small, lambda d: t0(d).update(text="changed"), 1, "text is"),
            ("location", self.small, lambda d: t0(d).update(location="elsewhere"), 1, "location is"),
            ("rules", self.small, lambda d: t0(d)["norm_rule_ids"].pop(), 1, "norm_rule_ids is"),
            ("restatements", self.small, lambda d: t0(d).update(restated_norm_rule_ids=["X"]), 1, "restated_norm_rule_ids is"),
            ("covered", self.small, lambda d: t0(d).update(norm_rule_tag_covered=0.5), 1, "norm_rule_tag_covered is"),
            ("relation", self.small, lambda d: t0(d).update(relation="same"), 1, "relation is"),
            ("override_bad", self.small, lambda d: t0(d).update(relation_override="sideways"), 1, "is not one of"),
            ("override_repeat", self.small, lambda d: t0(d).update(relation_override="split"), 1, "repeats relation"),
            ("override_no_note", self.small, lambda d: t0(d).update(relation_override="partial", note=""), 1,
             "relation_override needs a note"),
            ("summary", self.small, lambda d: d["summary"].update(split=0), 1, "summary is"),
            ("override_summary", self.small, lambda d: t0(d).update(relation_override="partial"), 1, "summary is"),
            ("without_added", self.small,
             lambda d: d["norm_rules_without_norm_rule_tags"].append({"norm_rule_id": "X", "note": "n"}), 1,
             "norm_rules_without_norm_rule_tags differ"),
            ("included_file_dropped", self.large, lambda d: large_tag(d).pop("included_file"), 1, "included_file is None"),
            ("included_file_wrong", self.large, lambda d: large_tag(d).update(included_file="elsewhere.adoc"), 1,
             "included_file is 'elsewhere.adoc'"),
            ("excluded_rules_dropped", self.small, lambda d: t0(d).pop("excluded_norm_rule_ids"), 1, "excluded_norm_rule_ids is None"),
            ("relation_excluded_forged", self.small, lambda d: t0(d).update(relation="excluded"), 1,
             "relation is 'excluded'"),
            ("without_reason_dropped", self.large, drop_reason, 1, "norm_rules_without_norm_rule_tags differ"),
            ("summary_excluded", self.small,
             lambda d: d["summary"].update(norm_rules_without_norm_rule_tags_excluded=5), 1, "summary is"),
            # names replaced by docs/terminology.md (tag-compare 0.8)
            ("old_tool", self.small, lambda d: d["run"].update(tool=d["run"].pop("script")), 1,
             "run: 'tool' is an old name (now script"),
            ("old_rules_file", self.small, lambda d: d["run"].update(rules_file=d["run"].pop("norm_rules_file")), 1,
             "run: 'rules_file' is an old name (now norm_rules_file"),
            ("old_rules_path", self.small, lambda d: d["run"].update(norm_rules_file="rules/unpriv/rv32e.yaml"), 1,
             "is under rules/"),
            ("old_without", self.small,
             lambda d: d.update(norm_rules_without_tags=d.pop("norm_rules_without_norm_rule_tags")), 1,
             "'norm_rules_without_tags' is an old name (now norm_rules_without_norm_rule_tags"),
            ("old_summary", self.small, lambda d: d["summary"].update({"tag-only": 0}), 1,
             "summary: 'tag-only' is an old name (now norm_rule_tag_only"),
            ("old_covered", self.small, lambda d: t0(d).update(tag_covered=t0(d).pop("norm_rule_tag_covered")), 1,
             "'tag_covered' is an old name (now norm_rule_tag_covered"),
            ("old_relation_value", self.small, lambda d: t0(d).update(relation_override="tag-only"), 1,
             "relation_override: 'tag-only' is an old name (now norm-rule-tag-only"),
        ]
        for name, base, fault, want, text in cases:
            with self.subTest(fault=name):
                status, out = self.check(self.planted(base, fault), name)
                self.assertEqual(status, want, out)
                self.assertIn(text, out)

    def test_tag_lists_its_excluded_norm_rule(self):
        t = self.small["norm_rule_tags"][0]
        self.assertEqual(t["relation"], "split")
        self.assertEqual(t.get("excluded_norm_rule_ids"), ["N-sec-02"])

    def test_empty_notes_are_reported(self):
        """A norm-rule-tag-only norm rule tag and an untagged norm rule need a note; with notes filled in, check is OK."""
        rules = {"run": {}, "norm_rules": SMALL_RULES}
        no_rules = dict(rules, norm_rules=[])                  # the one norm rule tag becomes norm-rule-tag-only
        extra_rule = copy.deepcopy(rules)                      # a norm rule on untagged text
        extra_rule["norm_rules"].append({"norm_rule_id": "N-sec-03", "text": "Zeta six.",
                                         "location": f"{SMALL} § sec (Sec)"})
        for name, doc, text in (("no_rules", no_rules, "norm-rule-tag-only needs a note"),
                                ("extra_rule", extra_rule, "needs a note")):
            with self.subTest(case=name):
                out = self.work / f"{name}_comparison.yaml"
                out.unlink(missing_ok=True)
                status, msg = run("generate", SMALL, dump(doc, self.work / f"{name}_rules.yaml"),
                                  SPEC, out)
                self.assertEqual(status, 0, msg)
                status, msg = run("check", out, SPEC)
                self.assertEqual(status, 1, msg)
                self.assertIn(text, msg)
                filled = yaml.safe_load(out.read_text())
                for entry in filled["norm_rule_tags"] + filled["norm_rules_without_norm_rule_tags"]:
                    entry["note"] = "n"
                status, msg = run("check", dump(filled, out), SPEC)
                self.assertEqual(status, 0, msg)
                if name == "no_rules":
                    self.assertEqual(filled["norm_rule_tags"][0]["relation"], "norm-rule-tag-only")
                else:
                    self.assertIn("N-sec-03", [r["norm_rule_id"] for r in filled["norm_rules_without_norm_rule_tags"]])


def synthetic_spec(work, files):
    for rel, text in files.items():
        (work / rel).parent.mkdir(parents=True, exist_ok=True)
        (work / rel).write_text(text)
    return work


def generate_synthetic(work, source, rules):
    out = work / "comparison.yaml"
    status, msg = run("generate", source, dump({"run": {}, "norm_rules": rules}, work / "rules.yaml"), work, out)
    assert status == 0, msg
    return yaml.safe_load(out.read_text()), msg


class TestPlacement(unittest.TestCase):
    def test_repeated_quotes_follow_rule_order(self):
        """The same sentence twice in a section, under two norm rule tags, and the same line in two included files."""
        work = synthetic_spec(scratch("placement"), {
            "src/x/main.adoc": "[[sec]]\n== Sec\n\n"
                               "[[norm:first]]\nAlpha one. Same sentence here.\n\n"
                               "include::inc1.adoc[]\n\n"
                               "[[norm:second]]\nBeta two. Same sentence here.\n\n"
                               "include::inc2.adoc[]\n",
            "src/x/inc1.adoc": "(draw-box \"F\" {:span 4})\n",
            "src/x/inc2.adoc": "(draw-box \"F\" {:span 4})\n"})
        loc = "src/x/main.adoc § sec (Sec)"
        rules = [{"norm_rule_id": f"X-sec-0{i}", "text": text, "location": loc} for i, text in enumerate(
            ("Same sentence here.", "Same sentence here.", "(draw-box \"F\" {:span 4})", "Beta two.",
             "Same sentence here.", "(draw-box \"F\" {:span 4})"), start=1)]
        doc, msg = generate_synthetic(work, "src/x/main.adoc", rules)
        self.assertEqual({t["norm_rule_tag"]: t["norm_rule_ids"] for t in doc["norm_rule_tags"]},
                         {"first": ["X-sec-01", "X-sec-02"], "second": ["X-sec-04", "X-sec-05"]})
        self.assertNotIn("occurs", msg)
        units = compare_tags.load_units(work, "src/x/main.adoc")
        spans, prev, problems = [], None, []
        for r in rules:
            prev = compare_tags.find_quote(units, r["text"], "sec", r["norm_rule_id"], problems, prev)
            spans.append(prev)
        self.assertEqual((spans[2][0], spans[5][0]), (1, 2))   # each diagram line in its own included file
        self.assertEqual(problems, [])


class TestIncludes(unittest.TestCase):
    def test_include_line_tags_cover_their_files(self):
        """Two tagged diagrams with an identical box; one schema norm rule for each (as for the hip and hie diagrams)."""
        diagram = "[bytefield]\n----\n(draw-box \"Interrupts\" {:span 16})\n----\n"
        work = synthetic_spec(scratch("includes"), {
            "src/y/main.adoc": "[[sec]]\n== Sec\n\n[[norm:figa]]\n.Fig A.\ninclude::inca.adoc[]\n\n"
                               "[[norm:figb]]\n.Fig B.\ninclude::incb.adoc[]\n",
            "src/y/inca.adoc": diagram, "src/y/incb.adoc": diagram})
        loc = "src/y/main.adoc § sec (Sec)"
        rules = [{"norm_rule_id": f"Y-sec-0{i}", "text": "(draw-box \"Interrupts\" {:span 16})", "location": loc,
                  "derivation": "schema"} for i in (1, 2)]
        doc, msg = generate_synthetic(work, "src/y/main.adoc", rules)
        self.assertEqual({t["norm_rule_tag"]: (t["norm_rule_ids"], t.get("included_file")) for t in doc["norm_rule_tags"]},
                         {"figa": (["Y-sec-01"], "src/y/inca.adoc"), "figb": (["Y-sec-02"], "src/y/incb.adoc")})
        self.assertNotIn("WARNING", msg)


class TestExcluded(unittest.TestCase):
    def test_excluded_relation_and_fields(self):
        """A norm rule tag on two excluded norm rules, one on a kept and an excluded norm rule, and an excluded norm
        rule with no norm rule tag."""
        work = synthetic_spec(scratch("excluded"), {
            "src/z/main.adoc": "[[sec]]\n== Sec\n\n[[norm:all]]\nAlpha one. Gamma three.\n\n"
                               "[[norm:some]]\nBeta two. Delta four.\n\nEpsilon five.\n"})
        loc = "src/z/main.adoc § sec (Sec)"
        rules = [{"norm_rule_id": "Z-sec-01", "text": "Alpha one.", "location": loc, "excluded": "reserved"},
                 {"norm_rule_id": "Z-sec-02", "text": "Gamma three.", "location": loc, "excluded": "hw-should"},
                 {"norm_rule_id": "Z-sec-03", "text": "Beta two.", "location": loc},
                 {"norm_rule_id": "Z-sec-04", "text": "Delta four.", "location": loc, "excluded": "hw-may"},
                 {"norm_rule_id": "Z-sec-05", "text": "Epsilon five.", "location": loc, "excluded": "software"}]
        doc, _ = generate_synthetic(work, "src/z/main.adoc", rules)
        self.assertEqual({t["norm_rule_tag"]: (t["relation"], t.get("excluded_norm_rule_ids")) for t in doc["norm_rule_tags"]},
                         {"all": ("excluded", ["Z-sec-01", "Z-sec-02"]), "some": ("split", ["Z-sec-04"])})
        self.assertEqual([{k: v for k, v in r.items() if k != "note"} for r in doc["norm_rules_without_norm_rule_tags"]],
                         [{"norm_rule_id": "Z-sec-05", "excluded": "software"}])
        self.assertEqual((doc["summary"]["excluded"], doc["summary"]["norm_rules_without_norm_rule_tags_excluded"]),
                         (1, 1))
        self.assertIn("norm_rule_tag_only", doc["summary"])

    def test_blank_lines_before_sections_and_entries(self):
        """generate writes a blank line before each top-level section and each norm rule tag or norm rule entry (D3)."""
        self.test_excluded_relation_and_fields()
        lines = (SCRATCH / "excluded" / "comparison.yaml").read_text().splitlines()
        before_blank = [lines[i + 1] for i, line in enumerate(lines[:-1]) if not line]
        self.assertEqual([line.split(":")[0] for line in before_blank],
                         ["summary", "norm_rule_tags", "- norm_rule_tag", "- norm_rule_tag",
                          "norm_rules_without_norm_rule_tags", "- norm_rule_id"])


class TestTrimMarkup(unittest.TestCase):
    """Markup that renders as no text at either end of a norm rule tag is left out of the `same` test (post-E1 (e)):
    one test per kind of markup, on trim_markup, then the relation of an open block over a lead-in and its table."""

    def trimmed(self, flat):
        s, e = compare_tags.trim_markup(flat, 0, len(flat))
        return flat[s:e]

    def test_table_delimiters(self):
        for d in ("|===", "!===", ",===", ":===", "|======"):
            with self.subTest(d):
                self.assertEqual(self.trimmed(f"Lead-in: |A |B {d}"), "Lead-in: |A |B")

    def test_block_delimiters(self):
        for d in ("--", "----", "====", "****", "....", "____", "++++", "////"):
            with self.subTest(d):
                self.assertEqual(self.trimmed(f"{d} Some text. {d}"), "Some text.")

    def test_attribute_lists(self):
        for a in ('[cols="20,80",options="header"]', "[NOTE]", "[%header]", "[.role]", "[source,c]", "[]"):
            with self.subTest(a):
                self.assertEqual(self.trimmed(f"{a} Some text."), "Some text.")
                self.assertEqual(self.trimmed(f"Some text. {a}"), "Some text.")

    def test_anchors(self):
        for a in ("[[exceptions-1]]", "[#exceptions-1]"):
            with self.subTest(a):
                self.assertEqual(self.trimmed(f"{a} Some text. {a}"), "Some text.")

    def test_list_continuation(self):
        self.assertEqual(self.trimmed("Some text. +"), "Some text.")

    def test_several_at_once(self):
        self.assertEqual(self.trimmed('[[t]] [cols="1,2"] |=== |a |b |=== --'), "|a |b")

    def test_text_is_kept(self):
        for text in ("irq_i[31:0] is level-sensitive.", "[31:0] bits", "a -- b", "x = y ==== z", "|2 |Illegal",
                     "All of it is markup-free"):
            with self.subTest(text):
                self.assertEqual(self.trimmed(text), text)

    def test_only_markup_is_left_alone(self):
        """A norm rule tag on markup alone (no text) is not trimmed to nothing."""
        flat = "|=== |==="
        s, e = compare_tags.trim_markup(flat, 0, len(flat))
        self.assertLess(s, e)

    def test_open_block_over_lead_in_and_table_is_same(self):
        work = synthetic_spec(scratch("trim-markup"), {
            "docs/source/e.adoc": "[[exceptions]]\n== Exceptions\n\n[[norm:causes]]\n--\n"
                                  "The core can trigger the following exceptions:\n\n[[t1]]\n.Exceptions\n"
                                  "[cols=\"20,80\",options=\"header\"]\n|===\n|*Code* |*Description*\n\n"
                                  "|2 |Illegal instruction\n|3 |Breakpoint\n|===\n--\n"})
        loc = "docs/source/e.adoc § exceptions (Exceptions)"
        rules = [{"norm_rule_id": "E-exceptions-01", "text": "The core can trigger the following exceptions:",
                  "location": loc, "derivation": "table",
                  "parts": [{"text": "|2 |Illegal instruction"}, {"text": "|3 |Breakpoint"}]}]
        doc, _ = generate_synthetic(work, "docs/source/e.adoc", rules)
        tag = doc["norm_rule_tags"][0]
        self.assertTrue(tag["text"].endswith("|==="), tag["text"])
        self.assertEqual((tag["norm_rule_ids"], tag["relation"]), (["E-exceptions-01"], "same"))


class TestTrackedItems(unittest.TestCase):
    """The author notes' Tracked items table (tag-compare 0.10): one planted fault per check, and the open items
    reported as INFO only."""

    TAGS = ["trap_a", "trap_b"]
    HEAD = ("# Notes\n\n## Tracked items\n\nSome prose.\n\n"
            "| ID | Kind | Status | Norm rule tags | Item | History |\n| --- | --- | --- | --- | --- | --- |\n")
    GOOD = ["| TRAP-01 | question | proposed | `trap_a` | Is X meant? | 2026-11-14 proposed |",
            "| TRAP-02 | rewording | applied | `trap_a`, `trap_b` | Split the sentence. | "
            "2026-11-14 proposed; 2026-11-15 accepted: by the authors; 2026-11-16 applied: in the conversion |",
            "| TRAP-03 | typo | dropped | - | \"teh\" \\| \"the\" | 2026-11-14 proposed; 2026-11-15 dropped: not a typo |",
            "| TRAP-04 | question | answered | `trap_b` | Is Y meant? | 2026-11-14 proposed; 2026-11-20 answered: yes |"]

    def check(self, rows, tags=None, tail="\n## Next\n\n| not | this |\n"):
        errors = []
        infos = compare_tags.check_tracked_items(self.HEAD + "\n".join(rows) + "\n" + tail, tags or self.TAGS, errors)
        return errors, infos

    def test_good_table(self):
        errors, infos = self.check(self.GOOD)
        self.assertEqual(errors, [])
        self.assertEqual(infos, ["tracked items: 1 of 4 open, for the authors: TRAP-01 (question, proposed)"])

    def test_escaped_pipe_in_item(self):
        self.assertEqual(compare_tags.tracked_items(self.HEAD + self.GOOD[2] + "\n")[0]["Item"], '"teh" | "the"')

    def test_none_open(self):
        errors, infos = self.check(self.GOOD[1:])
        self.assertEqual((errors, infos), ([], ["tracked items: none of 3 open"]))

    def planted(self, row, expected, tags=None):
        errors, _ = self.check(self.GOOD + [row], tags)
        self.assertTrue(any(expected in e for e in errors), errors)

    def test_faults(self):
        cases = [
            ("| TRAP-1 | typo | proposed | - | x | 2026-11-14 proposed |", "ID must be <PREFIX>-<nn>"),
            ("| HWLOOP-05 | typo | proposed | - | x | 2026-11-14 proposed |", "ID prefix must be TRAP"),
            ("| TRAP-01 | typo | proposed | - | x | 2026-11-14 proposed |", "duplicate ID"),
            ("| TRAP-05 | note | proposed | - | x | 2026-11-14 proposed |", "kind 'note' is not one of"),
            ("| TRAP-05 | typo | open | - | x | 2026-11-14 open |", "status 'open' is not one of"),
            ("| TRAP-05 | typo | answered | - | x | 2026-11-14 proposed; 2026-11-15 answered: y |",
             "only a question can be answered"),
            ("| TRAP-05 | question | applied | - | x | 2026-11-14 proposed; 2026-11-15 applied: y |",
             "a question is answered, not applied"),
            ("| TRAP-05 | typo | proposed | trap_a | x | 2026-11-14 proposed |", "must be in backticks"),
            ("| TRAP-05 | typo | proposed | `trap_z` | x | 2026-11-14 proposed |", "is not one of the chapter's"),
            ("| TRAP-05 | typo | proposed | - |  | 2026-11-14 proposed |", "the item is empty"),
            ("| TRAP-05 | typo | proposed | - | x | 14 Nov proposed |", "must be \"<YYYY-MM-DD> <status>"),
            ("| TRAP-05 | typo | accepted | - | x | 2026-11-14 proposed; 2026-11-15 accepted |", "needs a reason"),
            ("| TRAP-05 | typo | accepted | - | x | 2026-11-14 accepted: y |", "must start with proposed"),
            ("| TRAP-05 | typo | accepted | - | x | 2026-11-14 proposed; 2026-11-13 accepted: y |", "not in date order"),
            ("| TRAP-05 | typo | accepted | - | x | 2026-11-14 proposed |", "is not the last in its history"),
            ("| TRAP-05 | typo | proposed | - | x |  |", "the history is empty"),
            ("| TRAP-05 | typo | proposed | - | x |", "cells, expected 6"),
        ]
        for row, expected in cases:
            with self.subTest(expected):
                self.planted(row, expected)

    def test_bad_columns_and_missing_section(self):
        errors = []
        compare_tags.check_tracked_items("## Tracked items\n\n| ID | Kind |\n| --- | --- |\n", self.TAGS, errors)
        self.assertIn("must have the columns", errors[0])
        errors = []
        compare_tags.check_tracked_items("# Notes\n", self.TAGS, errors)
        self.assertEqual(errors, ["author_notes: no ## Tracked items section"])

    def test_mixed_tag_prefixes_skip_the_prefix_check(self):
        errors, _ = self.check(["| HWLOOP-05 | typo | proposed | - | x | 2026-11-14 proposed |"],
                               tags=["trap_a", "hwloop_b"])
        self.assertEqual(errors, [])

    def test_generate_keeps_author_notes(self):
        work = synthetic_spec(scratch("author-notes"), {"src/n/main.adoc": "[[sec]]\n== Sec\n\n[[norm:n_a]]\nAlpha.\n"})
        rules = [{"norm_rule_id": "N-sec-01", "text": "Alpha.", "location": "src/n/main.adoc § sec (Sec)"}]
        out = work / "comparison.yaml"
        out.write_text("author_notes: prs/x/main-tags.md\n")
        doc, _ = generate_synthetic(work, "src/n/main.adoc", rules)
        self.assertEqual(list(doc)[:3], ["run", "author_notes", "summary"])
        self.assertEqual(doc["author_notes"], "prs/x/main-tags.md")
        self.assertIn("\n\nauthor_notes: prs/x/main-tags.md\n\nsummary:", out.read_text())


class TestRunBlock(unittest.TestCase):
    def setUp(self):
        self.work = scratch("run_block")
        make_spec()

    def test_docs_resources_commit_is_the_pinned_gitlink(self):
        # The submodule is usually not checked out, so `rev-parse HEAD` inside it gives the spec's own HEAD.
        self.assertEqual(compare_tags.docs_resources_commit(SPEC), DOCS_COMMIT)
        self.assertEqual(compare_tags.git_head(SPEC), support.git(SPEC, "rev-parse", "HEAD"))

    def test_project_path(self):
        rules = ROOT / "norm_rules" / "unpriv" / "rv32e.yaml"
        self.assertEqual(compare_tags.project_path(rules), "norm_rules/unpriv/rv32e.yaml")
        with cwd(self.work):
            self.assertEqual(compare_tags.project_path("../../../../norm_rules/unpriv/rv32e.yaml"),
                             "norm_rules/unpriv/rv32e.yaml")
            self.assertEqual(compare_tags.from_project("norm_rules/unpriv/rv32e.yaml"), rules)
        self.assertEqual(compare_tags.project_path(ROOT.parent), str(ROOT.parent))

    def test_generate_with_absolute_rules_path_then_check_elsewhere(self):
        out = self.work / "small.yaml"
        rules = dump({"run": {"spec_commit": "3" * 40}, "norm_rules": SMALL_RULES}, self.work / "small-rules.yaml")
        quiet = io.StringIO()
        with contextlib.redirect_stdout(quiet):
            self.assertEqual(compare_tags.cmd_generate(SMALL, str(rules), str(SPEC), str(out)), 0)
        run_block = yaml.safe_load(out.read_text())["run"]
        self.assertEqual(run_block["norm_rules_file"], "tmp/tests/compare_tags/run_block/small-rules.yaml")
        self.assertEqual(run_block["norm_rules_spec_commit"], "3" * 40)
        self.assertEqual(run_block["skill_version"], compare_tags.skill_version(compare_tags.SKILL_MD.read_text()))
        self.assertEqual(run_block["script"], "tag-compare/scripts/compare_tags.py")
        self.assertEqual(run_block["docs_resources_commit"], compare_tags.docs_resources_commit(SPEC))
        with cwd(self.work), contextlib.redirect_stdout(quiet):
            self.assertEqual(compare_tags.cmd_check(str(out), str(SPEC)), 0, quiet.getvalue())


class TestNoDocsResources(unittest.TestCase):
    """A git clone of a spec without the docs-resources submodule (synthetic; git is simulated) has no
    docs_resources_commit to record, and one with it must record it."""
    def setUp(self):
        self.work = scratch("no_docs_resources")
        self.spec = self.work / "spec"
        self.spec.mkdir()
        (self.spec / "main.adoc").write_text("[[sec]]\n== Section\n\n[[norm:a]]\nThe core must do A.\n")
        rule = {"norm_rule_id": "X-sec-01", "text": "The core must do A.", "location": "main.adoc#sec (Section)",
                "derivation": "explicit", "strength": "required"}
        self.rules = dump({"run": {"source": "main.adoc"}, "norm_rules": [rule]}, self.work / "rules.yaml")
        self.out = self.work / "comparison.yaml"

    def call(self, command, *args, pinned=None):
        revs = {"HEAD": "1" * 40, "HEAD:docs-resources": pinned}
        text = io.StringIO()
        with mock.patch.object(compare_tags, "git_rev", lambda path, rev: revs[rev]), \
                mock.patch.object(compare_tags, "git_head", lambda path: revs["HEAD"]), contextlib.redirect_stdout(text):
            status = command(*map(str, args))
        return status, text.getvalue()

    def generate(self, **kw):
        status, text = self.call(compare_tags.cmd_generate, "main.adoc", self.rules, self.spec, self.out, **kw)
        self.assertEqual(status, 0, text)
        return yaml.safe_load(self.out.read_text())

    def test_generate_then_check(self):
        doc = self.generate()
        self.assertNotIn("docs_resources_commit", doc["run"])
        self.assertEqual([t["relation"] for t in doc["norm_rule_tags"]], ["same"])
        status, text = self.call(compare_tags.cmd_check, self.out, self.spec)
        self.assertEqual(status, 0, text)
        self.assertNotIn("docs_resources_commit", text)

    def test_a_commit_the_spec_does_not_pin_is_a_warning(self):
        doc = self.generate()
        doc["run"]["docs_resources_commit"] = "abc"
        status, text = self.call(compare_tags.cmd_check, dump(doc, self.out), self.spec)
        self.assertEqual(status, 0, text)
        self.assertIn("WARNING: run.docs_resources_commit", text)

    def test_missing_is_an_error_where_the_spec_pins_one(self):
        self.generate()
        status, text = self.call(compare_tags.cmd_check, self.out, self.spec, pinned="2" * 40)
        self.assertEqual(status, 1, text)
        self.assertIn("ERROR: run: missing docs_resources_commit", text)


if __name__ == "__main__":
    unittest.main()
