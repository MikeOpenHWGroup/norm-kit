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
"""Tests of the repository itself: the copies in the skills, the licence headers, the links, the versions, and that each
skill works when its folder is copied to another project on its own.

Run from the project directory:  python3 -m unittest discover -v tests
"""
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import support  # noqa: E402
import test_check_rules  # noqa: E402
import test_pr_check  # noqa: E402

ROOT = support.ROOT
SKILLS = ROOT / ".claude" / "skills"
NAMES = ("norm-rules", "tag-compare", "tag-pr", "dv-plan")
SHIPPED = (".claude/skills", ".github", "docs", "examples", "tests", "tools")
NOT_SHIPPED = {"GitHubRepos", "adoc-out", "tmp", "__pycache__"}
TOP_FILES = (".gitignore", "CLAUDE.md", "CONTRIBUTING.md", "README.md", "requirements.txt")


def shipped():
    """Every file of the repository, except LICENSE and NOTICE, and without clones, builds and scratch files."""
    for name in TOP_FILES:
        yield ROOT / name
    for folder in SHIPPED:
        for p in sorted((ROOT / folder).rglob("*")):
            if p.is_file() and not NOT_SHIPPED & set(p.relative_to(ROOT).parts):
                yield p


def header_of(text):
    """The licence header at the top of a file, without its comment marks; None if it does not start with one."""
    text = re.sub(r"\A(#![^\n]*\n|---\n)", "", text)
    m = re.match(r"<!--\n(.*?)\n-->\n", text, re.S)
    if m:
        return m.group(1)
    lines = []
    for line in text.split("\n"):
        if not line.startswith("#"):
            break
        lines.append(line[2:])
    return "\n".join(lines) or None


class TestLicenceHeaders(unittest.TestCase):
    def test_every_file_has_the_header_of_the_readme(self):
        def any_year(text):
            return re.sub(r"\ACopyright \d{4} ", "Copyright YEAR ", text or "")
        want = any_year(header_of((ROOT / "README.md").read_text()))
        self.assertTrue(want.startswith("Copyright YEAR Eclipse Foundation\n"))
        self.assertIn("SPDX-License-Identifier: EPL-2.0 AND CC0-1.0", want)
        bad, seen = [], 0
        for p in shipped():
            seen += 1
            beside = p.with_name(p.name + ".license")
            if p.suffix == ".license" or beside.is_file():
                got = (beside if beside.is_file() else p).read_text().strip()
            else:
                got = header_of(p.read_text())
            # a comment of the file itself may follow the header
            if not (any_year(got) + "\n").startswith(want + "\n"):
                bad.append(str(p.relative_to(ROOT)))
        self.assertEqual(bad, [], "these files do not start with the licence header of README.md")
        self.assertGreater(seen, 90)

    def test_licence_files(self):
        self.assertIn("Eclipse Public License - v 2.0", (ROOT / "LICENSE").read_text())
        self.assertIn("SPDX-License-Identifier: EPL-2.0 AND CC0-1.0", (ROOT / "NOTICE").read_text())


