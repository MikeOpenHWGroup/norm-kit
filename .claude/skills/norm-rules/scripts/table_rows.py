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
"""Print YAML norm rule skeletons for every data row of one AsciiDoc table.

Usage: table_rows.py <source.adoc> <table-anchor> --heading-id <id> --heading <text>
                     [--source-path <path in spec repo>] [--render <template>]
                     [--skip-rows <n>] [--key-col <n>]

Each skeleton carries the exact source quote (`text`), the rendered row (`text_rendered`),
`location`, `keyword: "table row"` and `derivation: table`; `norm_rule_id`, `strength` and `subject` are left
as TODO for the extractor to classify. The keys are those of terminology.md.

`location` names the source file by its path in the spec tree: --source-path if given, else its path below the
nearest directory above it that holds `.git` (a clone) or `build-record.yaml` (a generated tree such as
adoc-out/cv32e40p), e.g. docs/source/exceptions_interrupts.adoc; else the path as given.

  --render     Template for text_rendered. {1}..{n} are the row's rendered cells in order
               (spanned cells count once); {group} is the most recent full-width group row.
               Default: the cells joined with " | ".
  --skip-rows  Number of leading rows to skip as headers (default 1 if the table has
               options="header", else 0).
  --key-col    Cell whose name stem (digits removed) groups rows into a ⋮ run (default: the whole
               row with digits removed).

Rows separated by a {vertical-ellipsis} row become one range skeleton: the run is the rows next to
the ellipsis whose key matches the row next to it, and its quote spans first row to last row.
Cells that differ between the first and last row of a run are rendered as "first–last" where they
differ only in one token; otherwise both values are given, separated by " / ", for the extractor to edit.
Rows that a full-width cell spans (group rows) are not norm rules.

A cell may continue over several source lines. When two or more cells of a row hold the same number
of values separated by " +" hard line breaks (a stacked row), each value line becomes its own
skeleton, and a cell with one value applies to every line. The quote of each stacked skeleton is
the whole table row. A row in which only one cell has line breaks is a single row (the breaks are
just layout); a row whose multi-value cells disagree in count is reported on stderr and emitted as
a single skeleton.
"""
import argparse
import json
import re
import sys
from pathlib import Path

# A cell starts at "|", optionally preceded by a cell spec (span, duplication, alignment, style); the spec itself
# must start the line or follow whitespace, but a bare "|" separates cells anywhere (e.g. "|00|Disabled").
CELL_RX = re.compile(r"(?:(?:^|(?<=\s))(?:(\d+)(?:\.(\d+))?\+)?(?:(\d+)\*)?[<^>]?(?:\.[<^>])?[adehlmsv]?)?\|")
ATTRS = {"{endash}": "–", "{emdash}": "—", "{ne}": "≠", "{le}": "≤", "{ge}": "≥", "{pm}": "±", "{nbsp}": " ", "{vertical-ellipsis}": "⋮"}


def render(s):
    """Render RISC-V manual macros and attributes as src/lib/macros.rb and the skill describe."""
    s = re.sub(r"(?:csr|csrlink)::\[(\w+)\]", lambda m: f"`{m.group(1).upper()}`", s)
    s = re.sub(r"(?:csr|csrlink):(\w+)\[(\w+)\]", lambda m: f"`{m.group(1)}.{m.group(2).upper()}`", s)
    s = re.sub(r"(?:csr|csrlink):(\w+)\[\]", r"`\1`", s)
    s = re.sub(r"(?:insn|insnlink):([\w.]+)\[([^\]]*)\]",
               lambda m: m.group(1).upper() + (" " + ", ".join(a.strip() for a in m.group(2).split(",")) if m.group(2) else ""), s)
    s = re.sub(r"(?:ext|extlink):(\w+)\[\]", lambda m: f"`{m.group(1)[0].upper()}{m.group(1)[1:]}`", s)
    s = re.sub(r"qty:([\w.]+)\[(\w+)\]", r"\1 \2", s)
    for k, v in ATTRS.items():
        s = s.replace(k, v)
    s = re.sub(r"``([^`]+)``", r"`\1`", s)
    s = re.sub(r"(?<![\w`])_([^_]+)_(?![\w`])", r"\1", s)
    s = re.sub(r"(?<![\w`])\*([^*]+)\*(?![\w`])", r"\1", s)
    return s.strip()


