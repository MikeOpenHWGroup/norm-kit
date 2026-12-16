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
"""Shared AsciiDoc norm rule tag model for the norm-kit tools.

Source(raw) parses one AsciiDoc file and gives:
  - tags: every [[norm:x]] paragraph norm rule tag, [#norm:x]#...# inline norm rule tag and [[norm:x]] row norm rule tag
    (in the first cell of a table row), with its form, line, and its text as a span of the flattened source with the
    norm rule tag markup removed;
  - row_problems: {name: (line, reason)} of the [[norm:x]] anchors in table cells that cannot cover their row;
  - sections: each heading's anchor (explicit or the Asciidoctor auto-generated ID);
  - warnings: norm rule tags that upstream's docs-resources/normative-rules/tags.rb would reject or that tag nothing.

The span logic re-implements what tags.rb extracts, from the AsciiDoc source:
  - inline norm rule tags [#norm:name]#text# and [#norm:name]+text+, which must not start with whitespace or span a
    blank line;
  - paragraph norm rule tags [[norm:name]] or [#norm:name] on their own line, tagging the next block (paragraph, list
    or table);
    of several anchor lines in a row only the last counts, as in Asciidoctor;
  - row norm rule tags: an anchor [[norm:name]] in the first cell of a table row covers the row (docs-resources from
    December 2026). Every row of the table must start on a new line, and the row may have no row span, nor be covered by
    one. The text here is the row; tags.rb puts the table's attribute lines and header row before it.
It does not render AsciiDoc, so norm rule tag text is the source text, not the rendered text.
build_check.py compares it with the real tags.rb output.

anchors() and xrefs() list the IDs defined and the cross-references made in a file, for pr_check.py.
"""
import re

ADMONITIONS = ("NOTE", "TIP", "WARNING", "IMPORTANT", "CAUTION")
INLINE_RX = re.compile(r"\[#(norm:[^\]\s]+)\]([#+])")
ANCHOR_LINE_RX = re.compile(r"^(?:\[\[([^\]]+)\]\]|\[#([^\]\s]+)\])\s*$")
ADMONITION_PARA_RX = re.compile(rf"^({'|'.join(ADMONITIONS)}): ")
ADMONITION_BLOCK_RX = re.compile(rf"^\[({'|'.join(ADMONITIONS)})\]\s*$")
HEADING_RX = re.compile(r"^(=+)[ \t]+(\S.*)$")   # Asciidoctor accepts several blanks after the =s
LIST_START_RX = re.compile(r"^\s*(\*+|\.+|-|\d+\.)\s|^.*\S::(\s|$)")
DELIMITERS = ("====", "----", "****", "....", "____", "--", "++++")
INLINE_NORM_RX = re.compile(r"\[#norm:[^\]]*\]([#+])(.*?)\1(?!\w)", re.DOTALL)
BLOCK_NORM_RX = re.compile(r"\[\[norm:[^\]]*\]\]|^\[#norm:[^\]]*\]\s*$", re.MULTILINE)
# A table cell starts at an unescaped "|", with an optional spec before it (span, duplication, alignment, style), which
# starts the line or follows white space.
CELL_RX = re.compile(r"(?:(?:^|(?<=\s))(?:(?:(?P<cs>\d+)(?:\.(?P<rs>\d+))?|\.(?P<rs2>\d+))\+)?(?:(?P<dup>\d+)\*)?"
                     r"[<^>]?(?:\.[<^>])?(?P<style>[adehlmsv])?)?(?<!\\)\|", re.MULTILINE)
COLS_RX = re.compile(r"\bcols=(?:\"([^\"]*)\"|([^,\]\s]+))")
ATTR_LINE_RX = re.compile(r"^\[.*\]\s*$")
TITLE_LINE_RX = re.compile(r"^\.[^.\s]")
ATTRS = {"endash": "–", "emdash": "—", "ge": "≥", "le": "≤", "ne": "≠"}


def flatten(text):
    return " ".join(text.split())


def strip_norm_tags(text):
    return BLOCK_NORM_RX.sub("", INLINE_NORM_RX.sub(r"\2", text))


# ---------------------------------------------------------------------------------------------------------------
# Source model: stripped text, norm rule tags and sections, all as spans in the flattened stripped text