class TestConsistency(unittest.TestCase):
    def test_copies_in_the_skills(self):
        p = subprocess.run([sys.executable, str(ROOT / "tools" / "sync_skills.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_skill_front_matter_and_version(self):
        for name in NAMES:
            with self.subTest(skill=name):
                text = (SKILLS / name / "SKILL.md").read_text()
                front = yaml.safe_load(re.match(r"---\n(.*?)\n---\n", text, re.S).group(1))
                self.assertEqual(front["name"], name)
                self.assertTrue(front["description"])
                self.assertEqual(len(re.findall(r"^Version: \d+\.\d+$", text, re.M)), 1)

    def test_profile_versions_agree(self):
        profiles = sorted(SKILLS.glob("*/profiles/*.md"))
        self.assertTrue(profiles)
        for p in profiles:
            with self.subTest(profile=str(p.relative_to(SKILLS))):
                text = p.read_text()
                front = yaml.safe_load(re.match(r"---\n(.*?)\n---\n", text, re.S).group(1))
                self.assertEqual(re.findall(r"^Version: (\S+)", text, re.M), [str(front["version"])])

    def test_links_to_files(self):
        broken = []
        for p in [ROOT / "NOTICE", *shipped()]:
            if p.suffix == ".md" and "fixtures" not in p.parts:
                for target in re.findall(r"\]\(([^)#:\s]+)(?:#[^)]*)?\)", p.read_text()):
                    if not (p.parent / target).exists():
                        broken.append(f"{p.relative_to(ROOT)}: {target}")
        self.assertEqual(broken, [])


class TestSkillAlone(unittest.TestCase):
    """Each skill's folder, copied into a project that has no other part of norm-kit, with no NORMKIT_ROOT set."""

    def setUp(self):
        self.project = support.SCRATCH / "alone"
        shutil.rmtree(self.project, ignore_errors=True)
        (self.project / "norm_rules").mkdir(parents=True)       # what marks a project directory

    def install(self, name):
        self.skill = self.project / ".claude" / "skills" / name
        shutil.copytree(SKILLS / name, self.skill, ignore=shutil.ignore_patterns("__pycache__"))

    def run_script(self, script, *args, status=0, **env):
        clean = {k: v for k, v in os.environ.items() if k not in ("NORMKIT_ROOT", "TAGS_RB", "PYTHONPATH")}
        p = subprocess.run([sys.executable, str(self.skill / "scripts" / script), *map(str, args)], capture_output=True,
                           text=True, cwd=self.project, env={**clean, **env})
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, status, f"{script}: {out}")
        return out

    def dump(self, name, doc):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
        return path

    def test_every_script_finds_its_modules(self):
        """Import each script, and each module it has in shared/, from the copied folder only."""
        code = ("import runpy, sys; runpy.run_path(sys.argv.pop(1), run_name='m'); "
                "print([v.__file__ for v in list(sys.modules.values()) if getattr(v, '__file__', None)])")
        clean = {k: v for k, v in os.environ.items() if k not in ("NORMKIT_ROOT", "PYTHONPATH")}
        for name in NAMES:
            self.install(name)
            for script in sorted((self.skill / "scripts").rglob("*.py")):
                with self.subTest(script=str(script.relative_to(self.skill.parent))):
                    env = dict(clean, PYTHONPATH=str(script.parent))
                    p = subprocess.run([sys.executable, "-c", code, str(script)], capture_output=True, text=True,
                                       cwd=self.project, env=env)
                    self.assertEqual(p.returncode, 0, p.stderr)
                    for path in re.findall(r"'([^']+)'", p.stdout):
                        # installed packages may be in a virtual environment inside the clone
                        if str(ROOT) in path and "site-packages" not in Path(path).parts:
                            self.assertIn(str(self.skill), path, "a module from outside the skill's folder")

    def test_norm_rules(self):
        self.install("norm-rules")
        support.write(self.project / "spec", {test_check_rules.SOURCE: test_check_rules.ADOC,
                                              **{f"docs/source/{n}": t for n, t in test_check_rules.RST.items()}})
        doc = test_check_rules.base_doc()
        doc["assumptions"][0]["review"] = {"status": "deferred", "date": "2026-12-01"}
        rules = self.dump("norm_rules/s.yaml", doc)
        self.assertIn("OK", self.run_script("check_rules.py", rules, "spec"))
        rst = test_check_rules.TestRstProfile().doc()
        self.assertIn("OK", self.run_script("check_rules.py", self.dump("norm_rules/rst.yaml", rst), "spec"))
        self.assertIn("PRIV-s-A01", self.run_script("review_report.py", "norm_rules"))

    def test_tag_compare(self):
        self.install("tag-compare")
        support.make_repo(self.project / "spec", {"s.adoc": "[[sec]]\n== Sec\n\n[[norm:a]]\nAlpha one.\n"})
        rules = self.dump("norm_rules/s.yaml", {"run": {"spec_commit": "3" * 40}, "norm_rules": [
            {"norm_rule_id": "S-sec-01", "text": "Alpha one.", "location": "s.adoc § sec (Sec)"}]})
        self.run_script("compare_tags.py", "generate", "s.adoc", rules, "spec", "comparisons/s.yaml")
        self.assertIn("OK", self.run_script("compare_tags.py", "check", "comparisons/s.yaml", "spec"))
        run = yaml.safe_load((self.project / "comparisons/s.yaml").read_text())["run"]
        self.assertEqual(run["norm_rules_file"], "norm_rules/s.yaml")

    def test_tag_pr(self):
        self.install("tag-pr")
        support.make_repo(self.project / "spec", test_pr_check.SPEC)
        edits = self.project / "prs" / "a.edits.yaml"
        edits.parent.mkdir()
        edits.write_text(f"format: 1\nfiles:\n  {test_pr_check.CHAPTER}:\n"
                         "  - tag: a_lead_in_list\n    before: '* The first bit'\n")
        self.run_script("apply_edits.py", "apply", edits, "spec")
        self.assertIn("1 added, 0 removed", self.run_script("pr_check.py", "local", "spec", "--base", "main"))
        draft = self.project / "prs" / "a.md"
        draft.write_text("One line\nand its end.\n")
        self.run_script("oneline.py", draft)
        self.assertEqual(draft.read_text(), "One line and its end.\n")

    def test_dv_plan(self):
        self.install("dv-plan")
        example = ROOT / "examples" / "cv32e40p-hwloop"
        for folder in ("norm_rules", "comparisons", "dvplans"):
            shutil.copytree(example / folder, self.project / folder, dirs_exist_ok=True)
        plan = "dvplans/cv32e40p/corev_hw_loop.yaml"
        self.assertIn("OK", self.run_script("check_dvplan.py", plan))
        self.run_script("dvplanview.py", plan)
        self.assertTrue((self.project / "tmp/dvplanview/corev_hw_loop/index.html").is_file())


if __name__ == "__main__":
    unittest.main()
