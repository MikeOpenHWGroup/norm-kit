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
"""An HTML page of a DV plan (dv-plan 0.8 and later), for review and for the engineers who implement it.

    dvplanview.py <dvplan.yaml> [--root <project root>] [--out <dir>] [--traceview <traceview.html>]
                  [--title <title>] [--artifact]

Reads the DV plan and the norm rules file and comparison its run: block names, and writes <out>/index.html
(default tmp/dvplanview/<stem>/). With --traceview, the chapter's traceview (tools/traceview.py) is copied next to it as
traceview.html, and each norm rule tag on the page links to where it starts there (traceview.html#src-<name>);
a norm rule tag with no such anchor in the traceview is reported. The page has:
  - a summary: counts of DV items by role, priority and testbench component, and the properties with their directives;
  - by norm rule tag, in the order of the source: one row per norm rule tag (or kept norm rule without one), one
    column per testbench component the plan uses, grouped as stimulus, constraints, checks, properties and coverage,
    each cell naming the DV items;
  - by feature: one card per DV item with its role, priority, norm rule tags and norm rule IDs, its entries grouped by
    component, and the text of its norm rules (collapsed);
  - the excluded norm rules with their reasons, do_not_compare, plan assumptions and open dependencies;
  - filters for role, priority and component (kept in the reader's browser).
check_dvplan.py is run on the plan; if it fails, the page still renders, with its errors at the top.
--artifact writes the page without the document skeleton, as the Artifact tool wraps it; traceview.html is always a
whole document.
"""
import html
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
from projectroot import ROOT  # noqa: E402

CHECKER = Path(__file__).resolve().with_name("check_dvplan.py")
GROUPS = (("stimulus", "Stimulus"), ("constraints", "Constraints"), ("checks", "Checks"),
          ("properties", "Properties"), ("coverage", "Coverage"))
ROLES = ("check", "constraint", "scenario")
PRIORITIES = ("high", "medium", "low")
SRC_RX = re.compile(r'id="src-([^"]+)"')


def esc(value):
    return html.escape(str(value))


def run_check(plan_path, root):
    """(exit status, error lines) of check_dvplan.py on the plan."""
    p = subprocess.run([sys.executable, "-I", str(CHECKER), str(plan_path), str(root)], capture_output=True, text=True)
    return p.returncode, [line[len("ERROR: "):] for line in p.stdout.splitlines() if line.startswith("ERROR: ")]


def traceview_anchors(text):
    """The norm rule tag names a traceview page has a src-<name> anchor for."""
    return set(SRC_RX.findall(text))


def item_list(plan):
    return [(f, i) for f in plan.get("features") or [] for i in f.get("items") or [] if not i.get("withdrawn")]


def components_of(item, group):
    """The testbench components (or, for properties, the property names) an item names in one group."""
    if group == "properties":
        return [p.get("name") for p in item.get("properties") or []]
    return [e.get("component") for e in item.get(group) or [] if isinstance(e, dict)]


def used_columns(items):
    """{group: [component, ...]} in first-use order, for the groups the plan uses."""
    cols = {}
    for group, _ in GROUPS:
        seen = []
        for _, item in items:
            for c in components_of(item, group):
                if group == "properties":
                    c = "properties"
                if c and c not in seen:
                    seen.append(c)
        if seen:
            cols[group] = seen
    return cols


def short(iid):
    return iid.rsplit("-", 1)[-1]


def tag_link(name, anchors, linked):
    label = f'<code class="tag">norm:{esc(name)}</code>'
    if linked and (anchors is None or name in anchors):
        return f'<a class="taglink" href="traceview.html#src-{esc(name)}" title="Where it starts in the traceview">' \
               f'{label}</a>'
    return label


def pill(kind, value):
    return f'<span class="pill {kind}-{esc(value)}">{esc(value)}</span>'


def comp_chip(group, component):
    return f'<span class="comp g-{group}">{esc(component)}</span>'


def item_classes(item, cols):
    cls = [f"role-{item.get('role')}", f"prio-{item.get('priority')}"]
    return " ".join(cls)


