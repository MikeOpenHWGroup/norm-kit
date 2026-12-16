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
"""Check a DV plan (dv-plan) against the skill's format and the norm rules file it was made from.

Usage: check_dvplan.py <dvplan.yaml> [<project-root>]

The names of keys and values are those of terminology.md (skills 0.5 and 0.6); a name it replaced (`rules:`, a
DV item's `id`, `rules`, `basis` and `blocked_by`, the origin `rule-text`, a feature's or plan assumption's `id`,
`items:` of a plan assumption, a norm rule trace entry or an `open:` entry, `rule:` of a norm rule trace entry or a
`do_not_compare:` entry, `run.rules_file`, `run.rules_sha256`, `run.spec_commit`) is an error, and so is a
norm_rules_file under rules/.
run.norm_rules_file and run.depends_on paths are resolved against <project-root> (default: see shared/projectroot.py).
A skill_version older than SKILL.md's is a warning; a newer or malformed one is an error.
A norm rule the norm rules file marks excluded has item_ids: [] and the same excluded reason in the norm rule trace;
no DV item may name it.
Every DV item for a norm rule flagged impl-choice needs applies_when.

Skill 0.8 (DUT-specific DV plans) changed the item format; a plan is checked in the format of its run.skill_version:
  before 0.8: free-text stimulus, checks and coverage, and a methods list (non-empty is a warning); a top-level
              superseded: "<reason>" is allowed;
  0.8 on:     run.comparison_file and comparison_sha256 (the comparison must be of this norm rules file), or neither
              for a source with no comparison, whose norm_rule_tags are all []; each item
              has a role (check, constraint, scenario) and norm_rule_tags (those the comparison records for
              its norm rules); stimulus, checks, constraints and coverage are entries naming a component of SKILL.md
              *Components*; properties {name p_*, directives assert/cover,
              abstract_description (skill 0.9; was what)} are unique in the file; a check item
              has a check or an assert property, a constraint item a constraint, a scenario item coverage or a cover
              property; every norm rule flagged scenario has a scenario item; stimulus may name violates: [norm rule
              IDs]; methods is an error; the norm rule trace lists each norm rule's norm_rule_tags.
Exits 1 if any error is found. Warnings do not change the exit status.
"""
import hashlib
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
from projectroot import ROOT  # noqa: E402

SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"
TOP_FIELDS = ("run", "parameters", "features", "norm_rules", "do_not_compare")
RUN_FIELDS = ("norm_rules_file", "norm_rules_sha256", "norm_rules_spec_commit", "date", "skill_version", "skill_sha256")
ITEM_FIELDS = ("item_id", "title", "norm_rule_ids", "origin", "description", "stimulus", "checks", "coverage", "methods",
               "priority")
ORIGINS = ("norm-rule-text", "accepted-reading", "plan-assumption", "domain-knowledge")
PLAN_ASSUMPTION_FIELDS = ("assumption_id", "statement", "reason", "evidence", "question", "item_ids")
# Names replaced by terminology.md (skills 0.5 and 0.6), where they are found, and the name that replaced them.
OLD_TOP = {"rules": "norm_rules"}
OLD_RUN = {"rules_file": "norm_rules_file", "rules_sha256": "norm_rules_sha256", "spec_commit": "norm_rules_spec_commit"}
OLD_FEATURE = {"id": "feature_id"}
OLD_ITEM = {"id": "item_id", "rules": "norm_rule_ids", "basis": "basis_assumption_ids",
            "blocked_by": "blocked_by_assumption_ids"}
OLD_ORIGIN = {"rule-text": "norm-rule-text"}
OLD_DO_NOT_COMPARE = {"rule": "norm_rule_id"}
OLD_OPEN = {"items": "item_ids"}
OLD_TRACE = {"rule": "norm_rule_id", "items": "item_ids"}
OLD_ASSUMPTION = {"id": "assumption_id", "items": "item_ids"}
PRIORITY = {"required": "high", "prohibited": "high", "reserved": "high",
            "permitted": "medium", "impl-defined": "medium",
            "recommended": "low", "discouraged": "low", "deprecated": "low"}
