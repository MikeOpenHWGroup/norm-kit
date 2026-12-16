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
"""Traceability view: one HTML page showing a source file's text with every norm rule of its norm rules file marked
on it.

    traceview.py <norm rules file> <spec_root> [--out <page.html>] [--master <book>] [--repo <owner/name>]
                 [--comparison <comparison.yaml>]
                 [--published <url template>]

The source (<spec_root>/<run.source>) is read through the project's block adapters (tools/docblocks.py for .rst,
tools/adocblocks.py for .adoc, with the book --master, default docs/source/index.adoc) and shown block by block, as
rendered text. Each quote of the norm rules file is highlighted where it occurs and labelled with its norm rule:
  a kept norm rule, an excluded norm rule (with its reason), a restatement of a norm rule, an assumption's clause.
Each norm rule has a card at the end of the page with its fields and links:
  - to its place in the published manual: --published is a URL with {stem} (the source file's name without suffix),
    {anchor} (the section's ID as written) and {id} (the same made into a docutils ID, as Sphinx publishes it), e.g.
      https://docs.openhwgroup.org/projects/cv32e40p-user-manual/en/latest/{stem}.html#{id}
  - to the quoted lines on GitHub, at run.spec_commit: given --repo, and only when run.spec_tree_clean is true (a
    permalink to any other tree, such as a generated tree recorded by run.spec_tree, would show different text).
The legend is a row of checkboxes, one per kind (kept norm rule, excluded norm rule, restatement, assumption clause,
norm rule tag): unticking one hides that kind's highlights, labels and cards (a small inline script; the choice is kept
in the reader's browser). Where quotes of several kinds overlap, the text is wrapped once per kind, the top kind
innermost, so the kind under a hidden one shows through. A "How to read this page" box follows the legend.
The page ends with the text no quote covers: every block, outside notes and headings, without a highlighted quote.
A quote that cannot be found in the rendered text is listed at the top. It is not an error in the norm rules file if
check_rules.py accepts it: a table row or diagram quoted in another form than the adapter's, for example, is not found.

Norm rule tags (AsciiDoc sources): every [[norm:...]] / [#norm:...]#...# norm rule tag of the source
(tools/normtags.py) is drawn on the text as a band, labelled with its name where it starts. A norm rule tag is placed by
position: each block's source, without norm rule tag markup, is found in normtags' flattened text of the file, and the
part of it a norm rule tag covers is mapped onto the block's rendered text. A norm rule tag that cannot be placed is
listed at the top. The label links to the norm rule tag's row in the norm rule tag table, and the row's name links back
to the label (id src-<name>).
--comparison <comparison.yaml> (tag-compare: its norm_rule_tags and norm_rules_without_norm_rule_tags) adds each
norm rule tag's relation and note, the norm rule tags on each norm rule's card, and the kept norm rules no norm rule tag
covers.
--out defaults to tmp/traceview/<stem>.html in the project.
"""
import difflib
import html
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import normtags  # noqa: E402
import reanchor  # noqa: E402
from projectroot import ROOT as PROJECT  # noqa: E402

KIND_ORDER = {"rule": 0, "excluded": 1, "restatement": 2, "clause": 3}


def make_id(anchor):
    from docutils.nodes import make_id as docutils_id
    return docutils_id(anchor)


def quote_list(doc):
    """Every quote: dict(id of its norm rule or assumption, kind, the quote mapping, the norm rule or assumption)."""
    out = []
    for r in doc.get("norm_rules") or []:
        rid = r["norm_rule_id"]
        out.append({"id": rid, "kind": "excluded" if r.get("excluded") else "rule", "q": r, "rule": r})
        for q in r.get("restatements") or []:
            out.append({"id": rid, "kind": "restatement", "q": q, "rule": r})
        for n, q in enumerate(r.get("parts") or [], 1):           # a lead-in's list items (norm-rules 0.18)
            out.append({"id": rid, "kind": "excluded" if r.get("excluded") or q.get("configs") == [] else "rule",
                        "q": dict(q, location=r.get("location")), "rule": r, "part": n})
    for a in doc.get("assumptions") or []:
        if isinstance(a.get("clause"), dict):
            out.append({"id": a["assumption_id"], "kind": "clause", "q": a["clause"], "rule": a})
    return out


