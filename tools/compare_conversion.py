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
"""Check that an RST -> AsciiDoc conversion kept the manual's content: compare the two block by block.

    compare_conversion.py <rst_spec_root> <adoc_spec_root> [--source-dir docs/source] [--master index.adoc]
                          [--file <name>] [--accept <yaml>]

Each <name>.rst under <rst_spec_root>/<source-dir> is read with tools/docblocks.py and the matching <name>.adoc with
tools/adocblocks.py (the AsciiDoc book loaded whole). The blocks are aligned in order and compared on kind, section
anchor, informative mark and rendered text, after these known, explained differences are normalized away:
  - numbering:  docblocks gives :numref: as `Table "<caption>"`, Asciidoctor as "Table <n>" (both become "Table #");
  - footnotes:  the footnote's own text is a paragraph in docblocks only (Asciidoctor puts it at the end of the book);
  - section IDs that rst2adoc prefixed with the file name, because the docutils ID is used in more than one file
                (listed at the end);
  - whitespace.
--accept names a YAML list of further explained differences, each {op: "-" (block only in RST) or "+" (only in
AsciiDoc), file: <name>, kind, anchor, reason} and optionally text: the block's rendered text, which must then be
equal to it (after the normalization above), so that the entry explains only that block and not every other block of
that kind in that section; they are listed with their reason, not counted.
Every other difference is listed. Exit status 1 if there is one.
"""
import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adocblocks  # noqa: E402
import docblocks  # noqa: E402

NUM_RST = re.compile(r'\b(Table|Figure) "[^"]*"')
NUM_ADOC = re.compile(r"\b(Table|Figure) \d+\b")


def norm_rst(text):
    return " ".join(NUM_RST.sub(r"\1 #", text).split())


def norm_adoc(text):
    return " ".join(NUM_ADOC.sub(r"\1 #", text).split())


def key(b, text, anchor=None):
    return (b["kind"], anchor if anchor is not None else b["anchor"], b["informative"], text)


def compare_file(rst_root, adoc_root, source_dir, name, master, renamed):
    rst = docblocks.read(rst_root, f"{source_dir}/{name}.rst")
    adoc = adocblocks.read(adoc_root, f"{source_dir}/{name}.adoc", f"{source_dir}/{master}")
    footnote_paras = footnote_texts(rst_root, f"{source_dir}/{name}.rst")
    a = [key(b, norm_rst(b["text"])) for b in rst["blocks"] if b["text"] not in footnote_paras]
    rst_anchors = {b["anchor"] for b in rst["blocks"]}
    b = []
    for x in adoc["blocks"]:
        anchor = x["anchor"]
        if anchor not in rst_anchors and anchor.startswith(name + "-"):   # a duplicate auto ID, prefixed by rst2adoc
            renamed.add(f"{name}: {anchor[len(name) + 1:]} -> {anchor}")
            anchor = anchor[len(name) + 1:]
        b.append(key(x, norm_adoc(x["text"]), anchor))
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    diffs = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        diffs.append((op, a[i1:i2], b[j1:j2]))
    return len(a), len(b), diffs


def footnote_texts(root, source):
    from docutils import nodes
    tree, _ = docblocks.parse(Path(root) / source)
    return {docblocks.flat(docblocks.render_inline(p, {})) for f in tree.findall(nodes.footnote)
            for p in f.findall(nodes.paragraph)}


def accept(accepted, op, name, k, explained):
    """True if an --accept entry ({op, file, kind, anchor, reason[, text]}) explains this extra or missing block."""
    kind, anchor, text = k[0], k[1], k[3]
    for a in accepted:
        if a["op"] == op and a["file"] == name and a["kind"] == kind and a["anchor"] == anchor and \
                ("text" not in a or " ".join(str(a["text"]).split()) == text):
            explained.append(f"{op} {name} {kind} {anchor}: {a['reason']}")
            return True
    return False


def show(k):
    kind, anchor, informative, text = k
    return f"{kind:<13} {anchor}{' [informative]' if informative else ''}: {text}"


def main():
    argv, args = sys.argv[1:], []
    opts = {"--source-dir": "docs/source", "--master": "index.adoc", "--file": None, "--accept": None}
    while argv:
        a = argv.pop(0)
        if a in opts:
            opts[a] = argv.pop(0)
        else:
            args.append(a)
    if len(args) != 2:
        sys.exit(__doc__.split("\n\n")[1])
    rst_root, adoc_root = args
    names = [opts["--file"]] if opts["--file"] else \
        [p.stem for p in sorted(Path(rst_root, opts["--source-dir"]).glob("*.rst"))]
    accepted = []
    if opts["--accept"]:
        import yaml
        accepted = yaml.safe_load(Path(opts["--accept"]).read_text()) or []
    total, renamed, explained = 0, set(), []
    for name in names:
        n_rst, n_adoc, diffs = compare_file(rst_root, adoc_root, opts["--source-dir"], name, opts["--master"],
                                            renamed)
        kept = []
        for op, x, y in diffs:
            x = [k for k in x if not accept(accepted, "-", name, k, explained)]
            y = [k for k in y if not accept(accepted, "+", name, k, explained)]
            if x or y:
                kept.append((op, x, y))
        ndiff = sum(max(len(x), len(y)) for _, x, y in kept)
        total += ndiff
        print(f"{name}: {n_rst} RST blocks, {n_adoc} AsciiDoc blocks, {ndiff} differ")
        for op, x, y in kept:
            for k in x:
                print(f"  - {show(k)}")
            for k in y:
                print(f"  + {show(k)}")
            print()
    for r in sorted(renamed):
        print(f"section ID renamed (explained): {r}")
    for e in explained:
        print(f"accepted: {e}")
    print(f"total: {total} differing blocks")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
