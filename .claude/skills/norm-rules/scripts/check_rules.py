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
"""Check a norm rules file (norm-rules) against the skill's format and the spec source.

Usage: check_rules.py <norm rules file> <spec-root> [--project DIR]

The names of keys and values are those of terminology.md (skills 0.20 and 0.21). A name it replaced (`rules:`,
`id`, `notes`, a norm rule's `source`, an assumption's `id` and `rule`, `run.commit`, `run.tree_clean`,
`run.build_record`, and the profile's `rule_prefixes`) is an error, and so is a norm rules file kept under rules/
instead of norm_rules/.
Quotes are checked against the source file plus every file it includes (recursively),
both as written and with [[norm:...]] / [#norm:...]#...# norm rule tag markup removed.
A skill_version older than SKILL.md's is a warning; a newer or malformed one is an error.
An assumption's optional review block must have a known status and a YYYY-MM-DD date.
A norm rule's optional excluded reason and flags must have known values; a norm rule whose strength or applies_to
suggests an exclusion, but which is neither excluded nor flagged mixed/uncertain, is a warning (and the reverse,
until run.exclusion_review records the user's review).

Profiles (skill 0.16): when run.profile names a profile, profiles/<profile>.md must exist; its front matter gives the
profile's version (checked like skill_version, against run.profile_version and run.profile_sha256), the norm rule ID
prefixes (a norm rule ID with another prefix is a warning) and the configurations a norm rule's configs: may name.
A configs: list that is empty must go with excluded: unverified-config, and the reverse.
Files written before 0.16 have no profile fields and are checked as before.

Source formats: run.source_format asciidoc (the default) is read as above. rst is read through the
shared/docblocks.py adapter: a quote must occur in the raw sources of the file's blocks, in document order, where a
table row's source is its cells' raw sources joined by " | ". Text inside `.. only::` blocks is not in the blocks.
Parts (skill 0.18): a norm rule's optional parts (the items of the list its lead-in introduces) are each quoted and
checked like a restatement, may give only the fields in PART_FIELDS, and inherit the rest from the norm rule; a part's
configs: [] means it applies in no verified configuration, and a kept norm rule must have at least one part that
applies.
The spec tree: a git clone is recorded by run.spec_commit and run.spec_tree_clean. A generated tree (skill 0.17: a spec
root with a build-record.yaml, shared/buildrecord.py) is not a git repository, and is recorded by run.spec_tree (its
build_record, base_commit, base_tree_clean and the edits applied, as in a comparison) and run.source_sha256, the
checksum of the source file. A source_sha256 that does not match, a build_record that does not exist, a base_commit
that differs from the build record's, and edits that are not the first edits of the build record are warnings.
Kept applies_to (skill 0.19): a profile whose front matter lists software in keeps_applies_to keeps some software
norm rules (it says which), so a kept applies_to: software norm rule is not warned about; a value not in APPLIES_TO is
an error.
Exits 1 if any error is found. Warnings do not change the exit status.
"""
import hashlib
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
from projectroot import ROOT as PROJECT  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_MD = SKILL_DIR / "SKILL.md"
PROFILES = SKILL_DIR / "profiles"
RUN_FIELDS = ("source", "date", "skill_version", "skill_sha256")
GIT_TREE_FIELDS = ("spec_commit", "spec_tree_clean")
SPEC_TREE_FIELDS = ("build_record", "base_commit", "base_tree_clean", "edits")
# Names replaced by terminology.md (skills 0.20 and 0.21), where they are found, and the name that replaced them.
OLD_TOP = {"rules": "norm_rules"}
OLD_RUN = {"commit": "spec_commit (or spec_tree.base_commit)", "tree_clean": "spec_tree_clean",
           "build_record": "spec_tree.build_record"}
OLD_RULE = {"id": "norm_rule_id", "notes": "note", "source": "derivation"}
OLD_PART = {"notes": "note"}
OLD_ASSUMPTION = {"id": "assumption_id", "rule": "norm_rule_id"}
OLD_PROFILE = {"rule_prefixes": "norm_rule_id_prefixes"}
PROFILE_FIELDS = ("profile", "profile_version", "profile_sha256")
SOURCE_FORMATS = ("asciidoc", "rst")
APPLIES_TO = ("hardware", "software", "both", "integrator")
REVIEW_STATUS = ("accepted", "deferred", "promoted", "out-of-scope")
EXCLUDED = ("hw-should", "hw-may", "software", "reserved", "unspecified", "not-required", "untestable",
            "restated", "unverified-config")
