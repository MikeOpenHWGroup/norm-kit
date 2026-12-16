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
"""Apply, check or derive a norm rule tag edit file: the record of one Pull-Request's changes to a specification.

  apply_edits.py apply     <edits.yaml> <clone>                 write the edits into the clone's working tree
                                                               (in a generated tree with a build-record.yaml,
                                                               also record the edit file there)
  apply_edits.py check     <edits.yaml> <clone> [--base REV] [--expect REV]
                                                               apply to the base in memory and compare, byte for
                                                               byte, with --expect (default: the file's commit)
  apply_edits.py from-diff <clone> --rev REV [--base REV] -o <edits.yaml> [--pr N] [--description FILE]
                                                               write an edit file that turns the base into REV
  apply_edits.py from-files <base.adoc> <target.adoc> --path src/... -o <edits.yaml> [--base REV] [--branch B]
                                                               the same, for a change that is not committed yet

An edit file (YAML):

  format: 1
  repo: riscv/riscv-isa-manual
  pr: 3509                         # once the PR exists
  branch: hyp-lead-in-lists
  base: <commit the edits apply to>
  commit: <commit they reproduce>  # once committed; check compares with it
  description: prs/hypervisor/08-lead-in-lists.md
  files:
    src/priv/hypervisor.adoc:
      - tag: henvcfg_lpe_op_list   # paragraph norm rule tag: a [[norm:NAME]] line above the line that starts with `before`
        before: "* The hart does not update"
      - tag: geilen                # inline norm rule tag: [#norm:NAME]# before `start`, and # after the first `end` at or after it
        start: "This number is known as"
        end: "`hgeie`."
      - tag: dcsr_cetrig_acc_rst   # row norm rule tag: [[norm:NAME]] before `row`, the start of the first cell's text
        row: "cetrig |This bit"  # after an anchor that the cell already starts with, never before it
      - untag: hgatp_mode_x4       # remove a norm rule tag's markup (paragraph line, inline delimiters, or an anchor in a line)
      - replace: "STCE` bit is `henvcfg`"     # anything else; the text must occur exactly once
        with: "STCE` bit in `henvcfg`"
      ...                          # every op may carry `why: "..."`

Norm rule tag names are written without the norm: prefix. Ops apply in order, each to the result of the one before, and
every anchor text must be unique (a `before` among line starts) at the point its op applies, so an edit file
either applies exactly or stops with the op that no longer fits. Moving a norm rule tag is `untag` followed by `tag`.
"""
import argparse
import difflib
import re
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_api  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
import normtags  # noqa: E402
import buildrecord  # noqa: E402

DEFAULT_REPO = "riscv/riscv-isa-manual"
MIN_ANCHOR = 12   # shortest anchor text from-diff chooses, unless the text is shorter


class EditError(Exception):
    pass


# ---------------------------------------------------------------------------------------------------------------
# Applying


def full(name):
    return name if name.startswith("norm:") else f"norm:{name}"


def line_starts(text):
    return [0] + [m.end() for m in re.finditer(r"\n", text)]


def find_once(text, s, what):
    n = text.count(s)
    if n != 1:
        raise EditError(f"{what}: {s[:70]!r} occurs {n} times, not once")
    return text.index(s)


def find_line_start(text, prefix, what):
    hits = [p for p in line_starts(text) if text.startswith(prefix, p)]
    if len(hits) != 1:
        raise EditError(f"{what}: {len(hits)} lines start with {prefix[:70]!r}, not one")
    return hits[0]


def markup_of(text, name):
    """[(start, end)] of the markup of norm rule tag name in text."""
    src = normtags.Source(text)
    for t in src.tags:
        if t["name"] == name:
            return t["markup"]
    for m in normtags.MIDLINE_ANCHOR_RX.finditer(text):
        if m.group(1) == name:
            return [(m.start(), m.end())]
    raise EditError(f"untag {name}: no such norm rule tag")


def remove_spans(text, spans):
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + text[end:]
    return text


