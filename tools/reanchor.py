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
"""Re-anchor a norm rules file on a new version of its source: which norm rules still quote the spec, and where.

    reanchor.py <norm rules file> <old_spec_root> <new_spec_root> [--source <new source>] [--master <book>]
                [--threshold 0.75] [--out <new norm rules file>] [--all]

The norm rules file was written against <old_spec_root>/<run.source>. Each quote in it (a norm rule's text, each
restatement and part, each assumption's clause) is looked up, by its rendered text, first in the old source (to know
which block and section it came from) and then in the new one (<new_spec_root>/<--source>, by default the same path).
Each quote is then:
  unchanged   its rendered text is in the new source, in the same section;
  moved       its rendered text is in the new source, but in another section, or now inside (or outside) a note;
  edited      not found as written, but a passage at least --threshold alike is (the norm rule must be re-reviewed);
  gone        nothing that alike is left;
  not-in-old  not found in the old source either: the norm rules file does not match <old_spec_root>.
The report also lists the text that changed between the two versions and that no quote covers: each block added or
rewritten, with the words in it that are new and outside every quote found in it. Such text may hold a norm rule nobody
has extracted.

Both sources are read through the project's block adapters: tools/docblocks.py for .rst, tools/adocblocks.py for .adoc
(the book --master, default docs/source/index.adoc, is loaded whole). So the old and new source may be in different
formats, e.g. a norm rules file written on the RST manual can be moved onto its AsciiDoc conversion. Rendered text is
compared with whitespace collapsed and table/figure numbers normalized ("Table 3", Table "caption" -> "Table #").

--out writes a copy of the norm rules file in which each unchanged or moved quote has its text (the source markup,
taken from the new source, without any norm rule tag markup), text_rendered and location updated, and run: names the
new source, its format and the spec tree (spec_commit and spec_tree_clean for a git clone; spec_tree and source_sha256
for a generated tree with a build-record.yaml, as docs/terminology.md says). Edited and gone quotes are left as they
were, for review. The file is edited line by line, so comments and layout are kept.
A quote of a table row (a norm rule or part quoted by its row's source lines, "|2 |Illegal instruction") keeps those
source lines as its text when they are in the new source file, since they are not a span of the rendered text.
--all lists the unchanged quotes too. Exit status 1 if any quote is edited, gone or not-in-old.
"""
import datetime
import difflib
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

NUM_RST = re.compile(r'\b(Table|Figure) "[^"]*"')
NUM_ADOC = re.compile(r"\b(Table|Figure) \d+\b")
SENTENCE_END = re.compile(r"(?<!\be\.g)(?<!\bi\.e)(?<!\betc)\.(?= |$)")
MARKS = "*_`+#"                                   # inline markup that may wrap the start or end of a quote
STATUSES = ("unchanged", "moved", "edited", "gone", "not-in-old")


def flat(text):
    return " ".join(str(text).split())


def norm(text):
    return flat(NUM_ADOC.sub(r"\1 #", NUM_RST.sub(r"\1 #", flat(text))))


def read_blocks(spec_root, source, master):
    if source.endswith(".adoc"):
        import adocblocks
        blocks = adocblocks.read(spec_root, source, master)["blocks"]
    else:
        import docblocks
        blocks = docblocks.read(spec_root, source)["blocks"]
    import normtags
    for b in blocks:
        b["norm"] = norm(b["text"])
        # A quote never includes norm rule tag markup (norm rules are extracted without looking at the norm rule tags).
        b["flat_source"] = flat(normtags.strip_norm_tags(b["source"]))
    return blocks


