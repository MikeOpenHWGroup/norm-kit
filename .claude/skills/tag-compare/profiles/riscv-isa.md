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
review: audit
---

# Profile: the RISC-V ISA manual

Version: 1.0

This profile adds what is specific to the RISC-V ISA manual to `tag-compare`.
Read it with `SKILL.md`, which holds the method; where the two differ, this profile wins for this spec.
Increment its version whenever it changes.

## Kind of review

**Auditing existing norm rule tags.** The spec's authors wrote them, so each gap worth raising is a CUI,
and Step 3 (`tag-pr`) turns the accepted CUIs into Pull-Requests for riscv/riscv-isa-manual.

## Inputs

- The spec root is a git checkout of riscv/riscv-isa-manual (e.g. `GitHubRepos/riscv/riscv-isa-manual/main`).
  It has docs-resources as a submodule, so the comparison must record `docs_resources_commit`.
- Sources are `src/<path>.adoc`; the comparison of `src/<path>.adoc` is `comparisons/<path>.yaml`.
- The tagging guide is `tagging_normative_rules.adoc` at the spec root, read with the general guide that `SKILL.md` names.
- The issue template is `.github/ISSUE_TEMPLATE/normative-rules-issue.md`.

## Rulings on what is and is not a gap

The rulings in riscv/riscv-isa-manual#3460 still apply.

- **Only testable norm rules are tagged** (#3460), which is the first criterion in `SKILL.md`.
- **Context stays in a norm rule tag.** For example, `Zicsr_write_ro`: "A read/write register might also contain some bits that
  are read-only, in which case writes to the read-only bits are ignored."
- **A definition stays in a norm rule tag** (ruling on riscv/riscv-isa-manual#3527): in `geilen`, "The number of bits implemented
  in `hgeip` and `hgeie` … is UNSPECIFIED and may be zero. This number is known as _GEILEN_." says what GEILEN counts,
  and the norm rule after it is not clear without it. Do not propose narrowing such a norm rule tag.
- **A reserved encoding of a WARL field is a norm rule** (ruling on riscv/riscv-isa-manual#3527; the `riscv-isa` profile
  of `norm-rules`, *Field access types and reserved values*): a write of the reserved value must read back a legal value.
  A norm rule tag that covers "The encoding `0b10` is reserved" for `henvcfg`.CBIE is not narrowed to leave it out.
- **How software observes a norm rule is already covered.** For example,
  "The number of implemented VMID bits, termed VMIDLEN, may be determined by writing one to every bit position in the
  VMID field, then reading back the value in `hgatp`…" adds nothing to the tagged norm rule that the least-significant VMID
  bits are implemented first.
- **Register field layout is not tagged.** No norm rule tag says that `hstatus`.VGEIN is bits 17:12, where the WPRI bits sit,
  or where MODE, VMID and PPN sit in `hgatp`; the register diagram gives the layout, and most diagrams are untagged.
  A field's *behaviour* is tagged per field. Where tagged prose does state a position
  (e.g. `hideleg_acc`: "bits 10, 6, and 2 … are writable"), it is a norm rule like any other.
- **Ratified text does not change.** A requirement tagged twice is in ratified text both times,
  so the fix is usually a question for the tagging guide.