# Exclusions that do not follow from a norm rule's strength, so are not warned about as unexpected.
EXCLUDED_ANY_STRENGTH = ("restated", "unverified-config")
FLAGS = ("mixed", "uncertain", "from-note", "impl-choice", "scenario")
# Strengths that normally mean the statement is excluded, and the reason they imply.
EXCLUDING_STRENGTH = {"recommended": "hw-should", "discouraged": "hw-should", "permitted": "hw-may",
                      "reserved": "reserved", "unspecified": "unspecified"}
DATE_RX = re.compile(r"\d{4}-\d{2}-\d{2}")
RULE_ID_RX = re.compile(r"[A-Z][A-Z0-9]*-[A-Za-z0-9_.-]+-\d\d")
ASSUMPTION_ID_RX = re.compile(r"[A-Z][A-Z0-9]*-[A-Za-z0-9_.-]+-A\d\d")
INCLUDE_RX = re.compile(r"^include::([^\[]+)\[", re.MULTILINE)
# Inline norm rule tags wrap their text: [#norm:name]#text#. Paragraph norm rule tags sit on their own line:
# [[norm:name]].
INLINE_TAG_RX = re.compile(r"\[#norm:[^\]]*\]#(.*?)#", re.DOTALL)
BLOCK_TAG_RX = re.compile(r"\[\[norm:[^\]]*\]\]")


def parse_version(value):
    """Return a version string such as '0.3' as a tuple of ints, or None if it is not one."""
    if not re.fullmatch(r"\d+(\.\d+)*", str(value)):
        return None
    return tuple(int(n) for n in str(value).split("."))


def flatten(text):
    return " ".join(text.split())


def read_with_includes(path, seen=None):
    """Return the text of path followed by every file it includes, recursively."""
    seen = seen if seen is not None else set()
    if path in seen or not path.is_file():
        return ""
    seen.add(path)
    text = path.read_text()
    parts = [text]
    for target in INCLUDE_RX.findall(text):
        parts.append(read_with_includes((path.parent / target.strip()).resolve(), seen))
    return "\n".join(parts)


def strip_norm_tags(text):
    return BLOCK_TAG_RX.sub("", INLINE_TAG_RX.sub(r"\1", text))


def check_quote(quote, where, flat_sources, errors):
    """Check one {text, text_rendered, location} quote against the source with and without norm rule tags."""
    if not isinstance(quote, dict):
        errors.append(f"{where}: not a mapping")
        return
    if not quote.get("text"):
        errors.append(f"{where}: missing text")
    elif not any(flatten(quote["text"]) in s for s in flat_sources):
        errors.append(f"{where}: text not verbatim in source")
    if not quote.get("text_rendered"):
        errors.append(f"{where}: missing text_rendered")
    if not quote.get("location"):
        errors.append(f"{where}: missing location")


def check_exclusion(rule, rid, errors, warnings, reviewed_file=False, kept_applies_to=()):
    """Check a norm rule's excluded reason and flags, and their consistency with strength and applies_to.

    Once the user has reviewed the file (run.exclusion_review), an exclusion the strength does not imply is their decision
    and is not warned about; a norm rule that looks excludable but is not excluded is still warned about.
    """
    excluded = rule.get("excluded")
    flags = rule.get("flags") or []
    if excluded is not None and excluded not in EXCLUDED:
        errors.append(f"{rid}: excluded must be one of {', '.join(EXCLUDED)}")
    if not isinstance(flags, list):
        errors.append(f"{rid}: flags must be a list")
        return
    for flag in flags:
        if flag not in FLAGS:
            errors.append(f"{rid}: unknown flag {flag!r} (known: {', '.join(FLAGS)})")
    if len(set(flags)) != len(flags):
        errors.append(f"{rid}: repeated flag")
    # A scenario flag records a review that kept the norm rule as a scenario (a "should"/"may"
    # naming a usage the DV plan must exercise), so it is reviewed as mixed/uncertain are.
    reviewed = "mixed" in flags or "uncertain" in flags or "scenario" in flags
    implied = EXCLUDING_STRENGTH.get(rule.get("strength"))
    if rule.get("applies_to") == "software" and "software" not in kept_applies_to:
        implied = "software"
    if implied and excluded is None and not reviewed:
        warnings.append(f"{rid}: {rule.get('strength')}/{rule.get('applies_to', 'hardware')} norm rule is not excluded "
                        f"(expected excluded: {implied}, or a mixed/uncertain/scenario flag)")
    if excluded and excluded not in EXCLUDED_ANY_STRENGTH and not implied and not reviewed and not reviewed_file:
        warnings.append(f"{rid}: excluded {excluded} but strength {rule.get('strength')} does not imply it "
                        f"(add a mixed/uncertain flag if this was reviewed)")
    if rule.get("strength") == "impl-defined" and excluded is None and "impl-choice" not in flags:
        warnings.append(f"{rid}: impl-defined norm rule without the impl-choice flag")


