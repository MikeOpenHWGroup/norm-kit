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
name: norm-rules
description: Extract and classify normative rules (SHALL/MUST/SHOULD/MAY, RESERVED, UNDEFINED, field access types such as RW, RO, W1C or WARL, and implicit requirements) from technical specifications such as the RISC-V ISA manual, processor user manuals, RFCs, ISO standards and datasheets, in AsciiDoc, reStructuredText, Markdown or PDF. Use when asked to find, list, tag, count or audit requirements or normative statements in a spec.
---

# Norm Rule Extraction

Version: 0.28

Increment this version whenever this skill is changed. Every extraction run records it.

## Purpose

This is Step 1 of the norm-kit workflow.
It extracts the normative rules (norm rules) of one source file into a norm rules file (`norm_rules/<path>.yaml`), working from the text alone.
`dv-plan` builds a design-verification plan from the norm rules file.
A spec's profile says which other steps use it (for the RISC-V ISA manual, Steps 2 and 3).

## Project directory

The scripts use the modules in `scripts/shared/`, so this skill folder works on its own.
Paths such as `norm_rules/` and `comparisons/` are in the project directory: `--project DIR`, else `$NORMKIT_ROOT`,
else the nearest directory, from the current one up, that holds `norm_rules/` or is a norm-kit clone,
else the current directory.

## Profiles and source formats

Everything specific to one specification is in a **profile**, `profiles/<name>.md` in this skill's directory:

| Profile     | Specification                                                         |
| ----------- | --------------------------------------------------------------------- |
| `riscv-isa` | The RISC-V Instruction Set Manual (github.com/riscv/riscv-isa-manual) |
| `cv32e40p`  | The CV32E40P User Manual (github.com/openhwfoundation/cv32e40p)       |

**Step 0: pick the profile** from the spec's repository, or ask the user. Read it before anything else;
where it differs from this file, the profile wins for its spec.
A profile states at least: who must comply (the conformance target), what a test of an implementation can observe,
the keyword convention, which parts are informative, the norm rule ID prefix and output folder, and any terms of art
with how they are classified, including field access types that *Field access types* below does not cover
or that the spec defines differently. Its front matter gives the same facts in machine-readable form
for `scripts/check_rules.py`.
For a spec with no profile, use this file alone, and propose a profile from what the user's review settles.

**Source formats.** AsciiDoc is read directly. reStructuredText is read through the adapter `scripts/shared/docblocks.py`
(in the project), which turns the sources into an ordered list of blocks (section, anchor, kind, informative flag,
raw source and rendered text); quotes, locations and the check script all work from those blocks.
Markdown and PDF have no adapter yet.

## What "normative" means here

In a specification, a **normative** statement is one an implementation must honour to claim conformance.
An **informative** statement only explains, motivates or illustrates, and imposes nothing.

Each statement has a **strength**: how strongly the specification binds the implementation to it.
Strengths range from an absolute requirement (`required`), through a recommendation (`recommended`)
and an option (`permitted`), to an outcome the specification deliberately leaves open (`unspecified`).
The strength comes from the statement's keyword, such as "must" or "may", or from its wording where there is no keyword.
*Strict terminology* lists every strength.

The job is to find every normative statement, record exactly what it says, and classify its strength.
It is *not* to decide how a designer ought to interpret it.

A statement that is not testable is not normative, however it is worded:
"if it is not testable, it is not a normative statement".
A test is a test of *an implementation*: an RTL model, a behavioural model, an emulator or any other implementation
of the specification. The profile says what such a test can drive and observe
(for an ISA, a program running on the implementation; for a core, also its ports) and gives examples.

A statement is testable if a design-verification plan must do at least one of these with it:

| Role           | What the DV plan does with it                                                                                                                                        |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **check**      | It observes the implementation's outputs or architectural state and decides pass or fail.                                                                            |
| **constraint** | The testbench or the test programs must obey it, so that their stimulus is legal (e.g. an input tied off, an order in which a program must write registers).         |
| **scenario**   | The plan must exercise it, as a coverage goal, even though no single check proves it (e.g. the ways a system may clear an interrupt at its source).                  |

