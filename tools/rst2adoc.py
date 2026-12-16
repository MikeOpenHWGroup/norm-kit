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
"""Convert a Sphinx reStructuredText manual (the CV32E40P User Manual) to AsciiDoc.

    rst2adoc.py <rst_source_dir> <out_dir> [--master index] [--report <file>] [--record <tree>]

Every <name>.rst in rst_source_dir becomes <out_dir>/<name>.adoc; the master document (index.rst, whose toctree
lists the chapters) becomes a book that includes them. A report of what was dropped or needs a human look is
printed (and written to --report). --record starts <tree>/build-record.yaml (tools/buildrecord.py), the record of
what the tree was built from; <tree> is the root of the generated tree, above docs/.

It reuses the docutils parse of tools/docblocks.py (the same Sphinx stand-ins), so the two read the manual alike:
  - each file's top section is a chapter (==); deeper sections follow (===, ...);
  - a section's ID is its explicit label as written (`.. _label:`), else the docutils ID (global duplicates of an
    auto ID get the file name as a prefix); tables and figures get the docutils ID of their :name:;
  - :ref: is <<id>> (the section title, or the table's or figure's caption); :numref: is xref:id[xrefstyle=short]
    ("Table N" / "Figure N");
  - ``code`` / :file: are monospace; **x** bold; *x* and `x` (title reference) italic;
  - grid and list tables become |=== tables with their column widths, spans (c.r+|) and header rows
    (a second header row is a body row of header cells, h|);
  - notes become [NOTE] blocks; code-block a [source,<lang>] block; a :: literal a .... block;
  - an indented block quote (in this manual, always an indented list or formula) is unwrapped;
  - .. only:: content is dropped (it is not in the published manual); .. changelog:: becomes a link to the
    GitHub releases; .. raw:: latex \\newpage becomes <<<; toctree, highlight and index are dropped;
  - comments are kept as // or //// comments; the licence header gets "Copyright <year> Eclipse Foundation".
Text is escaped only where AsciiDoc would otherwise read it as markup or replace characters (->, <=, ..., 'x).
"""
import datetime
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docblocks  # noqa: E402
from docutils import nodes  # noqa: E402
from docutils.parsers.rst import Directive, directives  # noqa: E402

IMAGES_DIR = "../images"          # the manual's images, relative to its source directory: the book's imagesdir


def image_target(uri):
    """An image path relative to imagesdir (so an HTML build can copy the images under its own output directory)."""
    prefix = IMAGES_DIR + "/"
    return uri[len(prefix):] if uri.startswith(prefix) else uri


YEAR = datetime.date.today().year
COPYRIGHT = f"Copyright {YEAR} Eclipse Foundation"
ID_RX = re.compile(r"^[A-Za-z_:][\w:.-]*$")


# --- the changelog directive keeps its place, so the converter can put a link there ---------------------------------

class changelog(nodes.General, nodes.Element):
    pass


class ChangelogDirective(Directive):
    has_content = True
    optional_arguments = 1
    final_argument_whitespace = True
    option_spec = docblocks.AnyOptions()

    def run(self):
        return [changelog(github=self.options.get("github", "").strip(), line=self.lineno)]


def parse(path):
    docblocks._register()
    directives.register_directive("changelog", ChangelogDirective)
    return docblocks.parse(path)


# --- names and IDs across the manual ---------------------------------------------------------------------------------

