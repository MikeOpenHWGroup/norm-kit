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
"""Compare the norm rule tags ([[norm:...]], [#norm:...]#...#) in a spec source file with a norm rules file.

Usage:
  compare_tags.py generate <source> <norm rules file> <spec-root> <out.yaml>
  compare_tags.py check <comparison.yaml> <spec-root>
  compare_tags.py tags <file.adoc>
generate and check also take --project DIR (see shared/projectroot.py).

<source> is relative to <spec-root> (e.g. src/unpriv/rv32.adoc).
The names of keys and values are those of terminology.md (tag-compare 0.8); a name it replaced is an error.

Norm rule tags and norm rule quotes are matched by position, not by fuzzy text: the source is stripped of norm rule tag
markup, whitespace is collapsed, and each norm rule tag's span and each norm rule quote's span are located in that text.
Overlapping spans are links, so one norm rule tag may link to several norm rules and one norm rule to
several norm rule tags. A norm rule tag whose span starts and ends within 2 characters of its norm rule's is the same;
markup that renders as no text at either end of the norm rule tag (a block delimiter such as a table's closing |===,
a block attribute list or anchor, a list continuation) is left out of that test (see trim_markup). A norm rule with parts (a lead-in and its list, norm-rules 0.18) spans from its lead-in
to the end of its last part. A quote that occurs more than once in its section is placed at the first occurrence at or after the previous
norm rule (strictly after it when both are schema norm rules with the same quote: one schema norm rule per diagram
field). A paragraph norm rule tag on an include:: line spans the whole included file, as Asciidoctor expands the
include before tagging; the entry then names the file in included_file.
A row norm rule tag covers its table row, but not a norm rule that another norm rule tag inside the row already covers
(e.g. a tagged sentence in the description cell): that norm rule is linked to its own norm rule tag only.

The span logic (shared/normtags.py) re-implements what docs-resources' normative-rules/tags.rb extracts;
see normtags.py for what it follows.

The comparison file lists norm_rule_tags (one entry per norm rule tag: norm_rule_tag, its norm_rule_ids, relation,
note) and norm_rules_without_norm_rule_tags (one entry per norm rule no norm rule tag reaches: norm_rule_id, note).
The *_ids keys (norm_rule_ids, restated_norm_rule_ids for norm rules the norm rule tag reaches only through a
restatement, excluded_norm_rule_ids, norm_rule_id) hold norm rule IDs of the norm rules file, where each norm rule's
analysis is. A norm rule tag whose linked norm rules (or, with none, restatement norm rules) are all excluded by the
norm rules file's exclusion review has relation excluded; a norm rule tag linked to some excluded norm rules lists them
in excluded_norm_rule_ids. A norm rule without norm rule tags that is excluded carries its reason in excluded.

generate keeps the note and relation_override of every norm rule tag and norm rule already in <out.yaml>, and writes a
blank line before each top-level section and each entry of norm_rule_tags and norm_rules_without_norm_rule_tags, for
readability. It records the skill (skill_version, skill_sha256 of SKILL.md) and this script (script, script_sha256).
check re-derives everything and reports any difference, a missing note, or a stale sha256; a comparison with no
skill_version (written before 0.8 and migrated, not regenerated) is a warning.
The spec root is a git clone (the run records spec_commit) or a generated tree with a build-record.yaml, such as
adoc-out/cv32e40p (the run records spec_tree and source_sha256, and needs $TAGS_RB; see spec_state).

A comparison may name its chapter's author notes (author_notes: a project path such as
prs/cv32e40p/exceptions_interrupts-tags.md); generate keeps it. check then reads the notes' *Tracked items* table
(tag-compare, *Tracked items*): one row per rewording, question or typo raised with the authors, with the columns
ID | Kind | Status | Norm rule tags | Item | History. It checks that each ID is <PREFIX>-<nn>, unique, with the prefix of the
chapter's norm rule tags in upper case (TRAP for trap_...); that the kind and status are known (answered only for a
question, applied never for one); that each norm rule tag named (in backticks, or "-" for none) is the chapter's; and
that the history, entries "<YYYY-MM-DD> <status>[: <reason>]" separated by "; ", starts with proposed, runs in date
order, gives a reason for every other status, and ends with the row's status. Open items (proposed or accepted) are
listed as INFO: they do not hold Step 2 open.

tags prints {name: text} as JSON (used to test the span logic against docs-resources' expected output).
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import yaml

NORMTAGS = Path(__file__).resolve().parent / "shared" / "normtags.py"
sys.path.insert(0, str(NORMTAGS.parent))
from normtags import Source, flatten, strip_norm_tags  # noqa: E402
import buildrecord  # noqa: E402
from projectroot import ROOT  # noqa: E402

SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"
SCRIPT = "tag-compare/scripts/compare_tags.py"      # recorded by skill: the skill may be installed anywhere
RELATIONS = ("same", "split", "merged", "partial", "restatement", "norm-rule-tag-only", "excluded")
NEEDS_NOTE = ("norm-rule-tag-only",)
RUN_FIELDS = ("norm_rules_file", "norm_rules_sha256", "date", "script", "script_sha256")
ITEM_KINDS = ("rewording", "question", "typo")
ITEM_STATUSES = ("proposed", "accepted", "applied", "answered", "dropped")
ITEM_OPEN = ("proposed", "accepted")
ITEM_COLUMNS = ("ID", "Kind", "Status", "Norm rule tags", "Item", "History")
ITEMS_HEADING = "## Tracked items"
HISTORY_RX = re.compile(r"(\d{4}-\d{2}-\d{2}) ([a-z]+)(?:: (.+))?$")
# Names replaced by terminology.md (0.8), where they are found, and the name that replaced them.
OLD_TOP = {"norm_rules_without_tags": "norm_rules_without_norm_rule_tags"}
OLD_RUN = {"tool": "script", "tool_sha256": "script_sha256", "rules_file": "norm_rules_file",
           "rules_sha256": "norm_rules_sha256", "rules_spec_commit": "norm_rules_spec_commit"}
OLD_SUMMARY = {"tag-only": "norm_rule_tag_only", "norm_rules_without_tags": "norm_rules_without_norm_rule_tags",
               "norm_rules_without_tags_excluded": "norm_rules_without_norm_rule_tags_excluded"}
OLD_TAG = {"tag_covered": "norm_rule_tag_covered"}
OLD_VALUES = {"tag-only": "norm-rule-tag-only"}


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------------------------
# Matching


INCLUDE_LINE_RX = re.compile(r"^include::([^\[]+)\[")


class Unit:
    """One file of the source: the main file or a file it includes. section_at() falls back to the include point."""

    def __init__(self, path, rel, parent=None, parent_pos=0):
        self.path, self.rel, self.parent, self.parent_pos = path, rel, parent, parent_pos
        self.src = Source(path.read_text(errors="replace"))

    def section_at(self, pos):
        anchor, heading = self.src.section_at(pos)
        if anchor is None and self.parent is not None:
            return self.parent.section_at(self.parent_pos)
        return anchor, heading

    def doc_key(self, pos):
        """Sort key of a position in document order: an included file sorts at its include point."""
        if self.parent is None:
            return (pos,)
        return self.parent.doc_key(self.parent_pos) + (pos,)

    def location(self, pos, main_rel):
        anchor, heading = self.section_at(pos)
        if self.parent is None:
            return f"{self.rel} § {anchor} ({heading})"
        return f"{self.rel} (included in {main_rel} § {anchor} ({heading}))"


def load_units(spec_root, source_rel):
    """Return the main file and every file it includes (recursively), main first, in include order."""
    spec_root = Path(spec_root).resolve()
    units, seen = [], set()

    def add(path, parent, parent_pos):
        if path in seen or not path.is_file():
            return
        seen.add(path)
        unit = Unit(path, str(path.relative_to(spec_root)), parent, parent_pos)
        units.append(unit)
        for i, line in enumerate(unit.src.lines):
            m = INCLUDE_LINE_RX.match(line)
            if m and not unit.src.comment[i]:
                pos, _ = unit.src.to_flat(unit.src.line_start[i], unit.src.line_start[i])
                add((path.parent / m.group(1).strip()).resolve(), unit, pos)

    add((spec_root / source_rel).resolve(), None, 0)
    return units


def find_quote(units, quote, anchor, where, problems, after=None, strict=False):
    """Return (unit index, start, end) of a norm rule quote, using its location's anchor to choose between occurrences.

    after is the (unit index, start, end) span of the previous norm rule: norm rules files are in document order, so of
    several occurrences in the section the first one at or after the previous norm rule's start is taken (strictly
    after it if strict is set).
    """
    q = flatten(strip_norm_tags(quote))
    hits = []
    for ui, unit in enumerate(units):
        k = unit.src.flat.find(q)
        while k != -1:
            hits.append((ui, k))
            k = unit.src.flat.find(q, k + 1)
    if not hits:
        problems.append(f"{where}: quote not found in the stripped source or its included files")
        return None
    in_section = [h for h in hits if units[h[0]].section_at(h[1])[0] == anchor]
    chosen = in_section or hits
    if not in_section:
        problems.append(f"{where}: quote not found in section {anchor}; using its first occurrence")
    elif len(in_section) > 1:
        # compared in document order, so an included diagram sorts at its include point
        def is_later(h):
            here, prev = units[h[0]].doc_key(h[1]), units[after[0]].doc_key(after[1])
            return here > prev if strict else here >= prev

        later = [h for h in in_section if after is None or is_later(h)]
        later.sort(key=lambda h: units[h[0]].doc_key(h[1]))
        if later:
            chosen = later
        else:
            problems.append(f"{where}: quote occurs {len(in_section)} times in section {anchor}, none after the previous "
                            "norm rule; using the first")
    ui, k = chosen[0]
    return (ui, k, k + len(q))


def overlap(a, b):
    if a[0] != b[0]:
        return 0
    return max(0, min(a[2], b[2]) - max(a[1], b[1]))


def location_anchor(location):
    m = re.search(r"§ (\S+)", location or "")
    return m.group(1) if m else None


def covered_inside(span, rule_span, inner):
    """True if the part of rule_span that lies in a row norm rule tag's span is covered by the norm rule tags inside the
    row (inner: their spans), but for a punctuation mark or a space at each end of each of them."""
    start, end = max(span[1], rule_span[1]), min(span[2], rule_span[2])
    left, n = set(range(start, end)), 0
    for _, a, b in inner:
        if a < end and b > start:
            left -= set(range(a, b))
            n += 1
    return n > 0 and len(left) <= 2 * n


def derive(source_rel, rules_path, spec_root):
    """Return (norm_rule_tags, norm_rules_without_norm_rule_tags, problems, src, rules_doc)."""
    units = load_units(spec_root, source_rel)
    src = units[0].src
    rules_doc = yaml.safe_load(Path(rules_path).read_text()) or {}
    problems = []
    for unit in units:
        problems += [f"{unit.rel}: {w}" for w in unit.src.warnings]
    main_spans, restatement_spans = {}, {}
    previous, previous_rule = None, {}
    for r in rules_doc.get("norm_rules") or []:
        rid = r["norm_rule_id"]
        anchor = location_anchor(r.get("location"))
        # the skill records one schema norm rule per diagram field, so two schema norm rules in a row with the same
        # quote are two copies of the field (e.g. the hip and hie diagrams), not two readings of one sentence
        strict = r.get("derivation") == "schema" and previous_rule.get("derivation") == "schema" \
            and flatten(previous_rule.get("text", "")) == flatten(r["text"])
        span = find_quote(units, r["text"], anchor, rid, problems, previous, strict)
        previous_rule = r
        if span:
            # a norm rule with parts (a lead-in and its list) runs from its lead-in to the end of its last part
            for n, part in enumerate(r.get("parts") or [], 1):
                ps = find_quote(units, part["text"], anchor, f"{rid} part {n}", problems, span)
                if ps and ps[0] == span[0] and ps[2] > span[2]:
                    span = (span[0], span[1], ps[2])
            main_spans[rid] = span
            previous = span
            computed = units[span[0]].section_at(span[1])[0]
            if computed != anchor:
                problems.append(f"{rid}: location anchor {anchor} differs from the computed section {computed}")
        restatement_spans[rid] = []
        for n, rs in enumerate(r.get("restatements") or [], 1):
            span = find_quote(units, rs["text"], location_anchor(rs.get("location")), f"{rid} restatement {n}", problems)
            if span:
                restatement_spans[rid].append(span)
    rule_order = [r["norm_rule_id"] for r in rules_doc.get("norm_rules") or []]
    excluded = {r["norm_rule_id"]: r["excluded"] for r in rules_doc.get("norm_rules") or [] if r.get("excluded")}

    tags = []
    for ui, unit in enumerate(units):
        for t in unit.src.tags:
            span = (ui, t["start"], t["end"])
            included = None
            if INCLUDE_LINE_RX.match(t["text"]):
                # a paragraph norm rule tag on an include:: line tags the included block (Asciidoctor expands includes
                # first)
                child = [ci for ci, u in enumerate(units) if u.parent is unit and t["start"] <= u.parent_pos <= t["end"]]
                if child:
                    included = units[child[0]].rel
                    span = (child[0], 0, len(units[child[0]].src.flat))
            # a row norm rule tag leaves the norm rules that are tagged inside the row to their own norm rule tags
            inner = [(ui, u["start"], u["end"]) for u in unit.src.tags
                     if u is not t and t["start"] <= u["start"] and u["end"] <= t["end"]] if t["form"] == "row" else []
            rules = [rid for rid in rule_order if rid in main_spans and overlap(span, main_spans[rid])
                     and not covered_inside(span, main_spans[rid], inner)]
            rest = [rid for rid in rule_order if rid not in rules
                    and any(overlap(span, s) and not covered_inside(span, s, inner) for s in restatement_spans[rid])]
            covered = set()
            for rid in rules:
                _, a, b = main_spans[rid]
                covered.update(range(max(a, span[1]), min(b, span[2])))
            length = max(1, span[2] - span[1])
            entry = {"norm_rule_tag": t["name"][len("norm:"):] if t["name"].startswith("norm:") else t["name"],
                     "form": t["form"], "text": t["text"]}
            if included:
                entry["included_file"] = included
            entry = dict(entry, location=unit.location(t["start"], source_rel), norm_rule_ids=rules, restated_norm_rule_ids=rest,
                         norm_rule_tag_covered=round(len(covered) / length, 2))
            if any(rid in excluded for rid in rules + rest):
                entry["excluded_norm_rule_ids"] = [rid for rid in rules + rest if rid in excluded]
            text_span = (span[0], *trim_markup(units[span[0]].src.flat, span[1], span[2]))
            tags.append(dict(entry, _span=span, _text_span=text_span))
    for t in tags:
        t["relation"] = suggest(t, tags, main_spans)
        linked_rules = t["norm_rule_ids"] or t["restated_norm_rule_ids"]
        if linked_rules and all(rid in excluded for rid in linked_rules):
            t["relation"] = "excluded"
    linked = {rid for t in tags for rid in t["norm_rule_ids"] + t["restated_norm_rule_ids"]}
    without = [{"norm_rule_id": rid, "excluded": excluded[rid]} if rid in excluded else {"norm_rule_id": rid}
               for rid in rule_order if rid not in linked]
    for t in tags:
        del t["_span"], t["_text_span"]
    return tags, without, problems, units, rules_doc


# Markup that renders as no text, at either end of a norm rule tag's span (in the flattened source): a block delimiter
# (a table's |===, !===, ,=== or :===; an open block's --; ----, ====, ****, ...., ____, ++++, ////), a block attribute
# list or anchor ([cols="20,80"], [NOTE], [%header], [.role], [[id]], [#id]) and a list continuation (+). An open block
# over a lead-in and its table takes the table's closing |===, which no norm rule quotes: without this, the relation
# would be partial.
MARKUP_TOKEN = (r"(?:[|!,:]={3,}|--|-{4,}|={4,}|\*{4,}|\.{4,}|_{4,}|\+{4,}|/{4,}|\+"
                r"|\[\[[^\[\]\s]+\]\]|\[(?:[A-Za-z#%.][^\[\]]*)?\])")
MARKUP_HEAD_RX = re.compile(rf"\s*{MARKUP_TOKEN}(?=\s|$)")
MARKUP_TAIL_RX = re.compile(rf"(?:^|(?<=\s)){MARKUP_TOKEN}\s*$")


def trim_markup(flat, start, end):
    """(start, end) of flat[start:end] without markup-only tokens and white space at either end; a span of markup
    alone is returned as it is."""
    start0, end0 = start, end
    while True:
        m = MARKUP_HEAD_RX.match(flat, start, end)
        if not m or m.end() >= end:
            break
        start = m.end()
    while True:
        m = MARKUP_TAIL_RX.search(flat, start, end)
        if not m or m.start() <= start:
            break
        end = m.start()
    while start < end and flat[start].isspace():
        start += 1
    while end > start and flat[end - 1].isspace():
        end -= 1
    return (start, end) if start < end else (start0, end0)


def suggest(tag, tags, main_spans):
    span = tag.get("_text_span") or tag["_span"]
    if not tag["norm_rule_ids"]:
        return "restatement" if tag["restated_norm_rule_ids"] else "norm-rule-tag-only"
    if len(tag["norm_rule_ids"]) >= 2:
        return "split"
    rid = tag["norm_rule_ids"][0]
    _, r0, r1 = main_spans[rid]
    tags_on_rule = [t for t in tags if rid in t["norm_rule_ids"]]
    if r0 <= span[1] and r1 >= span[2] and len(tags_on_rule) >= 2:
        return "merged"
    if abs(r0 - span[1]) <= 2 and abs(r1 - span[2]) <= 2:
        return "same"
    return "partial"


# ---------------------------------------------------------------------------------------------------------------
# Commands


def git_rev(path, rev):
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", rev], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def git_head(path):
    """The commit of the repository that tracks `path`, or None (see buildrecord.git_commit)."""
    return buildrecord.git_commit(path)


def docs_resources_commit(spec_root):
    """The docs-resources commit the spec pins (its submodule gitlink at HEAD), or None if it has no such submodule.

    Read from the spec repository rather than from the submodule's own checkout, which is usually not initialised:
    `git -C <spec>/docs-resources rev-parse HEAD` then falls through to the spec's own HEAD.
    """
    return git_rev(spec_root, "HEAD:docs-resources") if git_head(spec_root) else None


def spec_state(spec_root, source_rel):
    """The run fields that say which version of the spec was compared.

    A git clone: spec_commit (its HEAD) and, if it has docs-resources as a submodule, docs_resources_commit (the
    commit it pins).
    A generated tree with a build-record.yaml (shared/buildrecord.py), which has no commit: spec_tree (the record's
    path, the commit the tree was built from and the edit files applied), source_sha256 (the source file's checksum),
    and docs_resources_commit, the HEAD of the docs-resources clone that holds the tags.rb named by $TAGS_RB (the one
    the tree's `make tags` uses), with tags_rb its path.
    """
    rec = buildrecord.load(spec_root)
    if rec is None:
        pinned = docs_resources_commit(spec_root)
        return {"spec_commit": git_head(spec_root), **({"docs_resources_commit": pinned} if pinned else {})}
    tags_rb = os.environ.get("TAGS_RB")
    return {
        "spec_tree": {"build_record": project_path(buildrecord.path_of(spec_root)), **buildrecord.summary(rec)},
        "source_sha256": sha256_file(Path(spec_root) / source_rel),
        "tags_rb": project_path(tags_rb) if tags_rb else None,
        "docs_resources_commit": git_head(Path(tags_rb).resolve().parent) if tags_rb else None,
    }


def project_path(path):
    """`path` relative to the project root when it lies inside it, so the file records the same value however
    the path was given; otherwise the absolute path."""
    p = Path(path).resolve()
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def from_project(path):
    """Inverse of project_path: a relative path is taken from the project root, not the working directory."""
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def effective(t):
    return t.get("relation_override") or t["relation"]


def summary(tags, without):
    """The counts: one per relation (its value in snake case, e.g. norm_rule_tag_only), then the norm rules without
    norm rule tags, and how many of them are excluded."""
    counts = {rel.replace("-", "_"): 0 for rel in RELATIONS}
    for t in tags:
        rel = effective(t).replace("-", "_")
        if rel in counts:
            counts[rel] += 1
    counts["norm_rules_without_norm_rule_tags"] = len(without)
    counts["norm_rules_without_norm_rule_tags_excluded"] = sum(1 for r in without if r.get("excluded"))
    return counts


def spaced(text):
    """The dumped YAML with a blank line before each top-level section and each norm rule tag or norm rule entry."""
    return BLANK_BEFORE_RX.sub(lambda m: "\n" + m.group(0), text)


BLANK_BEFORE_RX = re.compile(r"^(?:author_notes|summary|norm_rule_tags|norm_rules_without_norm_rule_tags):"
                             r"|^- (?:norm_rule_tag|norm_rule_id):", re.M)


def cmd_generate(source_rel, rules_path, spec_root, out_path):
    tags, without, problems, _, rules_doc = derive(source_rel, rules_path, spec_root)
    old = {}
    if Path(out_path).is_file():
        old = yaml.safe_load(Path(out_path).read_text()) or {}
    old_tags = {t["norm_rule_tag"]: t for t in old.get("norm_rule_tags") or []}
    old_rules = {r["norm_rule_id"]: r for r in old.get("norm_rules_without_norm_rule_tags") or []}
    out_tags = []
    for t in tags:
        prev = old_tags.get(t["norm_rule_tag"], {})
        entry = dict(t)
        if prev.get("relation_override"):
            entry["relation_override"] = prev["relation_override"]
        entry["note"] = prev.get("note", "")
        out_tags.append(entry)
    out_without = [dict(r, note=old_rules.get(r["norm_rule_id"], {}).get("note", "")) for r in without]
    state = spec_state(spec_root, source_rel)
    if "spec_tree" in state and not state["docs_resources_commit"]:
        sys.exit("the spec root is a generated tree: set TAGS_RB to the tags.rb its build uses, in a docs-resources clone")
    rules_run = rules_doc.get("run") or {}
    skill_text = SKILL_MD.read_text()
    doc = {
        "run": {
            "source": source_rel,
            **state,
            "norm_rules_file": project_path(rules_path),
            "norm_rules_sha256": sha256_file(rules_path),
            "norm_rules_spec_commit": rules_run.get("spec_commit") or (rules_run.get("spec_tree") or {}).get("base_commit"),
            "date": date.today().isoformat(),
            "skill_version": skill_version(skill_text),
            "skill_sha256": hashlib.sha256(skill_text.encode()).hexdigest(),
            "script": SCRIPT,
            "script_sha256": sha256_file(__file__),
            "normtags_sha256": sha256_file(NORMTAGS),
        },
        "summary": summary(out_tags, out_without),
        "norm_rule_tags": out_tags,
        "norm_rules_without_norm_rule_tags": out_without,
    }
    if old.get("author_notes"):
        doc = {"run": doc["run"], "author_notes": old["author_notes"],
               **{k: v for k, v in doc.items() if k != "run"}}
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(spaced(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000)))
    print(f"{out_path}: {len(out_tags)} norm rule tags, {len(out_without)} norm rules without norm rule tags")
    for p in problems:
        print(f"WARNING: {p}")
    return 0


def skill_version(skill_text):
    m = re.search(r"^Version: (\S+)", skill_text, re.MULTILINE)
    return m.group(1) if m else None


def parse_version(value):
    """A version string such as '0.8' as a tuple of ints, or None if it is not one."""
    return tuple(int(n) for n in str(value).split(".")) if re.fullmatch(r"\d+(\.\d+)*", str(value)) else None


def check_old_names(doc, errors):
    """The names that terminology.md replaced (0.8) are errors, each with the name that replaced it."""
    def old(where, name, new):
        errors.append(f"{where}: {name!r} is an old name (now {new}, see terminology.md)")
    for key, new in OLD_TOP.items():
        if key in doc:
            old("top level", key, new)
    run = doc.get("run") or {}
    for key, new in OLD_RUN.items():
        if key in run:
            old("run", key, new)
    path = str(run.get("norm_rules_file") or run.get("rules_file") or "")
    if path.startswith("rules/"):
        errors.append(f"run: norm_rules_file {path} is under rules/ (norm rules files are kept in norm_rules/)")
    for key, new in OLD_SUMMARY.items():
        if key in (doc.get("summary") or {}):
            old("summary", key, new)
    for t in doc.get("norm_rule_tags") or []:
        where = t.get("norm_rule_tag", "<no norm_rule_tag>")
        for key, new in OLD_TAG.items():
            if key in t:
                old(where, key, new)
        for key in ("relation", "relation_override"):
            if t.get(key) in OLD_VALUES:
                old(f"{where}: {key}", t[key], OLD_VALUES[t[key]])


def check_skill(run, errors, warnings):
    """The skill that made the comparison: none recorded is a warning (a comparison migrated, not regenerated)."""
    if "skill_version" not in run:
        warnings.append("run: skill version not recorded (migrated from before tag-compare 0.8, not regenerated)")
        return
    skill_text = SKILL_MD.read_text()
    recorded, now = parse_version(run["skill_version"]), parse_version(skill_version(skill_text))
    if recorded is None or now is None or recorded > now:
        errors.append(f"run: skill_version {run['skill_version']} is not valid for SKILL.md version {skill_version(skill_text)}")
    elif recorded < now:
        warnings.append(f"run: skill_version {run['skill_version']} is older than SKILL.md version {skill_version(skill_text)}")
    elif run.get("skill_sha256") != hashlib.sha256(skill_text.encode()).hexdigest():
        warnings.append("run.skill_sha256 does not match SKILL.md (skill changed since generation)")


def cmd_check(comparison_path, spec_root):
    doc = yaml.safe_load(Path(comparison_path).read_text()) or {}
    run = doc.get("run") or {}
    errors, warnings = [], []
    check_old_names(doc, errors)
    if errors:
        return report(comparison_path, errors, warnings)
    generated = "spec_tree" in run
    spec_fields = ("spec_tree", "source_sha256", "tags_rb") if generated else ("spec_commit",)
    if generated or docs_resources_commit(spec_root):      # a spec without the submodule has no commit to record
        spec_fields += ("docs_resources_commit",)
    for f in ("source",) + spec_fields + RUN_FIELDS:
        if not run.get(f):
            errors.append(f"run: missing {f}")
    if errors:
        return report(comparison_path, errors, warnings)
    rules_file = from_project(run["norm_rules_file"])
    if run["norm_rules_sha256"] != sha256_file(rules_file):
        errors.append("run.norm_rules_sha256 does not match the norm rules file: regenerate")
    if generated:
        now = spec_state(spec_root, run["source"]) if buildrecord.load(spec_root) else None
        if now is None:
            errors.append(f"run.spec_tree: {spec_root} has no build-record.yaml")
        else:
            if run["source_sha256"] != now["source_sha256"]:
                errors.append("run.source_sha256 does not match the source file (it changed since generation)")
            if run["spec_tree"] != now["spec_tree"]:
                warnings.append("run.spec_tree does not match the tree's build-record.yaml (rebuilt since generation)")
            if not os.environ.get("TAGS_RB"):
                warnings.append("TAGS_RB is not set: run.docs_resources_commit not checked")
            elif run["docs_resources_commit"] != now["docs_resources_commit"]:
                warnings.append("run.docs_resources_commit does not match the docs-resources clone of $TAGS_RB")
    else:
        if run["spec_commit"] != git_head(spec_root):
            errors.append("run.spec_commit does not match the spec repository HEAD")
        if run.get("docs_resources_commit") != docs_resources_commit(spec_root):
            warnings.append("run.docs_resources_commit does not match the docs-resources commit the spec pins")
    check_skill(run, errors, warnings)
    if run["script_sha256"] != sha256_file(__file__):
        warnings.append("run.script_sha256 does not match this script (script changed since generation)")
    if not run.get("normtags_sha256"):
        warnings.append("run has no normtags_sha256 (generated before it was recorded): regenerate to record it")
    elif run["normtags_sha256"] != sha256_file(NORMTAGS):
        warnings.append("run.normtags_sha256 does not match shared/normtags.py (norm rule tag model changed since generation)")
    tags, without, problems, _, _ = derive(run["source"], rules_file, spec_root)
    warnings += problems
    got = doc.get("norm_rule_tags") or []
    if [t.get("norm_rule_tag") for t in got] != [t["norm_rule_tag"] for t in tags]:
        errors.append(f"norm_rule_tags differ from the source: file has {[t.get('norm_rule_tag') for t in got]}, "
                      f"source has {[t['norm_rule_tag'] for t in tags]}")
    for g, t in zip(got, tags):
        name = t["norm_rule_tag"]
        for f in ("form", "text", "included_file", "location", "norm_rule_ids", "restated_norm_rule_ids",
                  "excluded_norm_rule_ids", "norm_rule_tag_covered", "relation"):
            if g.get(f) != t.get(f):
                errors.append(f"{name}: {f} is {g.get(f)!r}, derived {t.get(f)!r}")
        ov = g.get("relation_override")
        if ov is not None:
            if ov not in RELATIONS:
                errors.append(f"{name}: relation_override {ov!r} is not one of {', '.join(RELATIONS)}")
            elif ov == g.get("relation"):
                errors.append(f"{name}: relation_override repeats relation")
            if not g.get("note"):
                errors.append(f"{name}: relation_override needs a note")
        if effective(g) in NEEDS_NOTE and not g.get("note"):
            errors.append(f"{name}: {effective(g)} needs a note")
    got_without = doc.get("norm_rules_without_norm_rule_tags") or []
    if [{k: v for k, v in r.items() if k != "note"} for r in got_without] != without:
        errors.append("norm_rules_without_norm_rule_tags differ: file has "
                      f"{[r.get('norm_rule_id') for r in got_without]}, derived {[r['norm_rule_id'] for r in without]}"
                      " (or an excluded reason differs)")
    for r in got_without:
        if not r.get("note"):
            errors.append(f"norm_rules_without_norm_rule_tags {r.get('norm_rule_id')}: needs a note")
    if doc.get("summary") != summary(got, got_without):
        errors.append(f"summary is {doc.get('summary')}, expected {summary(got, got_without)}")
    infos = []
    if doc.get("author_notes"):
        notes = from_project(doc["author_notes"])
        if not Path(notes).is_file():
            errors.append(f"author_notes: not found: {doc['author_notes']}")
        else:
            infos = check_tracked_items(Path(notes).read_text(), [t["norm_rule_tag"] for t in tags], errors)
    return report(comparison_path, errors, warnings, len(got), len(got_without), infos)


def table_cells(line):
    """The cells of one Markdown table row; a "\\|" inside a cell is a literal "|"."""
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", body)]


def tracked_items(text):
    """The rows of the author notes' Tracked items table, as dicts keyed by ITEM_COLUMNS; None if there is no such
    section; a str (the problem) if the table is malformed."""
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == ITEMS_HEADING)
    except StopIteration:
        return None
    rows = []
    for line in lines[start + 1:]:
        if line.startswith("## "):
            break
        if line.lstrip().startswith("|"):
            rows.append(table_cells(line))
    if len(rows) < 2 or tuple(rows[0]) != ITEM_COLUMNS:
        return f"the {ITEMS_HEADING} table must have the columns {' | '.join(ITEM_COLUMNS)}"
    out = []
    for cells in rows[2:]:
        if len(cells) != len(ITEM_COLUMNS):
            return f"tracked item row {cells[0] if cells else '?'}: {len(cells)} cells, expected {len(ITEM_COLUMNS)}"
        out.append(dict(zip(ITEM_COLUMNS, cells)))
    return out


def tag_prefix(tag_names):
    """The chapter's ID prefix for tracked items: the norm rule tags' common first word, in upper case."""
    heads = {n.split("_", 1)[0] for n in tag_names}
    return heads.pop().upper() if len(heads) == 1 else None


def check_tracked_items(text, tag_names, errors):
    """Check the author notes' Tracked items table; return the INFO lines (the open items)."""
    items = tracked_items(text)
    if items is None:
        errors.append(f"author_notes: no {ITEMS_HEADING} section")
        return []
    if isinstance(items, str):
        errors.append(f"author_notes: {items}")
        return []
    prefix = tag_prefix(tag_names)
    seen, open_items = set(), []
    for it in items:
        iid = it["ID"]
        where = f"tracked item {iid}"
        m = re.fullmatch(r"([A-Z][A-Z0-9]*)-(\d{2,})", iid)
        if not m:
            errors.append(f"{where}: ID must be <PREFIX>-<nn>")
        elif prefix and m.group(1) != prefix:
            errors.append(f"{where}: ID prefix must be {prefix} (the chapter's norm rule tags)")
        if iid in seen:
            errors.append(f"{where}: duplicate ID")
        seen.add(iid)
        kind, status = it["Kind"], it["Status"]
        if kind not in ITEM_KINDS:
            errors.append(f"{where}: kind {kind!r} is not one of {', '.join(ITEM_KINDS)}")
        if status not in ITEM_STATUSES:
            errors.append(f"{where}: status {status!r} is not one of {', '.join(ITEM_STATUSES)}")
        if status == "answered" and kind != "question":
            errors.append(f"{where}: only a question can be answered")
        if status == "applied" and kind == "question":
            errors.append(f"{where}: a question is answered, not applied")
        names = it["Norm rule tags"]
        if names not in ("-", "—"):
            for name in [n.strip() for n in names.split(",")]:
                if not re.fullmatch(r"`[^`]+`", name):
                    errors.append(f"{where}: norm rule tag {name!r} must be in backticks (or the cell \"-\")")
                elif name.strip("`") not in tag_names:
                    errors.append(f"{where}: norm rule tag {name} is not one of the chapter's")
        if not it["Item"]:
            errors.append(f"{where}: the item is empty")
        history = [h.strip() for h in re.split(r";\s*(?=\d{4}-\d{2}-\d{2} )", it["History"]) if h.strip()]
        parsed = []
        for h in history:
            hm = HISTORY_RX.fullmatch(h)
            if not hm:
                errors.append(f"{where}: history entry {h!r} must be \"<YYYY-MM-DD> <status>[: <reason>]\"")
                continue
            parsed.append(hm.groups())
            if hm.group(2) not in ITEM_STATUSES:
                errors.append(f"{where}: history status {hm.group(2)!r} is not one of {', '.join(ITEM_STATUSES)}")
            elif hm.group(2) != "proposed" and not hm.group(3):
                errors.append(f"{where}: history entry {h!r} needs a reason")
        if parsed:
            if parsed[0][1] != "proposed":
                errors.append(f"{where}: the history must start with proposed")
            if [d for d, _, _ in parsed] != sorted(d for d, _, _ in parsed):
                errors.append(f"{where}: the history is not in date order")
            if parsed[-1][1] != status:
                errors.append(f"{where}: status {status} is not the last in its history ({parsed[-1][1]})")
        elif not history:
            errors.append(f"{where}: the history is empty")
        if status in ITEM_OPEN:
            open_items.append(f"{iid} ({kind}, {status})")
    n = len(items)
    if open_items:
        return [f"tracked items: {len(open_items)} of {n} open, for the authors: {', '.join(open_items)}"]
    return [f"tracked items: none of {n} open"]


def report(path, errors, warnings, n_tags=0, n_without=0, infos=()):
    print(f"{path}: {n_tags} norm rule tags, {n_without} norm rules without norm rule tags")
    for i in infos:
        print(f"INFO: {i}")
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if not errors:
        print("OK")
    return 1 if errors else 0


def cmd_tags(adoc):
    src = Source(Path(adoc).read_text())
    print(json.dumps({t["name"]: t["text"] for t in src.tags}, ensure_ascii=False, indent=1))
    for w in src.warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    return 0


def main():
    if len(sys.argv) == 6 and sys.argv[1] == "generate":
        return cmd_generate(*sys.argv[2:6])
    if len(sys.argv) == 4 and sys.argv[1] == "check":
        return cmd_check(sys.argv[2], sys.argv[3])
    if len(sys.argv) == 3 and sys.argv[1] == "tags":
        return cmd_tags(sys.argv[2])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
