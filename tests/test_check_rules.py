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
"""Regression tests for norm-rules's check_rules.py.

Run from the project directory:  python3 -m unittest discover -v tests

The tests write a small specification, in AsciiDoc and in reStructuredText, and a norm rules file for it into
tmp/tests/check_rules/, change one thing in the norm rules file, and check it.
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
TOOL = ROOT / ".claude" / "skills" / "norm-rules" / "scripts" / "check_rules.py"
SKILL_MD = ROOT / ".claude" / "skills" / "norm-rules" / "SKILL.md"
SCRATCH = ROOT / "tmp" / "tests" / "check_rules"
SPEC = SCRATCH / "spec"
SOURCE = "src/priv/s.adoc"
ADOC = """\
[[alpha]]
== Alpha

Access instructions use the SYSTEM opcode. The size of the encoding space is 4096.

[#norm:s_wlrl_exception]#Implementations may raise an exception# on a write of an illegal value.
"""
RST = {"index.rst": "Manual\n======\n\n.. toctree::\n\n   sleep\n   csrs\n", "sleep.rst": """\
.. _sleep_unit:

Sleep Unit
==========

+------------------+-----------+---------------------------------------------+
| Signal           | Direction | Description                                 |
+==================+===========+=============================================+
| ``sleep_o``      | output    | ``CLUSTER`` = 0: asleep after a **wfi**.    |
+------------------+-----------+---------------------------------------------+

.. _cluster:

Cluster Extension
=================

If ``sleep_o`` = 0, then ``clock_en_i`` must be 1.
""", "csrs.rst": """\
.. _csrs:

CSRs
====

The CSRs are listed here.

.. only:: USER

  Counter Enable (``cnten``)
"""}


def rule(rid, text, **fields):
    return {"norm_rule_id": rid, "text": text, "text_rendered": text, "location": f"{SOURCE} § alpha (Alpha)",
            "strength": "required", "keyword": "use", "derivation": "inferred", "subject": "s",
            "applies_to": "hardware", **fields}


def base_doc():
    """A norm rules file that check_rules.py accepts, made before profiles (it names none)."""
    support.write(SPEC, {SOURCE: ADOC})
    skill = SKILL_MD.read_text()
    return {
        "run": {"spec_commit": "0" * 40, "spec_tree_clean": True, "source": SOURCE, "date": "2026-12-01",
                "skill_version": re.search(r"^Version: (\S+)", skill, re.MULTILINE).group(1),
                "skill_sha256": hashlib.sha256(skill.encode()).hexdigest()},
        "norm_rules": [
            rule("PRIV-alpha-01", "Access instructions use the SYSTEM opcode."),
            rule("PRIV-alpha-02", "The size of the encoding space is 4096.", excluded="untestable", flags=["uncertain"]),
            rule("PRIV-alpha-03", "Implementations may raise an exception", strength="permitted", keyword="may")],
        "assumptions": [{"assumption_id": "PRIV-s-A01", "norm_rule_id": "PRIV-alpha-01",
                         "clause": {"text": "Access instructions use the SYSTEM opcode.",
                                    "text_rendered": "Access instructions use the SYSTEM opcode.",
                                    "location": f"{SOURCE} § alpha (Alpha)"},
                         "ambiguity": "a", "assumed_reading": "b", "question": "c?"}]}


def check(doc, name):
    SCRATCH.mkdir(parents=True, exist_ok=True)
    path = SCRATCH / f"{name}.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
    p = subprocess.run([sys.executable, "-I", str(TOOL), str(path), str(SPEC)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


class TestExcludedReasons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        cls.doc = base_doc()

    def with_reason(self, reason):
        doc = yaml.safe_load(yaml.safe_dump(self.doc))
        rule = next(r for r in doc["norm_rules"] if r["norm_rule_id"] == "PRIV-alpha-01")
        rule["excluded"] = reason
        return doc

    def test_untestable_is_a_known_reason(self):
        status, out = check(self.with_reason("untestable"), "untestable")
        self.assertEqual(status, 0, out)
        self.assertNotIn("excluded must be one of", out)

    def test_unknown_reason_is_an_error(self):
        status, out = check(self.with_reason("not-observable"), "unknown")
        self.assertEqual(status, 1, out)
        self.assertIn("PRIV-alpha-01: excluded must be one of", out)
        self.assertIn("untestable", out)

    def with_flag(self, flag):
        doc = yaml.safe_load(yaml.safe_dump(self.doc))
        rule = next(r for r in doc["norm_rules"] if not r.get("excluded"))
        rule["flags"] = (rule.get("flags") or []) + [flag]
        return doc, rule["norm_rule_id"]

    def test_scenario_is_a_known_flag(self):
        """norm-rules 0.22: a norm rule that a DV plan exercises as a scenario is flagged scenario."""
        doc, rid = self.with_flag("scenario")
        status, out = check(doc, "scenario-flag")
        self.assertEqual(status, 0, out)
        self.assertNotIn(f"{rid}: unknown flag", out)

    def test_unknown_flag_is_an_error(self):
        doc, rid = self.with_flag("coverage")
        status, out = check(doc, "unknown-flag")
        self.assertEqual(status, 1, out)
        self.assertIn(f"{rid}: unknown flag 'coverage'", out)
        self.assertIn("scenario", out)

    def test_scenario_flag_marks_a_kept_may_as_reviewed(self):
        """Phase 4 (2026-11-17): a "may" kept as a scenario raises no "expected excluded" warning."""
        rid = "PRIV-alpha-03"   # permitted, hardware, not excluded
        status, out = check(self.doc, "may-unflagged")
        self.assertIn(f"{rid}: permitted/hardware norm rule is not excluded", out)
        doc = yaml.safe_load(yaml.safe_dump(self.doc))
        rule = next(r for r in doc["norm_rules"] if r["norm_rule_id"] == rid)
        rule["flags"] = (rule.get("flags") or []) + ["scenario"]
        status, out = check(doc, "may-scenario")
        self.assertEqual(status, 0, out)
        self.assertNotIn(f"{rid}: permitted/hardware norm rule is not excluded", out)


PROFILE = ROOT / ".claude" / "skills" / "norm-rules" / "profiles" / "riscv-isa.md"


class TestProfiles(unittest.TestCase):
    """Skill 0.16: the run block's profile fields, configs:, and the new applies_to and excluded values."""

    @classmethod
    def setUpClass(cls):
        cls.doc = base_doc()

    def with_profile(self, **run):
        doc = yaml.safe_load(yaml.safe_dump(self.doc))
        doc["run"].update(profile="riscv-isa", profile_version="1.0",
                          profile_sha256=hashlib.sha256(PROFILE.read_bytes()).hexdigest())
        doc["run"].update(run)
        return doc

    def rule(self, doc, rid="PRIV-alpha-01"):
        return next(r for r in doc["norm_rules"] if r["norm_rule_id"] == rid)

    def test_legacy_file_without_profile_is_unchanged(self):
        status, out = check(self.doc, "legacy")
        self.assertEqual(status, 0, out)
        self.assertNotIn("profile", out)

    def test_profile_fields_ok(self):
        status, out = check(self.with_profile(), "profile-ok")
        self.assertEqual(status, 0, out)
        self.assertNotIn("profile_sha256 does not match", out)

    def test_unknown_profile_is_an_error(self):
        status, out = check(self.with_profile(profile="no-such-spec"), "profile-unknown")
        self.assertEqual(status, 1, out)
        self.assertIn("no profile 'no-such-spec'", out)

    def test_newer_profile_version_is_an_error(self):
        status, out = check(self.with_profile(profile_version="9.0"), "profile-newer")
        self.assertEqual(status, 1, out)
        self.assertIn("profile_version 9.0 is not valid", out)

    def test_configs_need_profile_configurations(self):
        doc = self.with_profile()
        self.rule(doc)["configs"] = ["v1"]
        status, out = check(doc, "configs-none")
        self.assertEqual(status, 1, out)
        self.assertIn("configs given but the profile defines no configurations", out)

    def test_unverified_config_needs_empty_configs(self):
        doc = self.with_profile()
        self.rule(doc)["excluded"] = "unverified-config"
        status, out = check(doc, "unverified")
        self.assertEqual(status, 1, out)
        self.assertIn("excluded unverified-config needs configs: []", out)

    def test_restated_and_integrator_are_known(self):
        doc = self.with_profile()
        self.rule(doc)["excluded"] = "restated"
        self.rule(doc)["applies_to"] = "integrator"
        status, out = check(doc, "restated")
        self.assertEqual(status, 0, out)
        self.assertNotIn("PRIV-alpha-01", out)


MANUAL = SCRATCH / "manual"
CV32E40P = ROOT / ".claude" / "skills" / "norm-rules" / "profiles" / "cv32e40p.md"


def check_against(doc, name, spec):
    SCRATCH.mkdir(parents=True, exist_ok=True)
    path = SCRATCH / f"{name}.yaml"
    path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
    p = subprocess.run([sys.executable, "-I", str(TOOL), str(path), str(spec)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


class TestRstProfile(unittest.TestCase):
    """An RST norm rules file under profile cv32e40p: quotes from the adapter's raw sources, configs, CV32E40P IDs."""

    @classmethod
    def setUpClass(cls):
        support.write(MANUAL, {f"docs/source/{name}": text for name, text in RST.items()})

    def doc(self, **rule):
        skill = SKILL_MD.read_text()
        base = {"norm_rule_id": "CV32E40P-cluster-01",
                "text": "If ``sleep_o`` = 0, then ``clock_en_i`` must be 1",
                "text_rendered": "If `sleep_o` = 0, then `clock_en_i` must be 1",
                "location": "docs/source/sleep.rst § cluster (Cluster Extension)",
                "strength": "required", "keyword": "must", "derivation": "explicit", "subject": "clock_en_i",
                "applies_to": "integrator", "configs": [], "excluded": "unverified-config"}
        base.update(rule)
        return {"run": {"spec_commit": "0" * 40, "spec_tree_clean": True, "source": "docs/source/sleep.rst",
                        "date": "2026-11-10", "source_format": "rst",
                        "skill_version": re.search(r"^Version: (\S+)", skill, re.MULTILINE).group(1),
                        "skill_sha256": hashlib.sha256(skill.encode()).hexdigest(),
                        "profile": "cv32e40p", "profile_version": "1.0",
                        "profile_sha256": hashlib.sha256(CV32E40P.read_bytes()).hexdigest()},
                "norm_rules": [base]}

    def test_valid_rst_rule(self):
        status, out = check_against(self.doc(), "rst-ok", MANUAL)
        self.assertEqual(status, 0, out)
        self.assertNotIn("CV32E40P-cluster-01", out)

    def test_table_row_quote(self):
        status, out = check_against(self.doc(
            norm_rule_id="CV32E40P-sleep_unit-01", configs=["v2"], excluded=None,
            text="``sleep_o`` | output | ``CLUSTER`` = 0: asleep after a **wfi**."),
            "rst-row", MANUAL)
        self.assertNotIn("not verbatim", out)

    def test_only_block_text_is_not_a_source(self):
        doc = self.doc(text="Counter Enable (``cnten``)")
        doc["run"]["source"] = "docs/source/csrs.rst"
        status, out = check_against(doc, "rst-only", MANUAL)
        self.assertEqual(status, 1, out)
        self.assertIn("text not verbatim in source", out)

    def test_unknown_config(self):
        status, out = check_against(self.doc(configs=["v3"], excluded=None), "rst-config", MANUAL)
        self.assertEqual(status, 1, out)
        self.assertIn("unknown config 'v3'", out)


class TestOldNames(unittest.TestCase):
    """Skills 0.20 and 0.21: every name docs/terminology.md replaced is an error that names its replacement."""

    @classmethod
    def setUpClass(cls):
        cls.doc = base_doc()

    def copy(self):
        return yaml.safe_load(yaml.safe_dump(self.doc))

    def assert_old(self, doc, name, expected):
        status, out = check(doc, name)
        self.assertEqual(status, 1, out)
        self.assertIn(expected, out)

    def test_current_file_is_clean(self):
        status, out = check(self.copy(), "new-names")
        self.assertEqual(status, 0, out)
        self.assertNotIn("old name", out)

    def test_rules_top_level(self):
        doc = self.copy()
        doc["rules"] = doc.pop("norm_rules")
        self.assert_old(doc, "old-rules", "top level: 'rules' is an old name (now norm_rules")

    def test_run_commit_and_tree_clean(self):
        doc = self.copy()
        doc["run"]["commit"] = doc["run"].pop("spec_commit")
        doc["run"]["tree_clean"] = doc["run"].pop("spec_tree_clean")
        status, out = check(doc, "old-run")
        self.assertEqual(status, 1, out)
        self.assertIn("run: 'commit' is an old name (now spec_commit", out)
        self.assertIn("run: 'tree_clean' is an old name (now spec_tree_clean", out)

    def test_rule_keys(self):
        doc = self.copy()
        rule = doc["norm_rules"][0]
        rule["id"] = rule.pop("norm_rule_id")
        rule["source"] = rule.pop("derivation")
        rule["notes"] = "a note"
        status, out = check(doc, "old-rule")
        self.assertEqual(status, 1, out)
        for old, new in (("id", "norm_rule_id"), ("source", "derivation"), ("notes", "note")):
            self.assertIn(f"'{old}' is an old name (now {new}", out)

    def test_assumption_keys(self):
        doc = self.copy()
        a = next(a for a in doc["assumptions"] if "norm_rule_id" in a)
        a["id"] = a.pop("assumption_id")
        a["rule"] = a.pop("norm_rule_id")
        status, out = check(doc, "old-assumption")
        self.assertEqual(status, 1, out)
        self.assertIn("'id' is an old name (now assumption_id", out)
        self.assertIn("'rule' is an old name (now norm_rule_id", out)

    def test_rules_directory(self):
        old_dir = ROOT / "rules"
        self.assertFalse(old_dir.exists(), "the rules/ directory should be gone")
        old_dir.mkdir()
        try:
            path = old_dir / "s.yaml"
            path.write_text(yaml.safe_dump(self.doc, sort_keys=False))
            p = subprocess.run([sys.executable, "-I", str(TOOL), str(path), str(SPEC)], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1, p.stdout)
            self.assertIn("norm rules files are kept in norm_rules/, not rules/", p.stdout)
        finally:
            shutil.rmtree(old_dir)

    def test_profile_rule_prefixes(self):
        """Skill 0.21: the profile front matter's rule_prefixes is now norm_rule_id_prefixes."""
        old = PROFILE.with_name("test-old-prefixes.md")
        self.assertFalse(old.exists())
        old.write_text(PROFILE.read_text().replace("\nnorm_rule_id_prefixes:", "\nrule_prefixes:", 1))
        try:
            doc = self.copy()
            doc["run"]["profile"] = "test-old-prefixes"
            self.assert_old(doc, "old-profile",
                            "profile test-old-prefixes: 'rule_prefixes' is an old name (now norm_rule_id_prefixes")
        finally:
            old.unlink()


if __name__ == "__main__":
    unittest.main()