def place(quote, blocks):
    """(block index, start, end) of the quote in its block's rendered text, or None."""
    q = quote["q"]
    target = reanchor.flat(q.get("text_rendered", ""))
    anchor = reanchor.anchor_of(q.get("location"))
    row = re.search(r", row (.+)$", q.get("location", ""))
    hits = [i for i, b in enumerate(blocks) if target and target in b["display"]]
    if not hits:
        return None

    def score(i):
        b = blocks[i]
        first_cell = b["display"].split(" | ")[0]
        return (b["anchor"] == anchor, bool(row) and row.group(1).strip("`") in first_cell.replace("`", ""))
    best = max(hits, key=score)                                      # max keeps the first of equal scores
    start = blocks[best]["display"].find(target)
    return best, start, start + len(target)


def pieces(b):
    """[(flat source without norm rule tag markup, offset in the block's display text, display text)]: one per table cell."""
    if b["kind"] in ("table_header", "table_row") and b.get("cells"):
        out, pos = [], 0
        for src, disp in zip(b["cells"], b["display"].split(" | ")):
            out.append((reanchor.flat(normtags.strip_norm_tags(src)), pos, disp))
            pos += len(disp) + 3
        return out
    return [(reanchor.flat(normtags.strip_norm_tags(b["source"])), 0, b["display"])]


def to_display(src, disp, start, end):
    """Map src[start:end] onto disp, through the characters the two have in common."""
    pairs = [(m.a + k, m.b + k) for m in difflib.SequenceMatcher(None, src, disp, autojunk=False).get_matching_blocks()
             for k in range(m.size)]
    inside = [d for s, d in pairs if start <= s < end]
    return (inside[0], inside[-1] + 1) if inside else None


def place_tags(blocks, raw):
    """({block index: [norm rule tag marks in display coordinates]}, [norm rule tags that could not be placed],
    [all norm rule tags])."""
    src = normtags.Source(raw)
    tags = [dict(t, name=t["name"].removeprefix("norm:")) for t in src.tags]     # as the comparison names them
    marks, placed, cursor = {}, set(), 0
    for i, b in enumerate(blocks):
        for text, offset, disp in pieces(b):
            if not text:
                continue
            at = src.flat.find(text, cursor)
            if at < 0:
                continue
            cursor = at + len(text)
            for t in tags:
                s, e = max(t["start"], at), min(t["end"], cursor)
                if s >= e:
                    continue
                span = to_display(text, disp, s - at, e - at)
                if span is None:
                    continue
                marks.setdefault(i, []).append({"tag": t["name"], "start": offset + span[0], "end": offset + span[1],
                                                "first": t["name"] not in placed})
                placed.add(t["name"])
    return marks, [t for t in tags if t["name"] not in placed], tags


def tag_chip(name, info):
    rel = (info or {}).get("relation")
    title = f"norm:{name}" + (f" ({rel})" if rel else "")
    # id src-<name>: where the norm rule tag starts in the text, the target of its row in the norm rule tag table
    return f'<a class="tagname" id="src-{html.escape(name)}" href="#tag-{html.escape(name)}" ' \
           f'title="{html.escape(title)}">' \
           f'norm:{html.escape(name)}</a>'


def segments(text, marks, cuts=()):
    """Split text at every mark boundary and cut: [(start, end, [marks covering it])]."""
    points = sorted({0, len(text), *cuts, *(m["start"] for m in marks), *(m["end"] for m in marks)})
    return [(a, b, [m for m in marks if m["start"] <= a and b <= m["end"]]) for a, b in zip(points, points[1:])
            if a < b]