class Source:
    def __init__(self, raw):
        self.raw = raw
        self.lines = raw.split("\n")
        self.line_start = []
        pos = 0
        for line in self.lines:
            self.line_start.append(pos)
            pos += len(line) + 1
        self.warnings = []
        self._mark_comments()
        self._mark_admonitions()
        self._find_row_tags()
        self._strip()
        self._flatten()
        self._find_sections()

    # -- line classification ----------------------------------------------------------------------------------

    def _mark_comments(self):
        self.comment = [False] * len(self.lines)
        in_block = False
        for i, line in enumerate(self.lines):
            if line.rstrip() == "////":
                self.comment[i] = True
                in_block = not in_block
            elif in_block or (line.startswith("//") and not line.startswith("///")):
                self.comment[i] = True

    def _block_end(self, i):
        """Index of the last line of the block starting at line i."""
        line = self.lines[i].rstrip()
        if line == "|===":
            j = i + 1
            while j < len(self.lines) and self.lines[j].rstrip() != "|===":
                j += 1
            return min(j, len(self.lines) - 1)
        if line in DELIMITERS:
            j = i + 1
            while j < len(self.lines) and self.lines[j].rstrip() != line:
                j += 1
            return min(j, len(self.lines) - 1)
        is_list = bool(LIST_START_RX.match(self.lines[i]))
        j = i
        while True:
            while j + 1 < len(self.lines) and self.lines[j + 1].strip() and not self._is_block_break(j + 1):
                j += 1
            if not is_list:
                return j
            k = j + 1
            while k < len(self.lines) and (not self.lines[k].strip() or self.comment[k]):
                k += 1
            if k < len(self.lines) and LIST_START_RX.match(self.lines[k]):
                j = k
                continue
            return j

    def _is_block_break(self, i):
        line = self.lines[i].rstrip()
        return line in DELIMITERS or line == "|===" or bool(HEADING_RX.match(line))

    def _mark_admonitions(self):
        self.admonition = [False] * len(self.lines)
        i = 0
        while i < len(self.lines):
            line = self.lines[i]
            if self.comment[i]:
                i += 1
                continue
            if ADMONITION_PARA_RX.match(line):
                end = self._block_end(i)
                for k in range(i, end + 1):
                    self.admonition[k] = True
                i = end + 1
                continue
            if ADMONITION_BLOCK_RX.match(line) and i + 1 < len(self.lines):
                end = self._block_end(i + 1)
                for k in range(i, end + 1):
                    self.admonition[k] = True
                i = end + 1
                continue
            i += 1

    def _line_of(self, pos):
        lo, hi = 0, len(self.line_start) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.line_start[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo

    # -- table rows ---------------------------------------------------------------------------------------------

    def _columns(self, table_line):
        """[style or None] for each column that the cols attribute above the table gives, or None without one."""
        i = table_line - 1
        while i >= 0 and (not self.lines[i].strip() or self.comment[i] or ATTR_LINE_RX.match(self.lines[i])
                          or TITLE_LINE_RX.match(self.lines[i])):
            m = COLS_RX.search(self.lines[i]) if ATTR_LINE_RX.match(self.lines[i]) and not self.comment[i] else None
            if m:
                out = []
                for spec in re.split(r"[,;]", m.group(1) if m.group(1) is not None else m.group(2)):
                    n = re.match(r"\s*(\d+)\*", spec)
                    style = re.search(r"([adehlmsv])\s*$", spec)
                    out += [style.group(1) if style else None] * (int(n.group(1)) if n else 1)
                return out
            i -= 1
        return None

    def table_rows(self):
        """[[row, ...], ...]: the rows of each |=== table, as dicts with start and end (raw offsets), cells [(start, end,
        style)], line, and spanned (a cell has a row span, or a row span from above covers the row)."""
        tables = []
        i, listing = 0, None
        while i < len(self.lines):
            line = self.lines[i].rstrip()
            if not self.comment[i] and line in ("----", "...."):
                listing = None if listing == line else (listing or line)
            if self.comment[i] or listing or line != "|===":
                i += 1
                continue
            end = self._block_end(i)
            columns = self._columns(i)
            # the table's text, with comment lines blanked so that offsets stay the same
            first = self.line_start[i] + len(self.lines[i]) + 1
            body = "\n".join(" " * len(self.lines[k]) if self.comment[k] else self.lines[k] for k in range(i + 1, end))
            found = list(CELL_RX.finditer(body))
            if not found:
                i = end + 1
                continue
            if columns is None:                                # the cells on the first line give the number of columns
                top = body.find("\n", found[0].start())
                columns = [None] * sum(int(m.group("cs") or m.group("dup") or 1) for m in found
                                       if top == -1 or m.start() < top)
            rows, carry, cur = [], [], None                    # carry: columns that row spans take in the next rows
            for k, m in enumerate(found):
                stop = found[k + 1].start() if k + 1 < len(found) else len(body)
                across, down = int(m.group("cs") or 1), int(m.group("rs") or m.group("rs2") or 1)
                for _ in range(int(m.group("dup") or 1)):
                    if cur is None:
                        taken = carry.pop(0) if carry else 0
                        cur = {"start": first + m.start(), "line": self._line_of(first + m.start()), "cells": [],
                               "spanned": taken > 0, "filled": taken}
                    style = m.group("style") or (columns[cur["filled"]] if cur["filled"] < len(columns) else None)
                    cur["cells"].append((first + m.end(), first + stop, style))
                    cur["filled"] += across
                    if down > 1:
                        cur["spanned"] = True
                        carry += [0] * (down - 1 - len(carry))
                        for d in range(down - 1):
                            carry[d] += across
                    if cur["filled"] >= len(columns):
                        rows.append(cur)
                        cur = None
                        while carry and carry[0] >= len(columns):   # a row that row spans fill has no cells of its own
                            carry.pop(0)
            for row, after in zip(rows, rows[1:] + [None]):
                row["end"] = after["start"] if after else first + len(body)
            if rows:
                tables.append(rows)
            i = end + 1
        return tables

    def _find_row_tags(self):
        """Sort the [[norm:x]] anchors in table cells into self.row_tags and self.row_problems."""
        self.row_tags, self.row_problems = [], {}
        if "[[norm:" not in self.raw:
            return
        for rows in self.table_rows():
            for m in CELL_ANCHOR_RX.finditer(self.raw, rows[0]["start"], rows[-1]["end"]):
                line = self._line_of(m.start())
                if self.comment[line]:
                    continue
                row = next(r for r in rows if r["start"] <= m.start() < r["end"])
                n, (start, end, style) = next((k, c) for k, c in enumerate(row["cells"]) if c[0] <= m.start() < c[1])
                text_before = self.raw[start:m.start()]
                rest = self.raw[m.end():self.raw.find("\n", m.end())]
                if style == "a" and not rest.strip() and not text_before.rpartition("\n")[2].strip():
                    continue                                   # in an AsciiDoc cell, an anchor line tags the block below it
                if any(a["line"] >= b["line"] for a, b in zip(rows, rows[1:])):
                    reason = "each row of the table must start on a new line"
                elif n != 0:
                    reason = "a row norm rule tag must be in the first cell of the row"
                elif row["spanned"]:
                    reason = "the row has a row span, or one covers it"
                else:
                    self.row_tags.append({"name": m.group(1), "form": "row", "line": line + 1,
                                          "raw_start": row["start"], "raw_end": row["end"],
                                          "admonition": self.admonition[line], "markup": [(m.start(), m.end())]})
                    continue
                self.row_problems[m.group(1)] = (line + 1, reason)

    # -- stripping ----------------------------------------------------------------------------------------------

    def _strip(self):
        """Build the stripped text and record each norm rule tag's span in raw coordinates."""
        raw = self.raw
        removals = []      # (raw_start, raw_end, keep_start, keep_end): replace raw[start:end] by raw[keep_start:keep_end]
        raw_tags = []      # dicts with name, form, raw_start, raw_end, line, admonition, markup [(start, end)]
        self.markup = []   # (raw_start, raw_end) of norm rule tag markup: anchor lines (with their newline) and inline delimiters
        # comment lines are dropped from the stripped text: they are neither norm rule tag text nor quotable
        for li, is_comment in enumerate(self.comment):
            if is_comment:
                removals.append((self.line_start[li], self.line_start[li] + len(self.lines[li]), 0, 0))
        # row norm rule tags
        in_cell = set()                                        # lines whose anchor belongs to a table row, not to a block
        for t in self.row_tags:
            removals.append((*t["markup"][0], 0, 0))
            self.markup += t["markup"]
            raw_tags.append(t)
            in_cell.add(t["line"] - 1)
        in_cell |= {line - 1 for line, _ in self.row_problems.values()}
        # paragraph norm rule tags
        i = 0
        while i < len(self.lines):
            m = ANCHOR_LINE_RX.match(self.lines[i])
            if not m or self.comment[i] or i in in_cell:
                i += 1
                continue
            group = []
            while i < len(self.lines) and ANCHOR_LINE_RX.match(self.lines[i]) and not self.comment[i]:
                mm = ANCHOR_LINE_RX.match(self.lines[i])
                group.append((i, mm.group(1) or mm.group(2)))
                i += 1
            for k, (li, name) in enumerate(group):
                if name.startswith("norm:"):
                    removals.append((self.line_start[li], self.line_start[li] + len(self.lines[li]), 0, 0))
                    self.markup.append((self.line_start[li], min(len(raw), self.line_start[li] + len(self.lines[li]) + 1)))
                    if k != len(group) - 1:
                        self.warnings.append(f"line {li + 1}: {name} is followed by another anchor line, so it tags nothing")
            last_line, name = group[-1]
            if not name.startswith("norm:"):
                continue
            j = i
            on_admonition = False
            while j < len(self.lines) and (self.comment[j] or re.match(r"^\[.*\]\s*$", self.lines[j])
                                            or re.match(r"^\.[^.\s]", self.lines[j])):
                if ADMONITION_BLOCK_RX.match(self.lines[j]):
                    on_admonition = True
                j += 1
            if j >= len(self.lines) or not self.lines[j].strip():
                self.warnings.append(f"line {last_line + 1}: {name} is not followed by a block")
                continue
            end = self._block_end(j)
            first, last = j, end
            if self.lines[first].rstrip() == "|===" or self.lines[first].rstrip() in DELIMITERS:
                first, last = first + 1, last - 1
            raw_tags.append({"name": name, "form": "paragraph", "line": last_line + 1,
                             "raw_start": self.line_start[first],
                             "raw_end": self.line_start[last] + len(self.lines[last]),
                             "admonition": on_admonition or self.admonition[j],
                             "markup": [(self.line_start[last_line],
                                         min(len(raw), self.line_start[last_line] + len(self.lines[last_line]) + 1))]})
        # inline norm rule tags
        for m in INLINE_RX.finditer(raw):
            li = self._line_of(m.start())
            if self.comment[li]:
                continue
            name, delim = m.group(1), m.group(2)
            body_start = m.end()
            if body_start >= len(raw) or raw[body_start].isspace():
                self.warnings.append(f"line {li + 1}: {name} has no text right after the opening '{delim}', so it tags nothing")
                continue
            close_rx = re.compile(re.escape(delim) + r"(?!\w)") if delim == "#" else re.compile(re.escape(delim))
            k = body_start
            close = None
            while True:
                c = close_rx.search(raw, k)
                if c is None:
                    break
                if c.start() > body_start and not raw[c.start() - 1].isspace():
                    close = c
                    break
                k = c.start() + 1
            if close is None or re.search(r"\n[ \t]*\n", raw[body_start:close.start()]):
                self.warnings.append(f"line {li + 1}: {name} does not close within its block, so it tags nothing")
                continue
            removals.append((m.start(), body_start, 0, 0))
            removals.append((close.start(), close.end(), 0, 0))
            self.markup += [(m.start(), body_start), (close.start(), close.end())]
            raw_tags.append({"name": name, "form": "inline", "line": li + 1,
                             "raw_start": body_start, "raw_end": close.start(),
                             "admonition": self.admonition[li],
                             "markup": [(m.start(), body_start), (close.start(), close.end())]})
        # build stripped text and raw -> stripped offset map
        removals.sort()
        out, rmap = [], [0] * (len(raw) + 1)
        pos = 0
        n = 0
        for start, end, _, _ in removals:
            if start < pos:
                continue
            for p in range(pos, start):
                rmap[p] = n
                out.append(raw[p])
                n += 1
            for p in range(start, end):
                rmap[p] = n
            pos = end
        for p in range(pos, len(raw)):
            rmap[p] = n
            out.append(raw[p])
            n += 1
        rmap[len(raw)] = n
        self.stripped = "".join(out)
        self.rmap = rmap
        names = [t["name"] for t in raw_tags]
        for dup in sorted({x for x in names if names.count(x) > 1}):
            self.warnings.append(f"duplicate norm rule tag name {dup}")
        for t in raw_tags:
            if t["admonition"]:
                self.warnings.append(f"line {t['line']}: {t['name']} is in or on an admonition (upstream reports an error)")
        self.raw_tags = sorted(raw_tags, key=lambda t: t["raw_start"])

    def _flatten(self):
        """Collapse whitespace in the stripped text; map stripped offsets to flat offsets."""
        s = self.stripped
        fmap = [0] * (len(s) + 1)
        out = []
        n = 0
        in_space = True   # drop leading whitespace
        for p, ch in enumerate(s):
            fmap[p] = n
            if ch.isspace():
                if not in_space:
                    out.append(" ")
                    n += 1
                    in_space = True
            else:
                out.append(ch)
                n += 1
                in_space = False
        fmap[len(s)] = n
        self.flat = "".join(out)
        self.fmap = fmap
        self.tags = []
        for t in self.raw_tags:
            fs, fe = self.to_flat(t["raw_start"], t["raw_end"])
            self.tags.append(dict(t, start=fs, end=fe, text=self.flat[fs:fe]))

    def to_flat(self, raw_start, raw_end):
        fs = self.fmap[self.rmap[raw_start]]
        fe = self.fmap[self.rmap[raw_end]]
        while fs < fe and self.flat[fs] == " ":
            fs += 1
        while fe > fs and self.flat[fe - 1] == " ":
            fe -= 1
        return fs, fe

    # -- sections -----------------------------------------------------------------------------------------------

    def _find_sections(self):
        self.sections = []   # (flat_start, anchor, heading)
        used = set()
        in_listing = None
        for i, line in enumerate(self.lines):
            if self.comment[i]:
                continue
            if line.rstrip() in ("----", "...."):
                in_listing = None if in_listing == line.rstrip() else (in_listing or line.rstrip())
                continue
            if in_listing:
                continue
            m = HEADING_RX.match(line)
            if not m:
                continue
            heading = render_heading(m.group(2))
            anchor = None
            k = i - 1
            while k >= 0 and (self.comment[k] or re.match(r"^\(\(\(.*\)\)\)\s*$", self.lines[k])):
                k -= 1
            am = ANCHOR_LINE_RX.match(self.lines[k]) if k >= 0 else None
            if am and not (am.group(1) or am.group(2)).startswith("norm:"):
                anchor = am.group(1) or am.group(2)
            if anchor is None:
                anchor = auto_id(heading)
                base, n = anchor, 2
                while anchor in used:
                    anchor = f"{base}_{n}"
                    n += 1
            used.add(anchor)
            fs, _ = self.to_flat(self.line_start[i], self.line_start[i])
            self.sections.append((fs, anchor, heading))

    def section_at(self, flat_pos):
        best = (None, None)
        for fs, anchor, heading in self.sections:
            if fs <= flat_pos:
                best = (anchor, heading)
        return best


def render_heading(text):
    text = re.sub(r"insn:([^\[\s]+)\[\]", lambda m: m.group(1).upper(), text)
    text = re.sub(r"\{(\w+)\}", lambda m: ATTRS.get(m.group(1), m.group(0)), text)
    return text.replace("`", "")


def auto_id(heading):
    s = heading.lower()
    s = re.sub(r"[^\w \-.]", "", s)
    s = re.sub(r"[ \-.]+", "_", s)
    return "_" + s.rstrip("_")


def prose(raw):
    """The source with every norm rule tag markup removed and nothing else changed (comments and line breaks are kept).

    Two versions of a file that differ only in their norm rule tags have the same prose(). Mid-line [[norm:x]] anchors
    (see midline_anchors) count as norm rule tag markup too.
    """
    src = Source(raw)
    out, pos = [], 0
    marks = list(src.markup) + [(m.start(), m.end()) for m in MIDLINE_ANCHOR_RX.finditer(raw)
                                if not src.comment[raw.count("\n", 0, m.start())]]
    for start, end in sorted(marks):
        if start < pos:
            continue
        out.append(raw[pos:start])
        pos = end
    out.append(raw[pos:])
    return "".join(out)


# ---------------------------------------------------------------------------------------------------------------
# IDs and cross-references, for checking that every <<ref>> resolves


ID_PATTERNS = (
    re.compile(r"\[\[\[?([A-Za-z_:][\w:.\-]*)(?:,[^\]]*)?\]\]"),           # [[id]], [[id,reftext]], [[[bib]]]
    re.compile(r"\[#([A-Za-z_:][\w:.\-]*?)(?=[\].%,])"),                     # [#id], [#id.role], [#id%opt], [#id,...]
    re.compile(r"\banchor:([A-Za-z_:][\w:.\-]*)\["),                        # anchor:id[]
    re.compile(r"\[(?:[^\]]*,)?\s*id=\"?([A-Za-z_:][\w:.\-]*)"),           # [id=x] in an attribute list
)
XREF_PATTERNS = (
    # <<id>>, <<id,text>>, <<f.adoc#id>>, and natural cross-references to a title, <<A Section Title>>
    re.compile(r"<<(?:[\w./\-]+\.adoc#)?([A-Za-z_:](?:[^<>,\n]*[^<>,\s])?)(?:,[^>\n]*)?>>"),
    re.compile(r"\bxref:(?:[\w./\-]+\.adoc#|#)?([A-Za-z_:][\w:.\-]*)\["),     # xref:id[], xref:f.adoc#id[]
)


def anchors(raw):
    """{id: first line number} of every ID defined in the file, including auto-generated section IDs."""
    src = Source(raw)
    found = {}
    for i, line in enumerate(src.lines):
        if src.comment[i]:
            continue
        for rx in ID_PATTERNS:
            for m in rx.finditer(line):
                found.setdefault(m.group(1), i + 1)
    for _, anchor, heading in src.sections:
        found.setdefault(anchor, None)
        found.setdefault(heading, None)   # Asciidoctor also resolves <<Section Title>>
    return found


def hidden_ids(raw):
    """[(norm rule tag, id, line)] where a row norm rule tag stands before another anchor in its cell.

    Asciidoctor registers an anchor in a table cell only if the cell starts with it, so the norm rule tag hides the
    other ID, and cross-references to it break. After the other anchor, the norm rule tag covers the row just as well.
    """
    out = []
    for t in Source(raw).row_tags:
        start, end = t["markup"][0]
        m = re.compile(r"[ \t]*\[\[([^\],]+)[^\]]*\]\]").match(raw, end)
        if m and raw[:start].rstrip(" \t").endswith("|"):
            out.append((t["name"], m.group(1), t["line"]))
    return out


def id_definitions(raw):
    """[(id, line number)] for every explicit ID definition in the file, one entry per occurrence, so that an ID
    defined twice in one file shows up twice. Auto-generated section IDs are left out: Asciidoctor makes those unique
    itself (`_2`, `_3`, ...)."""
    src = Source(raw)
    out = []
    for i, line in enumerate(src.lines):
        if src.comment[i]:
            continue
        for rx in ID_PATTERNS:
            out += [(m.group(1), i + 1) for m in rx.finditer(line)]
    return out


BIB_ENTRY_RX = re.compile(r"^@\w+\{([^,\s]+),", re.MULTILINE)


def bib_ids(raw):
    """The entry keys of a BibTeX file, which asciidoctor-bibtex turns into IDs."""
    return BIB_ENTRY_RX.findall(raw)


def xrefs(raw):
    """[(id, line number)] of every cross-reference in the file, outside comments and listing blocks."""
    src = Source(raw)
    refs, listing = [], None
    for i, line in enumerate(src.lines):
        if src.comment[i]:
            continue
        if line.rstrip() in ("----", "...."):
            listing = None if listing == line.rstrip() else (listing or line.rstrip())
            continue
        if listing:
            continue
        for rx in XREF_PATTERNS:
            for m in rx.finditer(line):
                refs.append((m.group(1), i + 1))
    return refs


MIDLINE_ANCHOR_RX = re.compile(r"(?<!^)\[\[(norm:[^\]]+)\]\]", re.MULTILINE)
CELL_ANCHOR_RX = re.compile(r"\[\[(norm:[^\]]+)\]\]")


def midline_anchors(raw):
    """[(name, line)] of [[norm:x]] anchors that do not stand on their own line and are not row norm rule tags.

    Asciidoctor makes such an anchor an inline anchor with no text, so tags.rb records the norm rule tag with empty text
    (e.g. the cbo-inval_*_enc items in hypervisor.adoc). Source.tags does not include them.
    """
    src = Source(raw)
    out = []
    rows = {t["markup"][0][0] for t in src.row_tags}
    for m in MIDLINE_ANCHOR_RX.finditer(raw):
        line = raw.count("\n", 0, m.start())
        if m.start() not in rows and not src.comment[line] and src.lines[line].strip() != m.group(0):
            out.append((m.group(1), line + 1))
    return out
