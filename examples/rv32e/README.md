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

# Example: the RV32E chapter of the RISC-V ISA manual

The smallest complete example: one page of specification, two norm rules.

| File                              | Made by       | Holds                                                                              |
| --------------------------------- | ------------- | ---------------------------------------------------------------------------------- |
| `norm_rules/unpriv/rv32e.yaml`    | `norm-rules`  | Two norm rules, one of them excluded, and four assumptions with questions          |
| `comparisons/unpriv/rv32e.yaml`   | `tag-compare` | The chapter's one norm rule tag, which covers both norm rules (`split`)            |

This directory is a project directory of its own, so run the commands from here.

## What to look at

- Each norm rule quotes the specification word for word, and says where the quote is and how strong it is (`strength`).
- The second norm rule is `excluded: reserved`. It stays in the file, so the decision can be seen and reversed.
- Each entry of `assumptions` is a place where the text can be read in more than one way: the reading taken,
  and a question for the specification's authors.
- The comparison's `note` says why one norm rule tag over two norm rules of different strength is a gap.

## Check it

Get the specification at the commit that the files record:

```bash
git clone https://github.com/riscv/riscv-isa-manual.git GitHubRepos/riscv/riscv-isa-manual/main
git -C GitHubRepos/riscv/riscv-isa-manual/main checkout 1b9ca13819259df4b3bc87a7d7dcda06dd2fb6a9
```

Then run the two check scripts:

```bash
python3 ../../.claude/skills/norm-rules/scripts/check_rules.py norm_rules/unpriv/rv32e.yaml GitHubRepos/riscv/riscv-isa-manual/main
python3 ../../.claude/skills/tag-compare/scripts/compare_tags.py check comparisons/unpriv/rv32e.yaml GitHubRepos/riscv/riscv-isa-manual/main
```

Both end with `OK`.
The first warns that the file was made with an older version of the skill. That is true, and expected:
every result records the version that made it. Other warnings of this kind can appear as the skills change.

## See it as a web page

This step needs Docker, because it reads the whole AsciiDoc book:

```bash
python3 ../../tools/traceview.py norm_rules/unpriv/rv32e.yaml GitHubRepos/riscv/riscv-isa-manual/main --master src/riscv-spec.adoc --comparison comparisons/unpriv/rv32e.yaml
```

It writes the trace view, `tmp/traceview/rv32e.html`: the chapter with its norm rules and its norm rule tag marked on the text,
and a list of the text that no norm rule covers.