def chip(m):
    label = m["id"] if m["kind"] != "clause" else m["id"].rsplit("-", 1)[1]
    if m.get("part"):
        label += f" #{m['part']}"
    excl = m["rule"].get("excluded") or ("configs: [] (no verified configuration)" if m.get("part") else None)
    title = {"rule": m["q"].get("strength") or m["rule"].get("strength", ""), "excluded": f"excluded: {excl}",
             "restatement": "restatement", "clause": "assumption clause"}[m["kind"]]
    return f'<a class="chip {m["kind"]}" href="#{html.escape(m["id"])}" title="{html.escape(title)}">' \
           f'{html.escape(label)}</a>'


def render_text(text, marks, start=0, end=None, tags=(), tag_info=None):
    """HTML of text[start:end] with its marks highlighted and a chip after each quote that ends inside it;
    norm rule tags (marks with a "tag" name) are drawn as a band, with the norm rule tag's name where it starts."""
    end = len(text) if end is None else end
    code = [(m.start(), m.end()) for m in re.finditer(r"`[^`]+`", text)]       # `x` is how the adapters show code
    cuts = {start, end, *(p for s, e in code for p in (s, s + 1, e - 1, e)),
            *(p for t in tags for p in (t["start"], t["end"]))}
    out = []
    for a, b, cover in segments(text, marks, cuts):
        if a < start or b > end:
            continue
        out += [tag_chip(t["tag"], (tag_info or {}).get(t["tag"])) for t in tags if t["start"] == a and t["first"]]
        piece = html.escape(text[a:b])
        if any(a == s or a == e - 1 for s, e in code) and b - a == 1:
            piece = ""                                                       # the backtick itself
        elif any(s < a and b < e for s, e in code):
            piece = f"<code>{piece}</code>"
        if piece and any(t["start"] <= a and b <= t["end"] for t in tags):
            piece = f'<span class="t">{piece}</span>'
        if cover and piece:
            # one span per kind that covers the piece, the top kind innermost, so that switching a kind off on the
            # page shows the kind under it
            for kind in sorted({m["kind"] for m in cover}, key=KIND_ORDER.get):
                piece = f'<span class="q {kind}">{piece}</span>'
        out.append(piece)
        out += [chip(m) for m in marks if m["end"] == b]
    return "".join(out)


def render_block(b, marks, tags=(), tag_info=None):
    text = b["display"]
    if b["kind"] in ("table_header", "table_row"):
        cells, pos = [], 0
        for cell in text.split(" | "):
            cells.append(render_text(text, marks, pos, pos + len(cell), tags, tag_info))
            pos += len(cell) + 3
        tag = "th" if b["kind"] == "table_header" else "td"
        return "<tr>" + "".join(f"<{tag}>{c}</{tag}>" for c in cells) + "</tr>"
    body = render_text(text, marks, tags=tags, tag_info=tag_info)
    if b["kind"] == "heading":
        return f'<h2 id="sec-{html.escape(b["anchor"])}">{body} <span class="anchor">§ {html.escape(b["anchor"])}' \
               f'</span></h2>'
    if b["kind"] == "code":
        return f"<pre>{html.escape(b['source'])}</pre>"
    if b["kind"] == "list_item":
        return f"<li>{body}</li>"
    if b["kind"] in ("table_caption", "figure_caption"):
        return f'<p class="caption">{body}</p>'
    if b["kind"] == "term":
        return f'<p class="term">{body}</p>'
    return f"<p>{body}</p>"


def body_html(blocks, marks_by_block, tags_by_block=None, tag_info=None):
    out, open_tag, note = [], None, None
    for i, b in enumerate(blocks):
        want = {"list_item": "ul", "table_header": "table", "table_row": "table"}.get(b["kind"])
        container = b.get("container") if b["informative"] else None
        if want != open_tag or container != note:
            if open_tag:
                out.append(f"</{open_tag}>")
            if container != note:
                if note:
                    out.append("</div>")
                if container:
                    out.append(f'<div class="note"><div class="note-kind">{html.escape(container)}</div>')
                note = container
            if want:
                out.append(f"<{want}>")
            open_tag = want
        out.append(f'<div id="b{i}" class="blk">' if not want else "")
        out.append(render_block(b, marks_by_block.get(i, []), (tags_by_block or {}).get(i, []), tag_info))
        out.append("</div>" if not want else "")
    if open_tag:
        out.append(f"</{open_tag}>")
    if note:
        out.append("</div>")
    return "\n".join(x for x in out if x)


