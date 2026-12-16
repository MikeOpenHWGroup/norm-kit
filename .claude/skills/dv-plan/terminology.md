<!--
Copyright 2026 Eclipse Foundation

This repository and the accompanying materials are made available under
the terms of the Eclipse Public License 2.0 which accompanies this
distribution, and is available at https://www.eclipse.org/legal/epl-2.0/

AI Disclosure: This repository was largely AI-generated. The AI-generated
portions are made available under CC0-1.0 and not subject to the
repository's licence. The human contributor has reviewed and verified
that the content is correct.

SPDX-License-Identifier: EPL-2.0 AND CC0-1.0
Assisted-by: Anthropic CLAUDE
-->

# Terminology

Approved 2026-11-14 (D4a); the files and scripts use these names since D4b, and the prose since D4c (2026-11-14).
The checkers report each name listed in *Replaced names* as an error.

This file fixes the terms used by the norm-kit skills, scripts and files,
and the YAML keys, values and paths that stand for them.
The skills, profiles and tagging guide use these terms and point here instead of defining their own;
`tools/termcheck.py` reports a short form in their prose.
The CUI files and Step 3 trackers are records of earlier discussions and keep their wording.

## Principles

1. **One term, one thing.** A term names one thing, and a key named after it holds that thing.
2. **Always the full term.** Prose says "norm rule", "norm rule tag" and "norm rules file" every time,
   never "rule", "tag", "norm tag" or "rules file", even after the first mention.
   Keys and values use the full term too (`norm_rule_tag_covered`, not `tag_covered`).
   Names of scripts and skills (`normtags.py`, `tag-compare`, `tag-pr`) and names from outside the
   project (`tags.rb`) keep their names; a key that records one of them keeps its name too (`normtags_sha256`, `tags_rb`).
3. **IDs are always qualified.** A key that holds an ID is `<thing>_id`, and a list of them is `<thing>_ids`,
   both for an entry's own ID and for a reference to another entry. The bare key `id` is not used.
4. **Case.** Keys are `snake_case`; enumerated values are `kebab-case` (`hw-should`, `norm-rule-tag-only`).
   A key derived from a value, such as a count in a comparison's `summary`, is in snake case (`norm_rule_tag_only`).
5. **Number.** A key that holds a list is plural; a key that holds one value is singular.
6. **Quotes.** Text quoted from the specification is always `text`, with `text_rendered` and `location` beside it.

## Documents

| Term                 | Meaning                                                                                                  |
| -------------------- | -------------------------------------------------------------------------------------------------------- |
| specification (spec) | The document the norm rules come from: the RISC-V ISA manual, the CV32E40P User Manual.                 |
| source file          | One file of the spec (`src/priv/csrs.adoc`, `docs/source/sleep.adoc`); the unit of work of every step.  |
| spec tree            | The directory the source file is read from: a git clone, or a generated tree in `adoc-out/`.            |
| build record         | The record of what a generated spec tree was built from (`build-record.yaml`), in place of a commit.    |
| profile              | What is specific to one spec (`profiles/<spec>.md`).                                                     |

## Step 1: norm rules