def collect_ids(src_dir, files):
    """{file: {"sections": {node line+title: id}}, ...} and {normalized name: (id, kind, caption)} over all files."""
    names, section_ids, auto = {}, {}, {}
    trees = {}
    for path in files:
        tree, dropped = parse(path)
        lines = path.read_text().splitlines()
        trees[path] = (tree, dropped, lines)
        for sec in tree.findall(nodes.section):
            sid = docblocks.section_anchor(sec, lines)
            labelled = f".. _{sid}:" in (l.strip() for l in lines)
            section_ids[id(sec)] = sid
            if not labelled:
                auto.setdefault(sid, []).append((path, sec))
    used = {}
    for path, (tree, _, _) in trees.items():
        for sec in tree.findall(nodes.section):
            sid = section_ids[id(sec)]
            used.setdefault(sid, []).append(path)
    renamed = []
    for sid, users in auto.items():
        if len(used[sid]) > 1:
            for path, sec in users:
                new = f"{path.stem}-{sid}"
                section_ids[id(sec)] = new
                renamed.append(f"{path.name}: auto section ID {sid} is used more than once; written as {new}")
    for path, (tree, _, _) in trees.items():
        for node in tree.findall(nodes.Element):
            if isinstance(node, nodes.section):
                title = docblocks.flat(node[0].astext())
                for n in node["names"]:
                    names.setdefault(n, (section_ids[id(node)], "section", title))
            elif isinstance(node, nodes.table) and node["names"]:
                cap = next((c for c in node.children if isinstance(c, nodes.title)), None)
                for n in node["names"]:
                    names.setdefault(n, (node["ids"][0], "table", cap))
            elif isinstance(node, (nodes.figure, nodes.image)) and node["names"]:
                fig = node if isinstance(node, nodes.figure) else node.parent
                cap = next(iter(fig.findall(nodes.caption)), None)
                for n in node["names"]:
                    names.setdefault(n, (node["ids"][0], "figure", cap))
            elif node["names"] and node.get("ids") and not isinstance(node, (nodes.target, nodes.reference,
                                                                             nodes.footnote)):
                for n in node["names"]:
                    names.setdefault(n, (node["ids"][0], "other", None))
    return trees, section_ids, names, renamed


# --- inline ----------------------------------------------------------------------------------------------------------

WORD = re.compile(r"\w")
REPLACEMENTS = re.compile(r"(\(C\)|\(R\)|\(TM\)|(?<=\S)--(?=\S)|(?<=\s)--(?=\s)|\.\.\.|->|=>|<=|<-|(?<=\w)'(?=\w))")
ATTR_RX = re.compile(r"\{(?=[\w-]+\})")
PASS_NEEDED = re.compile(r"[*^~#`+{}]|\[\[|<<|--|\.\.\.|->|=>|<=|<-|\w'\w|\((C|R|TM)\)|(^|\W)_|_(\W|$)")


MARK_CHARS = {"*": "{asterisk}", "^": "{caret}", "~": "{tilde}", "`": "{backtick}", "_": "pass:[_]", "#": "pass:[#]"}
UNCONSTRAINED = re.compile(r"(\*\*|__|##)")
XREF_LIKE = re.compile(r"<<(?=[\w:.#/-]+(,[^>]*)?>>)")


def escape_marks(s):
    """Replace each formatting mark that could pair with another in s by an equivalent that cannot."""
    if UNCONSTRAINED.search(s):
        s = UNCONSTRAINED.sub(lambda m: MARK_CHARS[m.group(1)[0]] * 2, s)
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c in MARK_CHARS:
            prev = s[i - 1] if i else ""
            nxt = s[i + 1] if i + 1 < len(s) else ""
            opener = (not prev or not WORD.match(prev)) and nxt and not nxt.isspace()
            closer_later = re.search(r"(?<=\S)" + re.escape(c) + r"(?!\w)", s[i + 2:]) is not None
            if c in "^~":                                  # super/subscript need no word boundary, no spaces
                pair = re.match(re.escape(c) + r"\S+?" + re.escape(c), s[i:])
                if pair:
                    out.append(MARK_CHARS[c])
                    i += 1
                    continue
            elif opener and closer_later:
                out.append(MARK_CHARS[c])
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def escape_text(s, in_table):
    s = REPLACEMENTS.sub(lambda m: "\\" + m.group(1), s)
    s = ATTR_RX.sub(r"\\{", s)
    s = escape_marks(s)
    s = s.replace("[[", "\\[[")
    s = XREF_LIKE.sub(r"\\<<", s)
    if in_table:
        s = s.replace("|", "\\|")
    return s


