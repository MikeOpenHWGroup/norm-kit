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

# norm-kit

norm-kit finds the normative rules (**norm rules**) in a technical specification:
the statements that an implementation must honour to claim conformance.
It is a set of [Claude Code](https://code.claude.com/docs) skills, with Python scripts that check their work.

With the norm rules of a specification you can:

- review the specification for statements that are ambiguous, contradictory or untestable;
- mark the norm rules in its AsciiDoc source with **norm rule tags**, or check the ones it has;
- build a design-verification plan (**DV plan**) that traces every item to the specification.

norm-kit was developed on the RISC-V Instruction Set Manual and the CV32E40P User Manual,
but the method is meant for any technical specification.

## The skills

| Skill         | What it does                                                                                              |
| ------------- | --------------------------------------------------------------------------------------------------------- |
| `norm-rules`  | Extracts the norm rules of one source file into a YAML file, each with its exact quote and its strength.  |
| `tag-compare` | Compares the norm rules with the norm rule tags in the specification, and records the gaps.               |
| `tag-pr`      | Adds or changes norm rule tags in your clone, checks the change, and writes the Pull-Request description. |
| `dv-plan`     | Prototype: builds a DV plan for a RISC-V core from its norm rules.                                        |

Most people need only `norm-rules`.
It can also make a **trace view**: a web page of the source file with every norm rule marked on the text,
and a list of the text that no norm rule covers.
[CLAUDE.md](CLAUDE.md) describes how the skills combine into workflows,
and [docs/terminology.md](docs/terminology.md) defines the terms.

To see how norm rule tags are written and named, read RISC-V International's guide for the RISC-V ISA manual,
[How to Tag Normative Rules in the ISA Manuals](https://github.com/riscv/riscv-isa-manual/blob/25d24b1fc683597bc58e384b61510392e8712a3d/tagging_normative_rules.adoc)
(`tagging_normative_rules.adoc`).
Its naming rules are for that manual; another specification needs its own.

Two principles apply throughout:

- **If it is not testable, it is not a normative statement.**
- **You decide.** Claude proposes; you review every doubtful statement, every exclusion and every gap.
  Claude is told never to commit, push, or post to GitHub.

## What you need

- [Claude Code](https://code.claude.com/docs)
- Python 3.12 or later, git and curl
- Docker, only to read a whole AsciiDoc book (for the CV32E40P example, or the trace view of an AsciiDoc source)
  or to build the RISC-V ISA manual

## Quick start

Clone norm-kit, and install the two Python packages that the scripts use.
The commands below make a virtual environment in `.venv`, which git ignores.
If you keep your virtual environments elsewhere, activate your own instead of running the two `.venv` lines.

```bash
git clone https://github.com/MikeOpenHWGroup/norm-kit.git
cd norm-kit
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

In each new terminal, activate the virtual environment again before you start Claude Code or run a script.
On Debian and Ubuntu, `python3 -m venv` needs the package `python3-venv`.

### 1. Look at a finished example

[examples/rv32e](examples/rv32e/README.md) holds the norm rules of a one-page chapter of the RISC-V ISA manual,
and shows how to check them against the specification. It does not need Docker.

### 2. Get your specification

The skills read a local copy of the specification's source files, normally a git clone.
Any place works; norm-kit suggests `GitHubRepos/<org>/<repo>/<branch>`, which git ignores. For example:

```bash
git clone https://github.com/riscv/riscv-isa-manual.git GitHubRepos/riscv/riscv-isa-manual/main
```

### 3. Extract its norm rules

Start Claude Code in the `norm-kit` directory with `claude`, and say which file to start with:

```
Extract the norm rules of src/unpriv/rv32e.adoc in GitHubRepos/riscv/riscv-isa-manual/main
```

Start with a short chapter.
Claude lists the statements that it is unsure of and those that it proposes to exclude, and waits for your decisions.
It then writes `norm_rules/unpriv/rv32e.yaml` and runs the check script on it.
Ask for the trace view to see the result on the text of the chapter.

### 4. Go on from there

Ask in the same way for a comparison with the norm rule tags, for norm rule tags to be added, or for a DV plan.

## Specifications and formats

| Format           | `norm-rules`                                | `tag-compare` and `tag-pr`                    |
| ---------------- | ------------------------------------------- | --------------------------------------------- |
| AsciiDoc         | yes                                         | yes                                           |
| reStructuredText | yes                                         | after conversion with `tools/rst2adoc.py`     |
| Markdown, PDF    | read, but with less support (see *Limits*)  | no                                            |

What is specific to one specification is in a **profile**: who must comply, what its keywords mean,
which parts are informative. norm-kit has profiles for the RISC-V ISA manual (`riscv-isa`)
and the CV32E40P User Manual (`cv32e40p`).
A specification without one works too: Claude proposes a profile from what your review settles.
To write one yourself, start from a file in `.claude/skills/norm-rules/profiles/`.

## Using one skill in another project

Each skill folder works on its own. Copy it to your project, or to your home directory for all your projects:

```bash
mkdir -p <your project>/.claude/skills
cp -r .claude/skills/norm-rules <your project>/.claude/skills/
```

The results go to the project directory, e.g. `norm_rules/`.
The scripts look for it from the current directory upwards;
to choose another, use `--project <directory>` or set `NORMKIT_ROOT`.
`tag-pr` can look up your open Pull-Requests: set `NORMKIT_GH_USER` to your GitHub user name.

## Examples

| Example                                                                             | Shows                                                                        |
| ----------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| [examples/rv32e](examples/rv32e/README.md)                                          | Norm rules and a comparison, for one short chapter                           |
| [examples/cv32e40p-hwloop](examples/cv32e40p-hwloop/README.md)                      | An untagged chapter, from norm rules to norm rule tags and a DV plan         |
| [tag-pr/examples/hypervisor](.claude/skills/tag-pr/examples/hypervisor/README.md)   | Edit files of real Pull-Requests to the RISC-V ISA manual                    |

## Limits

- The results depend on a language model and on your review. The scripts check that each quote is in the specification
  word for word and that the file is complete and consistent. They cannot check that no norm rule was missed.
- `check_rules.py` needs a specification in a git clone, so the norm rules of a PDF cannot pass it yet.
- The trace view lists the quotes that it cannot find in the text.
  In the RISC-V ISA manual these are many: most table rows and register diagrams, and some sentences.
- `dv-plan` is a prototype with one fixed format, for RISC-V cores only.
- The full build check of `tag-pr` works only for the RISC-V ISA manual.

## Contributing and licence

See [CONTRIBUTING.md](CONTRIBUTING.md).
norm-kit is licensed under [EPL-2.0 AND CC0-1.0](LICENSE).
It quotes specifications that have licences of their own; [NOTICE](NOTICE) lists them.