def check_version(label, recorded, current, where, errors, warnings):
    """Compare a recorded version with the current one: newer or malformed is an error, older a warning."""
    file_version = parse_version(recorded)
    now = parse_version(current)
    if file_version is None or now is None or file_version > now:
        errors.append(f"run: {label} {recorded} is not valid for {where} version {current}")
    elif file_version < now:
        warnings.append(f"run: {label} {recorded} is older than {where} version {current} (re-run to refresh)")


def load_profile(name):
    """Return (front matter dict, file text) of profiles/<name>.md, or (None, None) if there is none."""
    path = PROFILES / f"{name}.md"
    if not path.is_file():
        return None, None
    text = path.read_text()
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    return (yaml.safe_load(match.group(1)) if match else {}) or {}, text


def check_profile(run, errors, warnings):
    """Check the run block's profile fields; return the profile's front matter (or None)."""
    if "profile" not in run:
        for field in PROFILE_FIELDS[1:]:
            if field in run:
                errors.append(f"run: {field} without profile")
        return None
    front, text = load_profile(run["profile"])
    if front is None:
        errors.append(f"run: no profile {run['profile']!r} in {PROFILES}")
        return None
    for field in PROFILE_FIELDS[1:]:
        if field not in run:
            errors.append(f"run: missing {field}")
    for key, new in OLD_PROFILE.items():
        if key in front:
            errors.append(f"profile {run['profile']}: {key!r} is an old name (now {new}, see terminology.md)")
    check_version("profile_version", run.get("profile_version"), front.get("version"),
                  f"profile {run['profile']}", errors, warnings)
    if run.get("profile_sha256") != hashlib.sha256(text.encode()).hexdigest():
        warnings.append(f"run: profile_sha256 does not match profiles/{run['profile']}.md (profile changed since this run)")
    return front


def check_configs(rule, rid, profile, errors):
    """Check a norm rule's configs list against the profile's configurations and its exclusion."""
    if "configs" not in rule:
        if rule.get("excluded") == "unverified-config":
            errors.append(f"{rid}: excluded unverified-config needs configs: []")
        return
    configs = rule["configs"]
    known = (profile or {}).get("configs") or {}
    if not isinstance(configs, list):
        errors.append(f"{rid}: configs must be a list")
        return
    if not known:
        errors.append(f"{rid}: configs given but the profile defines no configurations")
    for name in configs:
        if known and name not in known:
            errors.append(f"{rid}: unknown config {name!r} (known: {', '.join(known)})")
    if (configs == []) != (rule.get("excluded") == "unverified-config"):
        errors.append(f"{rid}: configs: [] and excluded: unverified-config go together")


PART_FIELDS = ("text", "text_rendered", "condition", "subject", "strength", "applies_to", "configs", "note")
STRENGTHS = ("required", "prohibited", "recommended", "discouraged", "permitted", "reserved", "deprecated",
             "unspecified", "impl-defined")


def check_parts(rule, rid, profile, flat_sources, errors):
    """Check a norm rule's parts (skill 0.18): one per item of the list its lead-in introduces."""
    if "parts" not in rule:
        return
    parts = rule["parts"]
    if not isinstance(parts, list) or not parts:
        errors.append(f"{rid}: parts must be a non-empty list")
        return
    known = (profile or {}).get("configs") or {}
    all_out = True
    for n, part in enumerate(parts, 1):
        where = f"{rid} part {n}"
        if not isinstance(part, dict):
            errors.append(f"{where}: not a mapping")
            continue
        for key in part:
            if key not in PART_FIELDS:
                hint = f" (now {OLD_PART[key]}, see terminology.md)" if key in OLD_PART else \
                    f" (a part has {', '.join(PART_FIELDS)})"
                errors.append(f"{where}: unknown field {key!r}{hint}")
        check_quote(dict(part, location=rule.get("location")), where, flat_sources, errors)
        if "strength" in part and part["strength"] not in STRENGTHS:
            errors.append(f"{where}: strength must be one of {', '.join(STRENGTHS)}")
        if "applies_to" in part and part["applies_to"] not in APPLIES_TO:
            errors.append(f"{where}: applies_to must be one of {', '.join(APPLIES_TO)}")
        configs = part.get("configs", rule.get("configs"))
        if "configs" in part:
            if not isinstance(part["configs"], list):
                errors.append(f"{where}: configs must be a list")
            else:
                if not known:
                    errors.append(f"{where}: configs given but the profile defines no configurations")
                for name in part["configs"]:
                    if known and name not in known:
                        errors.append(f"{where}: unknown config {name!r} (known: {', '.join(known)})")
        if configs != []:
            all_out = False
    if all_out and not rule.get("excluded"):
        errors.append(f"{rid}: every part has configs: [] (exclude the norm rule as unverified-config instead)")