def matrix(rows, items, cols, anchors, linked):
    by_rule = {}
    for _, item in items:
        for rid in item.get("norm_rule_ids") or []:
            by_rule.setdefault(rid, []).append(item)
    head1 = '<th rowspan="2">Norm rule tag</th>' + "".join(
        f'<th colspan="{len(cols[g])}" class="g-{g}">{label}</th>' for g, label in GROUPS if g in cols)
    head2 = "".join(f'<th class="g-{g} c-{esc(c)}">{esc(c)}</th>' for g, _ in GROUPS if g in cols for c in cols[g])
    body = []
    for label, rids in rows:
        its = []
        for rid in rids:
            for it in by_rule.get(rid, []):
                if it not in its:
                    its.append(it)
        cells = []
        for g, _ in GROUPS:
            for c in cols.get(g, []):
                hits = [it for it in its if (c == "properties" and it.get("properties")) or
                        (c != "properties" and c in components_of(it, g))]
                links = " ".join(f'<a class="ilink {item_classes(it, cols)}" href="#{esc(it["item_id"])}" '
                                 f'title="{esc(it["title"])}">{esc(short(it["item_id"]))}</a>' for it in hits)
                cells.append(f'<td class="g-{g} c-{esc(c)}">{links}</td>')
        first = label if label.startswith("<") else f'<code>{esc(label)}</code>'
        ids = "<br>".join(f'<a class="rid" href="#{esc(r)}">{esc(r)}</a>' for r in rids)
        body.append(f'<tr><th class="rowhead">{first}<div class="rids">{ids}</div></th>{"".join(cells)}</tr>')
    return (f'<div class="scroll"><table class="matrix"><thead><tr>{head1}</tr><tr>{head2}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>')


def entry_list(group, entries):
    out = []
    for e in entries:
        if not isinstance(e, dict):
            out.append(f"<li>{esc(e)}</li>")
            continue
        extra = ""
        if e.get("violates"):
            extra = '<div class="violates">Knowingly breaks ' + ", ".join(
                f'<a href="#{esc(r)}">{esc(r)}</a>' for r in e["violates"]) + "</div>"
        out.append(f'<li class="e c-{esc(e.get("component"))}">{comp_chip(group, e.get("component"))} '
                   f'<span>{esc(e.get("what", ""))}</span>{extra}</li>')
    return f'<ul class="entries">{"".join(out)}</ul>'


def card(item, rules, anchors, linked):
    iid = item["item_id"]
    parts = [f'<article class="card {item_classes(item, None)}" id="{esc(iid)}">',
             f'<header><span class="iid">{esc(iid)}</span> {pill("role", item.get("role"))} '
             f'{pill("prio", item.get("priority"))}<h4>{esc(item.get("title", ""))}</h4></header>',
             '<div class="traces">' + " ".join(tag_link(t, anchors, linked) for t in item.get("norm_rule_tags") or [])
             + '<span class="ids">' + ", ".join(f'<a href="#{esc(r)}">{esc(r)}</a>'
                                                for r in item.get("norm_rule_ids") or []) + "</span></div>",
             f'<p>{esc(item.get("description", ""))}</p>']
    origin = ", ".join(item.get("origin") or [])
    basis = ", ".join(item.get("basis_assumption_ids") or [])
    meta = f"Origin: {esc(origin)}" + (f" · based on {esc(basis)}" if basis else "")
    parts.append(f'<p class="meta">{meta}</p>')
    if item.get("origin_note"):
        parts.append(f'<p class="note">{esc(item["origin_note"])}</p>')
    for group, label in GROUPS:
        if group == "properties":
            props = item.get("properties") or []
            if props:
                lis = "".join(f'<li class="e c-properties"><code class="pname">{esc(p.get("name"))}</code> '
                              + " ".join(pill("dir", d) for d in p.get("directives") or [])
                              + f' <span>{esc(p.get("abstract_description", ""))}</span></li>' for p in props)
                parts.append(f'<h5 class="g-{group}">{label}</h5><ul class="entries">{lis}</ul>')
            continue
        entries = item.get(group) or []
        if group == "coverage":
            if entries:
                lis = []
                for c in entries:
                    if not isinstance(c, dict):
                        lis.append(f"<li>{esc(c)}</li>")
                        continue
                    points = "".join(f"<li><code>{esc(p)}</code></li>" for p in c.get("coverpoints") or [])
                    crosses = "".join(f"<li>{esc(x)}</li>" for x in c.get("crosses") or [])
                    lis.append(f'<li class="e c-{esc(c.get("component"))}">{comp_chip(group, c.get("component"))} '
                               f'<code class="cg">{esc(c.get("covergroup"))}</code><ul class="points">{points}</ul>'
                               + (f'<div class="crosses">Crosses</div><ul class="points">{crosses}</ul>'
                                  if crosses else "") + "</li>")
                parts.append(f'<h5 class="g-{group}">{label}</h5><ul class="entries">{"".join(lis)}</ul>')
            continue
        if entries:
            parts.append(f'<h5 class="g-{group}">{label}</h5>{entry_list(group, entries)}')
        elif group == "checks" and item.get("role") == "scenario":
            parts.append(f'<h5 class="g-{group}">{label}</h5><p class="meta">None of its own: a scenario, whose '
                         "checks are those of the norm rules it exercises.</p>")
    texts = []
    for rid in item.get("norm_rule_ids") or []:
        r = rules.get(rid) or {}
        facts = ", ".join(x for x in (r.get("strength"), r.get("applies_to"),
                                      " ".join(f"flag {f}" for f in r.get("flags") or [])) if x)
        texts.append(f'<p><a href="#{esc(rid)}" class="rid">{esc(rid)}</a> <span class="meta">({esc(facts)})</span>'
                     f'<br>{esc(r.get("text_rendered") or r.get("text") or "")}</p>')
    parts.append(f'<details class="ruletext"><summary>Norm rule text</summary>{"".join(texts)}</details>')
    parts.append("</article>")
    return "".join(parts)


