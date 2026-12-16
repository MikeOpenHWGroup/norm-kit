---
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
name: tag-compare
description: Compare the norm rules extracted from a technical specification (a norm rules file made by the norm-rules skill) with the norm rule tags already in its AsciiDoc source, and record the gaps - norm rule tags on statements that are not norm rules, redundant norm rule tags, norm rules with no norm rule tag - with a status and a fix type. Works for any specification with `norm:` anchors, such as the RISC-V ISA manual or a processor user manual. Use when asked to compare norm rules with norm rule tags, review or update a comparison or a list of candidate upstream issues (CUIs), or measure how far merged changes have closed the gaps.
---

# Norm rules compared with norm rule tags

Version: 0.17

Increment this version whenever this skill is changed.

## Purpose

This is Step 2 of the norm-kit workflow.
Step 1 (`norm-rules`) writes `norm_rules/<path>.yaml`, the norm rules we extract from one source file without looking at
its norm rule tags. The spec marks its own norm rules with norm rule tags. This step lines the two up and reports what differs:

- **norm rule tags on statements that are not norm rules** (by Step 1's exclusion criteria);
- **redundant norm rule tags**, where two norm rule tags state one requirement;
- **missing norm rule tags**, norm rules that no norm rule tag states.

Terms (`terminology.md`): a **norm rule** is an entry of our norm rules file; a **norm rule tag** is one of the spec's `norm:` anchors.
The comparison file is organised by norm rule tag: `norm_rule_tags` has one entry per norm rule tag (`norm_rule_tag`, its `text`, the `norm_rule_ids`
its text overlaps, `restated_norm_rule_ids`, `excluded_norm_rule_ids`, `relation`, `note`), and `norm_rules_without_norm_rule_tags` has one
entry per norm rule that no norm rule tag reaches (`norm_rule_id`, `excluded` if it is, `note`).
The `*_ids` keys hold norm rule IDs of the norm rules file, which holds each norm rule's analysis
(strength, subject, condition, note); `restated_norm_rule_ids` lists the norm rules a norm rule tag reaches only through
one of their restatements.

Each gap worth raising is a **candidate upstream issue (CUI)**: "candidate", because the norm rule tag authors may have left it
out on purpose, and because raising it is the user's decision. Use that exact phrase.
Never file an Issue or open a PR; Step 3 (`tag-pr`) turns accepted CUIs into PR text for the user.

## Project directory

The scripts use the modules in `scripts/shared/`, so this skill folder works on its own.
Paths such as `norm_rules/` and `comparisons/` are in the project directory: `--project DIR`, else `$NORMKIT_ROOT`,
else the nearest directory, from the current one up, that holds `norm_rules/` or is a norm-kit clone,
else the current directory.

## Profiles and the `norm:` convention

The method below applies to any specification written in AsciiDoc whose norm rules are marked with `norm:` anchors.
A specification in another format must be converted to AsciiDoc first.
The convention is RISC-V International's: its general guide is `normative-rules/README.md` in riscv/docs-resources
(https://github.com/riscv/docs-resources/blob/main/normative-rules/README.md; `normative-rules.md` before December 2026).
A specification can add its own tagging guide, which wins where the two differ.

What is specific to one specification is in a **profile**, `profiles/<name>.md` in this skill's directory:

| Profile     | Specification             | Kind of review                    |
| ----------- | ------------------------- | --------------------------------- |
| `riscv-isa` | The RISC-V ISA manual     | Auditing existing norm rule tags  |
| `cv32e40p`  | The CV32E40P User Manual  | Authoring norm rule tags          |

Read the profile before anything else; where it differs from this file, the profile wins for its specification.
A profile states at least: the kind of review (below), the tagging guide, where gaps are raised (and the issue template,
if there is one), and the rulings that settle what is and is not a gap in that specification.
These profiles have the same names as the `norm-rules` profiles, which say how the norm rules were extracted.

For a specification with no profile, use this file alone: ask the user which kind of review it is, which tagging guide
applies and where gaps are raised. Propose a profile from what the user's review settles.

## Inputs

- `norm_rules/<path>.yaml` from `norm-rules`, with its exclusion review done.
- The spec root, which is one of:
  - a git checkout of the spec at a known commit; the comparison records the commit (`spec_commit`) and,
    where the spec has riscv/docs-resources as a submodule, the commit it pins (`docs_resources_commit`);
  - a generated tree that is not a git repository, with a `build-record.yaml`
    (`scripts/shared/buildrecord.py`); the comparison records the tree's base commit and edit files (`spec_tree`)
    and the source file's checksum (`source_sha256`).
    Set `TAGS_RB` to the `tags.rb` the tree's build uses (as for `make tags`);
    the comparison records the commit of the docs-resources clone that holds it.
- The specification's tagging guide and issue template, where the profile names them.

## Two kinds of review

- **Auditing existing norm rule tags**: the spec's authors wrote the norm rule tags, before and independently of
  our norm rules. Any mismatch can occur (one norm rule tag over several norm rules, several norm rule tags over one
  norm rule, a norm rule tag over no norm rule), and each one worth raising is a CUI.
  This is the *Procedure* below in full.
- **Authoring norm rule tags** (a spec without norm rule tags of its own): we propose the norm rule tags, and any
  rewording they need, in an edit file under `prs/<spec>/`. The goal is one norm rule tag per kept norm rule and no
  norm rule tag on an excluded one: every relation is `same`, and anything else is our own defect, fixed in the edit file
  or the norm rules file.
  A lead-in and its list are one norm rule, with parts, to match the one norm rule tag they carry.
  Step 2 is then a check only.

## Specs where Step 2 is a check only

Where we author the norm rule tags, a gap is ours to fix, not one to raise with the spec's authors. Then:
- the comparison goes to `comparisons/<spec>/<file>.yaml`, and there is no CUI file, so Step 3 does not start from this comparison;
- steps 1 to 3 of the *Procedure* apply; a note says why a relation is right, or what was changed to fix it;
- a gap (an untagged kept norm rule, a norm rule tag on an excluded norm rule, a `partial` relation) is fixed in our edit file
  (or, where our extraction is wrong, in the norm rules file) and the comparison regenerated;
- Step 2 is complete for the file when `check` passes and the user has reviewed the notes.

### Tracked items

What we raise with the authors of such a spec (a rewording, a question about how a norm rule tag reads, a typo) is a
**tracked item**, a row of the *Tracked items* table in the chapter's author notes (`prs/<spec>/<file>-tags.md`),
which the comparison names in `author_notes:` (`generate` keeps it):

| ID         | Kind                                | Status                                                | Norm rule tags                       | Item                     | History                                                |
| ---------- | ----------------------------------- | ----------------------------------------------------- | ------------------------------------ | ------------------------ | ------------------------------------------------------ |
| `TRAP-09`  | `rewording`, `question` or `typo`   | `proposed`, `accepted`, `applied`, `answered`, `dropped` | the ones it concerns, in backticks, or `-` | its text, as raised | `2026-11-14 proposed; 2026-11-20 accepted: <reason>` |

- The ID is the chapter's norm rule tag prefix in upper case (`trap_` gives `TRAP`) and a two-digit number, never reused.
- A question is `answered`, never `applied`; only a question is `answered`.
- The history starts with `proposed` and runs in date order; every later entry gives a reason; the last one is the
  row's status. An item is never deleted: `dropped`, with its reason, keeps it.
- A typo is recorded with its current wording, and is not corrected in our edits.
- `check` validates the table and lists the open items (`proposed`, `accepted`) as INFO.
  Open items do not hold Step 2 open: the authors answer in their own time.
- A `|` inside a cell is written `\|`.

## Procedure

1. **Generate** the comparison:
   `scripts/compare_tags.py generate <source>.adoc norm_rules/<path>.yaml <spec-root> comparisons/<path>.yaml`.
   Each norm rule tag is matched to the norm rules whose quotes overlap its text (a norm rule with parts spans from its lead-in to its
   last part), and given a relation:

   | Relation             | Meaning                                                                                                                      |
   | -------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
   | `same`               | the norm rule tag and one norm rule cover the same text                                                                      |
   | `split`              | one norm rule tag covers several of our norm rules                                                                           |
   | `merged`             | several norm rule tags cover one of our norm rules                                                                           |
   | `partial`            | the norm rule tag and the norm rule overlap, but neither is the other                                                        |
   | `restatement`        | the norm rule tag matches only a restatement of one of our norm rules                                                        |
   | `norm-rule-tag-only` | the norm rule tag matches no norm rule of ours (needs a note saying why)                                                     |
   | `excluded`           | every norm rule the norm rule tag matches is excluded in Step 1: the norm rule tag is on a statement that is not a norm rule |

   `generate` keeps every `note` and `relation_override` already in the file, so it can be re-run.
2. **Review every norm rule tag and every untagged norm rule**, and write its `note`.
   Start each untagged norm rule's note with one label:

   | Label                 | Means                                                                                     |
   | --------------------- | ----------------------------------------------------------------------------------------- |
   | `[schema]`            | a field or encoding from a register or encoding diagram; a gap only if layout is tagged   |
   | `[table]`             | a row of a table; say whether the table is tagged anywhere                                |
   | `[software]`          | a norm rule on software; not a gap                                                        |
   | `[excluded]`          | excluded in Step 1; not a gap                                                             |
   | `[perhaps-redundant]` | tagged text may already state it; name the norm rule tags (see below)                     |
   | `[upstream-gap?]`     | a norm rule no norm rule tag states: a CUI                                                |

   Use `relation_override` (with a note) only where the computed relation is wrong.
   Fix our norm rules file, not the comparison, where the comparison shows our extraction is wrong.
3. **Check** it: `scripts/compare_tags.py check comparisons/<path>.yaml <spec-root>`.
   It re-derives everything, and reports any difference, any missing note, and a stale norm rules file or script.
4. **Write the CUIs** in `comparisons/<path>-candidate-upstream-issues.md` (format below), grouped by kind of gap,
   not one per norm rule.
5. **Review them with the user** until the user agrees the list. Every CUI, and every item in a CUI that lists several,
   carries a status line: `Status: candidate`, `Status: accepted` or `Status: dropped: <reason>`.
   Dropped CUIs and items stay in the file with their reason; never delete them.
6. **Give every accepted item a fix type** (below), and before Step 3 starts on a category,
   check each of its items against the current `main`: a norm rule tag may have been added or changed since the comparison.
7. **Measure progress** after PRs merge: regenerate the comparison against the new `main` and give the user the
   change in the summary (relations, untagged norm rules by label, CUI items closed).

## What is and is not a gap

These criteria apply to every specification. The profile adds the rulings made for its own.

- **If it is not testable, it is not a norm rule.**
  Ask of every candidate: does a test of an implementation check it, obey it as a constraint, or exercise it as a
  scenario? (`norm-rules`, *What "normative" means here*; its profile says what a test can drive and observe.)
  A statement about how the specification is organised is not a missing norm rule when its testable content lies in
  other, tagged norm rules and it adds no scenario.
  Do not propose norm rule tags for what an implementation need not do, for notes about
  software, or for what a future standard or extension may define. A statement Step 1 excludes is never a missing
  norm rule, and a norm rule tag that covers only such statements is a candidate for removal.
- **A norm rule tag that is testable as written is not narrowed** just because Step 1 excluded one of its clauses.
  A clause that only gives context stays in the norm rule tag.
- **A sentence that defines a term or parameter the norm rule uses stays in the norm rule tag**, even when it also says
  that the parameter's value is unspecified: the norm rule is not clear without it.
- **A sentence that only says how software observes a tagged norm rule is covered by that norm rule tag.**
  Label such a norm rule `[perhaps-redundant]`, name the covering norm rule tags, and drop it unless it
  adds a hardware constraint that no norm rule tag states.
- **A norm rule tag must state the norm rule's content to cover it.** A lead-in norm rule tag ("…the following rules apply:") does not cover
  the list after it, and a pointer ("is formatted as shown in <<x>>") does not cover what it points to.
- **Whether register field layout is tagged depends on the specification.** The profile or the tagging guide says;
  if neither does, ask the user. A field's *behaviour* is a norm rule like any other.
- **A table that is the only statement of its norm rules is a gap** when it is untagged, unless every row follows from
  tagged norm rules (then drop it as derivable, naming the norm rule tags).
- **A requirement tagged twice** (once where a field is described and once in a list elsewhere) is a redundancy CUI;
  where both copies are text that must not change, the fix is usually a question for the tagging guide, not a change.

## CUI file

The file starts with the spec commit (and the docs-resources commit, where there is one), the tagging guidance used, a dated "Updated:" line for each
revision, a one-paragraph summary of the comparison, and a table of the CUIs with their status.
Each CUI follows the repository's issue template, if the profile names one, so that it could be filed as it stands.
Otherwise use this form:

```
## CUI-<chapter>-<n>. [norm-kit] - <file>.adoc: <what is wrong>

**Status:** accepted | candidate | dropped: <reason>.  **Fix:** <fix type>.

### Description
<what the tags say, what they leave out, with tag names and quotes; each item with its own status line>

### Any changes required
<what the fix would be>
```

Where a CUI proposes removing or narrowing a norm rule tag (`remove`, `narrow`, `split`),
give the reason for each norm rule tag as one sentence that says what the covered text does and what that means for a test, e.g. "This norm rule leaves the
outcome UNSPECIFIED, so every outcome passes and there is no behaviour to test." The consequence for a test is required;
the wording is free. A label alone ("A convention for reading the specification.") is not enough.
Step 3 uses this sentence as the "Why" cell of the PR description (`tag-pr`).

## Fix types

Every accepted item names one, because it decides where the fix goes in Step 3:

| Fix type        | Step 3                                                                                                                                                                                                                 |
| --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `add`           | a new paragraph or inline norm rule tag, in a PR                                                                                                                                                                       |
| `move-boundary` | an existing norm rule tag's start or end moved, in a PR (`untag` then `tag`; the ID is kept)                                                                                                                           |
| `narrow`        | an existing norm rule tag shrunk to leave out what is not a norm rule, in a PR                                                                                                                                         |
| `split`         | an existing norm rule tag narrowed and a new norm rule tag added for the rest, in a PR                                                                                                                                 |
| `remove`        | a norm rule tag that covers no norm rule: proposed in a GitHub Issue, never in a PR, because removing it removes an ID. Renames go in the same Issue: one Issue per chapter for every existing ID to remove or rename. |
| `wording`       | the text is unclear or wrong, or a norm rule sits where no norm rule tag can go (e.g. a NOTE): a note for reviewers in the PR, a GitHub Issue drafted for the user, or the chapter's editorial PR for a typo           |
| `guide`         | a question for the spec's tagging guide: a note for reviewers                                                                                                                                                          |

Group accepted items into Step 3 categories by fix type and topic; one category becomes one PR.

## Tooling notes

- `compare_tags.py` works on the AsciiDoc source through `scripts/shared/normtags.py`, which re-implements
  docs-resources' `normative-rules/tags.rb` (`converters/tags.rb` before December 2026). Norm rule tag text is source text, not rendered text.
  For the RISC-V ISA manual, `tag-pr`'s `build_check.py` runs the real build and reports every norm rule tag where the two disagree;
  for hypervisor.adoc they agree except for diagrams (which `tags.rb` records with no text).
  Known gaps, to resolve chapter by chapter: a paragraph norm rule tag's block can run on past an `include::` line, a trailing
  anchor or `(((index)))` terms, and a blank line between a norm rule tag and its block is not followed.
- A **row norm rule tag** (`form: row`; an anchor in the first cell of a table row, new in December 2026) covers the whole
  row. A norm rule that another norm rule tag inside the row already covers is linked to that one only.
  A row norm rule tag over several norm rules of its row (e.g. a field's access type and its reset value) is `split`;
  that is what the guide asks for in such rows, so it is not a gap and needs no CUI.
- A paragraph norm rule tag on an `include::` line spans the included file (as Asciidoctor expands includes first);
  the norm rule tag entry then names it in `included_file`.
- The names of the comparison's keys and values are those of `terminology.md`; `check` reports a name it replaced
  as an error. Its run record has `norm_rules_file`, `norm_rules_sha256` and `norm_rules_spec_commit` (the norm rules
  file compared), and `norm_rule_tag_covered` is the share of a norm rule tag's text that norm rule quotes cover.
- `run.skill_version` and `run.skill_sha256` record this skill, and `run.script`, `run.script_sha256` and
  `run.normtags_sha256` the script and the norm rule tag model that made the file; `check` warns when any of them has changed
  since, and when a comparison records no skill version (one migrated in D4b without being regenerated).
