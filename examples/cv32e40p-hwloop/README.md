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

# Example: the hardware loop chapter of the CV32E40P User Manual

A specification that had no norm rule tags, taken from its norm rules to norm rule tags and a DV plan.

| File                                           | Made by       | Holds                                                                    |
| ---------------------------------------------- | ------------- | ------------------------------------------------------------------------ |
| `norm_rules/cv32e40p/corev_hw_loop.yaml`       | `norm-rules`  | 35 norm rules, 13 of them excluded, and 13 assumptions                   |
| `prs/cv32e40p/corev_hw_loop-tags.edits.yaml`   | `tag-pr`      | The edits that add a norm rule tag for each of the 22 kept norm rules    |
| `comparisons/cv32e40p/corev_hw_loop.yaml`      | `tag-compare` | The check of those norm rule tags: all 22 are `same`                     |
| `dvplans/cv32e40p/corev_hw_loop.yaml`          | `dv-plan`     | 20 DV items that verify the 22 norm rules                                |

The norm rule tags are an exercise: they are not part of the published manual.
This directory is a project directory of its own, so run the commands from here.

## What to look at

- A norm rule can be a **check**, a **constraint** on the test programs, or a **scenario** to exercise.
  The DV plan gives each item its `role`.
- The manual is written in reStructuredText, so it is converted to AsciiDoc before norm rule tags are added.
- The edit file adds norm rule tags and the delimiters of two blocks, and changes no text.

## Rebuild the AsciiDoc manual

The converted manual is not in this repository, but the commands below rebuild it.
First get the manual at the recorded commit, and the RISC-V docs-resources repository,
whose `tags.rb` defines what a norm rule tag covers:

```bash
git clone https://github.com/openhwfoundation/cv32e40p.git GitHubRepos/openhwfoundation/cv32e40p/master
git -C GitHubRepos/openhwfoundation/cv32e40p/master checkout b353438ff469c030c89f6804f3b24a2852880e8b
git clone https://github.com/riscv/docs-resources.git GitHubRepos/riscv/docs-resources/main
git -C GitHubRepos/riscv/docs-resources/main checkout 3972b0fdd4ae6f3a15afd3ae8533bd56909daf91
```

Then convert the manual and add the norm rule tags:

```bash
python3 ../../tools/rst2adoc.py GitHubRepos/openhwfoundation/cv32e40p/master/docs/source adoc-out/cv32e40p/docs/source --record adoc-out/cv32e40p
python3 ../../.claude/skills/tag-pr/scripts/apply_edits.py apply prs/cv32e40p/corev_hw_loop-tags.edits.yaml adoc-out/cv32e40p
```

The converter lists what it dropped or renamed. `adoc-out/cv32e40p/build-record.yaml` records what the tree was built from.
To start again, delete `adoc-out/` first.

## Check it

```bash
export TAGS_RB=GitHubRepos/riscv/docs-resources/main/normative-rules/tags.rb
python3 ../../.claude/skills/norm-rules/scripts/check_rules.py norm_rules/cv32e40p/corev_hw_loop.yaml adoc-out/cv32e40p
python3 ../../.claude/skills/tag-compare/scripts/compare_tags.py check comparisons/cv32e40p/corev_hw_loop.yaml adoc-out/cv32e40p
python3 ../../.claude/skills/dv-plan/scripts/check_dvplan.py dvplans/cv32e40p/corev_hw_loop.yaml
```

The first one needs Docker, because it reads the whole AsciiDoc book.
Each ends with `OK`. The warnings say that a file was made with an older version of its skill or profile,
which is true and expected.

## See it as a web page

```bash
python3 ../../tools/traceview.py norm_rules/cv32e40p/corev_hw_loop.yaml adoc-out/cv32e40p --comparison comparisons/cv32e40p/corev_hw_loop.yaml
python3 ../../.claude/skills/dv-plan/scripts/dvplanview.py dvplans/cv32e40p/corev_hw_loop.yaml --traceview tmp/traceview/corev_hw_loop.html
```

The first writes the trace view: the chapter with its norm rules and norm rule tags marked on the text (`tmp/traceview/corev_hw_loop.html`).
The second writes the DV plan, with links to it (`tmp/dvplanview/corev_hw_loop/index.html`).