def parse_cells(line):
    """Return [(colspan, rowspan, raw_text)] for one source line of table cells."""
    starts = list(CELL_RX.finditer(line))
    cells = []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(line)
        colspan = int(m.group(1)) if m.group(1) else 1
        rowspan = int(m.group(2)) if m.group(2) else 1
        dup = int(m.group(3)) if m.group(3) else 1
        for _ in range(dup):
            cells.append((colspan, rowspan, line[m.end():end].strip()))
    return cells


def values(text):
    """Split a cell's text into its " +" hard-line-break values; drop empty trailing values."""
    vals = [" ".join(v.split()) for v in re.split(r"\s\+(?:\n|$)", text)]
    while len(vals) > 1 and not vals[-1]:
        vals.pop()
    return vals


def flat(text):
    """A cell's text on one line: hard line breaks and line ends become single spaces."""
    return " ".join(v for v in values(text) if v) if "\n" in text or text.endswith(" +") else text


def read_table(lines, anchor):
    """Return (ncols, header_rows, rows); each row is {'lines': [...], 'cells': [...]}."""
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() in (f"[[{anchor}]]", f"[#{anchor}]"))
    except StopIteration:
        sys.exit(f"table anchor {anchor} not found")
    open_i = next(i for i in range(start, len(lines)) if lines[i].startswith("|==="))
    close_i = next(i for i in range(open_i + 1, len(lines)) if lines[i].startswith("|==="))
    attrs = " ".join(lines[start:open_i])
    cols = re.search(r'cols="([^"]*)"', attrs)
    header = 1 if re.search(r'options="[^"]*header', attrs) else 0
    ncols = None
    if cols:
        ncols = sum(int(c.split("*")[0]) if "*" in c else 1 for c in cols.group(1).split(","))
    rows = []
    cur = {"lines": [], "cells": [], "used": 0}
    carry = []  # columns occupied by rowspans in the coming rows
    for line in lines[open_i + 1:close_i]:
        if not line.strip():
            continue
        stripped = line.strip()
        if not line.lstrip().startswith(("|", "m|")) and not CELL_RX.match(stripped):
            # Continuation of the last cell started, which may belong to the row just completed.
            # Any cells that start later on the line are parsed as new cells.
            more = next((m for m in CELL_RX.finditer(stripped) if m.start() > 0), None)
            prefix = stripped[:more.start()].strip() if more else stripped
            row = cur if cur["lines"] else (rows[-1] if rows else None)
            if row is None or not row["cells"]:
                print(f"skipped continuation line: {line!r}", file=sys.stderr)
                continue
            row["lines"].append(line)
            colspan, text = row["cells"][-1]
            row["cells"][-1] = (colspan, f"{text}\n{prefix}")
            if not more:
                continue
            if row is not cur:
                # The line ends one row and starts the next; both quotes include it.
                if carry:
                    cur["used"] = carry.pop(0)
                cur["lines"].append(line)
            stripped = stripped[more.start():]
        else:
            if not cur["lines"] and carry:
                cur["used"] = carry.pop(0)
            cur["lines"].append(line)
        cells = parse_cells(stripped)
        if ncols is None:
            ncols = sum(c[0] for c in cells)
        for colspan, rowspan, text in cells:
            cur["cells"].append((colspan, text))
            cur["used"] += colspan
            for k in range(rowspan - 1):
                while len(carry) <= k:
                    carry.append(0)
                carry[k] += colspan
        if cur["used"] >= ncols:
            rows.append(cur)
            cur = {"lines": [], "cells": [], "used": 0}
    if cur["lines"]:
        print(f"incomplete final row: {cur['lines']!r}", file=sys.stderr)
    return ncols, header, rows


def key_of(row, key_col):
    texts = [t for _, t in row["cells"]]
    text = texts[key_col - 1] if key_col else " | ".join(texts)
    return re.sub(r"0x[0-9A-Fa-f]+|\d+", "#", text)


def merge(first, last):
    if first == last:
        return first
    tf = re.findall(r"`[^`]*`|\w+|\s+|[^\w\s]", first)
    tl = re.findall(r"`[^`]*`|\w+|\s+|[^\w\s]", last)
    if len(tf) == len(tl):
        diff = [i for i in range(len(tf)) if tf[i] != tl[i]]
        if len(diff) == 1:
            i = diff[0]
            return "".join(tf[:i]) + f"{tf[i]}–{tl[i]}" + "".join(tf[i + 1:])
    return f"{first} / {last}"


