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
"""reStructuredText adapter for norm-rules: one source file as an ordered list of blocks.

read(spec_root, source) parses <spec_root>/<source> with docutils and returns
  {"source": source, "blocks": [...], "dropped": [...], "messages": [...]}.

Each block is a dict:
  kind         heading | paragraph | term | list_item | code | table_caption | table_header | table_row | figure_caption
  section      the rendered title of the enclosing section
  anchor       the section's explicit label (`.. _label:` before its heading) as written, otherwise the docutils ID
  informative  true inside an admonition (note, warning, tip, ...)
  container    the admonition's name (e.g. "note"), when informative
  line         the source line, for finding the block only (never quoted as a location)
  source       the raw source of the block, markup included
  text         the rendered text: ``code`` and :file:`x` as `code`, emphasis markers removed, :ref: as the target's
               title, :numref: as `Table "<caption>"` / `Figure "<caption>"` (figure and table numbers are not computed)
  cells        (table rows only) the raw source of each cell; a cell spanning several rows is repeated in each of them,
               so a row is self-contained; `source` is the cells joined by " | ", `text` likewise

Text in a block's cells or list items is one paragraph after another, separated by a single space.

Sphinx directives and roles have stand-ins, because plain docutils does not know them:
  :ref: :numref: :file: :doc: :term: :code:      roles, resolved against the names defined in every .rst file under
                                                  the spec root (section labels, table and figure :name:)
  code-block / sourcecode                         a literal block (kind code)
  highlight, toctree                              ignored
  only, changelog                                 dropped: their content is not in the blocks (listed in "dropped");
                                                  `.. only::` content is not built into the published manual
  raw                                             not in the blocks
Comments are not in the blocks. "messages" lists docutils warnings and errors (level >= 2) and unresolved references.

Command line:  docblocks.py <spec_root> <source> [--yaml]
prints one line per block (kind, anchor, informative mark, rendered text), or the whole result as YAML.
"""
import re
import sys
from pathlib import Path

from docutils import nodes
from docutils.core import publish_doctree
from docutils.parsers.rst import Directive, directives, roles
from docutils.parsers.rst.directives.body import CodeBlock

_dropped = []          # filled by the dropping directives during one parse


class xref(nodes.Inline, nodes.TextElement):
    """A :ref:/:numref:/:doc:/:term: reference, resolved when the block is rendered."""


class Dropped(Directive):
    has_content = True
    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = None

    def run(self):
        _dropped.append({"directive": self.name, "argument": " ".join(self.arguments), "line": self.lineno})
        return []


class Ignored(Dropped):
    def run(self):
        return []


class AnyOptions(dict):
    """option_spec that accepts any option (for directives whose options we ignore)."""

    def __init__(self):
        super().__init__(_any=directives.unchanged)    # non-empty, or docutils reads the options as arguments

    def __getitem__(self, key):
        return directives.unchanged


class SphinxCodeBlock(CodeBlock):
    option_spec = AnyOptions()

    def run(self):
        self.options = {}
        return super().run()


Dropped.option_spec = AnyOptions()
Ignored.option_spec = AnyOptions()
EXPLICIT_TITLE_RX = re.compile(r"^(.+?)\s*<([^<>]+)>$", re.DOTALL)


def _xref_role(name, rawtext, text, lineno, inliner, options=None, content=None):
    m = EXPLICIT_TITLE_RX.match(text)
    title, target = (m.group(1), m.group(2)) if m else (None, text)
    node = xref(rawtext, title or "", reftype=name, reftarget=target.strip(), explicit=bool(m))
    return [node], []


def _literal_role(name, rawtext, text, lineno, inliner, options=None, content=None):
    return [nodes.literal(rawtext, text)], []


_registered = False


def _register():
    global _registered
    if _registered:
        return
    for name in ("ref", "numref", "doc", "term"):
        roles.register_local_role(name, _xref_role)
    for name in ("file", "code", "samp", "command", "envvar", "option"):
        roles.register_local_role(name, _literal_role)
    directives.register_directive("code-block", SphinxCodeBlock)
    directives.register_directive("sourcecode", SphinxCodeBlock)
    for name in ("highlight", "toctree", "index", "todo"):
        directives.register_directive(name, Ignored)
    for name in ("only", "changelog"):
        directives.register_directive(name, Dropped)
    _registered = True


SETTINGS = {"doctitle_xform": False, "sectsubtitle_xform": False, "report_level": 5, "halt_level": 5, "warning_stream": False, "file_insertion_enabled": False,
            "raw_enabled": True, "syntax_highlight": "none", "input_encoding": "utf-8"}


