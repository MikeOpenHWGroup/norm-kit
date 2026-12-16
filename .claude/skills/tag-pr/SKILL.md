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
name: tag-pr
description: Change the norm rule tags of an AsciiDoc specification and prepare the Pull-Requests - from reviewed candidate upstream issues (CUIs), or, for a specification that has no norm rule tags yet, from a reviewed norm rules file. Makes the changes in the user's clone, one category at a time, checks them (norm rule tag diff, prose unchanged, IDs, cross-references, overlaps with open PRs and, for the RISC-V ISA manual, the real Docker build) and writes the PR descriptions. Use when asked to add norm rule tags to a specification, to prepare, check or review a norm rule tag PR, or to plan the PRs for a chapter.
---

# Norm Rule Tag Pull-Requests

Version: 0.11

Increment this version whenever this skill is changed.

## Purpose

This is Step 3 of the norm-kit workflow.
It changes the norm rule tags of a specification written in AsciiDoc, and makes, for each category of changes,
one change to the spec and one PR description. It has two starting points:

| Start from                                  | When                                                  | What it does                                                                           |
| ------------------------------------------- | ----------------------------------------------------- | -------------------------------------------------------------------------------------- |
| accepted CUIs (`tag-compare`)               | the spec has norm rule tags, and they were compared   | closes the gaps that the user accepted, each CUI with its status and fix type          |
| a reviewed norm rules file (`norm-rules`)   | the spec, or this source file, has none yet           | adds a norm rule tag for each norm rule (see *Starting from a norm rules file*)        |

The user creates every branch and clone, commits (with a sign-off, where the project asks for one), pushes, and opens the PR.
Never `git add`, `git commit` or `git push`, never open a PR or file an Issue, and never log in to GitHub:
read GitHub through the public API (`scripts/gh_api.py`).

## Project directory

The scripts use the modules in `scripts/shared/`, so this skill folder works on its own.
Paths such as `norm_rules/` and `comparisons/` are in the project directory: `--project DIR`, else `$NORMKIT_ROOT`,
else the nearest directory, from the current one up, that holds `norm_rules/` or is a norm-kit clone,
else the current directory.
`pr_check.py overlap` looks at the open PRs of `--author`, or of the GitHub user named in `$NORMKIT_GH_USER`.

## Profiles

What is specific to one specification is in a **profile**, `profiles/<name>.md` in this skill's directory:

| Profile     | Specification          |
| ----------- | ---------------------- |
| `riscv-isa` | The RISC-V ISA manual  |

Read the profile before anything else; where it differs from this file, the profile wins for its specification.
A profile states at least: the repository the PRs go to, the tagging guide, what a contributor must do (e.g. sign off
commits), how a change is built and checked, and the rulings that reviewers have made.

