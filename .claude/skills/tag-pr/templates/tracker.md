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

# <Chapter> Step 3 tracker

Tracks each category of <chapter> candidate upstream issues (CUIs) from review to Pull-Request.

- CUI details: `comparisons/<path>-candidate-upstream-issues.md`.
- PR drafts: `prs/<chapter>/<nn>-<category>.md`; edit files: `prs/<chapter>/<nn>-<category>.edits.yaml`.
- Each category is made on its own branch, created by the user from `main`,
  in a clone at `GitHubRepos/<your-github-user>/<repo>/<branch>`.

Last updated: <YYYY-MM-DD>.

## Categories

| # | Category | CUI | Fix type | Reviewed | PR | Depends on | State |
|---|---|---|---|---|---|---|---|
| 1 | <category> | <chapter>-<n> | add | no | – | – | <state, with the date of each change> |

## Notes by category

### 1. <category>
- Branch and clone `<branch>`, from `main` at `<commit>`.
- Edit file, PR text, and the user's decisions, each with its date.
- Overlaps with other PRs (`pr_check.py overlap`) and what was done about them.

## Open items
None.
