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

## Context

norm-kit is a set of Claude skills, with the Python scripts that check their work.
They extract the normative rules (norm rules) from a technical specification,
compare them with the norm rule tags that may already exist in the specification,
and build design-verification plans ("DV plans") from them.
It was developed on the RISC-V ISA manual and the CV32E40P User Manual;
a profile holds what is specific to each specification.

How each step is done lives in its skill.
This file holds the workflow, the directories and the standing rules.
The user's instructions (personal preferences, permissions for your machine) belong in `CLAUDE.local.md`,
which is not committed.

## Skills and Workflows

norm-kit has several skills, which can be combined into a number of workflows.

| Skill         | What it does                                                                                                   |
| ------------- | -------------------------------------------------------------------------------------------------------------- |
| `norm-rules`  | Extracts one source file's norm rules into `norm_rules/<path>.yaml`, without looking at its norm rule tags.    |
| `tag-compare` | Compares the norm rules with the specification's norm rule tags, and records the gaps.                         |
| `tag-pr`      | Turns the accepted gaps, or the norm rules of an untagged file, into norm rule tags and PR descriptions.       |
| `dv-plan`     | Prototype: builds a DV plan for one RISC-V core from a norm rules file, and its comparison if there is one.    |

The terms, keys and values are defined in `docs/terminology.md`.
Always write the full terms "norm rule", "norm rule tag" and "norm rules file".

Below are a few useful workflows; encourage the user to pick the one(s) that suit their needs.

### Extract-only

It is anticipated that most users will only be interested in the `norm-rules` skill.
The idea here is simple: use the skill to review your specification and generate a list of norm rules.
These norm rules can be used by other norm-kit skills,
or by scriptware you create for your project's specific needs.

### DV plan generation

A primary motivation for developing norm-kit is to automate the generation of DV plans.
After extracting the norm rules from the specification,
the `dv-plan` skill can be used to produce a DV plan.
A comparison is optional: with one, the DV plan also records the norm rule tags.
For now, the design under test must be a RISC-V core.
A DV plan tends to be highly specialized,
and it may be that a generic `dv-plan` skill will not readily support multiple, disparate verification projects.
As of this writing (December 2026), the current `dv-plan` skill should be considered a prototype or a demonstration skill.
Before generating a DV plan, engage the user in a detailed planning phase,
to ensure both you and the user are aligned on the final format of the DV plan.

### Norm rule reviews

The `tag-compare` skill compares the norm rules identified by `norm-rules`
with the norm rule tags already embedded in an AsciiDoc specification.
Differences between the existing norm rule tags and the norm rules identified by `norm-rules` are referred to as "gaps".
Gaps should be reviewed by a human operator,
as the distinction between normative and non-normative statements can be subtle,
especially in specifications that lack rigor.
A gap worth raising against the specification is a "candidate upstream issue" (CUI).
Once a gap is reviewed and accepted by a human,
the `tag-pr` skill can be used to add, remove or modify norm rule tags in the user's clone of the specification,
check the change, and write the text of the Pull-Request description.
`tag-pr` needs a specification written in AsciiDoc,
and its full build check (`build_check.py`) works only for the RISC-V ISA manual.

### Tagging an untagged specification

A specification that has no norm rule tags yet can be given them from its norm rules:

1. Use `norm-rules` to extract the norm rules, and have the user review them.
2. Agree the naming rules for the norm rule tags with the user.
   The RISC-V ISA manual has its own, in `tagging_normative_rules.adoc`; another specification needs an equivalent.
3. Use `tag-pr` to add a norm rule tag for each accepted norm rule, and to write the text of the Pull-Request description.
4. Use `tag-compare` to check that every accepted norm rule has a norm rule tag that covers the right text.

`tag-pr` says how to start from a norm rules file instead of CUIs (*Starting from a norm rules file*).
A specification in another format must first be converted to AsciiDoc
(`tools/rst2adoc.py` converts reStructuredText).

### How to work through the steps

- Work on one source file at a time, and finish its review before starting the next.
- "If it is not testable, it is not a normative statement."
  A statement is testable if a test of an implementation must check it, obey it as a constraint,
  or exercise it as a scenario (see `norm-rules`).