RANK = {"low": 1, "medium": 2, "high": 3}
CONDITIONAL = ("permitted", "impl-defined")
DATE_RX = re.compile(r"\d{4}-\d{2}-\d{2}")
NAME_RX = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
TERM_IN_RX = re.compile(r"([A-Za-z_][A-Za-z0-9_]*) in \{([^{}]+)\}")
TERM_EQ_RX = re.compile(r"([A-Za-z_][A-Za-z0-9_]*) == (\S+)")

# Skill 0.8: the format of DUT-specific DV plans, and the testbench components of SKILL.md *Components*.
FORMAT_08 = (0, 8)
ITEM_FIELDS_08 = ("item_id", "title", "role", "norm_rule_ids", "norm_rule_tags", "origin", "description", "stimulus",
                  "checks", "coverage", "priority")
RUN_FIELDS_08 = ("comparison_file", "comparison_sha256")
ROLES = ("check", "constraint", "scenario")
DIRECTIVES = ("assert", "cover")
INTERFACES = ("obi_imem", "obi_dmem", "core_control", "interrupt", "debug", "rvfi")
STIMULUS_COMPONENTS = ("test_program",) + tuple(i for i in INTERFACES if i != "rvfi")
CHECK_COMPONENTS = ("arch_state_compare",) + tuple(f"{i}_protocol" for i in INTERFACES)
COVERAGE_COMPONENTS = tuple(f"{i}_cov" for i in INTERFACES)
PROPERTY_RX = re.compile(r"p_[a-z0-9_]+")
COVERGROUP_RX = re.compile(r"cg_[a-z0-9_]+")
COVERPOINT_RX = re.compile(r"cp_[a-z0-9_]+: \S.*")


class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def parse_version(value):
    """Return a version string such as '0.3' as a tuple of ints, or None if it is not one."""
    if not re.fullmatch(r"\d+(\.\d+)*", str(value)):
        return None
    return tuple(int(n) for n in str(value).split("."))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_applies_when(expr, params, where, rep):
    """Check an applies_when expression against the declared parameters."""
    for term in str(expr).split(" and "):
        term = term.strip()
        m = TERM_IN_RX.fullmatch(term)
        if m:
            name, values = m.group(1), [v.strip() for v in m.group(2).split(",")]
        else:
            m = TERM_EQ_RX.fullmatch(term)
            if not m:
                rep.error(f"{where}: applies_when term not understood: {term!r}")
                continue
            name, values = m.group(1), [m.group(2)]
        if name not in params:
            rep.error(f"{where}: applies_when names undeclared parameter {name!r}")
            continue
        for v in values:
            if v not in params[name]:
                rep.error(f"{where}: applies_when value {v!r} is not declared for parameter {name!r}")


def check_old_names(plan, rep):
    """The names that terminology.md replaced (skills 0.5 and 0.6) are errors, each with the name that replaced
    it."""
    def old(where, key, new):
        rep.error(f"{where}: {key!r} is an old name (now {new}, see terminology.md)")
    for key, new in OLD_TOP.items():
        if key in plan:
            old("top level", key, new)
    run = plan.get("run") or {}
    for key, new in OLD_RUN.items():
        if key in run:
            old("run", key, new)
    path = str(run.get("norm_rules_file") or run.get("rules_file") or "")
    if path.startswith("rules/"):
        rep.error(f"run: norm_rules_file {path} is under rules/ (norm rules files are kept in norm_rules/)")
    for f in plan.get("features") or []:
        where = f.get("feature_id") or f.get("id") or "<no feature_id>"
        for key, new in OLD_FEATURE.items():
            if key in f:
                old(where, key, new)
        for item in f.get("items") or []:
            iwhere = item.get("item_id") or item.get("id") or "<no item_id>"
            for key, new in OLD_ITEM.items():
                if key in item:
                    old(iwhere, key, new)
            origin = item.get("origin")
            for value in origin if isinstance(origin, list) else []:
                if value in OLD_ORIGIN:
                    rep.error(f"{iwhere}: origin {value!r} is an old value (now {OLD_ORIGIN[value]}, "
                              "see terminology.md)")
    for t in plan.get("norm_rules") or plan.get("rules") or []:
        where = f"norm rule trace {t.get('norm_rule_id') or t.get('rule')}"
        for key, new in OLD_TRACE.items():
            if key in t:
                old(where, key, new)
    for a in plan.get("assumptions") or []:
        where = a.get("assumption_id") or a.get("id") or "<no assumption_id>"
        for key, new in OLD_ASSUMPTION.items():
            if key in a:
                old(where, key, new)
    for d in plan.get("do_not_compare") or []:
        where = f"do_not_compare {d.get('norm_rule_id') or d.get('rule')}"
        for key, new in OLD_DO_NOT_COMPARE.items():
            if key in d:
                old(where, key, new)
    for i, o in enumerate(plan.get("open") or []):
        for key, new in OLD_OPEN.items():
            if key in o:
                old(f"open[{i}]", key, new)


