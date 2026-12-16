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
version: "1.7"
spec: RISC-V Instruction Set Manual (github.com/riscv/riscv-isa-manual)
source_format: asciidoc
source_root: src
norm_rule_id_prefixes: [UNPRIV, PRIV, DEBUG]
---

# Profile: the RISC-V ISA manual

Version: 1.7

This profile adds what is specific to the RISC-V ISA manual to `norm-rules`.
Read it with `SKILL.md`, which holds the method; where the two differ, this profile wins for this spec.
Increment its version whenever it changes. Every extraction run records it.

## The workflow for this spec

The norm rules file feeds Steps 2 and 3 of the norm-kit workflow, which apply to this spec only:
- Step 2 (`tag-compare`) compares the norm rules with the spec's norm rule tags and records the gaps as candidate
  upstream issues (CUIs), each with a status and a fix type;
- Step 3 (`tag-pr`) turns the accepted CUIs into Pull-Requests for the RISC-V ISA manual, one per category.

## Existing norm rule tags

Ignore existing norm rule tags (`[[norm:...]]` and `[#norm:...]` anchors):
do not use them to decide what is normative, and do not use them as norm rule IDs.
Do not compare the extracted norm rules with the norm rule tags afterwards either: that is the next step, `tag-compare`,
which needs this extraction made without them.
Any `[[norm:...]]` / `[#norm:...]#...#` norm rule tag markup inside a quoted span is omitted from both `text` and `text_rendered`.

## Conformance target

The unprivileged and privileged manuals' introductions (`src/unpriv/intro.adoc`, `src/priv/intro.adoc`) declare NOTE-formatted commentary non-normative.

Read the execution environment interface (EEI) as the "bare metal" hardware platform described in `src/unpriv/intro.adoc`
(§ RISC-V Software Execution Environments and Harts): harts implemented directly by physical processor threads, with full
access to the physical address space, starting at power-on reset. Norm rules cover only what the hardware must do to support the ISA:
- Drop an EEI condition from a norm rule and keep the hardware behaviour, narrowing the quote to it
  (e.g. "An EEI may not guarantee misaligned loads and stores are handled invisibly. In this case, loads and stores that are
  not naturally aligned may either complete execution successfully or raise an exception." becomes the norm rule
  "loads and stores that are not naturally aligned may either complete execution successfully or raise an exception.").
- "The EEI will define X" is an implementation choice of the hardware platform: keep it with `applies_to: hardware`
  and the `impl-choice` flag.
- What software does with the EEI (service-request conventions, whether a trap is contained or fatal) is excluded as `software`.

An excluded norm rule keeps its full, verbatim quote, including any EEI wording; only a kept norm rule may be narrowed to drop it.

**What a test can observe:** a test is a program running on the implementation;
a statement is testable as a check, a constraint or a scenario (see *What "normative" means here* in `SKILL.md`).
The `untestable` exclusion covers, for example, how the specification is organised ("The SYSTEM major opcode is used to
encode all privileged instructions"), an extension dependency ("The privileged architecture requires the Zicsr
extension") and the size of an encoding space. Register and encoding layout *is* testable (a program can write and read
a field) and is not excluded.

## What else to extract

- **WARL** (Write Any, Read Legal), **WLRL** (Write Legal, Read Legal) and **WPRI** (Writes Preserve, Reads Ignore) field annotations, each as its own norm rule against the named CSR field.
- Reserved encodings and fields, and the stated behaviour (often "raises an illegal-instruction exception") when they are used.
- "UNSPECIFIED" vs. "reserved": keep them distinct; they are different strengths.
- Statements tied to an extension (e.g. "If the C extension is implemented…"): record the condition in the `condition` field.

Do not extract norm rules about assembler pseudoinstructions (e.g. MV, J, JR, RET), meaning statements that a pseudoinstruction is encoded as or implemented by a real instruction.
This exclusion covers assembler pseudoinstructions only. Values that hardware writes and the spec calls "pseudoinstructions"
(e.g. the special `mtinst`/`htinst` values for guest-page faults) are architectural state, and their norm rules are extracted.

Do not extract a register diagram for a register that another chapter defines (e.g. the `mstatus` diagram repeated in the hypervisor chapter).
Do extract the prose about fields that this chapter adds to such a register.

When extracting the CSR address chapter (`src/priv/csrs.adoc`), run `scripts/riscv/check_riscv_csr_map.py <csrs.adoc> [<report>]`
and record every failure it reports as a conflict in the Assumptions Register.

## Field access types and reserved values

These add to *Exclusions* in `SKILL.md`:
- A reserved encoding whose behaviour the spec leaves UNSPECIFIED is excluded as `reserved`:
  no trap is required unless an extension such as Ssstrict says so.
- **The WPRI behaviour of reserved fields** (writes preserve the value, reads ignore it) stays a norm rule.
- **WARL fields:** the norm rule that writing an illegal value still leaves a legal value to be read stays a norm rule.
  The legal read value is implementation-specific, so add `impl-choice`.
  A reserved encoding of a WARL field ("The encoding `0b10` is reserved" for `henvcfg`.CBIE) is an illegal value,
  so the field's WARL behaviour applies to it: a write of the reserved value must read back a legal value,
  never the reserved one. Keep it as a norm rule with `impl-choice`, and name the field's WARL norm rule in `note`.
  This holds for WARL only: after an illegal write to a WLRL field the read value is not constrained,
  so a reserved value of a WLRL field stays excluded as `reserved`.