class Inline:
    """Renders the inline content of a node to AsciiDoc."""

    def __init__(self, conv, in_table=False):
        self.conv, self.in_table = conv, in_table

    def render(self, node):
        parts = []
        self._walk(node, parts)
        return self._join(parts)

    # parts are ("text", str) or ("mark", open, content, close, constrained_open, constrained_close)
    def _walk(self, node, parts):
        for child in node.children:
            self._one(child, parts)

    def _one(self, node, parts):
        if isinstance(node, nodes.Text):
            parts.append(("text", escape_text(node.astext(), self.in_table)))
        elif isinstance(node, nodes.literal):
            text = node.astext()
            if PASS_NEEDED.search(text) or (self.in_table and "|" in text):
                body = "pass:c[" + text.replace("]", "\\]") + "]" if "+" in text else "+" + text + "+"
                if self.in_table:
                    body = body.replace("|", "{vbar}") if body.startswith("pass:") else body.replace("|", "\\|")
            else:
                body = text
            parts.append(("mark", "`", body))
        elif isinstance(node, nodes.strong):
            parts.append(("mark", "*", Inline(self.conv, self.in_table).render(node)))
        elif isinstance(node, (nodes.emphasis, nodes.title_reference)):
            parts.append(("mark", "_", Inline(self.conv, self.in_table).render(node)))
        elif isinstance(node, docblocks.xref):
            parts.append(("text", self.conv.xref(node)))
        elif isinstance(node, nodes.reference):
            angle = bool(parts) and parts[-1][0] == "text" and parts[-1][1].endswith("<")
            if angle:                                      # "<https://x>" as text: AsciiDoc would eat the brackets
                parts[-1] = ("text", parts[-1][1][:-1] + "&lt;")   # {lt} is a raw "<", which breaks the PDF
            parts.append(("text", self.conv.reference(node, self, explicit=angle)))
        elif isinstance(node, nodes.footnote_reference):
            parts.append(("text", self.conv.footnote(node, self)))
        elif isinstance(node, (nodes.target, nodes.comment, nodes.system_message, nodes.raw, nodes.substitution_definition)):
            return
        elif isinstance(node, nodes.image):
            parts.append(("text", f"image:{image_target(node['uri'])}[]"))
        elif isinstance(node, nodes.Element):
            self._walk(node, parts)

    @staticmethod
    def _join(parts):
        out = ""
        for i, p in enumerate(parts):
            if p[0] == "text":
                out += p[1]
                continue
            _, mark, body = p
            if not body.strip():
                out += body
                continue
            nxt = ""
            for q in parts[i + 1:]:
                s = q[1] if q[0] == "text" else q[1]
                if s:
                    nxt = s[0]
                    break
            prev = out[-1:] if out else ""
            constrained = (not prev or not (WORD.match(prev) or prev in ":;")) and \
                          (not nxt or not WORD.match(nxt)) and \
                          body == body.strip()
            m = mark if constrained else mark * 2
            before = "{empty}" if mark == "`" and prev in "\"'" and prev else ""   # "` and `" are curly quotes
            after = "{empty}" if mark == "`" and nxt in "\"'" and nxt else ""
            out += before + m + body + m + after
        return out


# --- blocks ----------------------------------------------------------------------------------------------------------

LINE_RISK = re.compile(
    r"^(\*+\s|-\s|\.+\s|\d+\.\s|[a-zA-Z]\.\s|<\d+>|\.[^\s.]|\[.*\]\s*$|//|\||=+\s|\+\s*$|--\s*$|_{4,}\s*$|={4,}\s*$|"
    r"-{4,}\s*$|\.{4,}\s*$|\*{4,}\s*$|'{3,}\s*$|<<<\s*$|(NOTE|TIP|IMPORTANT|WARNING|CAUTION):\s|:[\w-]+:|"
    r"[^:\s][^:]*::(\s|$)|[^;\s][^;]*;;(\s|$))")


def protect_lines(text):
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if LINE_RISK.match(line):
            line = "{empty}" + line
        if re.search(r"\s\+$", line):                      # " +" at the end of a line is a hard line break
            line = line[:-1] + "{plus}"
        out.append(line)
    return "\n".join(out)


