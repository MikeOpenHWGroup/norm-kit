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
"""AsciiDoc adapter: one source file of a book as an ordered list of blocks, in the form tools/docblocks.py gives.

read(spec_root, source, master) loads <spec_root>/<master> whole with Asciidoctor (in the upstream Docker image,
through tools/adocblocks.rb), so cross-references resolve as in the published manual, and returns the blocks that
come from <source>:  {"source": source, "blocks": [...], "dropped": [], "messages": [...]}.

Each block has the keys of a docblocks block (kind, section, anchor, informative, container, line, source, text,
cells); "text" is rendered from Asciidoctor's HTML the way docblocks renders RST: monospace as `code`, other inline
markup removed, a cross-reference as the text Asciidoctor gives it (e.g. "Table 3"), a footnote reference as
"[n]". A table row's cells include a cell spanning several rows in each of them, as docblocks does.

Command line:  adocblocks.py <spec_root> <source> [--master <path>] [--yaml]
"""
import html
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

IMAGE = "ghcr.io/riscv/riscv-docs-base-container-image:latest"
RUBY = Path(__file__).resolve().parent / "adocblocks.rb"
_cache = {}


def run(spec_root, master):
    spec_root = Path(spec_root).resolve()
    key = (str(spec_root), master, max(p.stat().st_mtime for p in spec_root.rglob("*.adoc")))
    if key in _cache:
        return _cache[key]
    cmd = ["docker", "run", "--rm", "-u", f"{os.getuid()}:{os.getgid()}", "-v", f"{spec_root}:/spec:ro",
           "-v", f"{RUBY.parent}:/tools:ro", "-w", f"/spec/{Path(master).parent}", IMAGE,
           "ruby", "/tools/adocblocks.rb", f"/spec/{master}"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr)
    blocks = json.loads(p.stdout)
    _cache[key] = (blocks, [l for l in p.stderr.splitlines() if l.strip()])
    return _cache[key]


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag == "code":
            self.out.append("`")
        elif tag == "br":
            self.out.append(" ")
        elif tag == "sup" and ("class", "footnote") in attrs:
            self.skip = 1                                  # a footnote reference "[n]" renders as "n", as docblocks

    def handle_endtag(self, tag):
        if tag == "code":
            self.out.append("`")
        elif tag == "sup":
            self.skip = 0

    def handle_data(self, data):
        if self.skip:
            data = data.replace("[", "").replace("]", "")
        self.out.append(data)


def text_of(fragment):
    if fragment is None:
        return ""
    p = _Text()
    p.feed(fragment)
    p.close()
    return " ".join("".join(p.out).replace("\u200d", "").split())       # a zero-width joiner cannot be seen


def read(spec_root, source, master="docs/source/index.adoc"):
    raw, messages = run(spec_root, master)
    want = f"/spec/{source}"
    blocks = []
    pending = {}                                # table id -> {column: (cell, rows left)}
    table_key = None
    prev = None
    for b in raw:
        # Asciidoctor credits the last block of an included file with no trailing blank line to the including file;
        # such a block is still in the section the previous block was in, so it belongs to the previous block's file.
        if prev is not None and b["file"] == f"/spec/{master}" and prev["file"] != b["file"] \
                and b["anchor"] == prev["anchor"]:
            b["file"] = prev["file"]
        prev = b
        if b["file"] != want:
            continue
        block = {"kind": b["kind"], "section": text_of(b["section"]), "anchor": b["anchor"] or "",
                 "informative": b["container"] is not None}
        if b["container"]:
            block["container"] = b["container"]
        block["line"] = b["line"]
        if b["kind"] in ("table_header", "table_row"):
            key = (b["anchor"], b["line"])
            if key != table_key:
                table_key, pending = key, {}
            cells = expand(b["cells"], pending)
            block["source"] = " | ".join(c["source"] for c in cells)
            block["text"] = " | ".join(text_of(c["html"]) for c in cells)
            block["cells"] = [c["source"] for c in cells]
        elif b["kind"] == "code":
            block["source"] = block["text"] = b["source"]
        else:
            block["source"] = b["source"] or ""
            block["text"] = text_of(b["html"])
        blocks.append(block)
    return {"source": source, "blocks": blocks, "dropped": [], "messages": messages}


def expand(cells, pending):
    """The row's cells with each cell still spanning down from an earlier row put back in its column."""
    out, col = [], 0
    queue = list(cells)
    while queue or any(c >= col for c in pending):
        if col in pending:
            cell, left = pending[col]
            out.append(cell)
            if left == 1:
                del pending[col]
            else:
                pending[col] = (cell, left - 1)
            col += cell["colspan"]
            continue
        if not queue:
            col += 1
            continue
        cell = queue.pop(0)
        out.append(cell)
        if cell["rowspan"] > 1:
            pending[col] = (cell, cell["rowspan"] - 1)
        col += cell["colspan"]
    return out


def main():
    argv, master, args = sys.argv[1:], "docs/source/index.adoc", []
    while argv:
        a = argv.pop(0)
        if a == "--master":
            master = argv.pop(0)
        elif not a.startswith("--"):
            args.append(a)
    if len(args) != 2:
        sys.exit(__doc__.split("Command line:")[1].strip())
    doc = read(args[0], args[1], master)
    if "--yaml" in sys.argv:
        import yaml
        print(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
        return
    for b in doc["blocks"]:
        mark = f" [{b['container']}]" if b["informative"] else ""
        print(f"{b['kind']:<14} {b['anchor']}{mark}: {b['text']}")
    for m in doc["messages"]:
        print(f"message        {m}")


if __name__ == "__main__":
    main()