def rule_card(m, run, source, blocks, where, links, rule_tags=None):
    r = m["rule"]
    fields = ["strength", "keyword", "derivation", "subject", "condition", "configs", "applies_to", "excluded", "flags",
              "interpretation", "note"] if m["kind"] != "clause" else ["ambiguity", "assumed_reading", "question",
                                                                          "review"]
    rows = "".join(f"<tr><th>{f}</th><td>{html.escape(str(r[f]))}</td></tr>" for f in fields if f in r)
    if r.get("parts") and m["kind"] != "clause":
        items = "".join(f"<li>{render_text(p['text_rendered'], [])}"
                        + "".join(f' <span class="meta">{k}: {html.escape(str(p[k]))}</span>'
                                  for k in ("subject", "condition", "strength", "applies_to", "configs", "note") if k in p)
                        + "</li>" for p in r["parts"])
        rows += f"<tr><th>parts</th><td><ol>{items}</ol></td></tr>"
    if rule_tags is not None and m["kind"] != "clause":
        tagged = rule_tags.get(m["id"], [])
        cell = ", ".join(f'<a href="#tag-{html.escape(n)}">norm:{html.escape(n)}</a> ({html.escape(rel)})'
                         for n, rel in tagged) or ('<span class="missing">no norm rule tag</span>' if not r.get("excluded")
                                                   else "none (excluded)")
        rows = f"<tr><th>norm rule tags</th><td>{cell}</td></tr>" + rows
    nav = []
    if where is not None:
        b = blocks[where]
        nav.append(f'<a href="#b{where}">in the text</a>')
        if links.get("published"):
            url = links["published"].format(stem=Path(source).stem, anchor=b["anchor"], id=make_id(b["anchor"]))
            nav.append(f'<a href="{html.escape(url)}">published manual</a>')
        if links.get("repo") and run.get("spec_tree_clean") is True and b.get("line"):
            url = f"https://github.com/{links['repo']}/blob/{run['spec_commit']}/{source}#L{b['line']}"
            nav.append(f'<a href="{html.escape(url)}">GitHub, at {run["spec_commit"][:8]}</a>')
    else:
        nav.append('<span class="missing">not found in the source</span>')
    cls = m["kind"] if m["kind"] in ("rule", "excluded") else "clause"
    text = r["text_rendered"] if m["kind"] != "clause" else r["clause"]["text_rendered"]
    return (f'<div class="card {cls}" id="{html.escape(m["id"])}"><div class="card-head">'
            f'<span class="rid">{html.escape(m["id"])}</span> {" · ".join(nav)}</div>'
            f'<blockquote>{render_text(text, [])}</blockquote><table class="fields">{rows}</table></div>')


