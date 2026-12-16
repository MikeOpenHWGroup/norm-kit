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
"""Join wrapped lines so each paragraph, list item and table row is on one line (text pasted into GitHub)."""
import re
import sys
from pathlib import Path

# A line that starts one of these begins a new block instead of continuing the previous line.
BLOCK_START = re.compile(r"^\s*(- |\* |\d+\. |\||<|#|---|```|Title:|Labels:)")


def join(lines):
    out = []
    in_fence = False
    for line in lines:
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        prev = out[-1] if out else ""
        # List items may continue onto the next line; tables, HTML, headings and header lines may not.
        continues = (not in_fence and line.strip() and prev.strip()
                     and not BLOCK_START.match(line)
                     and not prev.lstrip().startswith(("|", "<", "#", "---", "```", "Title:", "Labels:")))
        if continues:
            out[-1] = prev.rstrip() + " " + line.strip()
        else:
            out.append(line.rstrip())
    return out


def main():
    for name in sys.argv[1:]:
        path = Path(name)
        before = path.read_text().splitlines()
        after = join(before)
        path.write_text("\n".join(after) + "\n")
        print(f"{path}: {len(before)} -> {len(after)} lines")


if __name__ == "__main__":
    main()