def counts(items, key, values):
    return {v: sum(1 for _, i in items if i.get(key) == v) for v in values}


STYLE = """
:root {
  /* Layout: one reading column; the matrix and wide tables scroll inside their own box. Palette of tools/traceview.py,
     with one hue per kind of testbench component. */
  --bg: #fdfcfa; --fg: #1f2328; --muted: #646b73; --line: #d9d5cc; --panel: #f3f1ec; --link: #0b5cad;
  --tag: #0f766e; --stim: #1d4ed8; --cons: #7c3aed; --chk: #b45309; --prop: #be185d; --cov: #047857;
  --high: #b91c1c; --med: #a16207; --low: #4b5563; --warn-bg: #fdecea; --warn: #b42318;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #16181b; --fg: #e6e6e3; --muted: #9aa1a8; --line: #33373c; --panel: #1f2226; --link: #7fb0f5;
    --tag: #5eead4; --stim: #93b4fb; --cons: #c4a5fb; --chk: #f0b45a; --prop: #f08bbd; --cov: #5fd3a4;
    --high: #f28b82; --med: #e9c46a; --low: #b0b7bf; --warn-bg: #3b1d1b; --warn: #f4a39b; color-scheme: dark;
  }
}
:root[data-theme="dark"] {
  --bg: #16181b; --fg: #e6e6e3; --muted: #9aa1a8; --line: #33373c; --panel: #1f2226; --link: #7fb0f5;
  --tag: #5eead4; --stim: #93b4fb; --cons: #c4a5fb; --chk: #f0b45a; --prop: #f08bbd; --cov: #5fd3a4;
  --high: #f28b82; --med: #e9c46a; --low: #b0b7bf; --warn-bg: #3b1d1b; --warn: #f4a39b; color-scheme: dark;
}
body { background: var(--bg); color: var(--fg); font: 16px/1.6 system-ui, sans-serif; margin: 0; }
main { max-width: 60rem; margin: 0 auto; padding-block: 1.5rem 4rem;
       padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
a { color: var(--link); }
h1 { font-size: 1.5rem; margin-bottom: .25rem; text-wrap: balance; }
h2 { font-size: 1.2rem; margin-top: 2.25rem; border-bottom: 1px solid var(--line); }
h3 { font-size: 1.05rem; margin-top: 1.75rem; }
h4 { font-size: 1rem; margin: .2rem 0 0; text-wrap: balance; }
h5 { font-size: .75rem; text-transform: uppercase; letter-spacing: .06em; margin: .75rem 0 .2rem; }
code { font-family: ui-monospace, monospace; font-size: .88em; }
.meta { color: var(--muted); font-size: .85rem; }
.note { border-left: 3px solid var(--muted); background: var(--panel); padding: .25rem .75rem; font-size: .9rem; }
.warning { background: var(--warn-bg); color: var(--warn); border-radius: 4px; padding: .5rem .75rem; }
.warning ul { margin: .25rem 0 0; padding-left: 1.2rem; font-size: .9rem; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; margin: .5rem 0; font-size: .85rem; font-variant-numeric: tabular-nums; }
th, td { border: 1px solid var(--line); padding: .25rem .45rem; vertical-align: top; text-align: left; }
thead th { position: sticky; top: 0; background: var(--panel); }
.summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr)); gap: .5rem 1.5rem; }
.summary > div { min-width: 0; }
.summary table { width: 100%; }
.matrix .rowhead { font-weight: normal; min-width: 14rem; }
.matrix .rids { font-size: .75rem; }
.matrix td { text-align: center; white-space: nowrap; }
.ilink { font: 600 .78rem ui-monospace, monospace; text-decoration: none; }
.g-stimulus { color: var(--stim); } .g-constraints { color: var(--cons); } .g-checks { color: var(--chk); }
.g-properties { color: var(--prop); } .g-coverage { color: var(--cov); }
.matrix td.g-stimulus, .matrix td.g-constraints, .matrix td.g-checks, .matrix td.g-properties,
.matrix td.g-coverage { color: var(--fg); }
.comp { font: 600 .74rem/1.2 ui-monospace, monospace; border: 1px solid currentColor; border-radius: 3px;
        padding: 0 .3rem; white-space: nowrap; }
.pill { font-size: .72rem; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; border-radius: 999px;
        padding: 0 .5rem; border: 1px solid currentColor; white-space: nowrap; }
.role-check { color: var(--chk); } .role-constraint { color: var(--cons); } .role-scenario { color: var(--cov); }
.prio-high { color: var(--high); } .prio-medium { color: var(--med); } .prio-low { color: var(--low); }
.dir-assert { color: var(--chk); } .dir-cover { color: var(--cov); }
.card { border: 1px solid var(--line); border-radius: 4px; padding: .6rem .85rem; margin: .75rem 0; color: var(--fg);
        scroll-margin-top: 1rem; }
.card:target { outline: 2px solid var(--link); }
.card header { display: flex; flex-wrap: wrap; align-items: baseline; gap: .25rem .5rem; }
.card header h4 { flex-basis: 100%; }
.iid { font: 600 .85rem ui-monospace, monospace; }
.traces { display: flex; flex-wrap: wrap; gap: .25rem .6rem; align-items: baseline; margin-top: .3rem; font-size: .85rem; }
.traces .ids { color: var(--muted); }
.tag { color: var(--tag); }
.taglink { text-decoration: none; border-bottom: 1px dashed var(--tag); }
.entries { list-style: none; margin: 0; padding: 0; display: grid; gap: .35rem; }
.entries > li { min-width: 0; overflow-wrap: anywhere; }
.points { margin: .15rem 0 0 1.2rem; padding: 0; font-size: .85rem; }
.crosses { font-size: .75rem; color: var(--muted); margin-top: .2rem; }
.violates { font-size: .8rem; color: var(--cons); }
.ruletext { margin-top: .6rem; font-size: .88rem; }
.ruletext summary { cursor: pointer; color: var(--muted); }
.rid { font: .8rem ui-monospace, monospace; }
.legend { border: 1px solid var(--line); border-radius: 4px; padding: .4rem .75rem .5rem; margin: 1rem 0 .5rem;
          display: grid; gap: .3rem; font-size: .88rem; }
.legend legend { color: var(--muted); font-size: .8rem; padding: 0 .25rem; }
.legend .row { display: flex; flex-wrap: wrap; gap: .25rem .9rem; align-items: center; }
.legend .row > b { font-size: .75rem; text-transform: uppercase; letter-spacing: .05em; color: var(--muted);
                   min-width: 6.5rem; }
.legend label { display: inline-flex; align-items: center; gap: .3rem; cursor: pointer; }
.legend input { margin: 0; accent-color: var(--link); }
.legend input:focus-visible, a:focus-visible, summary:focus-visible { outline: 2px solid var(--link); outline-offset: 2px; }
.legend button { font: inherit; font-size: .8rem; color: var(--link); background: none; border: 1px solid var(--line);
                 border-radius: 3px; padding: 0 .5rem; cursor: pointer; }
.excluded td:first-child { white-space: nowrap; }
"""