def tags_section(all_tags, unplaced, tag_info, comparison):
    """The list of norm rule tags (with the comparison's relation, norm rules and note), and the kept norm rules no
    norm rule tag covers."""
    if not all_tags:
        return ""
    rows = []
    for t in all_tags:
        info = tag_info.get(t["name"]) or {}
        rel = info.get("relation_override") or info.get("relation", "")
        rules = ", ".join(f'<a href="#{html.escape(r)}">{html.escape(r)}</a>' for r in info.get("norm_rule_ids") or [])
        name = f'<code>norm:{html.escape(t["name"])}</code>'
        if t in unplaced:
            cell = f'{name} <span class="missing">not placed on the text</span>'
        else:
            cell = f'<a href="#src-{html.escape(t["name"])}" title="where it starts in the text">{name}</a>'
        rows.append(f'<tr id="tag-{html.escape(t["name"])}"><td>{cell}</td>'
                    f'<td>{html.escape(t["form"])}</td>' +
                    (f'<td>{html.escape(rel)}</td><td>{rules}</td><td>{html.escape(info.get("note") or "")}</td>'
                     if comparison else "") + "</tr>")
    head = "<tr><th>Norm rule tag</th><th>Form</th>" + \
        ("<th>Relation</th><th>Norm rule IDs</th><th>Note</th>" if comparison else "") + "</tr>"
    out = f'<h2 id="tags">Norm rule tags</h2><table class="tagtable">{head}{"".join(rows)}</table>'
    if comparison:
        kept = [r for r in comparison.get("norm_rules_without_norm_rule_tags") or [] if not r.get("excluded")]
        out += '<h2 id="untagged">Kept norm rules no norm rule tag covers</h2>'
        out += ("<ul>" + "".join(f'<li><a href="#{html.escape(r["norm_rule_id"])}">{html.escape(r["norm_rule_id"])}</a> '
                                 f'{html.escape(r.get("note") or "")}</li>' for r in kept) + "</ul>") if kept else \
            '<p class="meta">None: every kept norm rule is covered by a norm rule tag.</p>'
    return out


def page(doc, blocks, rules_path, spec_root, links, raw=None, comparison=None):
    run = doc.get("run") or {}
    source = run.get("source", "")
    quotes = quote_list(doc)
    tags_by_block, unplaced, all_tags = place_tags(blocks, raw) if raw is not None else ({}, [], [])
    tag_info = {t["norm_rule_tag"]: t for t in (comparison or {}).get("norm_rule_tags") or []}
    rule_tags = None
    if comparison:
        rule_tags = {}
        for t in comparison.get("norm_rule_tags") or []:
            for r in t.get("norm_rule_ids") or []:
                rule_tags.setdefault(r, []).append((t["norm_rule_tag"], t.get("relation_override") or t["relation"]))
    marks_by_block, where_by_quote, missing = {}, {}, []
    for n, m in enumerate(quotes):
        found = place(m, blocks)
        if found is None:
            missing.append(m)
            continue
        i, s, e = found
        marks_by_block.setdefault(i, []).append(dict(m, start=s, end=e))
        where_by_quote[n] = i
    uncovered = [i for i, b in enumerate(blocks) if i not in marks_by_block and b["kind"] != "heading"
                 and not b["informative"]]
    rules = doc.get("norm_rules") or []
    kept = sum(1 for r in rules if not r.get("excluded"))
    cards = [rule_card(m, run, source, blocks, where_by_quote.get(n), links, rule_tags)
             for n, m in enumerate(quotes) if m["kind"] in ("rule", "excluded", "clause") and not m.get("part")]
    unplaced_html = "".join(f"<li><code>norm:{html.escape(t['name'])}</code>: {html.escape(t['text'])}</li>"
                            for t in unplaced)
    missing_html = "".join(f"<li>{html.escape(m['id'])} ({m['kind']}): {html.escape(m['q'].get('text_rendered', ''))}"
                           f"</li>" for m in missing)
    uncovered_html = "".join(f'<li><a href="#b{i}">§ {html.escape(blocks[i]["anchor"])}</a> '
                             f'{render_text(blocks[i]["display"], [])}</li>' for i in uncovered)
    counts = (f'{len(all_tags)} norm rule tags (<a href="#tags">list</a>) · ' if all_tags else "") + \
        f'{len(uncovered)} blocks with no quote (<a href="#uncovered">list</a>) · <a href="#rules">norm rule cards</a>'
    tree = run.get("spec_tree") or {}
    commit = run.get("spec_commit") or tree.get("base_commit") or ""
    state = "" if run.get("spec_tree_clean") is True else \
        " (a generated tree built from this commit)" if tree else " (the tree differed from this commit)"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Norm rules on {html.escape(Path(source).name)}</title>