def parse(path):
    """Return (doctree, dropped) for one .rst file."""
    _register()
    _dropped.clear()
    doctree = publish_doctree(Path(path).read_text(), source_path=str(path), settings_overrides=SETTINGS)
    return doctree, list(_dropped)


def flat(text):
    return " ".join(text.split())


# --- names defined across the spec, for :ref: and :numref: -----------------------------------------------------------

_index_cache = {}


def name_index(spec_root, source_dir):
    """{name: (kind, title)} for every section label, table name and figure name in the .rst files of source_dir."""
    key = str(Path(spec_root, source_dir).resolve())
    if key in _index_cache:
        return _index_cache[key]
    index = {}
    for path in sorted(Path(key).rglob("*.rst")):
        doctree, _ = parse(path)
        for node in doctree.findall(nodes.Element):
            if not node.get("names"):
                continue
            if isinstance(node, nodes.section):
                kind, title = "Section", render_inline(node[0], {})
            elif isinstance(node, nodes.table):
                kind = "Table"
                title = render_inline(node[0], {}) if node.children and isinstance(node[0], nodes.title) else ""
            elif isinstance(node, (nodes.figure, nodes.image)):
                figure = node if isinstance(node, nodes.figure) else node.parent
                caption = next(iter(figure.findall(nodes.caption)), None)
                kind, title = "Figure", render_inline(caption, {}) if caption else ""
            else:
                continue
            for name in node["names"]:
                index.setdefault(name, (kind, title))
    _index_cache[key] = index
    return index


# --- rendering --------------------------------------------------------------------------------------------------------

def render_inline(node, index, unresolved=None):
    """The rendered text of an inline-bearing node."""
    if isinstance(node, nodes.Text):
        return node.astext()                          # str() would keep docutils' NUL marks for backslash escapes
    if isinstance(node, nodes.literal):
        return "`" + node.astext() + "`"
    if isinstance(node, xref):
        target = node["reftarget"]
        if node["explicit"]:
            return node.astext()
        found = index.get(nodes.fully_normalize_name(target)) or index.get(target)
        if found is None:
            if unresolved is not None:
                unresolved.append(f":{node['reftype']}:`{target}`")
            return target
        kind, title = found
        if node["reftype"] == "numref":
            return f'{kind} "{title}"'
        return title
    if isinstance(node, (nodes.system_message, nodes.comment, nodes.target, nodes.raw)):
        return ""
    if isinstance(node, nodes.Element):
        return "".join(render_inline(c, index, unresolved) for c in node.children)
    return ""


TEXT_NODES = (nodes.paragraph, nodes.title, nodes.caption, nodes.literal_block, nodes.term, nodes.line,
              nodes.rubric, nodes.field_name)


def raw_of(node):
    """The raw source of a body node: its text-bearing descendants' raw sources, in order, joined by a space."""
    if isinstance(node, TEXT_NODES):
        return node.rawsource or node.astext()
    if isinstance(node, (nodes.system_message, nodes.comment, nodes.target, nodes.raw)):
        return ""
    if isinstance(node, nodes.Element):
        return " ".join(s for s in (raw_of(c) for c in node.children) if s)
    return ""


def text_of(node, index, unresolved):
    if isinstance(node, nodes.literal_block):
        return node.astext()
    if isinstance(node, TEXT_NODES):
        return flat(render_inline(node, index, unresolved))
    if isinstance(node, (nodes.system_message, nodes.comment, nodes.target, nodes.raw)):
        return ""
    if isinstance(node, nodes.Element):
        return " ".join(s for s in (text_of(c, index, unresolved) for c in node.children) if s)
    return ""


LABEL_RX = re.compile(r"^\.\. _([^:]+):\s*$")
ADORNMENT_RX = re.compile(r"^([!-/:-@\[-`{-~])\1+\s*$")


def section_anchor(section, lines):
    """The explicit label as written (`.. _label:` lines just above the heading), else the docutils ID."""
    i = (section[0].line or 0) - 3            # the title node's line is the underline; i indexes the line above the text
    labels = []
    while i >= 0:
        line = lines[i]
        m = LABEL_RX.match(line)
        if m:
            labels.append(m.group(1))
        elif line.strip() and not ADORNMENT_RX.match(line):
            break
        i -= 1
    if labels:
        return labels[-1]
    return section["ids"][0] if section["ids"] else nodes.fully_normalize_name(section[0].astext())


