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

Title: <file>.adoc: norm rule tag IDs to remove or rename

---

<n> norm rule tags in src/<path>.adoc cover only statements that are not testable hardware norm rules. I propose removing them:

| Norm rule tag | Text | Why it is not a norm rule |
|---|---|---|
| `<tag>` | "<quoted text>" | <UNSPECIFIED / reserved / an obligation on software / what a future standard may do / not observable by a program; and which norm rule tag, if any, states the norm rule next to it> |

Norm rule tags to rename:

| Norm rule tag | Proposed name | Why |
|---|---|---|
| `<tag>` | `<name>`, or "your call" | <the tagging guide's naming rule it breaks, or the suffix that no longer fits its text> |

<Say whether any of them is the target of a cross-reference.> They are raised here rather than changed in a PR because removing or renaming a norm rule tag changes an ID that may be referred to from outside this repository.

<Leave out a table that has no rows.>