def check_run(run, root, rules_doc_holder, rep):
    for f in RUN_FIELDS:
        if f not in run:
            rep.error(f"run: missing {f}")
    if "date" in run and not DATE_RX.fullmatch(str(run["date"])):
        rep.error(f"run.date: not YYYY-MM-DD: {run['date']!r}")
    skill_text = SKILL_MD.read_text()
    current = parse_version(re.search(r"^Version: (\S+)", skill_text, re.MULTILINE).group(1))
    recorded = parse_version(run.get("skill_version"))
    if recorded is None:
        rep.error(f"run.skill_version: malformed: {run.get('skill_version')!r}")
    elif recorded > current:
        rep.error(f"run.skill_version {run['skill_version']} is newer than SKILL.md")
    elif recorded < current:
        rep.warn(f"run.skill_version {run['skill_version']} is older than SKILL.md")
    elif run.get("skill_sha256") != hashlib.sha256(skill_text.encode()).hexdigest():
        rep.warn("run.skill_sha256 does not match SKILL.md (same version: was SKILL.md edited without a version bump?)")
    rules_path = root / str(run.get("norm_rules_file", ""))
    if not rules_path.is_file():
        rep.error(f"run.norm_rules_file: not found: {rules_path}")
        return
    if run.get("norm_rules_sha256") != sha256(rules_path):
        rep.error("run.norm_rules_sha256 does not match the norm rules file: the DV plan is out of date")
    rules_doc = yaml.safe_load(rules_path.read_text()) or {}
    rules_run = rules_doc.get("run") or {}
    spec_commit = rules_run.get("spec_commit") or (rules_run.get("spec_tree") or {}).get("base_commit")
    if run.get("norm_rules_spec_commit") != spec_commit:
        rep.error("run.norm_rules_spec_commit does not match the norm rules file's spec commit")
    for i, dep in enumerate(run.get("depends_on") or []):
        where = f"run.depends_on[{i}]"
        status = dep.get("status")
        if status not in ("pending", "present"):
            rep.error(f"{where}: status must be pending or present: {status!r}")
        exists = (root / str(dep.get("plan", ""))).is_file()
        if status == "present" and not exists:
            rep.error(f"{where}: plan {dep.get('plan')!r} is marked present but does not exist")
        if status == "pending" and exists:
            rep.warn(f"{where}: plan {dep.get('plan')!r} is marked pending but now exists")
    comparison = None
    if is_08(run) and not any(f in run for f in RUN_FIELDS_08):
        # no comparison: allowed, but not by oversight
        parts = Path(str(run.get("norm_rules_file", ""))).parts
        usual = Path("comparisons", *parts[1:])
        if parts[:1] == ("norm_rules",) and (root / usual).is_file():
            rep.warn(f"run: no comparison_file, but {usual} exists: name it, so that the norm rule tags are recorded")
    elif is_08(run):
        for f in RUN_FIELDS_08:
            if f not in run:
                rep.error(f"run: missing {f} (skill 0.8): give both comparison_file and comparison_sha256, or neither")
        cmp_path = root / str(run.get("comparison_file", ""))
        if not cmp_path.is_file():
            rep.error(f"run.comparison_file: not found: {cmp_path}")
        else:
            if run.get("comparison_sha256") != sha256(cmp_path):
                rep.error("run.comparison_sha256 does not match the comparison: the DV plan is out of date")
            comparison = yaml.safe_load(cmp_path.read_text()) or {}
            if (comparison.get("run") or {}).get("norm_rules_sha256") != sha256(rules_path):
                rep.error("run.comparison_file: the comparison was not made from this norm rules file "
                          "(its run.norm_rules_sha256 differs): regenerate it")
    rules_doc_holder.append((rules_path, rules_doc, comparison))