- `norm-rules` does not read the existing norm rule tags, so that `tag-compare` is an independent check of them.
- The user decides. Mixed sentences, uncertain "should" and "may" statements and proposed exclusions go to the user
  before a norm rules file is written, and every CUI goes to the user before `tag-pr` uses it.
- When a review settles a new kind of gap, or a new convention of a specification,
  propose adding it to the skill or the profile.
- Run the skill's check script on every file it produces, and report the errors and warnings it gives.
- Offer the user the trace view (`norm-rules`, `scripts/shared/traceview.py`) to review a norm rules file:
  an HTML page of the source file with the norm rules marked on the text.
  With a comparison (`--comparison`), it also shows how the norm rule tags relate to them.

## Directories

The results are written to the project directory. In a clone of this repository, that is the clone itself;
see *Project directory* in each skill for how to use another one.

| Path                                   | Holds                                                                                         |
| -------------------------------------- | --------------------------------------------------------------------------------------------- |
| `.claude/skills/<skill>/`              | The skills. Each folder works when copied on its own.                                         |
| `.claude/skills/*/profiles/`           | What is specific to each specification, for `norm-rules`, `tag-compare` and `tag-pr`.         |
| `.claude/skills/*/scripts/shared/`     | Copies of modules from `tools/`. Never edit them: see *Changing norm-kit*.                    |
| `tools/`                               | The shared modules, and tools for converting, viewing and checking.                           |
| `docs/terminology.md`                  | The terms, and the YAML keys and values that stand for them.                                  |
| `examples/`                            | Worked examples, each a small project directory of its own.                                   |
| `tests/`                               | Regression tests.                                                                             |
| `GitHubRepos/<org>/<repo>/<branch>`    | Clones of the specifications and of the user's forks. Not committed.                          |
| `norm_rules/`                          | `norm-rules` results, one YAML file for each source file.                                     |
| `reviews/`                             | Exclusion reviews and deferred questions from `norm-rules`.                                   |
| `comparisons/`                         | `tag-compare` comparisons and CUI files.                                                      |
| `prs/`, `issues/`                      | `tag-pr` edit files and Pull-Request descriptions; trackers and Issue drafts.                 |
| `dvplans/`                             | DV plans.                                                                                     |
| `adoc-out/`                            | Manuals converted to AsciiDoc, each with its `build-record.yaml`. Not committed.              |
| `tmp/`                                 | Scratch files, builds and the GitHub API cache. Not committed.                                |

## Standing rules

### Specification text

- Never change an existing ID (a norm rule tag or any other anchor): it may be referred to from outside the repository.
  Raise a rename as a note for reviewers instead.
- Never change the ratified wording of a specification, except for a typo in a separate editorial Pull-Request.
- Never extract norm rules from text that is commented out.
- Quote the specification word for word. Never correct or shorten a quote without saying so.

### Git and GitHub

- Never run `git add`, `git commit` or `git push`. The user commits and pushes.
- Never open a Pull-Request, file an Issue or post a comment. Write the text, and the user posts it.
- The user creates the branches and the clones that `tag-pr` changes.
- Read GitHub through its public API only, without logging in (`tag-pr`, `scripts/gh_api.py`).

### Files

- Write scratch files to `tmp/` in the project directory.
- Write only inside the project directory, and in a clone of a specification only when `tag-pr` applies an edit file.
- Text to be pasted into GitHub has each paragraph, list item and table row on one line,
  because GitHub shows every newline as a line break.

## Changing norm-kit

- Change a skill only if a plan names that specific change and the user approves the plan.
  Increment the skill's `Version:` each time.
  The results record the version that made them.
- The originals of the shared modules are in `tools/`, and that of the glossary is `docs/terminology.md`.
  After changing one, run `python3 tools/sync_skills.py`, which updates the copies in the skills.
- Every new file starts with the licence header of `README.md`, in the file's own comment style,
  with the current year.
  In a file with YAML front matter, it goes inside the front matter.
  A file that cannot hold a comment has a `.license` file beside it.
- Before handing over a change, run:
  - `python3 -m unittest discover tests`
  - `python3 tools/sync_skills.py --check`
  - `python3 tools/termcheck.py`

## What the tools need

Python 3.12 or later with PyYAML and docutils, git and curl.
Docker is needed only for the full builds of the RISC-V ISA manual and for reading a whole AsciiDoc book
(image `ghcr.io/riscv/riscv-docs-base-container-image`).