def quotes(doc):
    """Every quote in a norm rules file: (label, the mapping holding text/text_rendered/location).

    A norm rule's parts (norm-rules 0.18) are quotes too; they have no location of their own, so each is given its
    norm rule's location as _location, which loc() reads and write_out never writes.
    """
    out = []
    for r in doc.get("norm_rules") or []:
        rid = r["norm_rule_id"]
        out.append((rid, r))
        for n, q in enumerate(r.get("restatements") or [], 1):
            out.append((f"{rid} restatement {n}", q))
        for n, q in enumerate(r.get("parts") or [], 1):
            q.setdefault("_location", r.get("location"))       # a part is located by its norm rule (not written out)
            out.append((f"{rid} part {n}", q))
    for a in doc.get("assumptions") or []:
        if isinstance(a.get("clause"), dict):
            out.append((f"{a['assumption_id']} clause", a["clause"]))
    return out


def loc(q):
    return q.get("location") or q.get("_location") or ""


def anchor_of(location):
    m = re.search(r" § (\S+)", location or "")
    return m.group(1) if m else None


def find_exact(target, blocks, prefer_anchor=None):
    """(block index, offset in the block's norm text) of target, preferring a block in prefer_anchor; else None."""
    hits = [(i, b["norm"].find(target)) for i, b in enumerate(blocks) if target in b["norm"]]
    if not hits:
        return None
    same = [h for h in hits if blocks[h[0]]["anchor"] == prefer_anchor]
    return (same or hits)[0]


def find_alike(target, blocks, prefer_anchor=None):
    """The passage of any block most like target: (ratio, block index, start, end) in the block's norm text."""
    best = (0.0, None, 0, 0)
    for i, b in enumerate(blocks):
        text = b["norm"]
        sm = difflib.SequenceMatcher(None, target, text, autojunk=False)
        matches = [m for m in sm.get_matching_blocks() if m.size]
        if not matches:
            continue
        start, end = matches[0].b, matches[-1].b + matches[-1].size
        start = text.rfind(" ", 0, start) + 1                            # widen to whole words
        space = text.find(" ", end)
        end = len(text) if space < 0 else space
        if target.endswith(".") and not SENTENCE_END.match(text, end - 1):   # a whole sentence: run to its end
            stop = SENTENCE_END.search(text, end - 1)
            end = stop.end() if stop else len(text)
        ratio = difflib.SequenceMatcher(None, target, text[start:end], autojunk=False).ratio()
        if ratio > best[0] + 1e-9 or (abs(ratio - best[0]) < 1e-9 and b["anchor"] == prefer_anchor):
            best = (ratio, i, start, end)
    return best


def source_span(block, start, end):
    """The part of the block's (flattened) source that renders as norm text [start, end)."""
    text, src = block["norm"], block["flat_source"]
    matches = [m for m in difflib.SequenceMatcher(None, text, src, autojunk=False).get_matching_blocks() if m.size]
    s = e = None
    for prev, m in zip([None] + matches, matches):
        if s is None and start < m.a + m.size:
            s = m.b + (start - m.a) if start >= m.a else (prev.b + prev.size if prev else 0)
        if e is None and end <= m.a + m.size:
            e = m.b + (end - m.a) if end > m.a else m.b
    s = 0 if s is None else s
    e = len(src) if e is None else e
    k = s                                                                # an opening mark just before the span
    while k > 0 and src[k - 1] in MARKS:
        k -= 1
    if k < s and (k == 0 or not src[k - 1].isalnum()):
        s = k
    k = e                                                                # a closing mark just after it
    while k < len(src) and src[k] in MARKS:
        k += 1
    if k > e and (k == len(src) or not src[k].isalnum()):
        e = k
    for c in MARKS:                                                      # close markup cut by the ends of the span
        while src[s:e].count(c) % 2:
            if e < len(src) and src[e] == c:
                e += 1
            elif s > 0 and src[s - 1] == c:
                s -= 1
            else:
                break
    return src[s:e].strip()


def git_state(root):
    """(commit, whether the working tree is clean), or (None, None) if no git repository tracks `root`."""
    import buildrecord
    commit = buildrecord.git_commit(root)
    if commit is None:
        return None, None
    return commit, buildrecord.git(root, "status", "--porcelain") == ""


