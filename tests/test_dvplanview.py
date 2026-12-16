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
"""Regression tests for tools/dvplanview.py (the HTML view of a DV plan).

Run from the project directory:  python3 -m unittest discover -v tests

The tests render the DV plan of examples/cv32e40p-hwloop with a stand-in traceview that has a src-<name> anchor for every
norm rule tag of its comparison (a real traceview needs the AsciiDoc adapter in Docker).
"""
import collections
import re
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402

ROOT = support.ROOT
SCRIPTS = ROOT / ".claude" / "skills" / "dv-plan" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import dvplanview  # noqa: E402

PROJECT = ROOT / "examples" / "cv32e40p-hwloop"
PLAN = PROJECT / "dvplans" / "cv32e40p" / "corev_hw_loop.yaml"
SCRATCH = ROOT / "tmp" / "tests" / "dvplanview"


def render(plan_path, name, traceview_tags=None):
    """Run the tool on a plan; return (stdout, index.html text, the plan)."""
    out = SCRATCH / name
    out.mkdir(parents=True, exist_ok=True)
    args = [sys.executable, "-I", str(SCRIPTS / "dvplanview.py"), str(plan_path), "--out", str(out),
            "--title", "Test DV Plan", "--project", str(PROJECT)]
    if traceview_tags is not None:
        tv = out / "stand-in-traceview.html"
        tv.write_text("<!doctype html>" + "".join(f'<a class="tagname" id="src-{t}"></a>' for t in traceview_tags))
        args += ["--traceview", str(tv)]
    p = subprocess.run(args, capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout, (out / "index.html").read_text(), yaml.safe_load(plan_path.read_text())


class TestDvplanView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        plan = yaml.safe_load(PLAN.read_text())
        cmp_doc = yaml.safe_load((PROJECT / plan["run"]["comparison_file"]).read_text())
        cls.tags = [t["norm_rule_tag"] for t in cmp_doc["norm_rule_tags"]]
        cls.out, cls.page, cls.plan = render(PLAN, "hwloop", cls.tags)
        cls.rules = yaml.safe_load((PROJECT / plan["run"]["norm_rules_file"]).read_text())["norm_rules"]
        cls.items = [i for f in cls.plan["features"] for i in f["items"]]

    def test_every_item_tag_and_excluded_norm_rule_is_shown(self):
        for item in self.items:
            self.assertIn(f'id="{item["item_id"]}"', self.page)
        for tag in self.tags:
            self.assertIn(f"norm:{tag}", self.page)
        excluded = [r["norm_rule_id"] for r in self.rules if r.get("excluded")]
        self.assertTrue(excluded)
        table = re.search(r'<h2 id="excluded">.*?</table>', self.page, re.S).group(0)
        for rid in excluded:
            self.assertIn(rid, table)

    def test_ids_are_unique_and_links_have_targets(self):
        ids = re.findall(r' id="([^"]+)"', self.page)
        self.assertEqual([k for k, n in collections.Counter(ids).items() if n > 1], [])
        missing = sorted(set(re.findall(r'href="#([^"]+)"', self.page)) - set(ids))
        self.assertEqual(missing, [])

    def test_traceview_links_name_existing_anchors(self):
        linked = set(re.findall(r'href="traceview.html#src-([^"]+)"', self.page))
        self.assertEqual(linked, set(self.tags))
        self.assertNotIn("WARNING", self.out)
        self.assertTrue((SCRATCH / "hwloop" / "traceview.html").is_file())

    def test_missing_traceview_anchor_is_reported_and_not_linked(self):
        out, page, _ = render(PLAN, "hwloop-missing", self.tags[1:])
        self.assertIn(f"WARNING: norm rule tag {self.tags[0]} has no src-{self.tags[0]} anchor", out)
        self.assertNotIn(f'traceview.html#src-{self.tags[0]}"', page)

    def test_matrix_agrees_with_the_items(self):
        """Each cell of the matrix names exactly the items whose norm rules carry that row's norm rule tag and
        that name the column's component."""
        body = re.search(r'<table class="matrix">.*?</table>', self.page, re.S).group(0)
        heads = re.findall(r'<th class="g-(\w+) c-([\w]+)">', body)
        for row in re.findall(r"<tr><th class=\"rowhead\">(.*?)</tr>", body, re.S):
            tag = re.search(r"norm:(\w+)", row).group(1)
            cells = re.findall(r'<td class="g-\w+ c-\w+">(.*?)</td>', row)
            self.assertEqual(len(cells), len(heads))
            for (group, comp), cell in zip(heads, cells):
                got = re.findall(r'href="#([^"]+)"', cell)
                want = [i["item_id"] for i in self.items if tag in i["norm_rule_tags"] and
                        ((comp == "properties" and i.get("properties")) or
                         (comp != "properties" and comp in dvplanview.components_of(i, group)))]
                self.assertEqual(got, want, (tag, group, comp))

    def test_summary_counts(self):
        roles = collections.Counter(i["role"] for i in self.items)
        summary = re.search(r'<h2 id="summary">.*?<h2 id="by-tag">', self.page, re.S).group(0)
        for role, n in roles.items():
            self.assertIn(f'<span class="pill role-{role}">{role}</span></td><td>{n}</td>', summary)

    def test_filters_and_themes(self):
        self.assertIn('data-off="role-scenario"', self.page)
        self.assertIn('data-off="c-test_program"', self.page)
        self.assertEqual(self.page.count('id="show-c-test_program"'), 1)
        self.assertIn("main.off-c-rvfi_cov .c-rvfi_cov", self.page)
        self.assertIn('@media (prefers-color-scheme: dark)', self.page)
        self.assertIn(':root[data-theme="dark"]', self.page)

    def test_failing_plan_still_renders_with_the_errors(self):
        doc = yaml.safe_load(PLAN.read_text())
        doc["run"]["norm_rules_sha256"] = "0" * 64
        bad = SCRATCH / "bad" / "corev_hw_loop.yaml"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
        out, page, _ = render(bad, "bad")
        self.assertIn("check_dvplan.py reports", out)
        self.assertIn('<div class="warning" role="alert">', page)
        self.assertIn("run.norm_rules_sha256 does not match the norm rules file", page)
        self.assertIn(f'id="{self.items[0]["item_id"]}"', page)

    def test_artifact_form_has_no_skeleton(self):
        plan = yaml.safe_load(PLAN.read_text())
        rules_doc = yaml.safe_load((PROJECT / plan["run"]["norm_rules_file"]).read_text())
        cmp_doc = yaml.safe_load((PROJECT / plan["run"]["comparison_file"]).read_text())
        text = dvplanview.page(plan, rules_doc, cmp_doc, 0, [], "T", None, False, "p.yaml", artifact=True)
        self.assertTrue(text.startswith("<title>T</title>"))
        for tag in ("html", "head", "body", "!doctype"):       # whole tags: <header> is part of the cards
            self.assertIsNone(re.search(rf"<{tag}[\s>]", text, re.I), tag)


if __name__ == "__main__":
    unittest.main()
