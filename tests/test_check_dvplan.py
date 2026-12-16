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
"""Regression tests for dv-plan's check_dvplan.py: the names of docs/terminology.md (skills 0.5 and 0.6), the
scenario rule (0.7) and the format of DUT-specific DV plans (0.8, over the Hardware Loop norm rules file and comparison).

Run from the project directory:  python3 -m unittest discover -v tests

The tests use the norm rules files and the comparison in examples/. They write a DV plan into tmp/tests/check_dvplan/,
change one thing (e.g. put back a name that the terminology replaced), and check that it is reported.
"""
import hashlib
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
TOOL = ROOT / ".claude" / "skills" / "dv-plan" / "scripts" / "check_dvplan.py"
RV32E = ROOT / "examples" / "rv32e"
HWLOOP = ROOT / "examples" / "cv32e40p-hwloop"
RV32E_RULES = RV32E / "norm_rules" / "unpriv" / "rv32e.yaml"
SCRATCH = ROOT / "tmp" / "tests" / "check_dvplan"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan_03():
    """A DV plan in the format before skill 0.8 (free-text entries), over the norm rules of examples/rv32e."""
    rules = yaml.safe_load(RV32E_RULES.read_text())
    one, two = (r["norm_rule_id"] for r in rules["norm_rules"])
    item = {"origin": ["norm-rule-text"], "description": "d", "stimulus": ["a program"], "checks": ["a result"],
            "coverage": ["a bin"], "methods": [], "priority": "high"}
    return {"superseded": "made before skill 0.8",
            "run": {"norm_rules_file": str(RV32E_RULES.relative_to(RV32E)), "norm_rules_sha256": sha(RV32E_RULES),
                    "norm_rules_spec_commit": rules["run"]["spec_commit"], "date": "2026-10-26", "skill_version": "0.3",
                    "skill_sha256": "0" * 64},
            "parameters": [],
            "features": [{"feature_id": "DVP-UNPRIV-rv32e-F01", "title": "registers", "items": [
                {"item_id": "DVP-UNPRIV-rv32e-001", "title": "t", "norm_rule_ids": [one], **item,
                 "origin": ["norm-rule-text", "plan-assumption"], "basis_assumption_ids": ["DVP-UNPRIV-rv32e-A01"]},
                {"item_id": "DVP-UNPRIV-rv32e-002", "title": "t", "norm_rule_ids": [one], **item}]}],
            "norm_rules": [{"norm_rule_id": one, "strength": "required",
                            "item_ids": ["DVP-UNPRIV-rv32e-001", "DVP-UNPRIV-rv32e-002"]},
                           {"norm_rule_id": two, "strength": "reserved", "excluded": "reserved", "item_ids": []}],
            "do_not_compare": [],
            "assumptions": [{"assumption_id": "DVP-UNPRIV-rv32e-A01", "statement": "s", "reason": "r", "evidence": ["e"],
                             "question": "q?", "item_ids": ["DVP-UNPRIV-rv32e-001"]}]}