def spec_path(source):
    """The source file's path in its spec tree: below the nearest directory with .git or build-record.yaml."""
    path = Path(source).resolve()
    for d in path.parents:
        if (d / ".git").exists() or (d / "build-record.yaml").is_file():
            return str(path.relative_to(d))
    return source


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("anchor")
    ap.add_argument("--heading-id", required=True)
    ap.add_argument("--heading", required=True)
    ap.add_argument("--source-path")
    ap.add_argument("--render")
    ap.add_argument("--skip-rows", type=int)
    ap.add_argument("--key-col", type=int)
    args = ap.parse_args()

    lines = Path(args.source).read_text().split("\n")
    ncols, header, rows = read_table(lines, args.anchor)
    skip = header if args.skip_rows is None else args.skip_rows
    location = f"{args.source_path or spec_path(args.source)} § {args.heading_id} ({args.heading}), table {args.anchor}"

    items = []  # ("row", row, group) / ("ell", row)
    group = None
    for row in rows[skip:]:
        if len(row["cells"]) == 1 and row["cells"][0][0] >= ncols:
            group = render(row["cells"][0][1])
            continue
        texts = [t for _, t in row["cells"] if t]
        if texts and all(t == "{vertical-ellipsis}" for t in texts):
            items.append(("ell", row, group))
        else:
            items.append(("row", row, group))

    units = []  # lists of items forming one skeleton
    i = 0
    while i < len(items):
        if items[i][0] == "ell" and units and i + 1 < len(items) and items[i + 1][0] == "row":
            before_key = key_of(units[-1][-1][1], args.key_col)
            run = []
            while units and len(units[-1]) == 1 and key_of(units[-1][0][1], args.key_col) == before_key:
                run = units.pop() + run
            run.append(items[i])
            after_key = key_of(items[i + 1][1], args.key_col)
            j = i + 1
            while j < len(items) and items[j][0] == "row" and key_of(items[j][1], args.key_col) == after_key:
                run.append(items[j])
                j += 1
            units.append(run)
            i = j
        elif items[i][0] == "ell":
            print(f"ellipsis row without rows on both sides: {items[i][1]['lines']!r}", file=sys.stderr)
            i += 1
        else:
            units.append([items[i]])
            i += 1

    q = lambda s: json.dumps(s, ensure_ascii=False)
    # A leading "" makes {1} the first cell.
    fmt = lambda cells, group: args.render.format("", *cells, group=group or "") if args.render else " | ".join(cells)
    out = []

    def emit(text, rendered, note=None):
        out.append("- norm_rule_id: TODO")
        out.append(f"  text: {q(text)}")
        out.append(f"  text_rendered: {q(rendered)}")
        out.append(f"  location: {q(location)}")
        out.append("  strength: TODO")
        out.append('  keyword: "table row"')
        out.append("  derivation: table")
        out.append("  subject: TODO")
        if note:
            out.append(f"  note: {q(note)}")
        out.append("")

    for unit in units:
        rws = [it for it in unit if it[0] == "row"]
        text = " ".join(l.strip() for it in unit for l in it[1]["lines"])
        group = rws[0][2]
        if len(rws) == 1:
            vals = [values(t) for _, t in rws[0][1]["cells"]]
            multi = [len(v) for v in vals if len(v) > 1]
            if len(multi) >= 2 and len(set(multi)) == 1:
                n = multi[0]
                for k in range(n):
                    cells = [render(v[k] if len(v) == n else v[0]) for v in vals]
                    emit(text, fmt(cells, group), f"Stacked row: value line {k + 1} of {n} in one table row.")
                continue
            if len(set(multi)) > 1:
                print(f"stacked row with unequal value counts {[len(v) for v in vals]}: {rws[0][1]['lines'][0]!r}",
                      file=sys.stderr)
        first = [render(flat(t)) for _, t in rws[0][1]["cells"]]
        last = [render(flat(t)) for _, t in rws[-1][1]["cells"]]
        cells = [merge(a, b) for a, b in zip(first, last)] if len(rws) > 1 else first
        emit(text, fmt(cells, group), "Range norm rule: one norm rule for the rows elided by ⋮." if len(rws) > 1 else None)
    print("\n".join(out))


if __name__ == "__main__":
    main()