def reanchor(doc, old_blocks, new_blocks, old_source, new_source, threshold, new_raw=""):
    """new_raw: the new source file as written (flattened, without norm rule tag markup), where a table row's quote
    is looked up (see is_table_row)."""
    results = []
    for label, q in quotes(doc):
        target = norm(q.get("text_rendered", ""))
        want_anchor = anchor_of(loc(q))
        r = {"label": label, "quote": q, "target": target}
        old = find_exact(target, old_blocks, want_anchor)
        if old is None:
            r["status"] = "not-in-old"
            results.append(r)
            continue
        ob = old_blocks[old[0]]
        r["old_block"] = old[0]
        new = find_exact(target, new_blocks, ob["anchor"])
        if new is not None:
            nb = new_blocks[new[0]]
            same_place = nb["anchor"] == ob["anchor"] and nb["informative"] == ob["informative"]
            r.update(status="unchanged" if same_place else "moved", new_block=new[0],
                     new_rendered=target, span=(new[1], new[1] + len(target)), ratio=1.0)
        else:
            ratio, i, s, e = find_alike(target, new_blocks, ob["anchor"])
            if i is not None and ratio >= threshold:
                r.update(status="edited", new_block=i, new_rendered=new_blocks[i]["norm"][s:e], span=(s, e),
                         ratio=ratio)
            else:
                r.update(status="gone", ratio=ratio)
                if i is not None:
                    r.update(new_block=i, new_rendered=new_blocks[i]["norm"][s:e])
        if "new_block" in r:
            nb = new_blocks[r["new_block"]]
            r["new_text"] = source_span(nb, *r["span"]) if "span" in r else None
            if r["status"] in ("unchanged", "moved") and is_table_row(q) and flat(q.get("text", "")) in new_raw:
                r["new_text"] = q["text"]        # a table row keeps its source lines (source_span gives its rendered text)
            r["new_location"] = relocate(loc(q), old_source, ob, new_source, nb)
        results.append(r)
    return results


def is_table_row(q):
    """A quote of a table row, by its source lines (norm-rules, *Tables, sections and whole-table assumptions*):
    a norm rule's or part's text that starts with a cell separator."""
    return str(q.get("text", "")).lstrip().startswith("|")


def relocate(location, old_source, ob, new_source, nb):
    """The location with its file, section anchor and heading replaced; whatever follows (table, row) is kept."""
    prefix = f"{old_source} § {ob['anchor']} ({ob['section']})"
    rest = location[len(prefix):] if location.startswith(prefix) else \
        (re.sub(r"^\S+ § \S+ \([^)]*\)", "", location) if " § " in location else "")
    return f"{new_source} § {nb['anchor']} ({nb['section']}){rest}"


def uncovered(old_blocks, new_blocks, results):
    """The words added or changed in the new source that no quote covers: [(block index, [fragment, ...])]."""
    sm = difflib.SequenceMatcher(None, [b["norm"] for b in old_blocks], [b["norm"] for b in new_blocks],
                                 autojunk=False)
    spans = {}
    for r in results:
        if r["status"] in ("unchanged", "moved", "edited"):
            spans.setdefault(r["new_block"], []).append(r["span"])
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op not in ("insert", "replace"):
            continue
        for j in range(j1, j2):
            if new_blocks[j]["kind"] == "heading":
                continue
            words = list(re.finditer(r"\S+", new_blocks[j]["norm"]))
            # Compare with the most alike of the old blocks it replaces; with none alike, every word is new.
            likeness = [(difflib.SequenceMatcher(None, b["norm"], new_blocks[j]["norm"], autojunk=False).ratio(), i)
                        for i, b in enumerate(old_blocks[i1:i2], i1)]
            ratio, i = max(likeness, default=(0.0, None))
            old_words = old_blocks[i]["norm"].split() if ratio >= 0.5 else []
            wm = difflib.SequenceMatcher(None, old_words, [w.group() for w in words], autojunk=False)
            added = [k for o, _, _, k1, k2 in wm.get_opcodes() if o in ("insert", "replace") for k in range(k1, k2)]
            free = [k for k in added if not any(s <= words[k].start() < e for s, e in spans.get(j, []))]
            fragments, run = [], []
            for k in free:
                if run and k != run[-1] + 1:
                    fragments.append(run)
                    run = []
                run.append(k)
            if run:
                fragments.append(run)
            if fragments:
                out.append((j, [" ".join(words[k].group() for k in f) for f in fragments]))
    return out