class Converter:
    def __init__(self, src_dir, out_dir, master="index"):
        self.src_dir, self.out_dir, self.master = Path(src_dir), Path(out_dir), master
        self.files = sorted(self.src_dir.glob("*.rst"))
        self.trees, self.section_ids, self.names, renamed = collect_ids(self.src_dir, self.files)
        self.report = list(renamed)
        self.footnotes = {}

    # cross-references
    def xref(self, node):
        target = node["reftarget"]
        key = nodes.fully_normalize_name(target)
        found = self.names.get(key) or self.names.get(target)
        if found is None:
            self.report.append(f"{self.current.name}: unresolved :{node['reftype']}:`{target}`")
            return escape_text(node.astext() or target, False)
        tid, kind, cap = found
        if node["explicit"]:
            return f"<<{tid},{Inline(self).render(node)}>>"
        if node["reftype"] == "numref":
            return f"xref:{tid}[xrefstyle=short]"          # "Table N" / "Figure N"
        return f"<<{tid}>>"                                 # the section title or the table/figure caption

    def reference(self, node, inline, explicit=False):
        text = Inline(self, inline.in_table).render(node)
        if node.get("refid"):
            return f"<<{node['refid']},{text}>>"
        uri = node.get("refuri", "")
        if not uri:
            return text
        if node.astext() == uri and explicit:
            return f"link:{uri}[]"                         # after &lt;, a bare URL would be read as a <URL> autolink
        if node.astext() == uri:
            return uri if re.match(r"^(https?|ftp|mailto):", uri) else f"link:{uri}[]"
        macro = uri if re.match(r"^(https?|ftp):", uri) else f"link:{uri}"
        return f"{macro}[{text.replace(']', chr(92) + ']')}]"

    def footnote(self, node, inline):
        fid = node.get("refid")
        tree = self.trees[self.current][0]
        fn = next((f for f in tree.findall(nodes.footnote) if fid in f["ids"]), None)
        if fn is None:
            return ""
        body = " ".join(Inline(self, inline.in_table).render(p) for p in fn.children
                        if isinstance(p, nodes.paragraph))
        return f"footnote:[{docblocks.flat(body).replace(']', chr(92) + ']')}]"

    # files
    def convert_all(self):
        self.out_dir.mkdir(parents=True, exist_ok=True)
        for path in self.files:
            self.current = path
            text = self.convert(path)
            (self.out_dir / (path.stem + ".adoc")).write_text(text)
        return self.report

    def convert(self, path):
        tree, dropped, lines = self.trees[path]
        for d in dropped:
            if d["directive"] == "only":
                self.report.append(f"{path.name}: dropped `.. only:: {d['argument']}` (line {d['line']})")
        if path.stem == self.master:
            return self.master_doc(tree)
        out = []
        self.blocks(tree, out, level=0)
        return self.finish(out)

    def master_doc(self, tree):
        out = []
        self.blocks(tree, out, level=-1, master=True)
        return self.finish(out)

    @staticmethod
    def finish(out):
        text = "\n\n".join(b.rstrip("\n") for b in out if b is not None and b.strip("\n") != "")
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.rstrip() + "\n"

    # body
    def blocks(self, node, out, level, master=False):
        children = list(node.children)
        for i, child in enumerate(children):
            prev = out[-1] if out else None
            if isinstance(child, (nodes.bullet_list, nodes.enumerated_list)) and prev is not None \
                    and getattr(self, "_last_was_list", False):
                out.append("//-")
            self._last_was_list = False
            self.block(child, out, level, master)

    def block(self, child, out, level, master=False):
        if isinstance(child, nodes.section):
            sid = self.section_ids[id(child)]
            if not ID_RX.match(sid):
                self.report.append(f"{self.current.name}: section ID {sid!r} is not a valid AsciiDoc ID")
            title = Inline(self).render(child[0]).replace("\n", " ")
            if master:
                out.append(self.master_header(title))
            else:
                out.append(f"[[{sid}]]\n{'=' * (level + 2)} {title}")
            self.blocks(child, out, level + 1, master)
        elif isinstance(child, nodes.title):
            return
        elif isinstance(child, nodes.comment):
            out.append(self.comment(child))
        elif isinstance(child, nodes.paragraph):
            out.append(self.anchor(child) + protect_lines(Inline(self).render(child)))
        elif isinstance(child, (nodes.bullet_list, nodes.enumerated_list)):
            out.append(self.anchor(child) + self.list_(child, 1))
            self._last_was_list = True
        elif isinstance(child, nodes.definition_list):
            out.append(self.deflist(child))
        elif isinstance(child, nodes.block_quote):
            self.blocks(child, out, level)
        elif isinstance(child, nodes.Admonition):
            name = child.tagname.upper() if child.tagname != "admonition" else "NOTE"
            inner = []
            self.blocks(child, inner, level)
            out.append(f"[{name}]\n====\n" + self.finish(inner) + "====")
        elif isinstance(child, nodes.literal_block):
            out.append(self.literal(child))
        elif isinstance(child, nodes.table):
            out.append(self.table(child))
        elif isinstance(child, nodes.figure):
            out.append(self.figure(child))
        elif isinstance(child, nodes.image):
            out.append(f"image::{image_target(child['uri'])}[{child.get('alt', '')}]")
        elif isinstance(child, nodes.line_block):
            lines = [Inline(self).render(l) for l in child.findall(nodes.line)]
            out.append(" +\n".join(protect_lines(l) for l in lines))
        elif isinstance(child, nodes.raw):
            if child.get("format") == "latex" and "newpage" in child.astext():
                out.append("<<<")
            else:
                self.report.append(f"{self.current.name}: dropped raw {child.get('format')} block")
        elif isinstance(child, changelog):
            url = child["github"] or "https://github.com/openhwgroup/cv32e40p/releases/"
            out.append(f"The changes in each release are listed in the release notes at {url}[GitHub].")
            self.report.append(f"{self.current.name}: `.. changelog::` replaced by a link to {url}")
        elif isinstance(child, nodes.compound) and "toctree-wrapper" in child.get("classes", []):
            return
        elif isinstance(child, (nodes.target, nodes.system_message, nodes.substitution_definition,
                                nodes.footnote)):
            return
        elif isinstance(child, nodes.Element):
            self.report.append(f"{self.current.name}: unhandled {child.tagname} (line {child.line}); "
                               f"its children converted in place")
            self.blocks(child, out, level)

    def master_header(self, title):
        chapters = []
        for entry in self.toctree_entries():
            chapters.append(f"include::{entry}.adoc[]")
        head = [f"= {title}", ":doctype: book", ":toc: left", ":toclevels: 3", ":sectanchors:",
                ":figure-caption: Figure", ":table-caption: Table", f":imagesdir: {IMAGES_DIR}",
                ":source-highlighter: rouge", ":revnumber: v1.8.3"]
        return "\n".join(head) + "\n\n" + "\n\n".join(chapters)

    def toctree_entries(self):
        text = (self.src_dir / f"{self.master}.rst").read_text()
        m = re.search(r"^\.\. toctree::\n((?:[ \t]+.*\n|\s*\n)+)", text, re.M)
        entries = []
        for line in m.group(1).splitlines():
            s = line.strip()
            if s and not s.startswith(":"):
                entries.append(s)
        return entries

    def anchor(self, node):
        ids = [i for i in node.get("ids", []) if not isinstance(node, nodes.section)]
        for n in node.get("names", []):
            if n in self.names and self.names[n][0] in ids:
                return f"[[{self.names[n][0]}]]\n"
        return ""

    def comment(self, node):
        text = node.astext()
        if not text.strip():
            return None
        lines = text.split("\n")
        if any("Copyright" in l for l in lines) and not any(COPYRIGHT in l for l in lines):
            last = max(i for i, l in enumerate(lines) if "Copyright" in l)
            indent = re.match(r"\s*", lines[last]).group(0)
            lines.insert(last + 1, indent + COPYRIGHT)
        return "\n".join(("// " + l).rstrip() for l in lines)

    def literal(self, node):
        classes = [c for c in node.get("classes", []) if c != "code"]
        text = node.astext()
        if "code" in node.get("classes", []):
            lang = classes[0] if classes else ""
            head = f"[source,{lang}]" if lang and lang != "text" else "[source]"
            return f"{self.anchor(node)}{head}\n----\n{text}\n----"
        return f"{self.anchor(node)}....\n{text}\n...."

    def list_(self, node, depth):
        marker = ("*" if isinstance(node, nodes.bullet_list) else ".") * depth
        out = []
        if isinstance(node, nodes.enumerated_list) and node.get("start", 1) != 1:
            out.append(f"[start={node['start']}]")
        for item in node.children:
            parts = []
            children = list(item.children)
            first = children[0] if children else None
            if isinstance(first, nodes.paragraph):
                parts.append(f"{marker} {protect_lines(Inline(self).render(first))}")
                rest = children[1:]
            else:
                parts.append(f"{marker} {{empty}}")
                rest = children
            for c in rest:
                if isinstance(c, (nodes.bullet_list, nodes.enumerated_list)):
                    parts.append(self.list_(c, depth + 1))
                elif isinstance(c, nodes.block_quote) and all(isinstance(g, (nodes.bullet_list, nodes.enumerated_list))
                                                                 for g in c.children):
                    for g in c.children:
                        parts.append(self.list_(g, depth + 1))
                else:
                    inner = []
                    self.block(c, inner, level=0)
                    for b in inner:
                        if b:
                            parts.append("+\n" + b)
            out.append("\n".join(parts))
        return "\n".join(out)

    def deflist(self, node):
        out = []
        for item in node.children:
            term = next(c for c in item.children if isinstance(c, nodes.term))
            definition = next(c for c in item.children if isinstance(c, nodes.definition))
            inner = []
            self.blocks(definition, inner, level=0)
            body = "\n+\n".join(b for b in inner if b)
            out.append(f"{Inline(self).render(term)}::\n{body}")
        return "\n".join(out)

    def figure(self, node):
        image = next(iter(node.findall(nodes.image)))
        cap = next(iter(node.findall(nodes.caption)), None)
        fid = image["ids"][0] if image.get("ids") else (node["ids"][0] if node.get("ids") else None)
        head = f"[[{fid}]]\n" if fid else ""
        if cap is not None:
            head += "." + Inline(self).render(cap).replace("\n", " ") + "\n"
        alt = image.get("alt", Path(image["uri"]).stem)
        attrs = [alt]
        if node.get("align"):
            attrs.append(f"align={node['align']}")
        for k in ("width", "height", "scale"):
            if image.get(k):
                attrs.append(f"{k}={image[k]}")
        legend = [c for c in node.children if isinstance(c, nodes.legend)]
        if legend:
            self.report.append(f"{self.current.name}: figure {fid} has a legend; converted after the image")
        out = head + f"image::{image_target(image['uri'])}[{','.join(attrs)}]"
        for lg in legend:
            inner = []
            self.blocks(lg, inner, level=0)
            out += "\n\n" + self.finish(inner)
        return out

    def table(self, node):
        title = next((c for c in node.children if isinstance(c, nodes.title)), None)
        tgroup = next(iter(node.findall(nodes.tgroup)))
        widths = [int(c["colwidth"]) for c in tgroup.findall(nodes.colspec)]
        head = ""
        if node.get("ids"):
            head += f"[[{node['ids'][0]}]]\n"
        if title is not None:
            head += "." + Inline(self).render(title).replace("\n", " ") + "\n"
        thead = next((c for c in tgroup.children if isinstance(c, nodes.thead)), None)
        tbody = next(c for c in tgroup.children if isinstance(c, nodes.tbody))
        opts = "header" if thead is not None else "noheader"
        head += f'[cols="{",".join(str(w) for w in widths)}",options="{opts}"]\n|==='
        rows = []
        if thead is not None:
            for i, row in enumerate(thead.children):
                rows.append(self.row(row, header_style=i > 0))
                if i == 0:
                    rows.append("")
        for row in tbody.children:
            rows.append(self.row(row))
        return head + "\n" + "\n".join(rows) + "\n|==="

    def row(self, row, header_style=False):
        cells = []
        for entry in row.children:
            spec = ""
            cs, rs = int(entry.get("morecols", 0)) + 1, int(entry.get("morerows", 0)) + 1
            if cs > 1 and rs > 1:
                spec = f"{cs}.{rs}+"
            elif cs > 1:
                spec = f"{cs}+"
            elif rs > 1:
                spec = f".{rs}+"
            body_blocks = [c for c in entry.children if not isinstance(c, nodes.system_message)]
            complex_ = any(not isinstance(c, nodes.paragraph) for c in body_blocks)
            if complex_:
                inner = []
                for c in body_blocks:
                    self.block(c, inner, level=0)
                text = self.finish(inner).rstrip("\n").replace("|", "\\|")
                style = "a"
            else:
                text = "\n\n".join(protect_lines(Inline(self, in_table=True).render(p)) for p in body_blocks)
                style = "h" if header_style else ""
            cells.append(f"{spec}{style}|{text}" if text else f"{spec}{style}|")
        return "\n".join(cells)


def main():
    argv, opts = sys.argv[1:], {"--master": "index", "--report": None, "--record": None}
    args = []
    while argv:
        a = argv.pop(0)
        if a in opts:
            opts[a] = argv.pop(0)
        else:
            args.append(a)
    if len(args) != 2:
        sys.exit(__doc__.split("\n\n")[1])
    conv = Converter(args[0], args[1], opts["--master"])
    report = conv.convert_all()
    text = "\n".join(report) + "\n"
    if opts["--report"]:
        Path(opts["--report"]).write_text(text)
    sys.stdout.write(text)
    if opts["--record"]:
        import buildrecord
        buildrecord.start(opts["--record"], args[0])


if __name__ == "__main__":
    main()