<style>
:root {{
  --bg: #fdfcfa; --fg: #1f2328; --muted: #646b73; --line: #d9d5cc; --panel: #f3f1ec;
  --rule: #fde68a; --rule-edge: #b7791f; --excl: #e5e7eb; --excl-edge: #6b7280;
  --rest: #dbeafe; --rest-edge: #2563eb; --clause: #fce7f3; --clause-edge: #be185d; --link: #0b5cad;
  --tag: #0f766e;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    --bg: #16181b; --fg: #e6e6e3; --muted: #9aa1a8; --line: #33373c; --panel: #1f2226;
    --rule: #5c4813; --rule-edge: #e0b252; --excl: #34383d; --excl-edge: #9ca3af;
    --rest: #1e3a5f; --rest-edge: #7fb0f5; --clause: #4a1f36; --clause-edge: #f08bbd; --link: #7fb0f5;
    --tag: #5eead4; color-scheme: dark;
  }}
}}
:root[data-theme="dark"] {{
  --bg: #16181b; --fg: #e6e6e3; --muted: #9aa1a8; --line: #33373c; --panel: #1f2226;
  --rule: #5c4813; --rule-edge: #e0b252; --excl: #34383d; --excl-edge: #9ca3af;
  --rest: #1e3a5f; --rest-edge: #7fb0f5; --clause: #4a1f36; --clause-edge: #f08bbd; --link: #7fb0f5;
  --tag: #5eead4; color-scheme: dark;
}}
body {{ background: var(--bg); color: var(--fg); font: 16px/1.6 system-ui, sans-serif; margin: 0; }}
main {{ max-width: 52rem; margin: 0 auto; padding-block: 1.5rem 4rem;
        padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }}
.blk, li, td {{ overflow-wrap: anywhere; }}
a {{ color: var(--link); }}
h1 {{ font-size: 1.5rem; margin-bottom: .25rem; }}
h2 {{ font-size: 1.2rem; margin-top: 2rem; border-bottom: 1px solid var(--line); }}
.anchor, .meta, .caption {{ color: var(--muted); font-size: .85rem; font-weight: normal; }}
code {{ font-family: ui-monospace, monospace; font-size: .9em; }}
pre {{ background: var(--panel); padding: .75rem; overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; margin: .5rem 0; display: block; overflow-x: auto; }}
th, td {{ border: 1px solid var(--line); padding: .3rem .5rem; vertical-align: top; text-align: left; }}
.note {{ border-left: 3px solid var(--muted); background: var(--panel); padding: .25rem .75rem; margin: 1rem 0; }}
.note-kind {{ color: var(--muted); font-size: .8rem; text-transform: uppercase; letter-spacing: .05em; }}
.q {{ border-radius: 2px; padding: 0 1px; }} .q .q {{ padding: 0; }}
.q.rule, .swatch.rule {{ background: var(--rule); box-shadow: inset 0 -2px var(--rule-edge); }}
.q.excluded, .swatch.excluded {{ background: var(--excl); box-shadow: inset 0 -2px var(--excl-edge); }}
.q.restatement, .swatch.restatement {{ background: var(--rest); box-shadow: inset 0 -2px var(--rest-edge); }}
.q.clause, .swatch.clause {{ background: var(--clause); box-shadow: inset 0 -2px var(--clause-edge); }}
.chip {{ font: 600 .68rem/1 ui-monospace, monospace; vertical-align: super; margin-left: 2px; padding: 1px 3px;
        border-radius: 3px; text-decoration: none; border: 1px solid; white-space: nowrap; }}
.chip.rule {{ color: var(--rule-edge); }} .chip.excluded {{ color: var(--excl-edge); }}
.chip.restatement {{ color: var(--rest-edge); }} .chip.clause {{ color: var(--clause-edge); }}
.swatch {{ border-radius: 2px; padding: 0 3px; }}
.swatch.tag {{ border-top: 2px solid var(--tag); border-bottom: 2px solid var(--tag); }}
.legend {{ border: 1px solid var(--line); border-radius: 4px; padding: .4rem .75rem .5rem; margin: 1rem 0 .5rem;
           display: flex; flex-wrap: wrap; align-items: center; gap: .35rem 1rem; font-size: .9rem; }}