| Term                             | Meaning                                                                                                          | Keys, values and paths                                                  |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| normative rule (norm rule)       | A statement of the spec an implementation must honour, extracted in Step 1; kept or excluded.                   | `norm_rules:`                                   |
| norm rule ID                     | `<SPEC>-<anchor>-<nn>`, never changed once given.                                                               | `norm_rule_id`                                      |
| norm rule ID prefix              | A `<SPEC>` that a profile allows in norm rule IDs.                                                              | `norm_rule_id_prefixes` (profile front matter)      |
| norm rules file                  | One source file's norm rules.                                                       | `norm_rules/<path>.yaml`             |
| part                             | One item of a norm rule made of a lead-in and its list.                                                         | `parts:`                                                                |
| quote                            | The exact text of a norm rule, part, restatement or clause.                                                     | `text`, `text_rendered`, `location`                                     |
| restatement                      | Another place in the same source file that says the same as a norm rule.                                        | `restatements:` (a list of quotes)                                      |
| strength                         | How binding a norm rule is.                                                                                     | `strength`: `required`, `prohibited`, `recommended`, `discouraged`, `permitted`, `reserved`, `deprecated`, `unspecified`, `impl-defined` |
| kept norm rule, excluded norm rule | Kept: a DV plan must verify it. Excluded: recorded, with the reason it is not verified.                       | `excluded`: `hw-should`, `hw-may`, `software`, `reserved`, `unspecified`, `not-required`, `untestable`, `restated`, `unverified-config` |
| testable: check, constraint, scenario | What a DV plan does with a norm rule: checks it (pass or fail), obeys it in its stimulus, or exercises it as a coverage goal. A statement that is none of these is excluded as `untestable`. | `flags: [scenario]` (a scenario whose checks may all be in other norm rules) |
| restated (exclusion)             | The norm rule repeats a norm rule of another spec (for CV32E40P, the RISC-V ISA manual).                        | `excluded: restated`                                                    |
| who a norm rule applies to       |                                                                                                                  | `applies_to`: `hardware`, `software`, `both`, `integrator`             |
| note                             | Free text about one entry.                                                                                      | `note`                       |
| assumption                       | An entry of the Assumptions Register: a reading of an ambiguous norm rule, for the authors to confirm.          | `assumptions:`, `assumption_id`, `norm_rule_id`, `clause` (the quote), `ambiguity`, `assumed_reading`, `question`, `conflict`, `review` |
| derivation                       | How the norm rule was found: stated with a keyword, inferred from the text, read from a table, or from a diagram or code. | `derivation`: `explicit`, `inferred`, `table`, `schema` |
| other norm rule keys             |                                                                                                                  | `keyword`, `subject`, `condition`, `configs`, `interpretation`, `flags` |

## Step 2: norm rule tags and comparisons

| Term                           | Meaning                                                                                                    | Keys and values                                                    |
| ------------------------------ | ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| norm rule tag                  | An anchor `[[norm:<name>]]` or `[#norm:<name>]` in the spec that marks a statement as normative.          | `norm_rule_tags:`, `norm_rule_tag` (the name, without `norm:`)     |
| norm rule tag form             | How the norm rule tag is written: on a whole paragraph or block, on a span inside it, or on a table row.   | `form`: `paragraph`, `inline`, `row`                               |
| norm rule tag text             | The spec text the norm rule tag covers (a quote, so `text` by principle 6).                                | `text`                                                             |
| comparison                     | Step 2's record of how a source file's norm rules and norm rule tags match.                                | `comparisons/<path>.yaml`                                          |
| relation                       | How one norm rule tag matches the norm rules.                                                              | `relation`: `same`, `split`, `merged`, `partial`, `restatement`, `norm-rule-tag-only`, `excluded` |
| restatement (relation)         | The norm rule tag covers only a restatement of a norm rule.                                                | `restated_norm_rule_ids`                                           |
| norm rule tag covered          | Whether the norm rule tag's text is covered by quotes of norm rules.                                       | `norm_rule_tag_covered`               |
| norm rule without a norm rule tag | A norm rule that no norm rule tag covers.                                                              | `norm_rules_without_norm_rule_tags:`, `norm_rule_id` |
| summary counts                 |                                                                                                            | `same`, `split`, `merged`, `partial`, `restatement`, `norm_rule_tag_only`, `excluded`, `norm_rules_without_norm_rule_tags`, `norm_rules_without_norm_rule_tags_excluded` |
| author notes                   | The notes for the authors of a spec whose norm rule tags we write ourselves (CV32E40P), one file per chapter. | `author_notes` (in a comparison), `prs/<spec>/<file>-tags.md` |
| tracked item                   | A rewording, question or typo raised with those authors, with its state and history.                     | the *Tracked items* table; kind `rewording`, `question`, `typo`; status `proposed`, `accepted`, `applied`, `answered`, `dropped` |
| candidate upstream issue (CUI) | A gap worth raising against the spec (RISC-V ISA manual only); always this exact phrase.                  | `comparisons/<path>-candidate-upstream-issues.md`                  |