- An option the hardware may take *instead of* the normal behaviour ("may make F read-only", "a WARL field may hold only
  a subset of values") is not `hw-may` but a kept norm rule with `impl-choice`.

## Norm rule IDs

`<SPEC>` comes from the source folder: `UNPRIV` for `src/unpriv/`, `PRIV` for `src/priv/`, `DEBUG` for `src/debug-trace/`
(the Debug chapters; see *Volume IV: Debug*).
Output mirrors the folders below `src/` (e.g. `src/unpriv/rv32e.adoc` → `norm_rules/unpriv/rv32e.yaml`).
The anchor's generated ID (see *Norm rule IDs* in `SKILL.md`, AsciiDoc) is taken from the *rendered* heading, so this spec's
macros are expanded first (e.g. "===== insn:nop[] Instruction" renders as "NOP Instruction" → `_nop_instruction`).

## Rendering macros

Render the manual's macros as `src/lib/macros.rb` does:

| Source          | Rendered        |
| --------------- | --------------- |
| `insn:foo[]`    | `FOO`           |
| `insn:foo[a,b]` | `FOO a, b`      |
| `csr:foo[]`     | `` `foo` ``     |
| `csr::[bar]`    | `` `BAR` ``     |
| `csr:foo[bar]`  | `` `foo.BAR` `` |
| `ext:zoo[]`     | `` `Zoo` ``     |
| `qty:4[bits]`   | `4 bits`        |

The `insnlink:`, `csrlink:` and `extlink:` forms render the same as their non-link forms.

## Diagrams

Register and encoding diagrams are recorded as `derivation: schema`.
For a Wavedrom register or encoding diagram, quote the source lines that carry the constraint (e.g. the `{bits: …}` field
lines), and give a readable field-by-field summary in `text_rendered` (e.g. `funct3: SLLI/SRLI/SRAI; imm[11:5]: 0/0/32`).
For a bytefield diagram (`[bytefield]` in an `.edn` file), quote the `(draw-box "<name>" …)` line of the field;
its bit positions come from the bit-number boxes, so give the field's bits and width in `text_rendered` (e.g. `hgeip bits HSXLEN-1:1: Guest External Interrupts`).
Record one `schema` norm rule per field of a register diagram, including `WPRI` fields and fields drawn as `0`.

## Tables

When a row is followed by a `{vertical-ellipsis}` (`⋮`) row and then a closing row, the run is one range norm rule
(e.g. `hpmcounter3`–`hpmcounter31` at `0xC03`–`0xC1F`); quote the source lines from the first row of the run to the closing row.
`scripts/table_rows.py` (see *Tables* in `SKILL.md`) groups such runs, and renders this spec's macros with `--render`.

## Volume IV: Debug

This section covers the Debug chapters of `src/debug-trace/` (`introduction.adoc`, `overview.adoc`, `debug_module.adoc`,
`Sdext.adoc`, `Sdtrig.adoc`, `dtm.adoc`) and the register files they include from `src/debug-trace/registers/`.
The trace chapters are not covered yet.
Where this section differs from the rest of the profile, it wins for these files.

**Conformance target.** A hart that implements Sdext or Sdtrig, and its Debug Module (DM) as an external debugger sees it.
Chapters labelled "(non-ISA extension)" bind the DM and the Debug Transport Module (DTM).
The EEI reading above applies to the hart.

**What a test can observe.** A test is a program running on the hart (including its accesses to the trigger CSRs),
together with an external debugger driving the DM through the Debug Module Interface (DMI):
halting and resuming harts, abstract commands, the Program Buffer and System Bus Access.
Behaviour in Debug Mode is testable through these.

**The debugger is software.** What the debugger must, should or may do, and the choices it may make,
are `applies_to: software` and excluded as `software`.
How the hart or the DM must respond to what the debugger does is `hardware`.

**Informative parts.** The appendices are informative (`introduction.adoc` § Structure).
The Debug chapters do not declare NOTE blocks non-normative; the default in `SKILL.md` applies (notes are informative,
and a note that states a requirement on the conformance target is extracted with `from-note`).
`registers/sample_registers.adoc` only illustrates the register definition format and is informative.

**Register definitions.** The register files are frozen from the Debug Specification v1.0, generated from XML.
Each register has a bytefield diagram and a field table with the columns Field, Description, Access and Reset.
- One `schema` norm rule per field of the diagram (see *Diagrams*), including fields drawn as `0`.
- A field's Access cell is its own `table` norm rule. The access types (R, R/W, R/W1C, WARZ, W1, WARL) are
  this volume's terms of art, defined in `introduction.adoc` (table `tab:access`); classify each by that definition.
  What *Field access types and reserved values* says about WARL applies to a debug WARL field.
- A Reset cell with a constant is a `table` norm rule. "Preset" is an implementation-specific legal value:
  keep it with `impl-choice`.
- A field labelled `0` follows `introduction.adoc` § Register Definition Format: that hardware returns 0 and ignores
  writes is kept on that section's norm rule, so the diagram's `0` field is its `schema` norm rule only;
  that software must write only 0 is excluded as `software`.
- The statements in a Description cell are extracted as prose, quoted by the cell's source lines.
- **Norm rule IDs:** the norm rules of a field-table row are numbered under the field's own explicit anchor,
  not the section's (`[[dcsr-stepie]]` → `DEBUG-dcsr-stepie-03`), because one register section can hold more than
  99 norm rules; `location` still names the section.
- **Restated across files:** where a chapter and a register file both state one requirement (e.g. `Sdext.adoc` § Halt
  and the `dcsr` field descriptions), each file keeps it as a norm rule, with a `note` naming the other copy.

**Rendering.** The register and field attributes defined in `registers/*-def.adoc` (e.g. `{csr-dcsr}`, `{dcsr-cause}`)
are cross-references: render each as its link text (`dcsr`, `cause`).
An index term `((dcsr))` renders as its text, so `(((dcsr)), at 0x7b0)` renders as `(dcsr, at 0x7b0)`.