def check(doc, name, project=RV32E):
    SCRATCH.mkdir(parents=True, exist_ok=True)
    path = SCRATCH / f"{name}.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
    p = subprocess.run([sys.executable, "-I", str(TOOL), str(path), str(project)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


class TestOldNames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        cls.doc = plan_03()

    def copy(self):
        return yaml.safe_load(yaml.safe_dump(self.doc))

    def assert_old(self, doc, name, *expected):
        status, out = check(doc, name)
        self.assertEqual(status, 1, out)
        for text in expected:
            self.assertIn(text, out)

    def test_current_plan_is_clean(self):
        status, out = check(self.copy(), "new-names")
        self.assertEqual(status, 0, out)
        self.assertNotIn("old name", out)

    def test_top_level_and_run(self):
        doc = self.copy()
        doc["rules"] = doc.pop("norm_rules")
        run = doc["run"]
        run["rules_file"] = run.pop("norm_rules_file")
        run["rules_sha256"] = run.pop("norm_rules_sha256")
        run["spec_commit"] = run.pop("norm_rules_spec_commit")
        self.assert_old(doc, "old-run", "top level: 'rules' is an old name (now norm_rules",
                        "run: 'rules_file' is an old name (now norm_rules_file",
                        "run: 'rules_sha256' is an old name (now norm_rules_sha256",
                        "run: 'spec_commit' is an old name (now norm_rules_spec_commit")

    def test_rules_path(self):
        doc = self.copy()
        doc["run"]["norm_rules_file"] = "rules/unpriv/rv32e.yaml"
        self.assert_old(doc, "old-path", "is under rules/ (norm rules files are kept in norm_rules/)")

    def test_feature_and_item(self):
        doc = self.copy()
        feature = doc["features"][0]
        feature["id"] = feature.pop("feature_id")
        item = feature["items"][0]
        item["id"] = item.pop("item_id")
        item["rules"] = item.pop("norm_rule_ids")
        self.assert_old(doc, "old-item", "'id' is an old name (now feature_id", "'id' is an old name (now item_id",
                        "'rules' is an old name (now norm_rule_ids")

    def test_trace_and_assumption(self):
        doc = self.copy()
        trace = doc["norm_rules"][0]
        trace["rule"] = trace.pop("norm_rule_id")
        trace["items"] = trace.pop("item_ids")
        a = doc["assumptions"][0]
        a["id"] = a.pop("assumption_id")
        a["items"] = a.pop("item_ids")
        self.assert_old(doc, "old-trace", "'rule' is an old name (now norm_rule_id",
                        "'items' is an old name (now item_ids", "'id' is an old name (now assumption_id")

    def test_item_basis_blocked_by_and_origin(self):
        doc = self.copy()
        item = next(i for f in doc["features"] for i in f["items"] if "basis_assumption_ids" in i)
        item["basis"] = item.pop("basis_assumption_ids")
        item["blocked_by"] = []
        item["origin"] = ["rule-text" if o == "norm-rule-text" else o for o in item["origin"]] + ["rule-text"]
        self.assert_old(doc, "old-item-keys", "'basis' is an old name (now basis_assumption_ids",
                        "'blocked_by' is an old name (now blocked_by_assumption_ids",
                        "origin 'rule-text' is an old value (now norm-rule-text")

    def test_do_not_compare_and_open(self):
        doc = self.copy()
        rid = doc["norm_rules"][0]["norm_rule_id"]
        doc["do_not_compare"] = [{"rule": rid, "outcome": "x"}]
        doc["open"] = [{"source": "x", "needed": "y", "items": [doc["features"][0]["items"][0]["item_id"]]}]
        self.assert_old(doc, "old-dnc-open", f"do_not_compare {rid}: 'rule' is an old name (now norm_rule_id",
                        "open[0]: 'items' is an old name (now item_ids")


class TestScenario(unittest.TestCase):
    """dv-plan 0.7: an item may have empty checks only when every norm rule it covers is flagged scenario."""

    @classmethod
    def setUpClass(cls):
        cls.doc = plan_03()
        cls.rules = yaml.safe_load(RV32E_RULES.read_text())

    def plan_with(self, name, flag):
        """A copy of the plan whose first item that is not withdrawn has empty checks, over a copy of its norm rules file in which the
        item's norm rules carry the scenario flag (flag true) or not."""
        doc = yaml.safe_load(yaml.safe_dump(self.doc))
        rules = yaml.safe_load(yaml.safe_dump(self.rules))
        item = next(i for f in doc["features"] for i in f["items"] if not i.get("withdrawn"))
        item["checks"] = []
        if flag:
            for r in rules["norm_rules"]:
                if r["norm_rule_id"] in item["norm_rule_ids"]:
                    r["flags"] = (r.get("flags") or []) + ["scenario"]
        rules_path = SCRATCH / name / Path(doc["run"]["norm_rules_file"]).name
        rules_path.parent.mkdir(parents=True, exist_ok=True)
        rules_path.write_text(yaml.safe_dump(rules, sort_keys=False, allow_unicode=True, width=1000))
        doc["run"]["norm_rules_file"] = str(rules_path)
        doc["run"]["norm_rules_sha256"] = hashlib.sha256(rules_path.read_bytes()).hexdigest()
        return doc, item["item_id"]

    def test_empty_checks_allowed_for_scenario(self):
        doc, iid = self.plan_with("scenario", True)
        status, out = check(doc, "scenario")
        self.assertNotIn(f"{iid}: checks must be a non-empty list", out)
        self.assertEqual(status, 0, out)

    def test_empty_checks_refused_otherwise(self):
        doc, iid = self.plan_with("no-scenario", False)
        status, out = check(doc, "no-scenario")
        self.assertEqual(status, 1, out)
        self.assertIn(f"{iid}: checks must be a non-empty list (it may be empty only when every norm rule of the item "
                      "is flagged scenario)", out)



HWLOOP_RULES = HWLOOP / "norm_rules" / "cv32e40p" / "corev_hw_loop.yaml"
HWLOOP_CMP = HWLOOP / "comparisons" / "cv32e40p" / "corev_hw_loop.yaml"


def plan_08():
    """A minimal DV plan in the format of skill 0.8 over the Hardware Loop norm rules file and its comparison: one
    item per kept norm rule, its role from the norm rule (scenario if flagged scenario, constraint if a software norm
    rule, check otherwise)."""
    rules = yaml.safe_load(HWLOOP_RULES.read_text())
    cmp_doc = yaml.safe_load(HWLOOP_CMP.read_text())
    tags = {}
    for t in cmp_doc["norm_rule_tags"]:
        for rid in t["norm_rule_ids"]:
            tags.setdefault(rid, []).append(t["norm_rule_tag"])
    skill = (ROOT / ".claude" / "skills" / "dv-plan" / "SKILL.md").read_text()
    prio = {"required": "high", "prohibited": "high", "permitted": "medium", "recommended": "low"}
    items, trace = [], []
    for r in rules["norm_rules"]:
        rid = r["norm_rule_id"]
        entry = {"norm_rule_id": rid, "strength": r["strength"], "norm_rule_tags": sorted(tags.get(rid, []))}
        if r.get("excluded"):
            entry.update(item_ids=[], excluded=r["excluded"])
            trace.append(entry)
            continue
        iid = f"DVP-CV32E40P-corev_hw_loop-{len(items) + 1:03d}"
        flags = r.get("flags") or []
        role = "scenario" if "scenario" in flags else "constraint" if r.get("applies_to") == "software" else "check"
        item = {"item_id": iid, "title": rid, "role": role, "norm_rule_ids": [rid],
                "norm_rule_tags": sorted(tags.get(rid, [])), "origin": ["norm-rule-text"], "description": "d",
                "stimulus": [{"component": "test_program", "what": "a program"}],
                "checks": [{"component": "arch_state_compare", "what": "matches"}] if role == "check" else [],
                "coverage": [{"component": "rvfi_cov", "covergroup": "cg_x", "coverpoints": ["cp_x: a, b"]}]
                if role != "constraint" else [],
                "priority": prio[r["strength"]]}
        if role == "constraint":
            item["constraints"] = [{"component": "test_program", "what": "obeys it"}]
        items.append(item)
        entry["item_ids"] = [iid]
        trace.append(entry)
    run = rules["run"]
    return {"run": {"norm_rules_file": str(HWLOOP_RULES.relative_to(HWLOOP)), "norm_rules_sha256": sha(HWLOOP_RULES),
                    "norm_rules_spec_commit": run["spec_tree"]["base_commit"],
                    "comparison_file": str(HWLOOP_CMP.relative_to(HWLOOP)), "comparison_sha256": sha(HWLOOP_CMP),
                    "date": "2026-11-18", "skill_version": re.search(r"^Version: (\S+)", skill, re.M).group(1),
                    "skill_sha256": hashlib.sha256(skill.encode()).hexdigest()},
            "parameters": [],
            "features": [{"feature_id": "DVP-CV32E40P-corev_hw_loop-F01", "title": "all", "items": items}],
            "norm_rules": trace,
            "do_not_compare": [{"norm_rule_id": r["norm_rule_id"], "outcome": "o"} for r in rules["norm_rules"]
                               if r["strength"] == "unspecified"]}


class TestFormat08(unittest.TestCase):
    """dv-plan 0.8: roles, entries naming testbench components, properties, constraints and norm rule tags."""

    @classmethod
    def setUpClass(cls):
        cls.doc = plan_08()

    def copy(self):
        doc = yaml.safe_load(yaml.safe_dump(self.doc))
        return doc, doc["features"][0]["items"]

    def item(self, items, role):
        return next(i for i in items if i["role"] == role)

    def assert_error(self, doc, name, *expected):
        status, out = check(doc, name, HWLOOP)
        self.assertEqual(status, 1, out)
        for text in expected:
            self.assertIn(text, out)

    def test_minimal_plan_is_clean(self):
        doc, _ = self.copy()
        status, out = check(doc, "f08-clean", HWLOOP)
        self.assertEqual(status, 0, out)

    def test_old_plan_still_checked_in_its_format(self):
        status, out = check(plan_03(), "f08-legacy", RV32E)
        self.assertEqual(status, 0, out)

    def test_methods_removed(self):
        doc, items = self.copy()
        items[0]["methods"] = []
        self.assert_error(doc, "f08-methods", "methods was removed in skill 0.8")

    def test_superseded_only_before_08(self):
        doc, _ = self.copy()
        doc["superseded"] = "x"
        self.assert_error(doc, "f08-superseded", "superseded is for plans made before skill 0.8")

    def without_comparison(self):
        doc = plan_08()
        del doc["run"]["comparison_file"], doc["run"]["comparison_sha256"]
        for entry in [i for f in doc["features"] for i in f["items"]] + doc["norm_rules"]:
            entry["norm_rule_tags"] = []
        return doc

    def test_no_comparison_is_allowed(self):
        status, out = check(self.without_comparison(), "f08-without-cmp", HWLOOP)
        self.assertEqual(status, 0, out)
        self.assertIn("comparisons/cv32e40p/corev_hw_loop.yaml exists", out)      # a warning: it was not used

    def test_no_comparison_means_no_norm_rule_tags(self):
        doc = self.without_comparison()
        doc["features"][0]["items"][0]["norm_rule_tags"] = ["made_up"]
        self.assert_error(doc, "f08-without-cmp-tags", "do not match the comparison")

    def test_comparison_file_and_sha_go_together(self):
        doc, _ = self.copy()
        del doc["run"]["comparison_file"]
        self.assert_error(doc, "f08-no-cmp", "run: missing comparison_file (skill 0.8)")

    def test_comparison_sha(self):
        doc, _ = self.copy()
        doc["run"]["comparison_sha256"] = "0" * 64
        self.assert_error(doc, "f08-cmp-sha", "run.comparison_sha256 does not match the comparison")

    def test_unknown_role(self):
        doc, items = self.copy()
        items[0]["role"] = "test"
        self.assert_error(doc, "f08-role", "role 'test' is not one of check, constraint, scenario")

    def test_free_text_stimulus(self):
        doc, items = self.copy()
        items[0]["stimulus"] = ["a program"]
        self.assert_error(doc, "f08-free-text", "stimulus[0]: must be an entry with component and what")

    def test_agent_suffix_is_not_a_component(self):
        doc, items = self.copy()
        items[0]["stimulus"][0]["component"] = "interrupt_agent"
        self.assert_error(doc, "f08-agent", "component 'interrupt_agent' is not one of")

    def test_unknown_check_and_coverage_components(self):
        doc, items = self.copy()
        it = self.item(items, "check")
        it["checks"][0]["component"] = "scoreboard"
        it["coverage"][0]["component"] = "rvfi"
        self.assert_error(doc, "f08-components", "checks[0]: component 'scoreboard'", "coverage[0]: component 'rvfi'")

    def test_check_needs_a_check_or_an_assert_property(self):
        doc, items = self.copy()
        it = self.item(items, "check")
        it["checks"] = []
        self.assert_error(doc, "f08-no-check", f"{it['item_id']}: a check item needs a checks entry or an assert property")
        it["properties"] = [{"name": "p_x", "directives": ["assert"], "abstract_description": "w"}]
        status, out = check(doc, "f08-assert", HWLOOP)
        self.assertEqual(status, 0, out)

    def test_cover_property_stands_for_coverage(self):
        doc, items = self.copy()
        it = self.item(items, "check")
        it["coverage"] = []
        self.assert_error(doc, "f08-no-cov", f"{it['item_id']}: a check item needs a coverage entry or a cover property")
        it["properties"] = [{"name": "p_x", "directives": ["cover"], "abstract_description": "w"}]
        status, out = check(doc, "f08-cover", HWLOOP)
        self.assertEqual(status, 0, out)

    def test_property_names_and_directives(self):
        doc, items = self.copy()
        items[0]["properties"] = [{"name": "p_x", "directives": ["assume"], "abstract_description": "w"},
                                  {"name": "x", "directives": ["cover"], "abstract_description": "w"}]
        items[1]["properties"] = [{"name": "p_x", "directives": ["cover", "cover"], "abstract_description": "w"}]
        self.assert_error(doc, "f08-props", "directives must be one or both of assert, cover",
                          "name 'x' must be p_<name>", "property p_x is already named by")

    def test_constraint_needs_constraints(self):
        doc, items = self.copy()
        it = self.item(items, "constraint")
        del it["constraints"]
        self.assert_error(doc, "f08-constraint", f"{it['item_id']}: a constraint item needs a constraints entry")

    def test_scenario_flag_needs_a_scenario_item(self):
        doc, items = self.copy()
        it = self.item(items, "scenario")
        it["role"] = "check"
        it["checks"] = [{"component": "arch_state_compare", "what": "w"}]
        self.assert_error(doc, "f08-scenario", f"{it['norm_rule_ids'][0]}: flagged scenario, but no DV item with role "
                          "scenario covers it")

    def test_scenario_permitted_needs_no_applies_when(self):
        doc, items = self.copy()
        it = next(i for i in items if i["norm_rule_ids"] == ["CV32E40P-illegal-instruction-exception-handler-01"])
        self.assertNotIn("applies_when", it)
        status, out = check(doc, "f08-permitted", HWLOOP)
        self.assertNotIn("so applies_when is required", out)

    def test_coverage_names(self):
        doc, items = self.copy()
        it = self.item(items, "check")
        it["coverage"][0]["covergroup"] = "hwloop"
        it["coverage"][0]["coverpoints"] = ["loop"]
        self.assert_error(doc, "f08-cov-names", "covergroup 'hwloop' must be cg_<name>",
                          "coverpoint 'loop' must be 'cp_<name>: <bins in words>'")

    def test_violates_names_a_norm_rule(self):
        doc, items = self.copy()
        items[0]["stimulus"][0]["violates"] = ["CV32E40P-nope-01"]
        self.assert_error(doc, "f08-violates", "violates unknown norm rule CV32E40P-nope-01")

    def test_norm_rule_tags_match_the_comparison(self):
        doc, items = self.copy()
        items[0]["norm_rule_tags"] = ["hwloop_wrong"]
        doc["norm_rules"][0]["norm_rule_tags"] = []
        self.assert_error(doc, "f08-tags", f"{items[0]['item_id']}: norm_rule_tags ['hwloop_wrong'] do not match",
                          f"norm rule trace {doc['norm_rules'][0]['norm_rule_id']}: norm_rule_tags [] do not match")



class TestFormat09(unittest.TestCase):
    """dv-plan 0.9: a property's description is abstract_description (it was what)."""

    def test_what_is_an_old_name(self):
        doc = plan_08()
        item = next(i for i in doc["features"][0]["items"] if i["role"] == "check")
        item["properties"] = [{"name": "p_x", "directives": ["cover"], "what": "w"}]
        status, out = check(doc, "f09-what", HWLOOP)
        self.assertEqual(status, 1, out)
        self.assertIn("'what' is an old name (now abstract_description, skill 0.9)", out)
        self.assertIn("missing abstract_description", out)


if __name__ == "__main__":
    unittest.main()