def is_08(run):
    """True if the plan is in the format of skill 0.8 or later (by its run.skill_version)."""
    v = parse_version(run.get("skill_version"))
    return v is not None and v >= FORMAT_08


def tags_by_rule(comparison):
    """{norm rule ID: sorted norm rule tag names} from a comparison's norm_rule_tags."""
    out = {}
    for t in (comparison or {}).get("norm_rule_tags") or []:
        for rid in t.get("norm_rule_ids") or []:
            out.setdefault(rid, set()).add(t.get("norm_rule_tag"))
    return {rid: sorted(names) for rid, names in out.items()}


def main():
    plan_path = Path(sys.argv[1])
    root = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT
    rep = Report()
    plan = yaml.safe_load(plan_path.read_text()) or {}
    for f in TOP_FIELDS:
        if f not in plan:
            rep.error(f"missing top-level key {f}")
    check_old_names(plan, rep)
    holder = []
    check_run(plan.get("run") or {}, root, holder, rep)
    if not holder:
        finish(plan_path, rep, 0, 0)
    rules_path, rules_doc, comparison = holder[0]
    new_format = is_08(plan.get("run") or {})
    rule_tags = tags_by_rule(comparison)
    if new_format and "superseded" in plan:
        rep.error("top level: superseded is for plans made before skill 0.8")

    rules = {r["norm_rule_id"]: r for r in rules_doc.get("norm_rules") or []}
    rule_order = [r["norm_rule_id"] for r in rules_doc.get("norm_rules") or []]
    assumptions = {a["assumption_id"]: a for a in rules_doc.get("assumptions") or []}
    status_of = {aid: (a.get("review") or {}).get("status") for aid, a in assumptions.items()}
    deferred_for, out_of_scope = {}, set()
    for aid, a in assumptions.items():
        if a.get("norm_rule_id") and status_of[aid] == "deferred":
            deferred_for.setdefault(a["norm_rule_id"], set()).add(aid)
        if a.get("norm_rule_id") and status_of[aid] == "out-of-scope":
            out_of_scope.add(a["norm_rule_id"])
    spec = rule_order[0].split("-")[0] if rule_order else "X"
    stem = rules_path.stem
    feature_rx = re.compile(rf"DVP-{spec}-{re.escape(stem)}-F\d\d")
    item_rx = re.compile(rf"DVP-{spec}-{re.escape(stem)}-\d\d\d")
    plan_assumption_rx = re.compile(rf"DVP-{spec}-{re.escape(stem)}-A\d\d")

    params = {}
    for i, p in enumerate(plan.get("parameters") or []):
        name = p.get("name")
        if not NAME_RX.fullmatch(str(name)):
            rep.error(f"parameters[{i}]: bad name {name!r}")
        if name in params:
            rep.error(f"parameters[{i}]: duplicate name {name!r}")
        if "values" in p:
            rep.error(f"parameters[{i}] {name}: 'values' was renamed 'allowed' in v0.2")
        if not p.get("allowed"):
            rep.error(f"parameters[{i}] {name}: allowed must be a non-empty list")
        params[name] = [str(v) for v in p.get("allowed") or []]

    plan_assumptions = {}
    for i, a in enumerate(plan.get("assumptions") or []):
        aid = a.get("assumption_id")
        if not plan_assumption_rx.fullmatch(str(aid)):
            rep.error(f"assumptions[{i}]: assumption_id {aid!r} does not match {plan_assumption_rx.pattern}")
        if aid in plan_assumptions:
            rep.error(f"assumptions[{i}]: duplicate assumption_id {aid}")
        for f in PLAN_ASSUMPTION_FIELDS:
            if not a.get(f):
                rep.error(f"assumptions[{i}] {aid}: missing {f}")
        plan_assumptions[aid] = a

    items, seen_ids, property_names = {}, set(), {}
    for feature in plan.get("features") or []:
        fid = feature.get("feature_id")
        if not feature_rx.fullmatch(str(fid)):
            rep.error(f"feature_id {fid!r} does not match {feature_rx.pattern}")
        if fid in seen_ids:
            rep.error(f"duplicate id {fid}")
        seen_ids.add(fid)
        if not feature.get("title"):
            rep.error(f"{fid}: missing title")
        if not feature.get("items"):
            rep.error(f"{fid}: feature has no DV items")
        for item in feature.get("items") or []:
            iid = item.get("item_id")
            if not item_rx.fullmatch(str(iid)):
                rep.error(f"item_id {iid!r} does not match {item_rx.pattern}")
            if iid in seen_ids:
                rep.error(f"duplicate id {iid}")
            seen_ids.add(iid)
            items[iid] = item
            check_item(iid, item, rules, status_of, deferred_for, params, plan_assumptions, rep, new_format)
            if new_format:
                check_item_08(iid, item, rules, rule_tags, property_names, rep)

    if new_format:
        # every kept norm rule flagged scenario is exercised by a scenario item
        for rid, r in rules.items():
            if r.get("excluded") or "scenario" not in (r.get("flags") or []):
                continue
            if not any(rid in (i.get("norm_rule_ids") or []) and i.get("role") == "scenario" and not i.get("withdrawn")
                       for i in items.values()):
                rep.error(f"{rid}: flagged scenario, but no DV item with role scenario covers it")

    # plan assumptions and the DV items using them agree in both directions; every one is used
    for aid, a in plan_assumptions.items():
        listed = a.get("item_ids") or []
        for iid in listed:
            if iid not in items:
                rep.error(f"{aid}: unknown DV item {iid}")
            elif aid not in (items[iid].get("basis_assumption_ids") or []):
                rep.error(f"{aid}: lists {iid}, but {iid}.basis_assumption_ids does not name {aid}")
        users = [iid for iid, item in items.items() if aid in (item.get("basis_assumption_ids") or [])]
        for iid in users:
            if iid not in listed:
                rep.error(f"{iid}: basis_assumption_ids names {aid}, but {aid}.item_ids does not list {iid}")
        if not users:
            rep.error(f"{aid}: plan assumption is not used by any DV item")

    # norm rule trace: every norm rule once, in norm rules file order, consistent with the DV items
    table = plan.get("norm_rules") or []
    table_ids = [t.get("norm_rule_id") for t in table]
    for rid in rule_order:
        n = table_ids.count(rid)
        if n != 1:
            rep.error(f"norm rule trace: {rid} appears {n} times (must be exactly once)")
    for rid in table_ids:
        if rid not in rules:
            rep.error(f"norm rule trace: unknown norm rule {rid}")
    if [r for r in table_ids if r in rules] != [r for r in rule_order if r in table_ids]:
        rep.error("norm rule trace: norm rules are not in norm rules file order")
    traced_items = set()
    dnc = {d.get("norm_rule_id") for d in plan.get("do_not_compare") or []}
    for t in table:
        rid = t.get("norm_rule_id")
        if rid not in rules:
            continue
        strength = rules[rid].get("strength")
        if new_format:
            want = rule_tags.get(rid, [])
            got = t.get("norm_rule_tags")
            if not isinstance(got, list):
                rep.error(f"norm rule trace {rid}: norm_rule_tags must be a list ([] if none)")
            elif sorted(got) != want:
                rep.error(f"norm rule trace {rid}: norm_rule_tags {got} do not match the comparison ({want}; [] without one)")
        if t.get("strength") != strength:
            rep.error(f"norm rule trace {rid}: strength {t.get('strength')!r} does not match the norm rules file "
                      f"({strength!r})")
        listed = t.get("item_ids")
        nv = t.get("not_verifiable")
        excluded = rules[rid].get("excluded")
        if t.get("excluded") != excluded:
            rep.error(f"norm rule trace {rid}: excluded {t.get('excluded')!r} does not match the norm rules file "
                      f"({excluded!r})")
        if excluded:
            if listed != [] or nv is not None:
                rep.error(f"norm rule trace {rid}: an excluded norm rule has item_ids: [] and no not_verifiable")
            if strength == "unspecified" and rid not in dnc:
                rep.error(f"norm rule trace {rid}: unspecified norm rule missing from do_not_compare")
            continue
        if strength == "unspecified":
            if listed or nv:
                rep.error(f"norm rule trace {rid}: an unspecified norm rule has item_ids: [] and no not_verifiable")
            if rid not in dnc:
                rep.error(f"norm rule trace {rid}: unspecified norm rule missing from do_not_compare")
            continue
        if (listed is None) == (nv is None) or (listed is not None and not listed):
            rep.error(f"norm rule trace {rid}: needs either a non-empty item_ids list or not_verifiable, not both")
        if rid in out_of_scope and nv is None:
            rep.error(f"norm rule trace {rid}: tied to an out-of-scope assumption, so must be not_verifiable")
        for iid in listed or []:
            traced_items.add(iid)
            if iid not in items:
                rep.error(f"norm rule trace {rid}: unknown DV item {iid}")
            elif rid not in (items[iid].get("norm_rule_ids") or []):
                rep.error(f"norm rule trace {rid}: lists {iid}, but {iid}.norm_rule_ids does not name {rid}")
    for iid, item in items.items():
        if item.get("withdrawn"):
            continue
        for rid in item.get("norm_rule_ids") or []:
            entry = next((t for t in table if t.get("norm_rule_id") == rid), None)
            if entry is not None and iid not in (entry.get("item_ids") or []):
                rep.error(f"{iid}: names {rid}, but the norm rule trace entry for {rid} does not list {iid}")
        if iid not in traced_items:
            rep.error(f"{iid}: not listed against any norm rule in the norm rule trace")

    for d in plan.get("do_not_compare") or []:
        rid = d.get("norm_rule_id")
        if rid not in rules:
            rep.error(f"do_not_compare: unknown norm rule {rid}")
        elif rules[rid].get("strength") != "unspecified":
            rep.error(f"do_not_compare: {rid} is not an unspecified norm rule")
        if not d.get("outcome"):
            rep.error(f"do_not_compare {rid}: missing outcome")

    for i, o in enumerate(plan.get("open") or []):
        for f in ("source", "needed", "item_ids"):
            if not o.get(f):
                rep.error(f"open[{i}]: missing {f}")
        for iid in o.get("item_ids") or []:
            if iid not in items:
                rep.error(f"open[{i}]: unknown DV item {iid}")

    finish(plan_path, rep, len(items), len(table))