def rst_sources(spec_root, source):
    """The raw sources of an RST file's blocks, in order, from the adapter."""
    import docblocks
    doc = docblocks.read(spec_root, source)
    return " ".join(b["source"] for b in doc["blocks"])


def check_spec_tree(run, spec_root, errors, warnings):
    """The run's record of the spec tree: spec_commit and spec_tree_clean for a git clone, or, for a generated tree
    (with a build-record.yaml), which has no commit of its own, spec_tree and the source's checksum."""
    import buildrecord
    record = buildrecord.load(spec_root)
    if record is None:
        for field in GIT_TREE_FIELDS:
            if field not in run:
                errors.append(f"run: missing {field}")
        if "spec_tree" in run:
            errors.append("run: spec_tree given, but the spec root has no build-record.yaml")
        return
    for field in GIT_TREE_FIELDS:
        if field in run:
            errors.append(f"run: {field} given, but the spec root is a generated tree (use spec_tree)")
    tree = run.get("spec_tree")
    if not isinstance(tree, dict):
        errors.append("run: missing spec_tree (the spec root is a generated tree with a build-record.yaml)")
        return
    for field in SPEC_TREE_FIELDS:
        if field not in tree:
            errors.append(f"run.spec_tree: missing {field}")
    if "build_record" in tree and not (PROJECT / tree["build_record"]).is_file():
        warnings.append(f"run.spec_tree: build_record {tree['build_record']} does not exist")
    now = buildrecord.summary(record)
    if "base_commit" in tree and tree["base_commit"] != now["base_commit"]:
        warnings.append("run.spec_tree: base_commit differs from the build record's (the tree was rebuilt since)")
    edits = tree.get("edits") or []
    if edits != now["edits"][:len(edits)]:
        warnings.append("run.spec_tree: edits are not the first edits of the build record (the tree was rebuilt since)")
    source = spec_root / run.get("source", "")
    if "source_sha256" not in run:
        warnings.append("run: no source_sha256 (the spec root is a generated tree with a build-record.yaml)")
    elif source.is_file() and run["source_sha256"] != hashlib.sha256(source.read_bytes()).hexdigest():
        warnings.append("run: source_sha256 does not match the source file (it changed since this run)")


def check_old_names(doc, rules_path, errors):
    """The names that terminology.md replaced (skill 0.20) are errors, each with the name that replaced it."""
    def old(where, key, new):
        errors.append(f"{where}: {key!r} is an old name (now {new}, see terminology.md)")
    for key, new in OLD_TOP.items():
        if key in doc:
            old("top level", key, new)
    for key, new in OLD_RUN.items():
        if key in (doc.get("run") or {}):
            old("run", key, new)
    for r in doc.get("norm_rules") or doc.get("rules") or []:
        where = r.get("norm_rule_id") or r.get("id") or "<no norm_rule_id>"
        for key, new in OLD_RULE.items():
            if key in r:
                old(where, key, new)
    for a in doc.get("assumptions") or []:
        where = a.get("assumption_id") or a.get("id") or "<no assumption_id>"
        for key, new in OLD_ASSUMPTION.items():
            if key in a:
                old(where, key, new)
    try:
        rel = rules_path.resolve().relative_to(PROJECT)
    except ValueError:
        return
    if rel.parts and rel.parts[0] == "rules":
        errors.append(f"{rel}: norm rules files are kept in norm_rules/, not rules/ (see terminology.md)")