def dq(value):
    return json.dumps(value, ensure_ascii=False)


def write_out(rules_path, out_path, doc, results, new_root, new_source):
    """Copy the norm rules file with the unchanged and moved quotes updated, editing it line by line."""
    lines = rules_path.read_text().splitlines(keepends=True)
    cursor = 0

    def replace(key, old, new):
        nonlocal cursor
        rx = re.compile(rf"^(\s*(?:- )?){key}: (.*)$")
        for n in range(cursor, len(lines)):
            m = rx.match(lines[n].rstrip("\n"))
            if m and yaml.safe_load(m.group(2)) == old:
                lines[n] = f"{m.group(1)}{key}: {dq(new)}\n"
                cursor = n + 1
                return
        raise ValueError(f"{key}: {old!r} not found after line {cursor}")

    for r in results:                                   # results are in document order, as the quotes are
        q = r["quote"]
        if r["status"] not in ("unchanged", "moved"):
            continue
        replace("text", q["text"], r["new_text"])
        # The rendered text is the same, by construction, apart from whitespace and table/figure numbers.
        replace("text_rendered", q["text_rendered"], q["text_rendered"])
        if "location" in q:                             # a part has none (see quotes)
            replace("location", q["location"], r["new_location"])
            q.update(location=r["new_location"])
        q.update(text=r["new_text"])

    text = rewrite_run("".join(lines), doc["run"], new_root, new_source)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text)
    check = yaml.safe_load(text)
    assert [q.get("text") for _, q in quotes(check)] == [q.get("text") for _, q in quotes(doc)], "rewrite mismatch"


SPEC_KEYS = ("source", "source_format", "spec_commit", "spec_tree_clean", "spec_tree", "source_sha256")


def rewrite_run(text, run, new_root, new_source):
    """The text with its run: block naming the new source, its format and the spec tree it was read from.

    The block's comments and its other keys (date, skill, profile, exclusion_review) are kept as they were, after the
    keys this rewrites; a comment line records the re-anchoring.
    """
    import buildrecord
    commit, clean = git_state(new_root)
    record = None if commit else buildrecord.load(new_root)
    new = [f"  source: {dq(new_source)}\n",
           f"  source_format: {dq('asciidoc' if new_source.endswith('.adoc') else 'rst')}\n"]
    if record:          # a generated tree: its record stands in for a commit (docs/terminology.md, The run record)
        tree = {"build_record": buildrecord.project_path(buildrecord.path_of(new_root)), **buildrecord.summary(record)}
        new.append("  spec_tree:\n")
        new += [f"    {k}: {yaml_scalar(tree[k])}\n" for k in ("build_record", "base_commit", "base_tree_clean")]
        new.append("    edits:\n" if tree["edits"] else "    edits: []\n")
        new += [f"    - file: {dq(e['file'])}\n      sha256: {dq(e['sha256'])}\n" for e in tree["edits"]]
        new.append(f"  source_sha256: {dq(buildrecord.sha256_file(Path(new_root) / new_source))}\n")
    else:
        new += [f"  spec_commit: {dq(commit or run.get('spec_commit'))}\n",
                f"  spec_tree_clean: {yaml_scalar(clean if commit else False)}\n"]
    old_commit = run.get("spec_commit") or (run.get("spec_tree") or {}).get("base_commit")
    note = (f"  # Re-anchored by tools/reanchor.py on {datetime.date.today()} from {run.get('source')} at "
            f"{old_commit}" + ("" if commit else f"; {new_root} is not a git repository") +
            (f" (built from {record['base']['commit']}, see spec_tree)" if record else "") + "\n")
    lines = text.splitlines(keepends=True)
    start = lines.index("run:\n")
    end = next((n for n in range(start + 1, len(lines)) if lines[n][:1] not in (" ", "\n")), len(lines))
    comments, kept, skipping = [], [], False
    for line in lines[start + 1:end]:
        if line.lstrip().startswith("#"):
            comments.append(line)
            continue
        key = re.match(r"^  ([a-z_0-9]+):", line)
        if key:
            skipping = key.group(1) in SPEC_KEYS
        if not skipping:
            kept.append(line)
    return "".join(lines[:start + 1] + [note] + comments + new + kept + lines[end:])