def apply_op(text, op):
    if "untag" in op:
        return remove_spans(text, markup_of(text, full(op["untag"])))
    if "tag" in op:
        name = full(op["tag"])
        if any(t["name"] == name for t in normtags.Source(text).tags):
            raise EditError(f"tag {name}: already tagged (untag it first)")
        if "before" in op:
            p = find_line_start(text, op["before"], f"tag {name}")
            return text[:p] + f"[[{name}]]\n" + text[p:]
        if "row" in op:
            p = find_once(text, op["row"], f"tag {name}")
            new = text[:p] + f"[[{name}]]" + text[p:]
            src = normtags.Source(new)
            if not any(t["name"] == name for t in src.row_tags):
                raise EditError(f"tag {name}: {src.row_problems.get(name, (0, 'not in a table cell'))[1]}")
            for tag, other, _ in normtags.hidden_ids(new):
                if tag == name:
                    raise EditError(f"tag {name}: it would hide the ID {other}; start `row` after [[{other}]]")
            return new
        p = find_once(text, op["start"], f"tag {name} start")
        q = text.find(op["end"], p)
        if q == -1:
            raise EditError(f"tag {name}: end {op['end'][:70]!r} not found after start")
        q += len(op["end"])
        return text[:p] + f"[#{name}]#" + text[p:q] + "#" + text[q:]
    if "replace" in op:
        p = find_once(text, op["replace"], "replace")
        return text[:p] + op["with"] + text[p + len(op["replace"]):]
    raise EditError(f"unknown op {op}")


def apply_file(text, ops, path):
    for i, op in enumerate(ops, 1):
        try:
            text = apply_op(text, op)
        except EditError as e:
            raise EditError(f"{path} op {i}: {e}") from None
    return text


def load(path):
    doc = yaml.safe_load(Path(path).read_text())
    if not isinstance(doc, dict) or doc.get("format") != 1 or not isinstance(doc.get("files"), dict):
        sys.exit(f"{path}: not an edit file (format: 1 with files:)")
    return doc


def git_show(clone, rev, path):
    r = subprocess.run(["git", "-C", str(clone), "show", f"{rev}:{path}"], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"cannot read {rev}:{path} in {clone}: {r.stderr.strip()}")
    return r.stdout


def cmd_apply(a):
    doc = load(a.edits)
    clone = Path(a.clone)
    out = {}
    try:
        for path, ops in doc["files"].items():
            out[path] = apply_file((clone / path).read_text(), ops, path)
    except EditError as e:
        sys.exit(f"ERROR: {e} (nothing written)")
    for path, text in out.items():
        (clone / path).write_text(text)
        print(f"{clone / path}: {len(doc['files'][path])} ops applied")
    # A generated tree (not a git clone) records each edit file applied to it (shared/buildrecord.py).
    if buildrecord.add_edits(clone, a.edits) is not None:
        print(f"{buildrecord.path_of(clone)}: {a.edits} recorded")
    return 0


def cmd_check(a):
    doc = load(a.edits)
    base = a.base or doc.get("base")
    expect = a.expect or doc.get("commit")
    if not base or not expect:
        sys.exit("give --base and --expect (or base: and commit: in the edit file)")
    bad = 0
    for path, ops in doc["files"].items():
        try:
            got = apply_file(git_show(a.clone, base, path), ops, path)
        except EditError as e:
            print(f"ERROR: {e}")
            bad += 1
            continue
        want = git_show(a.clone, expect, path)
        if got == want:
            print(f"{path}: {len(ops)} ops reproduce {expect[:12]} exactly")
        else:
            bad += 1
            print(f"ERROR: {path}: the result differs from {expect[:12]}:")
            for line in list(difflib.unified_diff(want.split("\n"), got.split("\n"), "expected", "applied",
                                                  n=1, lineterm=""))[:40]:
                print(f"    {line}")
    return 1 if bad else 0


# ---------------------------------------------------------------------------------------------------------------
# Deriving an edit file from a commit


def words_prefix(s, n):
    """The shortest prefix of s that is at least n characters long and ends at a word boundary."""
    if len(s) <= n:
        return s
    m = re.compile(r"\W|$").search(s, n)
    return s[:m.start() if m.start() > 0 else len(s)] if m else s


def unique_prefix(text, pos, test):
    """Shortest anchor text[pos:pos+k] (at least MIN_ANCHOR, on a word boundary) for which test(anchor) holds."""
    k = MIN_ANCHOR
    while True:
        cand = words_prefix(text[pos:], k)
        if test(cand):
            return cand
        if pos + len(cand) >= len(text):
            raise EditError(f"no unique anchor at offset {pos}")
        k = len(cand) + 1


