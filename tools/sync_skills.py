#!/usr/bin/env python3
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
"""Copy the shared modules and the glossary into the skills that use them, so that each skill folder works on its own.

  sync_skills.py            write the copies
  sync_skills.py --check    write nothing; exit 1 if a copy is missing, differs, or is not listed here

The files in tools/ and docs/terminology.md are the originals: edit those, then run this script.
The copies are <skill>/scripts/shared/<module> and <skill>/terminology.md.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILLS = REPO / ".claude" / "skills"
MODULES = {
    "norm-rules": ("projectroot.py", "buildrecord.py", "docblocks.py", "adocblocks.py", "adocblocks.rb", "rst2adoc.py",
                   "normtags.py", "reanchor.py", "traceview.py"),
    "tag-compare": ("projectroot.py", "buildrecord.py", "normtags.py"),
    "tag-pr": ("projectroot.py", "buildrecord.py", "normtags.py"),
    "dv-plan": ("projectroot.py",),
}


def copies():
    """(original, copy) for every copy there should be."""
    for skill, modules in MODULES.items():
        for m in modules:
            yield REPO / "tools" / m, SKILLS / skill / "scripts" / "shared" / m
        yield REPO / "docs" / "terminology.md", SKILLS / skill / "terminology.md"


def problems():
    out, wanted = [], set()
    for original, copy in copies():
        wanted.add(copy)
        if not copy.is_file():
            out.append(f"{copy.relative_to(REPO)}: missing")
        elif copy.read_bytes() != original.read_bytes():
            out.append(f"{copy.relative_to(REPO)}: differs from {original.relative_to(REPO)}")
    for lib in SKILLS.glob("*/scripts/shared"):
        for p in lib.iterdir():
            if p.is_file() and p not in wanted:
                out.append(f"{p.relative_to(REPO)}: not listed in sync_skills.py")
    return sorted(out)


def main():
    if sys.argv[1:] == ["--check"]:
        bad = problems()
        for b in bad:
            print(f"ERROR: {b}")
        print("OK" if not bad else f"{len(bad)} problems: edit the originals, then run tools/sync_skills.py")
        return 1 if bad else 0
    if len(sys.argv) > 1:
        print(__doc__, file=sys.stderr)
        return 2
    for original, copy in copies():
        copy.parent.mkdir(parents=True, exist_ok=True)
        copy.write_bytes(original.read_bytes())
        copy.chmod(original.stat().st_mode & 0o777)
    print(f"{sum(1 for _ in copies())} copies written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