def yaml_scalar(v):
    return ("true" if v else "false") if isinstance(v, bool) else dq(v)


def report(results, extra, new_blocks, args, show_all):
    counts = {s: sum(r["status"] == s for r in results) for s in STATUSES}
    print(f"Re-anchoring {args['rules']}")
    print(f"  from {args['old_root']}/{args['old_source']}")
    print(f"  to   {args['new_root']}/{args['new_source']}")
    print("  " + ", ".join(f"{n} {s}" for s, n in counts.items()) + f" ({len(results)} quotes)")
    for status in ("not-in-old", "gone", "edited", "moved") + (("unchanged",) if show_all else ()):
        rows = [r for r in results if r["status"] == status]
        if not rows:
            continue
        print(f"\n{status.upper()}")
        for r in rows:
            where = f" -> {r['new_location']}" if "new_location" in r else ""
            print(f"  {r['label']}  ({loc(r['quote'])}){where}")
            if status in ("edited", "gone"):
                print(f"    was: {r['target']}")
                if r.get("new_rendered"):
                    print(f"    now: {r['new_rendered']}  [{r['ratio']:.2f} alike]")
    if extra:
        print("\nCHANGED TEXT THAT NO QUOTE COVERS (the block, then its added or changed words)")
        for j, fragments in extra:
            b = new_blocks[j]
            mark = f" [{b['container']}]" if b["informative"] else ""
            print(f"  § {b['anchor']}{mark} {b['kind']}: {b['text']}")
            print("    new: " + " | ".join(f'"{f}"' for f in fragments))
    return counts


def main():
    argv = sys.argv[1:]
    opts = {"--source": None, "--master": "docs/source/index.adoc", "--threshold": "0.75", "--out": None}
    pos, show_all = [], False
    while argv:
        a = argv.pop(0)
        if a in opts:
            opts[a] = argv.pop(0)
        elif a == "--all":
            show_all = True
        else:
            pos.append(a)
    if len(pos) != 3:
        sys.exit(__doc__.split("\n\n")[1])
    rules_path, old_root, new_root = Path(pos[0]), Path(pos[1]), Path(pos[2])
    doc = yaml.safe_load(rules_path.read_text())
    old_source = doc["run"]["source"]
    new_source = opts["--source"] or old_source
    old_blocks = read_blocks(old_root, old_source, opts["--master"])
    new_blocks = read_blocks(new_root, new_source, opts["--master"])
    import normtags
    new_raw = flat(normtags.strip_norm_tags((new_root / new_source).read_text()))
    results = reanchor(doc, old_blocks, new_blocks, old_source, new_source, float(opts["--threshold"]), new_raw)
    extra = uncovered(old_blocks, new_blocks, results)
    counts = report(results, extra, new_blocks, {"rules": rules_path, "old_root": old_root, "old_source": old_source,
                                                 "new_root": new_root, "new_source": new_source}, show_all)
    if opts["--out"]:
        write_out(rules_path, Path(opts["--out"]), doc, results, new_root, new_source)
        print(f"\nwrote {opts['--out']}")
    return 1 if counts["edited"] or counts["gone"] or counts["not-in-old"] else 0


if __name__ == "__main__":
    sys.exit(main())