def unique_suffix(text, start, end):
    """Shortest anchor text[e-k:end] such that the first occurrence at or after start ends at end."""
    k = MIN_ANCHOR
    while True:
        i = max(start, end - k)
        while i > start and not text[i - 1].isspace():     # start the anchor on a word
            i -= 1
        cand = text[i:end]
        if text.find(cand, start) == end - len(cand):
            return cand
        if i <= start:
            raise EditError(f"no unique end anchor before offset {end}")
        k = end - i + 1


def tag_ops_backward(target, names):
    """Remove the markup of names from target, last norm rule tag first; return (text without them, forward ops)."""
    ops = []
    text = target
    order = sorted((t for t in normtags.Source(target).tags if t["name"] in names), key=lambda t: t["raw_start"])
    for t in reversed(order):
        cur = next(x for x in normtags.Source(text).tags if x["name"] == t["name"])
        before = remove_spans(text, cur["markup"])
        short = cur["name"][len("norm:"):]
        if cur["form"] == "paragraph":
            p = cur["markup"][0][0]

            def ok(c):
                return sum(1 for q in line_starts(before) if before.startswith(c, q)) == 1

            ops.append({"tag": short, "before": unique_prefix(before, p, ok)})
        elif cur["form"] == "row":
            ops.append({"tag": short, "row": unique_prefix(before, cur["markup"][0][0], lambda c: before.count(c) == 1)})
        else:
            (o0, o1), (c0, c1) = cur["markup"]
            b0, b1 = o0, c0 - (o1 - o0)                      # the body's span once the markup is gone
            start = unique_prefix(before, b0, lambda c: before.count(c) == 1)
            ops.append({"tag": short, "start": start, "end": unique_suffix(before, b0, b1)})
        text = before
    return text, list(reversed(ops))


def replace_ops(text, target):
    """Replace ops (bottom-up) that turn text into target; each old text is unique where it applies."""
    ops = []
    a, b = text.splitlines(keepends=True), target.splitlines(keepends=True)
    codes = [c for c in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if c[0] != "equal"]
    for _, i1, i2, j1, j2 in reversed(codes):
        lo, hi, blo, bhi = i1, i2, j1, j2
        while True:
            old = "".join(a[lo:hi])
            if old and text.count(old) == 1:
                break
            if lo > 0:
                lo, blo = lo - 1, blo - 1
            if hi < len(a) and (not old or text.count(old) != 1):
                hi, bhi = hi + 1, bhi + 1
            if lo == 0 and hi == len(a):
                break
        new = "".join(b[blo:bhi])
        ops.append({"replace": old, "with": new})
        text = text.replace(old, new, 1)
        a = text.splitlines(keepends=True)
    return ops


def derive(base_text, target_text):
    """Ops that turn base_text into target_text: `untag` ops, then `replace` ops, then `tag` ops.

    A norm rule tag is redone (`untag`, then `tag`) if it is new or its form or text changed. When the wording changed too, each
    changed norm rule tag whose change a replace alone explains (a typo inside it) is kept as it is, if the ops still
    reproduce the target.
    """
    old = {t["name"]: t for t in normtags.Source(base_text).tags}
    new = {t["name"]: t for t in normtags.Source(target_text).tags}
    redo = {n for n, t in new.items()
            if n not in old or (t["form"], t["text"]) != (old[n]["form"], old[n]["text"])}
    ops = derive_with(base_text, target_text, redo)
    if normtags.prose(base_text) == normtags.prose(target_text):
        return ops          # only norm rule tags changed: every changed norm rule tag is an `untag` and a `tag`
    for n in sorted(redo & set(old)):
        if new[n]["form"] != old[n]["form"]:
            continue
        try:
            trial = derive_with(base_text, target_text, redo - {n})
            if apply_file(base_text, trial, "trial") == target_text:
                redo, ops = redo - {n}, trial
        except EditError:
            pass
    return ops