For a specification with no profile, use this file alone, and agree these points with the user before changing anything.
Propose a profile from what the user's review settles.
The general guide to norm rule tags is `normative-rules/README.md` in riscv/docs-resources
(https://github.com/riscv/docs-resources/blob/main/normative-rules/README.md).
A specification can add its own tagging guide, which wins where the two differ.

## Rules for every PR

- **One PR per category**, not one per CUI. A category groups CUIs with the same kind of fix
  (e.g. "lists after a tagged lead-in"). There is no paired Issue: the PR description explains the problem.
- **Norm rule tags only.** A PR adds norm rule tags, or moves or narrows existing ones. It never changes the text of the specification.
  Where the wording is unclear, or a gap needs new text, say so in a note for reviewers.
  The one exception is a typo, which goes in a separate editorial PR (one per chapter, e.g. branch `<chapter>-typos`),
  run with `pr_check.py local --allow-text`.
- **Never change or remove an existing ID** (a norm rule tag or any other anchor): it may be referred to from outside the
  repository. This holds even where the tagging guide says a norm rule tag replaces a block's ID.
  Raise a rename as a note for reviewers.
  Norm rule tags that should be removed or renamed go in one GitHub Issue per chapter, drafted from `templates/removal-issue.md`,
  which the user files.
- **Follow the tagging guide**: its naming rules, its norm rule tag forms, what it says about tables, and its gotchas.
- **Wait rather than conflict.** If a category's change touches lines that an open PR changes
  (`pr_check.py overlap`), make the category after that PR merges.
- **Keep the description lean** (`templates/pr-description.md`): the problem in a sentence or two, a table of the norm rule tags,
  "The text of the specification is unchanged, and no existing ID is changed.", and short numbered notes for reviewers.
  Leave out precedent norm rule tag lists and naming rationale; keep those in the tracker.
- **Say why for every removed or narrowed norm rule tag.** Its "Why" cell is one sentence that says what the covered text
  does and what that means for a test, e.g. "This norm rule says which document governs, not what the hart does, so there
  is no behaviour to test." The consequence for a test is required; the wording is free.
  A label alone ("Each covers only an UNSPECIFIED outcome.") or a CUI reference is not enough: the cell must make sense to
  a reviewer who has not seen our norm rules file. The CUI's reason (`tag-compare`, *CUI file*) is written in this
  form, so it can usually be used as it stands. Added and extended norm rule tags keep the "Norm rule" column instead.
- **Write for GitHub.** A file to be pasted into GitHub has each paragraph, list item and table row on one line
  (`scripts/oneline.py` joins wrapped lines). Link to the spec with permalinks at a commit.
  Put roles, placeholders and code in backticks so that `@name` notifies nobody (`pr_check.py posted` warns).
- **Report fresh state.** Before saying what a PR or branch contains or whether it passes, read it now:
  `git log` in the clone, `pr_check.py posted` for the PR. Take a build result only from the check runs' conclusions,
  never from `mergeable_state`.

## Norm rule tag forms

| Form                    | Source                                                         | Tags                                                                                     |
| ----------------------- | -------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| Paragraph norm rule tag | `[[norm:name]]` on a line of its own, directly above the block | the next paragraph, list or table                                                        |
| Inline norm rule tag    | `[#norm:name]#text#`                                           | the text between the `#`s, which must not start or end with a space or span a blank line |
| Row norm rule tag       | `[[norm:name]]` at the start of the first cell of a table row  | the whole table row                                                                      |

- A `[[norm:name]]` elsewhere in a line (e.g. after `* ` in a list item, or in another cell) is an inline anchor with no
  text: it tags nothing. `pr_check.py local` reports a new one as an error.
- A **row norm rule tag** is for a table whose cells are fragments that mean something only together, such as the access
  type and reset value of a register field: the row gets the norm rule tag, not those cells. A complete sentence in another cell of the row
  (e.g. the description) can have an inline norm rule tag of its own.
  Every row of the table must start on a new line, and the row may have no row span, nor be covered by one.
  If the cell already starts with an anchor, put the norm rule tag after it (`[[old-id]][[norm:name]]`): Asciidoctor
  registers only the anchor that a cell starts with, so the other order breaks every cross-reference to the old ID.
  `pr_check.py local` reports a row that breaks any of this as an error.
  Row norm rule tags need `tags.rb` from docs-resources of December 2026 or later. An older one records no text for them,
  so check which commit the spec pins before using one.
- An inline norm rule tag right after a letter, digit, `_`, `;`, `:` or `}` is not recognised, and one whose text wraps right
  after a bracketed construct (`csr::[x]`, `ext:m[]`) can vanish silently. `pr_check.py` warns about both, and
  `build_check.py` confirms what `tags.rb` actually sees.
- A list that follows a tagged lead-in ("…the following rules apply:") gets its own paragraph norm rule tag, named
  `<lead-in tag>_list`; an existing lead-in norm rule tag is not renamed.
- A table that is a norm rule gets a paragraph norm rule tag above its title. Where the table already has an ID, the norm rule tag would replace
  it; since IDs are never changed, raise it as a note unless the reviewers ask for the replacement.

## Starting from a norm rules file

For a source file with no norm rule tags, there is no comparison and there are no CUIs.
The norm rules file takes their place:

1. **Check that it is ready**: its exclusion review is done, `check_rules.py` (`norm-rules`) passes, and it was made from
   the commit that the user's clone is at.
2. **Agree with the user**, before writing any edit: the naming rules for the norm rule tags, which norm rules get one,
   and how to split them into categories (e.g. one PR per source file, or per group of sections).
   If the specification has no tagging guide, write the agreed naming rules down for its authors.
3. **Plan one norm rule tag for each kept norm rule**, and none for an excluded one:
   - a norm rule that is a whole paragraph, list or table gets a paragraph norm rule tag; one inside a paragraph, an
     inline norm rule tag; one that is a table row, a row norm rule tag;
   - a lead-in and its list that are one norm rule, with parts, get one norm rule tag over both;
   - where several norm rules share the same words, one norm rule tag may have to cover them: ask the user;
   - where no norm rule tag can go (e.g. in a NOTE), or the text would have to change first, leave the norm rule
     untagged and write a note for the authors.
   Show the user the list of norm rules with their planned norm rule tag names before going on.
4. **Follow *Workflow for one category***, with the planned norm rule tags in place of CUI items.
5. **Check the result with `tag-compare`**, against the changed clone: every kept norm rule should have a norm rule tag
   that covers the right text. Fix what differs in the edit file, or in the norm rules file where that is wrong.

## Workflow for one category

1. **Plan the category.** List its accepted CUI items and their fix types, or its norm rules. Choose the norm rule tag names.
   Check overlaps with every open PR and every other planned category:
   `scripts/pr_check.py overlap <clone> [<other clones>...]`.
   Ask the user for a branch name that describes the content (e.g. `hyp-lead-in-lists`), not the category number.
2. **Write the edit file** `prs/<chapter>/<nn>-<category>.edits.yaml` (format in `scripts/apply_edits.py`).
   Either write the ops by hand, or edit a copy of the file and derive them:
   `apply_edits.py from-files <base copy> <edited copy> --path src/<path>.adoc -o <edits.yaml>`.
3. **Apply it** in the user's clone: `scripts/apply_edits.py apply <edits.yaml> <clone>`.
   It writes nothing unless every op applies.
4. **Check it locally**: `scripts/pr_check.py local <clone>`. It must say OK. It lists every norm rule tag added, removed,
   changed and fixed, with the text each one now takes in or leaves out; read that list against the CUI items or norm rules.
5. **Build it** as the profile says. `scripts/build_check.py <clone>` does this for the RISC-V ISA manual only
   (about 7 minutes; run it in the background). For another specification, ask the user how it is built, and say plainly
   if a change was not built.
   The `tags.rb` diff against the base must be the change you meant, the build must be clean,
   and no new norm rule tag may be missing from `tags.rb`.
6. **Write the PR description** `prs/<chapter>/<nn>-<category>.md` from `templates/pr-description.md`,
   without the template's licence header.
7. **Hand over** to the user, who commits with a sign-off, pushes and opens the PR.
   Then record the commit in the edit file (`apply_edits.py from-diff <clone> --rev HEAD -o <edits.yaml> --pr <n>`,
   or add `commit:` and `pr:` by hand) and run `scripts/pr_check.py posted <pr> --draft <md> --clone <clone>`.
   It compares the PR's diff with the clone, the posted description with the draft, and lists every check run.
8. **Update the tracker** `issues/<chapter>-tracker.md` (`templates/tracker.md`): PR number, state, decisions.
9. **After any merge into main or any rebase**, run `pr_check.py local` again on every open branch that depends on
   it: a merge can leave a cross-reference to an ID the branch replaced.

When the user asks to review open PRs, run `pr_check.py posted` on each, and report the check runs that failed or
are still running, any difference between the PR and its clone, and any problem in the description.

## Scripts

All read-only except `apply_edits.py apply`, which writes the clone's working tree, and `build_check.py`, which
writes only under `<project>/tmp/build/`.

| Script                        | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/pr_check.py local`   | The norm rule tags a change adds, removes or alters, compared with the spec it started from (the merge-base with the newest `main`); errors for removed IDs, changed wording, unresolved cross-references, duplicate IDs (in the same file or another), mid-line anchors, norm rule tags in or on an admonition; warnings for blank-line changes, naming and the inline gotchas. `--allow-text` for a typo PR, `--allow-remove` where reviewers asked for IDs to be replaced. |
| `scripts/pr_check.py overlap` | Lines changed both by a clone and by an open PR by the same author or another clone (`--no-prs` to skip GitHub).                                                                                                                                                                                                                                                                                                                                                              |
| `scripts/pr_check.py posted`  | A posted PR against its draft and clone, and its check runs (`--repo` for another repository).                                                                                                                                                                                                                                                                                                                                                                                |
| `scripts/build_check.py`      | RISC-V ISA manual only: the upstream Docker build in a scratch clone; the `tags.rb` diff against the base; where `scripts/shared/normtags.py` disagrees with `tags.rb`. `--targets build-tags` for a one-minute run that builds only the norm rule tags.                                                                                                                                                                                                                                                       |
| `scripts/apply_edits.py`      | `apply`, `check`, `from-diff`, `from-files` for edit files.                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `scripts/gh_api.py`           | Cached, unauthenticated GitHub API calls (60 an hour), under `<project>/tmp/gh/`.                                                                                                                                                                                                                                                                                                                                                                                             |
| `scripts/oneline.py`          | Join wrapped lines of a Markdown file for pasting into GitHub.                                                                                                                                                                                                                                                                                                                                                                                                                |

The norm rule tag model they share is `scripts/shared/normtags.py`, a re-implementation of docs-resources'
`normative-rules/tags.rb` (`converters/tags.rb` before December 2026) from the AsciiDoc source. Where the two might differ, `build_check.py` is the authority.
The regression tests are in norm-kit's `tests/` (`python3 -m unittest discover tests`).
`pr_check.py` and `apply_edits.py` take the RISC-V ISA manual as the default repository; give `--repo OWNER/NAME` for another.

## Examples

`examples/hypervisor/` holds the edit file of every PR for the hypervisor chapter of the RISC-V ISA manual, with a README saying what each one shows:
adding paragraph and inline norm rule tags, moving a boundary, narrowing and splitting, a table ID replaced at the reviewers'
request, a typo PR, and a fix for mid-line anchors. The PR descriptions are on GitHub,
in the PRs that README names.
