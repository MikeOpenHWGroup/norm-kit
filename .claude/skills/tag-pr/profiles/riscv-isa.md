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
profile: riscv-isa
version: "1.0"
spec: RISC-V Instruction Set Manual (github.com/riscv/riscv-isa-manual)
---

# Profile: the RISC-V ISA manual

Version: 1.0

This profile adds what is specific to the RISC-V ISA manual to `tag-pr`.
Read it with `SKILL.md`, which holds the method; where the two differ, this profile wins for this spec.
Increment its version whenever it changes.

## Repository

- PRs go to riscv/riscv-isa-manual, from a branch of the user's fork. Sources are `src/<path>.adoc`.
- Every commit needs a DCO sign-off (`git commit -s`), which the user adds.
- The text is ratified: a PR never changes it, except for a typo in the chapter's editorial PR.

## Tagging guide

`tagging_normative_rules.adoc` at the spec root, read with the general guide that `SKILL.md` names:
its naming rules, its norm rule tag forms, "Tagging Tables", "Tagging Table Rows" and its gotchas.
`pr_check.py local` checks the naming rules it can.

- In a field table (one row for each register field, CSR or packet field), the row gets the norm rule tag, not its access,
  reset and width cells. Name it for its subject and the attributes that the row gives, e.g. `<reg>_<field>_acc_rst`
  (riscv/riscv-isa-manual#3647, December 2026).
- machine.adoc names a lead-in and its list `…_lead_in` and `…_list`.
- Register layout is not tagged, so do not add a norm rule tag to a register diagram (see `tag-compare`).

## Build

`scripts/build_check.py <clone>` runs the manual's own Docker build, with the docs-resources commit that the clone pins.
A branch made before December 2026 pins a `tags.rb` that does not know row norm rule tags.

## Rulings and precedents

- A table's existing ID is replaced by a norm rule tag only where the reviewers ask for it, as they did in #3482.
  That PR's merge commit left a cross-reference to the replaced ID, so check the open branches after every merge.
- Norm rule tags to remove or rename go in one GitHub Issue per chapter, which the user files.
