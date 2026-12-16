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

# Contributing to norm-kit

Bug reports, corrections and new profiles are welcome, as GitHub Issues and Pull-Requests.
By contributing, you agree that your contribution is licensed like the rest of norm-kit:
under [EPL-2.0](LICENSE), with any AI-generated portions made available under CC0-1.0.

## Reporting a problem

Say which skill and version (`Version:` in its `SKILL.md`) you used,
which specification and commit, and what you expected.
For a norm rule that was missed or wrongly classified, quote the sentence and say where it is.

## Changing something

| To change                              | Do this                                                                                          |
| -------------------------------------- | ------------------------------------------------------------------------------------------------ |
| A skill                                | Edit its `SKILL.md`, and increase its `Version:`. Say in the Pull-Request why it is needed.      |
| A profile                              | Edit it, and increase its version in both places: the front matter and the text.                 |
| A shared module                        | Edit the original in `tools/`, never the copy in `scripts/shared/`; then run `sync_skills.py`.   |
| A term, or a YAML key or value         | Edit `docs/terminology.md`, then run `sync_skills.py`.                                           |

A change to a skill should come from a case that the present text gets wrong. Describe the case.
Keep what is specific to one specification in its profile.

Every new file starts with the header of [README.md](README.md), in the file's own comment style,
with the current year.

If you quote a specification that [NOTICE](NOTICE) does not list, add it, with its licence.

## Before you open a Pull-Request

```bash
python3 tools/sync_skills.py
python3 -m unittest discover tests
python3 tools/termcheck.py
```

The last one checks that the text uses the full terms: "norm rule", "norm rule tag" and "norm rules file".
GitHub Actions runs the tests and both checks on every Pull-Request, with Python 3.12 and 3.14.
The tests need no clones: those that read a real specification are skipped, with the reason, if its clone is not there.