Ask of every candidate: *does a test check it, obey it, or exercise it?*
- A **validity window** ("only valid when X") is a check while X holds and a don't-care otherwise,
  as for an `unspecified` outcome: the norm rule is kept, and its "otherwise" needs no exclusion of its own.
- An **obligation** on software or on the system around the implementation ("must", "shall be tied to 0")
  is a constraint, where the profile keeps such norm rules (see *Who a norm rule applies to*).
- **Advice** ("should", "may", "is allowed to") to software or to the system around the implementation is kept only if it names
  a usage the plan should exercise; it is then a scenario. Otherwise it is excluded (`software`, `hw-may`, …).
- A statement whose checks are all in other norm rules is still kept if it adds a scenario
  (e.g. a usage that combines them); flag it `scenario` (see *Exclusions*).
- A statement that plays none of the three roles is excluded as `untestable`.

Formal-only properties are not yet covered by these roles.

Every candidate statement is recorded with its strength, but only some of them count as norm rules (see *Exclusions*).
The others stay in the norm rules file (the YAML output; see *Output format*), marked `excluded:` with a reason, so that the analysis is kept and can be compared.

## Inputs

- The user names a file, a directory, a section, or a URL. If the scope is unclear, ask before starting.
- AsciiDoc/Markdown/RST: read the source and follow `include::`/`.. include::` directives that fall in scope.
- Never extract norm rules from commented-out text (AsciiDoc `//` lines and `////` blocks, Markdown `<!-- -->`, RST `..` comments),
  or from text the profile treats as commented out (e.g. conditional blocks left out of the published document).
  Comments may be read for context only.
- PDF: extract the text page by page and cite page numbers as well as section headings.

### Where the specification is

The norm rules are taken from a local copy of the specification's source files, normally a git clone.

- If the user has not said where it is, ask for its path. Never guess, and never silently use another version.
- If there is no local copy, give the user the `git clone` command for the repository that the profile names
  (or that the user names), and let the user run it.
  The suggested place is `GitHubRepos/<org>/<repo>/<branch>` in the project directory, but any path works.
- Confirm the branch, release or commit with the user before starting. The norm rules file records the commit,
  and whether the clone had local changes (`spec_commit` and `spec_tree_clean`; see *Output format*).
- Where the profile names a generated tree (its `spec_root`), use that tree; see *Generated trees*.
- A specification that is neither a git clone nor a generated tree (e.g. a PDF) can be read, but its norm rules file
  cannot yet pass `scripts/check_rules.py`, which needs the commit or the build record. Tell the user before starting.

## Procedure

0. **Pick the profile** (see *Profiles and source formats*), and for an RST source run the adapter.
1. **Map the document.** List its sections and mark each one normative or informative.
   Treat these as informative unless the text says otherwise: notes, admonitions, "commentary"/"rationale" blocks, examples, figures captioned as examples, and appendices labelled informative.
   The document's own conformance or conventions section overrides these defaults, and so does the profile. Read them first.
   A note or admonition that nonetheless states a requirement on the conformance target is extracted:
   mark it `derivation: inferred`, add `from-note` to its `flags`, put `from NOTE block` (or the admonition type) in `note`,
   and give it an `assumptions:` entry. If the spec declares notes/commentary non-normative, say so in the entry's `ambiguity`.
   A note that reads as a norm rule of any other kind (e.g. a software recommendation) is not extracted;
   record it in `assumptions:` with a question for the spec authors.
2. **Extract explicit norm rules.** Go section by section and capture every sentence containing a keyword from *Strict terminology* below.
   Split a sentence that carries two independent obligations into two norm rules.
3. **Extract implicit norm rules.** Capture statements that constrain an implementation without a keyword (see *Ambiguous terminology*).
   Mark these `inferred`.
