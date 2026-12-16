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

# Worked examples: the hypervisor chapter

Every norm rule tag Pull-Request made for `src/priv/hypervisor.adoc` (Step 3), recorded as an edit file
that `../../scripts/apply_edits.py` applies.
The committed ones were made with `apply_edits.py from-diff` and reproduce their commit byte for byte;
`apply_edits.py check <file> <clone>` confirms it against the clone named in the file's `branch`.
The two without a PR number were made with `from-files`.

| Edit file | PR | What it shows |
|---|---|---|
| `01-missing-csr-fields.edits.yaml` | #3479 | inline norm rule tags added to untagged CSR-field sentences |
| `02-tables.edits.yaml` | #3482 | a table ID replaced by a norm rule tag, and its cross-references retargeted (`replace` ops) |
| `03-htval.edits.yaml` | #3495 | paragraph norm rule tags added (`tag … before`) |
| `04-hgatp-vsatp-active.edits.yaml` | #3497 | new norm rule tags, and an existing norm rule tag's start moved back (`untag` then `tag`) |
| `05-mtinst-htinst.edits.yaml` | #3498 | a mix of paragraph and inline norm rule tags, a `_lead_in`/`_list` pair, and a blank line added before a `[NOTE]` |
| `06-untagged-sections.edits.yaml` | — | norm rule tags for two sections that had none |
| `07-hlvx-mstatush-hfence.edits.yaml` | #3506 | single untagged sentences inside tagged sections |
| `08-lead-in-lists.edits.yaml` | #3509 | a paragraph norm rule tag on a list that follows a tagged lead-in |
| `11-not-rules.edits.yaml` | — | norm rule tags narrowed to leave out what is not a norm rule, and two split (`untag`, then two `tag`s) |
| `typos.edits.yaml` | #3510 | a wording fix (`replace`), the one kind of PR where the prose changes |
| `cbo-inval-list-tags.edits.yaml` | #3514 | mid-line `[[norm:…]]` anchors, which tag nothing, made inline norm rule tags in two files |

Categories 9 and 10 have no edit file of their own:
category 9's one fix is the boundary move in `04-…`, and category 10 became a note in the category 11 PR text.
Each PR's description is on GitHub. `description:` names the draft it was posted from, which is not in this repository.

## Using an edit file

```
apply_edits.py apply 11-not-rules.edits.yaml <clone>
pr_check.py local <clone>          # tags added/removed/changed, IDs, wording, cross-references
build_check.py <clone>             # the real build, and the tags.rb diff
```

`apply` writes nothing unless every op applies.
An op stops the run when its anchor text no longer occurs exactly once,
which is how a change to `main` since the edit file was written shows up.