SCRIPT = """
(function () {
  var main = document.querySelector("main");
  var boxes = Array.prototype.slice.call(document.querySelectorAll(".legend input[data-off]"));
  function load(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
  function save(key, value) { try { window.localStorage.setItem(key, value); } catch (e) {} }
  function apply() {
    var off = [];
    boxes.forEach(function (b) {
      main.classList.toggle("off-" + b.dataset.off, !b.checked);
      if (!b.checked) off.push(b.dataset.off);
    });
    save("dvplanview-off", off.join(" "));
  }
  var off = (load("dvplanview-off") || "").split(" ");
  boxes.forEach(function (b) {
    if (off.indexOf(b.dataset.off) >= 0) b.checked = false;
    b.addEventListener("change", apply);
  });
  Array.prototype.forEach.call(document.querySelectorAll(".legend button[data-show]"), function (button) {
    button.addEventListener("click", function () {
      boxes.forEach(function (b) { b.checked = button.dataset.show === "all"; });
      apply();
    });
  });
  apply();
})();
"""


def filter_css(cols):
    """The CSS that hides a role, a priority or a component when its box is unticked."""
    rules = [f"main.off-role-{r} .card.role-{r}, main.off-role-{r} .ilink.role-{r}" for r in ROLES]
    rules += [f"main.off-prio-{p} .card.prio-{p}, main.off-prio-{p} .ilink.prio-{p}" for p in PRIORITIES]
    for g in cols:
        for c in cols[g]:
            rules.append(f"main.off-c-{c} .c-{c}")
    return ",\n".join(rules) + " { display: none; }\n"