def main():
    rules_path = Path(sys.argv[1])
    spec_root = Path(sys.argv[2])
    doc = yaml.safe_load(rules_path.read_text())
    errors = []
    warnings = []
    check_old_names(doc, rules_path, errors)

    run = doc.get("run") or {}
    for field in RUN_FIELDS:
        if field not in run:
            errors.append(f"run: missing {field}")
    if "exclusion_review" in run and not DATE_RX.fullmatch(str(run["exclusion_review"])):
        errors.append("run: exclusion_review must be YYYY-MM-DD")
    source_format = run.get("source_format", "asciidoc")
    if source_format not in SOURCE_FORMATS:
        errors.append(f"run: source_format must be one of {', '.join(SOURCE_FORMATS)}")

    skill_text = SKILL_MD.read_text()
    version = re.search(r"^Version: (\S+)", skill_text, re.MULTILINE)
    if version is None:
        errors.append(f"{SKILL_MD}: no 'Version:' line")
    else:
        check_version("skill_version", run.get("skill_version"), version.group(1), "SKILL.md", errors, warnings)
    if run.get("skill_sha256") != hashlib.sha256(skill_text.encode()).hexdigest():
        warnings.append("run: skill_sha256 does not match the current SKILL.md (skill changed since this run)")
    profile = check_profile(run, errors, warnings)
    check_spec_tree(run, spec_root, errors, warnings)

    if source_format == "rst":
        flat_sources = (flatten(rst_sources(spec_root, run.get("source", ""))),)
    else:
        source = read_with_includes((spec_root / run.get("source", "")).resolve())
        flat_sources = (flatten(source), flatten(strip_norm_tags(source)))
    prefixes = (profile or {}).get("norm_rule_id_prefixes") or []

    rules = doc.get("norm_rules") or []
    ids = [r.get("norm_rule_id") for r in rules]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"duplicate norm_rule_id {dup}")
    kept_applies_to = (profile or {}).get("keeps_applies_to") or []
    for value in kept_applies_to:
        if value not in APPLIES_TO:
            errors.append(f"profile: keeps_applies_to {value!r} is not one of {', '.join(APPLIES_TO)}")
    for r in rules:
        rid = r.get("norm_rule_id", "<no norm_rule_id>")
        if not RULE_ID_RX.fullmatch(rid):
            errors.append(f"{rid}: bad norm_rule_id format")
        elif prefixes and rid.split("-")[0] not in prefixes:
            warnings.append(f"{rid}: prefix is not one of the profile's ({', '.join(prefixes)})")
        if "applies_to" in r and r["applies_to"] not in APPLIES_TO:
            errors.append(f"{rid}: applies_to must be one of {', '.join(APPLIES_TO)}")
        check_exclusion(r, rid, errors, warnings, "exclusion_review" in run, kept_applies_to)
        check_configs(r, rid, profile, errors)
        check_quote(r, rid, flat_sources, errors)
        for n, restatement in enumerate(r.get("restatements") or [], 1):
            check_quote(restatement, f"{rid} restatement {n}", flat_sources, errors)
        check_parts(r, rid, profile, flat_sources, errors)

    assumptions = doc.get("assumptions") or []
    aids = [a.get("assumption_id") for a in assumptions]
    for dup in sorted({i for i in aids if aids.count(i) > 1}):
        errors.append(f"duplicate assumption_id {dup}")
    for a in assumptions:
        aid = a.get("assumption_id", "<no assumption_id>")
        if not ASSUMPTION_ID_RX.fullmatch(aid):
            errors.append(f"{aid}: bad assumption_id format")
        if "norm_rule_id" in a and a["norm_rule_id"] not in ids:
            errors.append(f"{aid}: norm_rule_id {a['norm_rule_id']} not in this norm rules file")
        check_quote(a.get("clause"), f"{aid} clause", flat_sources, errors)
        for field in ("ambiguity", "assumed_reading", "question"):
            if not a.get(field):
                errors.append(f"{aid}: missing {field}")
        if "review" in a:
            review = a["review"]
            if not isinstance(review, dict):
                errors.append(f"{aid}: review is not a mapping")
                continue
            if review.get("status") not in REVIEW_STATUS:
                errors.append(f"{aid}: review status must be one of {', '.join(REVIEW_STATUS)}")
            if not DATE_RX.fullmatch(str(review.get("date", ""))):
                errors.append(f"{aid}: review date must be YYYY-MM-DD")
            if review.get("status") == "promoted" and "norm_rule_id" not in a:
                warnings.append(f"{aid}: review status promoted but no norm_rule_id names the extracted norm rule")

    print(f"{rules_path}: {len(rules)} norm rules, {len(assumptions)} assumptions")
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if not errors:
        print("OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