def table_rows(table):
    """[(kind, [cell nodes])] for the header and body rows of a table, with row-spanning cells repeated."""
    tgroup = next(iter(table.findall(nodes.tgroup)))
    ncols = int(tgroup["cols"])
    out = []
    for part in tgroup.children:
        if not isinstance(part, (nodes.thead, nodes.tbody)):
            continue
        kind = "table_header" if isinstance(part, nodes.thead) else "table_row"
        pending = {}                                   # column -> (entry, rows still to fill)
        for row in part.children:
            cells = [None] * ncols
            for col, (entry, left) in list(pending.items()):
                cells[col] = entry
                if left == 1:
                    del pending[col]
                else:
                    pending[col] = (entry, left - 1)
            col = 0
            for entry in row.children:
                while col < ncols and cells[col] is not None:
                    col += 1
                span = int(entry.get("morecols", 0)) + 1
                for c in range(col, min(col + span, ncols)):
                    cells[c] = entry if c == col else False   # False marks a column covered by a wider cell
                if entry.get("morerows"):
                    pending[col] = (entry, int(entry["morerows"]))
                col += span
            out.append((kind, [c for c in cells if c]))
    return out


def read(spec_root, source, source_dir=None):
    """Parse <spec_root>/<source> into ordered blocks (see the module docstring)."""
    path = Path(spec_root) / source
    if source_dir is None:
        source_dir = str(Path(source).parent)
    index = name_index(spec_root, source_dir)
    doctree, dropped = parse(path)
    lines = path.read_text().splitlines()
    blocks, unresolved = [], []
    messages = [f"line {m.get('line', '?')}: {m.astext()}" for m in doctree.findall(nodes.system_message)
                if m["level"] >= 2]

    def add(kind, node, context, source_text=None, text=None, **extra):
        block = {"kind": kind, "section": context["section"], "anchor": context["anchor"],
                 "informative": context["container"] is not None}
        if context["container"]:
            block["container"] = context["container"]
        block["line"] = node.line or (node.parent.line if node.parent is not None else None)
        block["source"] = source_text if source_text is not None else raw_of(node)
        block["text"] = text if text is not None else text_of(node, index, unresolved)
        block.update(extra)
        blocks.append(block)

    def walk(node, context):
        for child in node.children:
            if isinstance(child, nodes.section):
                ctx = dict(context, section=flat(render_inline(child[0], index, unresolved)),
                           anchor=section_anchor(child, lines))
                add("heading", child[0], ctx)
                walk(child, ctx)
            elif isinstance(child, nodes.title):
                continue                                   # a section's title, already added
            elif isinstance(child, nodes.Admonition):
                walk(child, dict(context, container=child.tagname if child.tagname != "admonition"
                                 else flat(child[0].astext())))
            elif isinstance(child, nodes.table):
                title = next((c for c in child.children if isinstance(c, nodes.title)), None)
                if title is not None:
                    add("table_caption", title, context)
                for kind, cells in table_rows(child):
                    raws = [raw_of(c) for c in cells]
                    texts = [text_of(c, index, unresolved) for c in cells]
                    add(kind, child, context, " | ".join(raws), " | ".join(texts), cells=raws)
            elif isinstance(child, nodes.figure):
                for caption in child.findall(nodes.caption):
                    add("figure_caption", caption, context)
            elif isinstance(child, nodes.list_item):
                first = True
                for item_child in child.children:
                    if isinstance(item_child, nodes.paragraph) and first:
                        add("list_item", item_child, context)
                        first = False
                    else:
                        walk(_Wrap(item_child), context)
            elif isinstance(child, (nodes.paragraph, nodes.line_block)):
                add("paragraph", child, context)       # a line block is one paragraph, its lines joined by a space
            elif isinstance(child, nodes.term):
                add("term", child, context)
            elif isinstance(child, nodes.literal_block):
                add("code", child, context)
            elif isinstance(child, (nodes.comment, nodes.target, nodes.raw, nodes.system_message,
                                    nodes.substitution_definition, nodes.image)):
                continue
            elif isinstance(child, nodes.Element):
                walk(child, context)

    walk(doctree, {"section": "", "anchor": "", "container": None})
    messages += [f"unresolved reference {u}" for u in dict.fromkeys(unresolved)]
    return {"source": source, "blocks": blocks, "dropped": dropped, "messages": messages}


class _Wrap:
    """Lets walk() visit a single node as if it were a parent with one child."""

    def __init__(self, node):
        self.children = [node]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2:
        sys.exit(__doc__.split("Command line:")[1].strip())
    doc = read(args[0], args[1])
    if "--yaml" in sys.argv:
        import yaml
        print(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=1000))
        return
    for b in doc["blocks"]:
        mark = f" [{b['container']}]" if b["informative"] else ""
        print(f"{b['kind']:<14} {b['anchor']}{mark}: {b['text']}")
    for d in doc["dropped"]:
        print(f"dropped        .. {d['directive']}:: {d['argument']} (line {d['line']})")
    for m in doc["messages"]:
        print(f"message        {m}")


if __name__ == "__main__":
    main()