def legend(cols):
    def box(key, label, cls=""):
        return (f'<label><input type="checkbox" id="show-{esc(key)}" data-off="{esc(key)}" checked> '
                f'<span class="{cls}">{esc(label)}</span></label>')
    rows = ['<div class="row"><b>Role</b>' + "".join(box(f"role-{r}", r, f"pill role-{r}") for r in ROLES) + "</div>",
            '<div class="row"><b>Priority</b>' + "".join(box(f"prio-{p}", p, f"pill prio-{p}") for p in PRIORITIES)
            + "</div>"]
    seen, comps = set(), ""
    for g, _ in GROUPS:
        for c in cols.get(g, []):
            if c not in seen:                       # test_program is both stimulus and constraints: one box
                seen.add(c)
                comps += box(f"c-{c}", c, f"comp g-{g}")
    rows.append(f'<div class="row"><b>Component</b>{comps}</div>')
    rows.append('<div class="row"><b></b><button type="button" data-show="all">All</button>'
                '<button type="button" data-show="none">None</button></div>')
    return f'<fieldset class="legend"><legend>Show</legend>{"".join(rows)}</fieldset>'


def page(plan, rules_doc, comparison, status, errors, title, anchors, linked, plan_path, artifact=False):
    rules = {r["norm_rule_id"]: r for r in rules_doc.get("norm_rules") or []}
    items = item_list(plan)
    cols = used_columns(items)
    # rows of the matrix: the comparison's norm rule tags in source order, then kept norm rules without one
    rows, tagged = [], set()
    for t in (comparison or {}).get("norm_rule_tags") or []:
        rows.append((tag_link(t["norm_rule_tag"], anchors, linked), t.get("norm_rule_ids") or []))
        tagged.update(t.get("norm_rule_ids") or [])
    for r in rules_doc.get("norm_rules") or []:
        if not r.get("excluded") and r["norm_rule_id"] not in tagged:
            rows.append((r["norm_rule_id"] + " (no norm rule tag)", [r["norm_rule_id"]]))
    roles, prios = counts(items, "role", ROLES), counts(items, "priority", PRIORITIES)
    comp_rows = "".join(
        f'<tr><td>{comp_chip(g, c)}</td><td>{sum(1 for _, i in items if (c == "properties" and i.get("properties")) or c in components_of(i, g))}</td></tr>'
        for g, _ in GROUPS if g in cols for c in cols[g])
    props = [(p, i) for _, i in items for p in i.get("properties") or []]
    prop_rows = "".join(
        f'<tr><td><code>{esc(p.get("name"))}</code></td><td>{" ".join(pill("dir", d) for d in p.get("directives") or [])}'
        f'</td><td><a class="ilink" href="#{esc(i["item_id"])}">{esc(short(i["item_id"]))}</a></td>'
        f'<td>{" ".join(tag_link(t, anchors, linked) for t in i.get("norm_rule_tags") or [])}</td></tr>'
        for p, i in props)
    features = []
    for f in plan.get("features") or []:
        cards = "".join(card(i, rules, anchors, linked) for i in f.get("items") or [] if not i.get("withdrawn"))
        features.append(f'<h3 id="{esc(f.get("feature_id"))}">{esc(f.get("title", ""))} '
                        f'<span class="meta">{esc(f.get("feature_id"))}</span></h3>{cards}')
    trace = {t.get("norm_rule_id"): t for t in plan.get("norm_rules") or []}
    excluded = "".join(
        f'<tr id="{esc(r["norm_rule_id"])}"><td><code>{esc(r["norm_rule_id"])}</code></td><td>{esc(r.get("strength"))}</td>'
        f'<td>{esc(r.get("excluded"))}</td><td>{esc(r.get("text_rendered") or r.get("text") or "")}</td></tr>'
        for r in rules_doc.get("norm_rules") or [] if r.get("excluded"))
    kept_links = "".join(
        f'<tr><td><code>{esc(r)}</code><span id="{esc(r)}" class="anchor-target"></span></td>'
        f'<td>{" ".join(tag_link(t, anchors, linked) for t in (trace.get(r) or {}).get("norm_rule_tags") or [])}</td>'
        f'<td>{" ".join(f"""<a class="ilink" href="#{esc(i)}">{esc(short(i))}</a>""" for i in (trace.get(r) or {}).get("item_ids") or [])}</td></tr>'
        for r in rules if not rules[r].get("excluded"))
    dnc = "".join(f'<li><a href="#{esc(d.get("norm_rule_id"))}">{esc(d.get("norm_rule_id"))}</a>: '
                  f'{esc(d.get("outcome", ""))}</li>' for d in plan.get("do_not_compare") or [])
    assumptions = "".join(f'<li><b>{esc(a.get("assumption_id"))}</b>: {esc(a.get("statement", ""))} '
                          f'<span class="meta">Question: {esc(a.get("question", ""))}</span></li>'
                          for a in plan.get("assumptions") or [])
    opens = "".join(f'<li>{esc(o.get("source"))}: {esc(o.get("needed"))}</li>' for o in plan.get("open") or [])
    run = plan.get("run") or {}
    warning = ""
    if status:
        warning = ('<div class="warning" role="alert"><b>check_dvplan.py reports errors in this DV plan.</b> The page '
                   'shows it as it is; fix the plan and regenerate.<ul>' + "".join(f"<li>{esc(e)}</li>" for e in errors)
                   + "</ul></div>")
    body = f"""<main>
<h1>{esc(title)}</h1>
<p class="meta">{esc(plan_path)} · dv-plan {esc(run.get("skill_version"))} · {esc(run.get("date"))} ·
from {esc(run.get("norm_rules_file"))}{" and " + esc(run["comparison_file"]) if run.get("comparison_file") else ""}{" · traceview: traceview.html" if linked else ""}</p>
{warning}
{legend(cols)}
<h2 id="summary">Summary</h2>
<p>{len(items)} DV items in {len(plan.get("features") or [])} features, tracing {len(rules)} norm rules
({sum(1 for r in rules.values() if not r.get("excluded"))} kept, {sum(1 for r in rules.values() if r.get("excluded"))} excluded).</p>
<div class="summary">
<div><table><thead><tr><th>Role</th><th>DV items</th></tr></thead><tbody>
{"".join(f"<tr><td>{pill('role', r)}</td><td>{n}</td></tr>" for r, n in roles.items())}</tbody></table></div>
<div><table><thead><tr><th>Priority</th><th>DV items</th></tr></thead><tbody>
{"".join(f"<tr><td>{pill('prio', p)}</td><td>{n}</td></tr>" for p, n in prios.items())}</tbody></table></div>
<div><table><thead><tr><th>Component</th><th>DV items</th></tr></thead><tbody>{comp_rows}</tbody></table></div>
</div>
{f'<h3 id="properties">Properties</h3><p class="meta">Abstract: each must be refined before it is written for a real implementation.</p><div class="scroll"><table><thead><tr><th>Property</th><th>Directives</th><th>DV item</th><th>Norm rule tags</th></tr></thead><tbody>{prop_rows}</tbody></table></div>' if props else ""}
<h2 id="by-tag">By norm rule tag</h2>
<p class="meta">In the order of the manual. Each cell names the DV items in which that component takes part;
select a number to go to its card, or a norm rule tag to see it in the traceview.</p>
{matrix(rows, items, cols, anchors, linked)}
<h2 id="by-feature">By feature</h2>
{"".join(features)}
<h2 id="trace">Kept norm rules</h2>
<div class="scroll"><table><thead><tr><th>Norm rule ID</th><th>Norm rule tags</th><th>DV items</th></tr></thead>
<tbody>{kept_links}</tbody></table></div>
<h2 id="excluded">Excluded norm rules</h2>
<p class="meta">Recorded with the reason they are not verified; they have no DV items.</p>
<div class="scroll"><table class="excluded"><thead><tr><th>Norm rule ID</th><th>Strength</th><th>Excluded</th><th>Text</th></tr></thead>
<tbody>{excluded}</tbody></table></div>
{f'<h2 id="do-not-compare">Do not compare</h2><p class="meta">Outcomes the reference model must not compare.</p><ul>{dnc}</ul>' if dnc else ""}
{f'<h2 id="assumptions">Plan assumptions</h2><ul>{assumptions}</ul>' if assumptions else ""}
{f'<h2 id="open">Open dependencies</h2><ul>{opens}</ul>' if opens else ""}
</main>
<script>{SCRIPT}</script>
"""
    style = f"<style>{STYLE}{filter_css(cols)}</style>"
    if artifact:
        return (f'<title>{esc(title)}</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n'
                f"{style}\n{body}")
    return (f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f"<title>{esc(title)}</title>\n{style}\n</head>\n<body>\n{body}</body>\n</html>\n")