## DV plans

| Term            | Meaning                                                                             | Keys and values                                                                                                   |
| --------------- | ----------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| DV plan         | The design-verification plan of one DUT, built from one norm rules file and its comparison, if any (dv-plan 0.8; ISA-level DV plans come from ACT4). | `dvplans/<path>.yaml`; `superseded` (a plan made before 0.8, kept as it is) |
| feature         | A group of DV items.                                                                | `features:`, `feature_id`                                                                     |
| DV item         | One thing to verify, traced to the norm rules it verifies and their norm rule tags. | `items:`, `item_id`, `norm_rule_ids`, `norm_rule_tags` |
| norm rule trace | For each norm rule of the norm rules file, its norm rule tags and the DV items that verify it. | `norm_rules:`, `norm_rule_id`, `norm_rule_tags`, `item_ids` |
| role            | What a DV item does with its norm rules: checks them, makes the stimulus obey them, or exercises them as a scenario. | `role`: `check`, `constraint`, `scenario` |
| testbench component | A part of the generic testbench that a DV item's entry names: a stimulus source, a check, or an interface's coverage model. | `component`: `test_program`, `obi_imem`, `obi_dmem`, `core_control`, `interrupt`, `debug`; `arch_state_compare`, `<interface>_protocol`; `<interface>_cov` |
| stimulus entry, check entry, constraint entry | What one testbench component does for a DV item. | `stimulus:`, `checks:`, `constraints:` entries with `component` and `what`; `violates` (stimulus that knowingly breaks a constraint) |
| coverage entry  | A covergroup of an interface's coverage model, with its coverpoints and crosses, in words. | `coverage:` entries with `component`, `covergroup` (`cg_<name>`), `coverpoints` (`cp_<name>: <bins>`), `crosses` |
| property, directive | A DUT-specific, cycle-accurate SystemVerilog property, instantiated as an `assert property`, a `cover property`, or both. | `properties:` entries with `name` (`p_<name>`), `directives`: `assert`, `cover`; `abstract_description` (to be refined before it is written for a real implementation) |
| plan assumption | An assumption made by the DV plan itself (not by Step 1).                           | `assumptions:`, `assumption_id`, `statement`, `item_ids`               |
| origin          | Where a DV item comes from, and the assumptions it rests on.                        | `origin`: `norm-rule-text`, `accepted-reading`, `plan-assumption`, `domain-knowledge`; `origin_note`; `basis_assumption_ids` |
| blocked DV item | A DV item that waits on deferred assumptions.                                       | `blocked_by_assumption_ids`                                            |
| do not compare  | An unspecified norm rule whose outcome a reference model must not compare.          | `do_not_compare:`, `norm_rule_id`, `outcome`                           |
| open dependency | What the DV plan needs from another source file.                                    | `open:`, `source`, `needed`, `item_ids`                                |

## The run record

Every norm rules file, comparison and DV plan starts with `run:`, the record of what it was made from.
The same key means the same thing in all three.