def check_item(iid, item, rules, status_of, deferred_for, params, plan_assumptions, rep, new_format=False):
    if item.get("withdrawn"):
        return
    check_common(iid, item, rules, status_of, deferred_for, params, plan_assumptions, rep, new_format)


def entries(iid, item, key, components, rep, required=True):
    """The {component, what} entries of item[key]; errors for a missing list, an unknown component or no what."""
    value = item.get(key, [] if not required else None)
    if not isinstance(value, list):
        rep.error(f"{iid}: {key} must be a list of entries")
        return []
    out = []
    for n, e in enumerate(value):
        where = f"{iid}: {key}[{n}]"
        if not isinstance(e, dict):
            rep.error(f"{where}: must be an entry with component and what (skill 0.8), not free text")
            continue
        if e.get("component") not in components:
            rep.error(f"{where}: component {e.get('component')!r} is not one of {', '.join(components)}")
        if not e.get("what"):
            rep.error(f"{where}: missing what")
        out.append(e)
    return out


def check_item_08(iid, item, rules, rule_tags, property_names, rep):
    """Skill 0.8: the role, the entries naming components, properties and norm rule tags of one DV item."""
    if item.get("withdrawn"):
        return
    role = item.get("role")
    if role not in ROLES:
        rep.error(f"{iid}: role {role!r} is not one of {', '.join(ROLES)}")
    if "methods" in item:
        rep.error(f"{iid}: methods was removed in skill 0.8 (the components say where verification happens)")
    rids = [r for r in item.get("norm_rule_ids") or [] if r in rules]
    stimulus = entries(iid, item, "stimulus", STIMULUS_COMPONENTS, rep)
    if not stimulus:
        rep.error(f"{iid}: stimulus must have at least one entry")
    for n, e in enumerate(stimulus):
        for rid in e.get("violates") or []:
            if rid not in rules:
                rep.error(f"{iid}: stimulus[{n}] violates unknown norm rule {rid}")
    checks = entries(iid, item, "checks", CHECK_COMPONENTS, rep)
    constraints = entries(iid, item, "constraints", STIMULUS_COMPONENTS, rep, required=False)
    coverage = item.get("coverage")
    if not isinstance(coverage, list):
        rep.error(f"{iid}: coverage must be a list of entries")
        coverage = []
    for n, c in enumerate(coverage):
        where = f"{iid}: coverage[{n}]"
        if not isinstance(c, dict):
            rep.error(f"{where}: must be an entry with component, covergroup and coverpoints (skill 0.8), not free text")
            continue
        if c.get("component") not in COVERAGE_COMPONENTS:
            rep.error(f"{where}: component {c.get('component')!r} is not one of {', '.join(COVERAGE_COMPONENTS)}")
        if not COVERGROUP_RX.fullmatch(str(c.get("covergroup"))):
            rep.error(f"{where}: covergroup {c.get('covergroup')!r} must be cg_<name>")
        points = c.get("coverpoints")
        if not (isinstance(points, list) and points):
            rep.error(f"{where}: coverpoints must be a non-empty list")
        for p in points or []:
            if not COVERPOINT_RX.fullmatch(str(p)):
                rep.error(f"{where}: coverpoint {p!r} must be 'cp_<name>: <bins in words>'")
        if "crosses" in c and not isinstance(c["crosses"], list):
            rep.error(f"{where}: crosses must be a list")
    directives = set()
    props = item.get("properties", [])
    if not isinstance(props, list):
        rep.error(f"{iid}: properties must be a list")
        props = []
    for n, p in enumerate(props):
        where = f"{iid}: properties[{n}]"
        name = p.get("name") if isinstance(p, dict) else None
        if not PROPERTY_RX.fullmatch(str(name)):
            rep.error(f"{where}: name {name!r} must be p_<name>")
        elif name in property_names:
            rep.error(f"{where}: property {name} is already named by {property_names[name]}")
        else:
            property_names[name] = iid
        d = p.get("directives") if isinstance(p, dict) else None
        if not (isinstance(d, list) and d and set(d) <= set(DIRECTIVES) and len(set(d)) == len(d)):
            rep.error(f"{where}: directives must be one or both of assert, cover")
        else:
            directives |= set(d)
        if isinstance(p, dict) and "what" in p:
            rep.error(f"{where}: 'what' is an old name (now abstract_description, skill 0.9)")
        if not (isinstance(p, dict) and p.get("abstract_description")):
            rep.error(f"{where}: missing abstract_description")
    scenario_only = bool(rids) and all("scenario" in (rules[r].get("flags") or []) for r in rids)
    if role == "check" and not checks and "assert" not in directives:
        rep.error(f"{iid}: a check item needs a checks entry or an assert property")
    if role == "constraint" and not constraints:
        rep.error(f"{iid}: a constraint item needs a constraints entry")
    if role in ("check", "scenario") and not coverage and "cover" not in directives:
        rep.error(f"{iid}: a {role} item needs a coverage entry or a cover property")
    if role == "scenario" and not checks and not scenario_only:
        rep.error(f"{iid}: checks may be empty only when every norm rule of the item is flagged scenario")
    tags = item.get("norm_rule_tags")
    want = sorted({t for r in rids for t in rule_tags.get(r, [])})
    if not isinstance(tags, list):
        rep.error(f"{iid}: norm_rule_tags must be a list")
    elif sorted(tags) != want:
        rep.error(f"{iid}: norm_rule_tags {tags} do not match the comparison's norm rule tags of its norm rules "
                  f"({want}; [] without one)")