def main():
    argv = sys.argv[1:]
    opts = {"--root": str(ROOT), "--out": None, "--traceview": None, "--title": None}
    flags, pos, i = set(), [], 0
    while i < len(argv):
        if argv[i] in opts:
            opts[argv[i]] = argv[i + 1]
            i += 2
        elif argv[i] == "--artifact":
            flags.add("--artifact")
            i += 1
        else:
            pos.append(argv[i])
            i += 1
    if len(pos) != 1:
        sys.exit(__doc__)
    plan_path, root = Path(pos[0]), Path(opts["--root"])
    plan = yaml.safe_load(plan_path.read_text()) or {}
    run = plan.get("run") or {}
    rules_doc = yaml.safe_load((root / run["norm_rules_file"]).read_text())
    cmp_path = root / str(run.get("comparison_file", ""))
    comparison = yaml.safe_load(cmp_path.read_text()) if run.get("comparison_file") and cmp_path.is_file() else None
    status, errors = run_check(plan_path, root)
    out = Path(opts["--out"]) if opts["--out"] else ROOT / "tmp" / "dvplanview" / plan_path.stem
    out.mkdir(parents=True, exist_ok=True)
    anchors, linked = None, False
    if opts["--traceview"]:
        tv = Path(opts["--traceview"])
        shutil.copyfile(tv, out / "traceview.html")
        anchors, linked = traceview_anchors(tv.read_text()), True
    title = opts["--title"] or f"{plan_path.stem} DV plan"
    text = page(plan, rules_doc, comparison, status, errors, title, anchors, linked,
                plan_path.as_posix(), "--artifact" in flags)
    (out / "index.html").write_text(text)
    missing = sorted({t for _, it in item_list(plan) for t in it.get("norm_rule_tags") or []} - (anchors or set())) \
        if linked else []
    for name in missing:
        print(f"WARNING: norm rule tag {name} has no src-{name} anchor in the traceview")
    if status:
        print(f"WARNING: check_dvplan.py reports {len(errors)} errors; the page shows them")
    print(f"wrote {out / 'index.html'}")


if __name__ == "__main__":
    main()