| Key | Meaning | Norm rules file | Comparison | DV plan |
| --- | ------- | :-: | :-: | :-: |
| `date` | The day the file was made. | ✓ | ✓ | ✓ |
| `source` | The source file, relative to the root of the spec tree. | ✓ | ✓ | – |
| `source_format` | Its format (`asciidoc`, `rst`). | ✓ | – | – |
| `source_sha256` | The hash of its content. | ✓ | ✓ | – |
| `spec_commit`, `spec_tree_clean` | The commit of the spec tree read, and whether the tree matched it (git trees). | ✓ | ✓ | – |
| `spec_tree:` `build_record`, `base_commit`, `base_tree_clean`, `edits` | The spec tree read, for a generated tree (in place of `spec_commit`). | ✓ | ✓ | – |
| `skill_version`, `skill_sha256` | The skill that made the file (absent from the comparisons migrated in D4b without being regenerated, which `check` warns about). | ✓ | ✓ | ✓ |
| `script`, `script_sha256` | The skill's script that wrote the file. | – | ✓ | – |
| `profile`, `profile_version`, `profile_sha256` | The spec profile used. | ✓ | – | – |
| `exclusion_review` | The day the exclusions were reviewed. | ✓ | – | – |
| `norm_rules_file`, `norm_rules_sha256`, `norm_rules_spec_commit` | The norm rules file the file was made from, and the spec commit it was extracted at. | – | ✓ | ✓ |
| `normtags_sha256`, `tags_rb`, `docs_resources_commit` | The norm rule tag model, and the tags.rb converter checked against. | – | ✓ | – |
| `depends_on` | Other DV plans this one relies on. | – | – | ✓ |
| `comparison_file`, `comparison_sha256` | The comparison the DV plan takes its norm rule tags from, if any (dv-plan 0.8). | – | – | ✓ |

## Replaced names

The names D4b and D4c replaced, for reading older files (the CUI files, Step 3 trackers, backups) and the checkers' errors.

| Where              | Old name                                                              | Name now                                                                       |
| ------------------ | --------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Directory, prose   | `rules/`, "rules file"                                                | `norm_rules/`, "norm rules file"                                               |
| Norm rules file    | `rules:`, `id`, `notes`, `source` (of a norm rule)                    | `norm_rules:`, `norm_rule_id`, `note`, `derivation`                            |
| Norm rules file    | assumption `id`, `rule`                                               | `assumption_id`, `norm_rule_id`                                                |
| Norm rules file    | `run.commit`, `run.tree_clean`, `run.build_record`                    | `run.spec_commit`, `run.spec_tree_clean`, `run.spec_tree` (generated trees)    |
| Comparison         | `run.tool`, `run.tool_sha256`                                         | `run.script`, `run.script_sha256`                                              |
| Comparison         | `run.rules_file`, `run.rules_sha256`, `run.rules_spec_commit`         | `run.norm_rules_file`, `run.norm_rules_sha256`, `run.norm_rules_spec_commit`   |
| Comparison         | `tag_covered`, relation `tag-only`                                    | `norm_rule_tag_covered`, `norm-rule-tag-only`                                  |
| Comparison         | `norm_rules_without_tags` (section and summary), `tag-only` (summary) | `norm_rules_without_norm_rule_tags`, `norm_rule_tag_only`                      |
| DV plan            | `run.rules_file`, `run.rules_sha256`, `run.spec_commit`               | `run.norm_rules_file`, `run.norm_rules_sha256`, `run.norm_rules_spec_commit`   |
| DV plan            | `rules:` with `rule` and `items`                                      | `norm_rules:` with `norm_rule_id` and `item_ids`                               |
| DV plan            | feature `id`; DV item `id`, `rules`; plan assumption `id`, `items`    | `feature_id`; `item_id`, `norm_rule_ids`; `assumption_id`, `item_ids`          |
| DV plan (D4c)      | DV item `basis`, `blocked_by`; origin `rule-text`                     | `basis_assumption_ids`, `blocked_by_assumption_ids`; `norm-rule-text`          |
| DV plan (D4c)      | `do_not_compare[].rule`; `open[].items`                               | `norm_rule_id`; `item_ids`                                                     |
| DV plan (0.9)      | property `what`                                                       | `abstract_description`                                                         |
| Profile (D4c)      | front matter `rule_prefixes`                                          | `norm_rule_id_prefixes`                                                        |
| Prose (D4c)        | "rule", "tag" (the noun), "norm tag", "rules file"                    | "norm rule", "norm rule tag", "norm rules file"                                |