.legend legend {{ color: var(--muted); font-size: .8rem; padding: 0 .25rem; }}
.legend label {{ display: inline-flex; align-items: center; gap: .35rem; cursor: pointer; }}
.legend input {{ margin: 0; accent-color: var(--link); }}
.legend input:focus-visible {{ outline: 2px solid var(--link); outline-offset: 2px; }}
.legend .all {{ display: inline-flex; gap: .4rem; margin-left: auto; }}
.legend button {{ font: inherit; font-size: .8rem; color: var(--link); background: none; border: 1px solid var(--line);
                  border-radius: 3px; padding: 0 .5rem; cursor: pointer; }}
.help {{ background: var(--panel); border-radius: 4px; padding: .4rem .75rem; margin: .5rem 0 1rem; font-size: .9rem; }}
.help summary {{ cursor: pointer; font-weight: 600; }} .help ul {{ margin: .4rem 0 .2rem; padding-left: 1.2rem; }}
main.off-rule .q.rule, main.off-excluded .q.excluded, main.off-restatement .q.restatement,
main.off-clause .q.clause {{ background: transparent; box-shadow: none; }}
main.off-rule .chip.rule, main.off-excluded .chip.excluded, main.off-restatement .chip.restatement,
main.off-clause .chip.clause, main.off-rule .card.rule, main.off-excluded .card.excluded,
main.off-clause .card.clause, main.off-tag .tagname {{ display: none; }}
main.off-tag .t {{ border-color: transparent; }}
.card {{ border: 1px solid var(--line); border-left: 4px solid var(--rule-edge); padding: .5rem .75rem;
         margin: .75rem 0; scroll-margin-top: 1rem; }}
