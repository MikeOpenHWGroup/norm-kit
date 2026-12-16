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
"""Where the project is: the directory that holds norm_rules/, comparisons/, dvplans/, GitHubRepos/ and tmp/.

A script of a skill may be anywhere (in this repository, or in a skill folder copied into ~/.claude/skills), so the
project is never looked for from the script's own path. It is the first of:
  1. --project DIR (or --project=DIR) on the command line, which is taken out of sys.argv;
  2. the environment variable NORMKIT_ROOT;
  3. the nearest directory, from the current one up, that holds norm_rules/ or is a clone of norm-kit (it holds
     tools/projectroot.py), so a script run inside GitHubRepos/... still finds the project around it;
  4. the current directory.
ROOT is found once, when the module is first imported, and passed on to child processes as NORMKIT_ROOT.
"""
import os
import sys
from pathlib import Path


def take_option(argv):
    """The value of --project, removed from argv; None if it is not given."""
    for i, a in enumerate(argv[1:], 1):
        if a == "--project":
            if i + 1 >= len(argv):
                sys.exit("--project needs a directory")
            value = argv[i + 1]
            del argv[i:i + 2]
            return value
        if a.startswith("--project="):
            del argv[i]
            return a.split("=", 1)[1]
    return None


def find(argv, env, cwd):
    given = take_option(argv) or env.get("NORMKIT_ROOT")
    if given:
        root = Path(given).expanduser().resolve()
        if not root.is_dir():
            sys.exit(f"the project directory does not exist: {given}")
        return root
    cwd = Path(cwd).resolve()
    return next((p for p in (cwd, *cwd.parents) if (p / "norm_rules").is_dir() or
                 (p / "tools" / "projectroot.py").is_file()), cwd)


ROOT = find(sys.argv, os.environ, Path.cwd())
os.environ["NORMKIT_ROOT"] = str(ROOT)