4. **Extract structured norm rules.** Tables, register/field layouts, encodings and formal schemas or code are normative unless marked otherwise.
   Record a norm rule for each constraint they impose (e.g. a field's access type, a reserved encoding, a reset value, a latency limit).
5. **Cross-check.** Where prose and a table/schema disagree, record both and flag the conflict. Do not resolve it silently.
6. **Classify.** Decide for every norm rule whether it is excluded (see *Exclusions*), which `flags` it carries,
   and, where the profile defines configurations, which of them it applies to (`configs:`).
   Judge from the text, not from the `strength` alone: a `required` norm rule can still contain a "may" or "should".
7. **Review before writing.** List every norm rule flagged `mixed` or `uncertain`, every proposed exclusion, and every
   `from-note` norm rule, with the reason for each, and give the list to the user for review. Write the norm rules file only after
   the user has reviewed it, and record their decisions.
8. **Report** using the output format below, then list open questions.
9. **Check.** Run `scripts/check_rules.py <rules.yaml> <spec-repo-root>` (in this skill's directory) on every output file.
   Fix every error before reporting; report any warnings. The script needs Python's `yaml` package (PyYAML).
   After recording review decisions (see *Review*), run `scripts/review_report.py <rules-dir> <output.md>` to regenerate the list of deferred items.
10. **Offer the trace view** (optional). It is an HTML page of the source file with every norm rule marked on the text,
   and a list of the text that no norm rule covers; it helps the user to review the result.
   Run `scripts/shared/traceview.py <rules.yaml> <spec-repo-root>`, which writes `tmp/traceview/<stem>.html`.
   For an AsciiDoc source it needs Docker, and `--master <book>`: the file that includes all the others
   (for the RISC-V ISA manual, `src/riscv-spec.adoc`).
   The page starts with the quotes that it could not find. Tell the user how many there are:
   in the RISC-V ISA manual, most table rows and register diagrams are not found yet.
   That is a limit of the page, not an error in a norm rules file that `check_rules.py` accepts.
   The page also shows the norm rule tags of the source, so make it only after the norm rules file is written,
   and do not change a norm rule because of a norm rule tag.

### Ownership and restatements

- **A norm rule belongs to the section that defines it.** A statement that only repeats a constraint defined elsewhere in the spec
  (e.g. an RV32E chapter restating that `x0` is hardwired to zero, which `rv32.adoc` defines) is not extracted.
  Where it helps the reader, mention it as a cross-reference in the `note` of a norm rule in this file.
- **One norm rule per constraint.** When a file states the same constraint more than once, the most specific statement becomes the norm rule;
  every other statement of it goes in that norm rule's `restatements:` list.
  If a restatement adds meaning (e.g. it also covers behaviour where the norm rule covers only encoding), say so in the norm rule's `interpretation`.
- **Restating another specification.** Where the profile names a specification that this one builds on (e.g. a processor
  manual restating the ISA it implements), a statement that only restates it is recorded and excluded as `restated`,
  with a pointer to that specification's norm rule or section in `note`. A statement that makes a choice the other
  specification leaves open, or adds to it, is kept.

## Strict terminology

Keywords as defined by RFC 2119/8174 and the ISO/IEC Directives Part 2. RFC 8174 says only the UPPERCASE forms carry this meaning in specs that adopt it; if the spec does not adopt a convention, treat lowercase forms as candidates and confirm from context.
The profile states the spec's convention.
The table gives each strength with its keywords.

| Strength       | Keywords                                  | Meaning                                                         |
| -------------- | ----------------------------------------- | --------------------------------------------------------------- |
| `required`     | SHALL, MUST, REQUIRED                     | Absolute requirement.                                           |
| `prohibited`   | SHALL NOT, MUST NOT                       | Absolute prohibition.                                           |
| `recommended`  | SHOULD, RECOMMENDED                       | Expected unless there is a justified, understood reason not to. |
| `discouraged`  | SHOULD NOT, NOT RECOMMENDED               | Avoid unless there is a justified, understood reason.           |
| `permitted`    | MAY, OPTIONAL                             | Truly optional; if implemented, it must behave as specified.    |
| `reserved`     | RESERVED                                  | Must not be used/assigned by implementations; future use only.  |
| `deprecated`   | DEPRECATED                                | Still conformant, but not to be used in new designs.            |
| `unspecified`  | UNDEFINED, UNSPECIFIED, INDETERMINATE     | The spec deliberately does not constrain the outcome.           |
| `impl-defined` | implementation-defined, platform-specific | Implementation chooses, but usually must document the choice.   |

CAN/CANNOT describe capability or possibility, not obligation. Do **not** extract them as norm rules unless the surrounding text makes them prescriptive; if in doubt, extract as `inferred` and say why.

Terms of art that a specification defines for itself are described, with how to extract and classify them, in its profile.
Field access types have a section of their own, next.

## Field access types

The access type of a register field says what reads and writes of the field do.
These are the common ones:

| Type | Also written | Usual meaning                                                                   |
| ---- | ------------ | ------------------------------------------------------------------------------- |
| RW   | R/W          | A read returns the last value written.                                          |
| RO   | R            | Software writes do not change the field.                                        |
| WO   | W            | A write takes effect; the value read is whatever the specification says it is. |
| W1C  | RW1C, R/W1C  | Writing 1 to a bit clears it; writing 0 has no effect.                          |
| W1S  | RW1S, R/W1S  | Writing 1 to a bit sets it; writing 0 has no effect.                            |
| W0C  | RW0C, R/W0C  | Writing 0 to a bit clears it; writing 1 has no effect.                          |
| RC   |              | Reading the field clears it.                                                    |
| RS   |              | Reading the field sets it.                                                      |

- **The specification's own definition comes first**, then the profile's, then this table. The same name can mean
  different things: "W1" is write-once in UVM (only the first write after a hard reset takes effect), but in the
  RISC-V debug specification it is write-only, and only writing 1 has an effect. It is not short for W1C or W1S.
- **A field's access type is one norm rule**, `required` unless the text says otherwise.
- **Do not fill in what the specification does not say**, e.g. whether a write to an RO field is ignored or raises an
  error, or what a read of a WO field returns. Record it in `assumptions:` with a question for the spec authors.
- **A type that neither the specification, the profile nor this table defines** goes to the user for review.
- A specification can define types of its own, such as WARL, WLRL and WPRI in the RISC-V ISA manual;
  its profile describes them.

## Ambiguous terminology

Many specs do not follow a keyword convention. Use these heuristics to decide **whether** something is a norm rule, but always record the strength the text supports, not a stricter one.

- **Pseudo-normative phrases** usually mean `required`: "is required to", "needs to", "has to", "is responsible for", "will", "is expected to", "must be" in lowercase.
- **Soft phrases** usually mean `recommended`: "ideally", "preferably", "it is important to", "typically", "normally".
  Upgrade to `required` only if the text states a consequence of non-compliance (e.g. "otherwise the device may be damaged"); quote that consequence in `note`.
- **Descriptive present tense** ("The register holds…", "The core ignores…") in a normative section usually states required behaviour. Extract as `required`, `inferred`.
- **Location matters:** the same sentence weighs less in an appendix or a note than in the main body.
- **Quantitative beats qualitative:** if prose says "fast" and a table says "< 5 ms", the table carries the norm rule.

Never silently upgrade or downgrade a strength. If a stricter reading seems wise, put it in `interpretation` and leave `strength` as written.

## Exclusions

Some candidate statements are recorded but do not count as norm rules. Keep the `strength` as the text supports it,
and add `excluded: <reason>`:

| `excluded`          | What it covers                                                                                                                                                                                                                                              |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `hw-should`         | What the hardware *should* or *should not* do (`recommended`, `discouraged`).                                                                                                                                                                               |
| `hw-may`            | What the hardware *may* do: options and permissions (`permitted`). An option the hardware may take *instead of* the normal behaviour is not `hw-may` but a kept norm rule with `impl-choice` (the profile gives examples).                                  |
| `software`          | Software behaviour (`applies_to: software`), unless the profile keeps it (see *Who a norm rule applies to*).                                                                                                                                                |
| `reserved`          | Anything reserved for future use, with no behaviour stated for using it, including a reserved encoding whose behaviour the spec leaves UNSPECIFIED. The profile may name field types whose reserved values are norm rules.                                  |
| `unspecified`       | Anything whose outcome the spec leaves unspecified, undefined or indeterminate.                                                                                                                                                                             |
| `not-required`      | Anything else that is not required (e.g. "not all registers are required").                                                                                                                                                                                 |
| `untestable`        | Anything that is neither a check, a constraint nor a scenario (see *What "normative" means here*): how the specification is organised, a dependency between features, the size of an encoding space (the profile gives examples). Layout *is* testable.   |
| `restated`          | A statement that only restates another specification the profile names (see *Ownership and restatements*).                                                                                                                                                  |
| `unverified-config` | A norm rule that applies to none of the configurations the profile puts in scope (see *Configurations*).                                                                                                                                                    |

These stay norm rules and are **not** excluded:
- `required` and `prohibited` statements: MUST, SHALL, MUST NOT, SHALL NOT and their lowercase equivalents.
- **Implementation-defined** norm rules, including choices such as "the hardware must do X or Y".
  The implementation chooses and must document the choice, but the expected behaviour is not known from the spec.
  Add `impl-choice` to the norm rule's `flags`.
- **The behaviour stated for a reserved encoding or field**, e.g. "raises an illegal-instruction exception".
  A bare "X is reserved" with no such behaviour is excluded as `reserved`,
  unless the profile says a reserved value of that kind of field is a norm rule.
- **Field access types** (e.g. RW, W1C, WARL), classified as *Field access types* and the profile say.
- A "may" that gives a test a second allowed outcome (e.g. "may raise an exception or ignore the write") is kept,
  with `impl-choice`: the norm rule still drives a test, with one or two allowed outcomes.
- Norm rules on the system around the implementation, where the profile says so (`applies_to: integrator`; see *Who a norm rule applies to*).

Flags (`flags:`, a list) mark norm rules that need attention:
- `mixed`: the sentence carries both an excluded part and a norm rule part
  (e.g. "The number of VMID bits is UNSPECIFIED and may be zero", followed by the norm rule that the LSBs are implemented first).
  Split such a sentence into a norm rule for each part. Flag only the excluded part(s); the part that is kept is a plain norm rule
  with no `mixed` flag. If one quote cannot be split and carries both parts, flag that norm rule.
- `uncertain`: it is unclear whether a "should" or "may" is an exclusion (e.g. a lowercase "may" that could mean "can").
  A trap the text calls typical but does not require ("typically raises an illegal-instruction exception") is flagged
  `uncertain` and left open for the user: neither kept as required nor excluded.
- `from-note`: extracted from a NOTE or other admonition (see *Procedure*, step 1).
- `impl-choice`: the expected behaviour depends on an implementation choice.
- `scenario`: the norm rule is a scenario: a DV plan exercises it as a coverage goal, and its checks may all be in other
  norm rules (see *What "normative" means here*). A norm rule that is also checked on its own is not flagged.

An excluded norm rule keeps its full, verbatim quote, including any conditional wording, as the record of what
was examined. Only a norm rule that is kept may have its quote narrowed (the profile says when, e.g. to drop a condition that
the conformance target always meets).

Norm rules flagged `mixed` or `uncertain` and every proposed exclusion go to the user for review before the file is written
(see *Procedure*, step 7). Record the outcome by setting or clearing `excluded:`. Keep the flag as a record that the norm rule
was reviewed, and put any decision the user explained in `note`.

## Configurations

Where an implementation is configurable, the profile may define the configurations in scope by name (in its front matter,
`configs:`). Give every norm rule a `configs:` list of the configurations it applies to; omit it when it applies to all.
A norm rule that applies to none of them keeps its full quote and is excluded as `unverified-config`.
Parameters the profile leaves free go in `condition` (e.g. "if NUM_MHPMCOUNTERS > 0").

## Output format

Unless the user asks otherwise, write one YAML file per source file to the project's `norm_rules/` directory,
mirroring the spec's own folder structure below its source root (the profile names the root and any prefix folder),
and print a summary in the chat.

### Norm rule IDs

`<SPEC>-<anchor>-<nn>`, e.g. `UNPRIV-rv32e-01`.
- `<SPEC>`: short uppercase name of the spec or volume, from the profile.
- `<anchor>`: the explicit ID of the enclosing section (e.g. `[[rv32e]]` → `rv32e`).
  If the section has no explicit ID, use the ID that the format's own toolchain generates for it:
  - **AsciiDoc:** the ID Asciidoctor generates with default settings:
    lowercase the rendered heading; delete every character that is not a letter, digit, `_`, space, `-` or `.`;
    replace each run of spaces, `-` and `.` with a single `_`; trim a trailing `_`; prefix with `_`.
    If that ID is already used earlier in the document, Asciidoctor appends `_2`, `_3`, ….
    Examples: "RV32E and RV64E Instruction Set Encoding" → `_rv32e_and_rv64e_instruction_set_encoding`;
    "RV32E and RV64E Programmers’ Model" → `_rv32e_and_rv64e_programmers_model` (the apostrophe is deleted, not replaced).
    The ID is generated from the *rendered* heading, so the spec's macros are expanded first (see the profile).
    A block anchor placed after a heading (e.g. `[[foo]]` on the line below `==== Heading`) belongs to the next block, not the section.
    Check the project's attributes for a non-default `idprefix`/`idseparator` first.
  - **reStructuredText:** the section's explicit label (`.. _label:` before the heading) as written;
    otherwise the ID docutils generates. The adapter gives both as the block's `anchor`.
  - **Other formats:** the format's own section identifier or a slug of the heading.
  Replace each `:` in the anchor with `_` (`[[sec:hstatus]]` → `PRIV-sec_hstatus-01`); `location` keeps the real anchor.
- `<nn>`: two-digit sequence number in document order within that section, starting at `01`.

### Quoted text

Every quote is recorded twice:
- `text`: the exact source, with line breaks joined by a single space. The check script verifies it against the source.
- `text_rendered`: the same text as a reader of the published spec sees it.
  - **AsciiDoc:** attribute references resolved (`{endash}` → `–`, `{emdash}` → `—`, `{ne}` → `≠`, `{le}` → `≤`, `{ge}` → `≥`, `{pm}` → `±`, `{nbsp}` → space, `{vertical-ellipsis}` → `⋮`);
    ` `` ` reduced to a single backtick and single backticks kept to mark code;
    `_italic_` and `*bold*` markers removed; `^sup^` written as `^sup` (e.g. `2^20^` → `2^20`).
  - **reStructuredText:** the block's `text` from the adapter, with ``` ``code`` ``` written as `` `code` ``.
  - The spec's own macros are rendered as its profile says.
- A table cell or row in an RST grid table has no contiguous source text; quote it as the adapter gives it
  (a row is its cells' raw sources joined by ` | `).

### Included files and diagrams

A norm rule may come from a file pulled in by `include::` (e.g. an encoding diagram).
Its `location` names that file as well as the section it is included into:
`<included file> (included in <file> § <anchor> (<section heading>))`.
Diagrams and other structured sources are recorded as `derivation: schema` (diagrams, code) or `derivation: table` (tables).
Quote a diagram by the source lines that carry the constraint, and give a readable field-by-field summary in
`text_rendered`; the profile describes its spec's diagram formats.
Record one `schema` norm rule per field of a register diagram, including reserved fields and fields drawn as constants.

### Tables, sections and whole-table assumptions

Quote a table row by its source line(s). An assumption about a whole table or section may quote
the table's caption line or the section's heading line as its `clause`.

For an AsciiDoc table, use `scripts/table_rows.py <source.adoc> <table-anchor> --heading-id <id> --heading <text>` to generate a skeleton for every row
(exact quote, rendered text, location, ⋮ runs grouped; `--render`, `--skip-rows` and `--key-col` are described in the script's docstring),
then classify each row yourself and edit any `text_rendered` it marks with " / ".
For an RST table, the adapter lists every row with its cells.

When two or more cells of one table row hold the same number of values separated by ` +` hard line breaks
(e.g. four exception codes beside four descriptions), each value line is its own row and its own norm rule;
a cell with a single value applies to every line. When only one cell of a row has line breaks, they are layout and the row is one norm rule.
Quote such a norm rule by the source lines of the whole table row; `table_rows.py` emits one skeleton per value line and
its `text_rendered` names that line's values.

### Norm rules with parts

Where a profile says so (e.g. `cv32e40p`, whose norm rule tags we write ourselves, one per norm rule), a lead-in sentence and the list
it introduces are **one norm rule**: the norm rule's `text` quotes the lead-in (with its own statement, if it makes one), and
`parts:` holds one entry per list item, in order.
A lead-in followed by a table is one norm rule in the same way, with one part per table row
(each part quoting its row's source lines, as in *Tables, sections and whole-table assumptions*).
A part has its own `text` and `text_rendered`, and may give `condition`, `subject`, `strength`, `applies_to`,
`configs` and `note`; any field it omits is the norm rule's. A part is not a norm rule: it has no ID, and a DV plan refers to
it as the norm rule's part *n* (counting from 1).
A part with `configs: []` applies in no verified configuration; the norm rule stays kept as long as one part applies.
Without such a profile instruction, each item that states a requirement is its own norm rule, as above.

### Who a norm rule applies to

`applies_to: hardware | software | both | integrator` (optional; omitted means `hardware`).
Use `software` for norm rules on programs, compilers, assemblers or calling conventions
(e.g. "standard software shall zero these fields"), and `both` where the norm rule binds the whole execution environment
or the spec's own future allocations.
Use `integrator` for a norm rule on the system around the implementation (the values or timing of its inputs, the cells or
modules it must be built with), where the profile keeps such norm rules; a DV plan turns them into constraints on stimulus.
A profile lists in its front matter `keeps_applies_to:` the kinds of norm rule it keeps although they do not bind the
implementation (e.g. `[integrator, software]`); it says which of them are kept and which are still excluded
(e.g. software norm rules a program must follow for the behaviour to be defined, kept as constraints on test programs).

### File layout

The names of the keys and values below are those of `terminology.md`; `check_rules.py` reports a name it
replaced as an error.

```yaml
run:
  source: "<path of the source file relative to the root of the spec tree>"
  source_format: asciidoc | rst       # omitted means asciidoc
  spec_commit: "<full commit hash of the spec repository>"           # a git clone
  spec_tree_clean: true | false       # a git clone: false if the spec working copy differs from that commit
  spec_tree:                          # a generated tree, in place of spec_commit and spec_tree_clean (see below)
    build_record: "<project path of the tree's build-record.yaml>"
    base_commit: "<the commit the tree was generated from>"
    base_tree_clean: true | false
    edits:                            # the edit files applied to the tree when the source was read, in order
    - file: "<project path of the edit file>"
      sha256: "<its sha256>"
  source_sha256: "<sha256 of the source file>"                     # only for a generated tree
  date: "<YYYY-MM-DD>"
  skill_version: "<Version from this file>"
  skill_sha256: "<sha256 of this SKILL.md>"
  profile: "<profile name>"
  profile_version: "<Version from the profile>"
  profile_sha256: "<sha256 of the profile file>"
  exclusion_review: "<YYYY-MM-DD>"    # date the user reviewed the exclusions and flags; omit until then
norm_rules:
- norm_rule_id: <SPEC>-<anchor>-<nn>
  text: "<exact quote from the spec source>"
  text_rendered: "<the quote as rendered>"
  location: "<file> § <anchor> (<section heading>)"   # or "p.<n>" for PDF; never source line numbers
  strength: required | prohibited | recommended | discouraged | permitted | reserved | deprecated | unspecified | impl-defined
  keyword: "<triggering word or phrase, or table/field annotation>"
  derivation: explicit | inferred | table | schema
  subject: "<what the rule constrains: instruction, CSR field, signal, interface…>"
  applies_to: hardware | software | both | integrator   # optional; omitted means hardware
  configs: [<config>, ...]            # optional; only where the profile defines configurations; omitted means all
  excluded: hw-should | hw-may | software | reserved | unspecified | not-required | untestable | restated | unverified-config   # omit if it is a normative rule
  flags: [mixed, uncertain, from-note, impl-choice, scenario]   # omit if none
  condition: "<when it applies, e.g. 'if Zicsr implemented'; omit if unconditional>"
  interpretation: "<only if ambiguous: the reading you propose and why>"
  note: "<conflicts, consequences quoted, cross-references>"
  restatements:                       # omit if none
  - text: "<exact quote>"
    text_rendered: "<as rendered>"
    location: "<file> § <anchor> (<section heading>)"
  parts:                              # omit unless the profile makes a lead-in and its list one rule (see above)
  - text: "<exact quote of one list item>"
    text_rendered: "<as rendered>"
    condition: "<optional; as for a rule>"    # also optional: subject, strength, applies_to, configs, note
assumptions:                          # omit if none
- assumption_id: <SPEC>-<file-stem>-A<nn>   # e.g. UNPRIV-rv32e-A01
  norm_rule_id: <norm rule ID>              # omit if the clause is not a norm rule (e.g. a non-normative NOTE)
  conflict: true | false
  clause:
    text: "<exact quote>"
    text_rendered: "<as rendered>"
    location: "<file> § <anchor> (<section heading>)"
  ambiguity: "<what is unclear>"
  assumed_reading: "Because <clause> is ambiguous, this extraction assumes <X>."
  question: "<concrete question for the spec authors>"
  review:                             # omit until the user has reviewed this assumption
    status: accepted | deferred | promoted | out-of-scope
    date: "<YYYY-MM-DD>"
    note: "<optional>"
```

Norm rules files written before version 0.16 have no `profile` fields; they were made under what is now the `riscv-isa` profile.

**Generated trees.** A spec root that is not a git repository but was generated (e.g. `adoc-out/cv32e40p`,
converted from the RST manual) has a `build-record.yaml` (`scripts/shared/buildrecord.py`) that stands in for the commit.
For such a tree, `spec_tree` records the tree as a comparison does: `build_record` names the record, `base_commit` and
`base_tree_clean` are the commit the tree was generated from and whether that clone was clean, and `edits` lists the
edit files applied to the tree when the source was read (the build record's, in order).
`source_sha256` is the checksum of the source file the norm rules were taken from; the check script warns when the source
file no longer matches it, or when `spec_tree` no longer matches the build record.

The chat summary should give: counts by `strength`, by `derivation`, by `applies_to`, by `excluded`, by flag and (where
defined) by configuration, the list of conflicts found, the **Assumptions Register**, and the check-script output.

## Assumptions Register

Add an `assumptions:` entry for every norm rule with an `interpretation`, every conflict, and every note that reads as a norm rule but was not extracted:
- **clause:** the quoted text and its location (plus `norm_rule_id:` if it is an extracted norm rule).
- **ambiguity:** what is unclear.
- **assumed_reading:** "Because <clause> is ambiguous, this extraction assumes <X>."
- **question:** a concrete question that would resolve it. These are candidates for the user to raise as spec issues; do not file them yourself.

Repeat the register in the chat summary.

### Review

Add a `review:` block to an assumption only to record a decision the user has made about it:
- `accepted`: the assumed reading stands.
- `deferred`: parked for later discussion; take no action. Use for conflicts the user wants to discuss later.
- `promoted`: the user treats the clause as normative; it is extracted as a norm rule, and `norm_rule_id:` names that norm rule.
- `out-of-scope`: the clause depends on material outside the specification being extracted (e.g. a separate spec); say which in `note`.

Keep `conflict:` and the `ambiguity` text as they are; the review status records the decision, not the analysis.
After recording reviews, regenerate the deferred list with `scripts/review_report.py`.

Further reading on keyword conventions is in [references.md](references.md).