def derive_with(base_text, target_text, redo):
    old = {t["name"] for t in normtags.Source(base_text).tags}
    new = {t["name"] for t in normtags.Source(target_text).tags}
    mid_old = {n for n, _ in normtags.midline_anchors(base_text)}
    mid_new = {n for n, _ in normtags.midline_anchors(target_text)}
    gone = (old - new) | (mid_old - mid_new)
    ops = []
    text = base_text
    for n in sorted((old & redo) | gone | (mid_old & redo), key=lambda n: base_text.find(n)):
        ops.append({"untag": n[len("norm:"):]})
        text = apply_op(text, ops[-1])
    plain, tag_ops = tag_ops_backward(target_text, redo)
    rep = replace_ops(text, plain)
    return ops + rep + tag_ops


class Literal(str):
    pass


def literal_representer(dumper, s):
    return dumper.represent_scalar("tag:yaml.org,2002:str", s, style="|" if "\n" in s else None)


def dump(doc):
    def conv(x):
        if isinstance(x, dict):
            return {k: conv(v) for k, v in x.items()}
        if isinstance(x, list):
            return [conv(v) for v in x]
        return Literal(x) if isinstance(x, str) else x

    yaml.add_representer(Literal, literal_representer, Dumper=yaml.SafeDumper)
    return yaml.safe_dump(conv(doc), sort_keys=False, allow_unicode=True, width=1000)


def cmd_from_diff(a):
    clone = Path(a.clone)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from pr_check import resolve_base, git   # noqa: E402
    rev = git(clone, "rev-parse", a.rev).strip()
    base = git(clone, "rev-parse", a.base).strip() if a.base else resolve_base(clone, a.rev, None)
    paths = [f for f in git(clone, "diff", "--name-only", base, rev, "--", "*.adoc").split("\n") if f]
    doc = {"format": 1, "repo": a.repo}
    if a.pr:
        doc["pr"] = a.pr
    branch = subprocess.run(["git", "-C", str(clone), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    doc.update({"branch": branch, "base": base, "commit": rev})
    if a.description:
        doc["description"] = a.description
    doc["files"] = {}
    for path in paths:
        b, t = git_show(clone, base, path), git_show(clone, rev, path)
        ops = derive(b, t)
        if apply_file(b, ops, path) != t:
            sys.exit(f"{path}: the derived ops do not reproduce {rev[:12]} (a bug in from-diff)")
        doc["files"][path] = ops
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(dump(doc))
    counts = ", ".join(f"{p}: {len(o)} ops" for p, o in doc["files"].items())
    print(f"{a.output}: {counts}; reproduces {rev[:12]} from {base[:12]}")
    return 0


def cmd_from_files(a):
    """Like from-diff, for a change not yet committed: the base and the target are files."""
    b, t = Path(a.base_file).read_text(), Path(a.target_file).read_text()
    ops = derive(b, t)
    if apply_file(b, ops, a.path) != t:
        sys.exit(f"{a.path}: the derived ops do not reproduce {a.target_file} (a bug in from-files)")
    doc = {"format": 1, "repo": a.repo}
    for key in ("pr", "branch", "base"):
        if getattr(a, key):
            doc[key] = getattr(a, key)
    if a.description:
        doc["description"] = a.description
    doc["files"] = {a.path: ops}
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    Path(a.output).write_text(dump(doc))
    print(f"{a.output}: {a.path}: {len(ops)} ops; reproduces {a.target_file} from {a.base_file}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("apply")
    p.add_argument("edits")
    p.add_argument("clone")
    p = sub.add_parser("check")
    p.add_argument("edits")
    p.add_argument("clone")
    p.add_argument("--base")
    p.add_argument("--expect")
    p = sub.add_parser("from-diff")
    p.add_argument("clone")
    p.add_argument("--rev", required=True)
    p.add_argument("--repo", default=DEFAULT_REPO, help="OWNER/NAME on GitHub (default %(default)s)")
    p.add_argument("--base")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--pr", type=int)
    p.add_argument("--description")
    p = sub.add_parser("from-files")
    p.add_argument("base_file")
    p.add_argument("target_file")
    p.add_argument("--path", required=True, help="the file's path in the spec, e.g. src/priv/hypervisor.adoc")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--base", help="the commit base_file is taken from")
    p.add_argument("--repo", default=DEFAULT_REPO, help="OWNER/NAME on GitHub (default %(default)s)")
    p.add_argument("--branch")
    p.add_argument("--pr", type=int)
    p.add_argument("--description")
    a = ap.parse_args()
    return {"apply": cmd_apply, "check": cmd_check, "from-diff": cmd_from_diff,
            "from-files": cmd_from_files}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