.card.excluded {{ border-left-color: var(--excl-edge); }} .card.clause {{ border-left-color: var(--clause-edge); }}
.card-head {{ font-size: .85rem; }} .rid {{ font: 600 .9rem ui-monospace, monospace; margin-right: .5rem; }}
.card blockquote {{ margin: .4rem 0; }}
.fields {{ font-size: .85rem; }} .fields th {{ width: 9rem; color: var(--muted); font-weight: normal; }}
.blk {{ scroll-margin-top: 1rem; }} .blk:target, tr:target {{ outline: 2px solid var(--link); }}
.missing {{ color: #c0392b; }}
.t {{ border-top: 2px solid var(--tag); border-bottom: 2px solid var(--tag); padding: 1px 0; }}
.tagname {{ font: 600 .68rem/1 ui-monospace, monospace; color: var(--tag); border: 1px dashed var(--tag);
           border-radius: 3px; padding: 1px 3px; margin-right: 3px; text-decoration: none; vertical-align: super;
           white-space: nowrap; }}
.tagtable {{ font-size: .85rem; }} .tagtable code {{ white-space: nowrap; }} tr:target {{ outline: 2px solid var(--link); }}
</style>
</head>
<body>
<main>
<h1>Norm rules on {html.escape(source)}</h1>
<p class="meta">{html.escape(str(rules_path))}: {len(rules)} norm rules ({kept} kept, {len(rules) - kept} excluded),
{len(doc.get("assumptions") or [])} assumptions. Source: {html.escape(str(spec_root))} at {html.escape(commit[:12])}{state}.</p>
<fieldset class="legend"><legend>Show</legend>
<label><input type="checkbox" id="show-rule" data-kind="rule" checked> <span class="swatch rule">kept norm rule</span></label>
<label><input type="checkbox" id="show-excluded" data-kind="excluded" checked> <span class="swatch excluded">excluded norm rule</span></label>
<label><input type="checkbox" id="show-restatement" data-kind="restatement" checked> <span class="swatch restatement">restatement</span></label>
<label><input type="checkbox" id="show-clause" data-kind="clause" checked> <span class="swatch clause">assumption clause</span></label>
<label><input type="checkbox" id="show-tag" data-kind="tag" checked> <span class="swatch tag">norm rule tag</span></label>
<span class="all"><button type="button" data-show="all">All</button><button type="button" data-show="none">None</button></span>
</fieldset>
<details class="help" id="help" open><summary>How to read this page</summary><ul>
<li>The text is the source file. A coloured background marks a quote of the norm rules file, in the colour of its kind;
a band above and below marks the text a norm rule tag covers, with the norm rule tag's name where it starts.</li>
<li>The small label after a quote names its norm rule (or assumption); select it to go to that norm rule's card below,
which holds the norm rule's fields, its norm rule tags and links back to the text.</li>
<li>Untick a kind under <em>Show</em> to hide it, on the text and among the cards; where quotes overlap, the kind under
it shows through. The page remembers your choice in this browser.</li></ul></details>
<p class="meta">{counts}</p>
{f'<h2>Quotes not found in the source</h2><ul class="missing">{missing_html}</ul>' if missing else ''}
{f'<h2>Norm rule tags not placed on the text</h2><ul class="missing">{unplaced_html}</ul>' if unplaced else ''}
{body_html(blocks, marks_by_block, tags_by_block, tag_info)}
<h2 id="rules">Norm rules and assumptions</h2>
{"".join(cards)}
{tags_section(all_tags, unplaced, tag_info, comparison)}
<h2 id="uncovered">Text no quote covers</h2>
<p class="meta">Blocks outside notes and headings in which no norm rule, restatement or clause was found.</p>
<ul>{uncovered_html}</ul>
</main>
<script>
(function () {{
  var main = document.querySelector("main");
  var boxes = Array.prototype.slice.call(document.querySelectorAll(".legend input[data-kind]"));
  var help = document.getElementById("help");
  function load(key) {{ try {{ return window.localStorage.getItem(key); }} catch (e) {{ return null; }} }}
  function save(key, value) {{ try {{ window.localStorage.setItem(key, value); }} catch (e) {{}} }}
  function apply() {{
    var off = [];
    boxes.forEach(function (b) {{
      main.classList.toggle("off-" + b.dataset.kind, !b.checked);
      if (!b.checked) off.push(b.dataset.kind);
    }});
    save("traceview-off", off.join(" "));
  }}
  var off = (load("traceview-off") || "").split(" ");
  boxes.forEach(function (b) {{
    if (off.indexOf(b.dataset.kind) >= 0) b.checked = false;
    b.addEventListener("change", apply);
  }});
  Array.prototype.forEach.call(document.querySelectorAll(".legend button[data-show]"), function (button) {{
    button.addEventListener("click", function () {{
      boxes.forEach(function (b) {{ b.checked = button.dataset.show === "all"; }});
      apply();
    }});
  }});
  if (load("traceview-help") === "closed") help.open = false;
  help.addEventListener("toggle", function () {{ save("traceview-help", help.open ? "open" : "closed"); }});
  apply();
}})();
</script>
</body>
</html>
"""


def main():
    argv = sys.argv[1:]
    opts = {"--out": None, "--master": "docs/source/index.adoc", "--repo": None, "--published": None,
            "--comparison": None}
    pos = []
    while argv:
        a = argv.pop(0)
        if a in opts:
            opts[a] = argv.pop(0)
        else:
            pos.append(a)
    if len(pos) != 2:
        sys.exit(__doc__.split("\n\n")[1])
    rules_path, spec_root = Path(pos[0]), Path(pos[1])
    doc = yaml.safe_load(rules_path.read_text())
    source = doc["run"]["source"]
    blocks = reanchor.read_blocks(spec_root, source, opts["--master"])
    for b in blocks:
        b["display"] = reanchor.flat(b["text"])
    out = Path(opts["--out"] or PROJECT / "tmp" / "traceview" / f"{Path(source).stem}.html")
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = (spec_root / source).read_text() if source.endswith(".adoc") else None     # norm rule tags: AsciiDoc only
    comparison = yaml.safe_load(Path(opts["--comparison"]).read_text()) if opts["--comparison"] else None
    out.write_text(page(doc, blocks, rules_path, spec_root, {"repo": opts["--repo"], "published": opts["--published"]},
                        raw, comparison))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