def check_common(iid, item, rules, status_of, deferred_for, params, plan_assumptions, rep, new_format):
    origin = item.get("origin")
    if not (isinstance(origin, list) and origin):
        rep.error(f"{iid}: origin must be a non-empty list")
        origin = []
    basis = item.get("basis_assumption_ids") or []
    for o in origin:
        if o not in ORIGINS:
            rep.error(f"{iid}: unknown origin {o!r}")
    if "accepted-reading" in origin and not any(a in status_of for a in basis):
        rep.error(f"{iid}: origin accepted-reading needs a norm rules file assumption in basis_assumption_ids")
    if "plan-assumption" in origin and not any(a in plan_assumptions for a in basis):
        rep.error(f"{iid}: origin plan-assumption needs a plan assumption in basis_assumption_ids")
    if "domain-knowledge" in origin and not item.get("origin_note"):
        rep.error(f"{iid}: origin domain-knowledge needs an origin_note")
    for f in ITEM_FIELDS_08 if new_format else ITEM_FIELDS:
        if f not in item:
            rep.error(f"{iid}: missing {f}")
    # an item whose norm rules are all flagged scenario may have no checks of its own (its checks are in other norm rules)
    rids = [r for r in item.get("norm_rule_ids") or [] if r in rules]
    scenario_only = bool(rids) and all("scenario" in (rules[r].get("flags") or []) for r in rids)
    if "norm_rule_ids" in item and not (isinstance(item["norm_rule_ids"], list) and item["norm_rule_ids"]):
        rep.error(f"{iid}: norm_rule_ids must be a non-empty list")
    if not new_format:                  # before 0.8; check_item_08 checks the entries of a 0.8 item
        for f in ("stimulus", "checks", "coverage"):
            if f == "checks" and scenario_only and item.get(f) == []:
                continue
            if f in item and not (isinstance(item[f], list) and item[f]):
                extra = " (it may be empty only when every norm rule of the item is flagged scenario)" if f == "checks" else ""
                rep.error(f"{iid}: {f} must be a non-empty list{extra}")
        if not isinstance(item.get("methods", []), list):
            rep.error(f"{iid}: methods must be a list")
        elif item.get("methods"):
            rep.warn(f"{iid}: methods is not empty (methods are not chosen yet)")
    strengths = []
    for rid in item.get("norm_rule_ids") or []:
        if rid not in rules:
            rep.error(f"{iid}: unknown norm rule {rid}")
            continue
        s = rules[rid].get("strength")
        if rules[rid].get("excluded"):
            rep.error(f"{iid}: names {rid}, which the norm rules file excludes ({rules[rid]['excluded']}); excluded "
                      "norm rules get no DV items")
            continue
        if "impl-choice" in (rules[rid].get("flags") or []) and not item.get("applies_when"):
            rep.error(f"{iid}: covers {rid}, flagged impl-choice, so applies_when is required")
        if s == "unspecified":
            rep.error(f"{iid}: names unspecified norm rule {rid}; unspecified norm rules get no DV items")
            continue
        strengths.append(s)
        # skill 0.8: a permitted norm rule kept as a scenario is a supported usage, not a configuration choice
        usage = new_format and "scenario" in (rules[rid].get("flags") or []) and "impl-choice" not in (rules[rid].get("flags") or [])
        if s in CONDITIONAL and not item.get("applies_when") and not usage:
            rep.error(f"{iid}: covers {s} norm rule {rid}, so applies_when is required")
        missing = deferred_for.get(rid, set()) - set(item.get("blocked_by_assumption_ids") or [])
        if missing:
            rep.error(f"{iid}: covers {rid}, which depends on deferred {sorted(missing)}; add to blocked_by_assumption_ids")
    if strengths:
        want = max((PRIORITY[s] for s in strengths if s in PRIORITY), key=RANK.get, default=None)
        if want and item.get("priority") != want:
            rep.error(f"{iid}: priority {item.get('priority')!r}, expected {want!r} from its norm rules' strengths")
    for aid in basis:
        if aid in plan_assumptions:
            if "plan-assumption" not in origin:
                rep.error(f"{iid}: basis_assumption_ids names plan assumption {aid}, so origin needs plan-assumption")
        elif aid not in status_of:
            rep.error(f"{iid}: basis_assumption_ids names unknown assumption {aid}")
        elif status_of[aid] not in ("accepted", "promoted"):
            rep.error(f"{iid}: basis_assumption_ids {aid} has review status {status_of[aid]!r}, not accepted")
    for aid in item.get("blocked_by_assumption_ids") or []:
        if aid not in status_of:
            rep.error(f"{iid}: blocked_by_assumption_ids names unknown assumption {aid}")
        elif status_of[aid] != "deferred":
            rep.error(f"{iid}: blocked_by_assumption_ids {aid} has review status {status_of[aid]!r}, not deferred")
    if item.get("applies_when"):
        check_applies_when(item["applies_when"], params, iid, rep)


def finish(plan_path, rep, n_items, n_rules):
    print(f"{plan_path}: {n_items} DV items, {n_rules} norm rules traced")
    for w in rep.warnings:
        print(f"WARNING: {w}")
    for e in rep.errors:
        print(f"ERROR: {e}")
    if rep.errors:
        sys.exit(1)
    print("OK")
    sys.exit(0)


if __name__ == "__main__":
    main()
