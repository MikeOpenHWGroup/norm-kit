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
"""Check a norm rule tag change to an AsciiDoc specification before and after it becomes a Pull-Request.

  pr_check.py local   <clone> [--rev REV] [--base REF] [--allow-remove] [--allow-text]
  pr_check.py overlap <clone>... [--rev REV] [--base REF] [--author LOGIN] [--repo OWNER/NAME] [--near N] [--no-prs]
  pr_check.py posted  <pr#> [--draft FILE] [--clone DIR] [--repo OWNER/NAME]

local compares a change with its base:
  the change is the clone's working tree (or --rev), the base is the merge-base of HEAD (or --rev) with main (or --base).
  It lists the norm rule tags added, removed and changed (for a changed norm rule tag, the text it takes in and leaves out, or
  its old and new text whole when most of it is new), and reports
    ERROR   an ID (norm rule tag or any other anchor) removed or renamed       (--allow-remove to accept)
    ERROR   the prose changed once norm rule tag markup is removed              (--allow-text to accept, e.g. a typo PR)
    ERROR   a cross-reference that resolved in the base and no longer does, or a new one that does not resolve
    ERROR   a new ID that is already defined, in the same file or another (tags.rb and Asciidoctor fail)
    ERROR   a new [[norm:x]] that is not on a line of its own (it tags nothing), unless it is a row norm rule tag
    ERROR   a new [[norm:x]] in a table cell that cannot cover its row: not in the first cell, a row span, or a table
            whose rows do not each start on a new line (tags.rb fails)
    ERROR   a new norm rule tag in or on an admonition (NOTE, TIP, ...), which is non-normative (tags.rb fails)
    WARNING a norm rule tag that tags nothing, does not close, or is not recognised (see normtags.Source)
    WARNING a new inline norm rule tag right after a word character or ';', ':' or '}' (Asciidoctor will not see it)
    WARNING a new inline norm rule tag that wraps right after a bracketed construct (the guide's "gotcha")
    WARNING a new name that breaks the naming rules of tagging_normative_rules.adoc (only if the spec has that file)
  IDs and cross-references are read from every .adoc file under src/, or in the whole repository if src/ has none.
  This is a quick approximation of the upstream build; for riscv-isa-manual, build_check.py runs the real one.

overlap reports where the change in each clone touches the same or nearby lines as an open PR by --author
  (default $NORMKIT_GH_USER) or as the change in another of the clones named. The PR's hunks are placed in the base by
  their text, so PRs made from an older main still line up.

posted checks a PR once it is on GitHub:
  its diff against the clone's commit, its description against the draft (truncation, unbalanced backticks or
  quotes, stray characters, @mentions), and the conclusion of every check run. mergeable_state is shown but never
  taken as the build result.

Exit status: 1 if any ERROR, else 0.
"""
import argparse
import difflib
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_api  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
import normtags  # noqa: E402

DEFAULT_REPO = "riscv/riscv-isa-manual"
DEFAULT_AUTHOR = os.environ.get("NORMKIT_GH_USER")


# ---------------------------------------------------------------------------------------------------------------
# Git helpers


def git(clone, *args, check=True):
    r = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed in {clone}: {r.stderr.strip()}")
    return r.stdout


class Tree:
    """The .adoc files under src/ (or, if it has none, in the whole repository) at a revision, or in the working tree
    when rev is None."""

    def __init__(self, clone, rev=None):
        self.clone, self.rev = Path(clone), rev
        self._cache, self._all = {}, None

    def files(self, ext=".adoc"):
        if self._all is None:
            if self.rev is None:
                self._all = sorted(str(p.relative_to(self.clone)) for p in self.clone.rglob("*")
                                   if p.suffix in (".adoc", ".bib") and ".git" not in p.parts)
            else:
                self._all = sorted(git(self.clone, "ls-tree", "-r", "--name-only", self.rev).split("\n"))
            if any(f.startswith("src/") and f.endswith(".adoc") for f in self._all):
                self._all = [f for f in self._all if f.startswith("src/")]
        return [f for f in self._all if f.endswith(ext)]

    def read(self, path):
        if path not in self._cache:
            if self.rev is None:
                p = self.clone / path
                self._cache[path] = p.read_text(errors="replace") if p.is_file() else None
            else:
                r = subprocess.run(["git", "-C", str(self.clone), "show", f"{self.rev}:{path}"],
                                   capture_output=True, text=True, errors="replace")
                self._cache[path] = r.stdout if r.returncode == 0 else None
        return self._cache[path]

    def label(self):
        return self.rev[:12] if self.rev else "working tree"


BASE_CANDIDATES = ("upstream/main", "origin/main", "main")


def resolve_base(clone, rev, base):
    """The merge-base of HEAD (or rev) with base; with no base, with the most recent of main, origin/main, upstream/main.

    A clone's local main is often behind, and a branch that has merged a newer main would then seem to change
    everything that main changed since.
    """
    head = rev or "HEAD"
    if base:
        return git(clone, "merge-base", head, base).strip()
    bases = []
    for ref in BASE_CANDIDATES:
        if subprocess.run(["git", "-C", str(clone), "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],
                          capture_output=True).returncode == 0:
            bases.append(git(clone, "merge-base", head, ref).strip())
    if not bases:
        sys.exit(f"{clone}: none of {', '.join(BASE_CANDIDATES)} exists; give --base")
    best = bases[0]
    for b in bases[1:]:
        if subprocess.run(["git", "-C", str(clone), "merge-base", "--is-ancestor", best, b]).returncode == 0:
            best = b
    return best


def changed_files(clone, base, rev):
    args = ["diff", "--name-only", base] + ([rev] if rev else []) + ["--", "*.adoc"]
    return [f for f in git(clone, *args).split("\n") if f]


def diff_hunks(diff_text):
    """{file: [(old_start, old_len, old_lines, new_lines)]} from a unified diff (old_lines = context and '-' lines)."""
    out, cur, hunk = {}, None, None
    for line in diff_text.split("\n"):
        if line.startswith("diff --git"):
            cur, hunk = None, None
        elif line.startswith("+++ "):
            name = line[4:].strip()
            cur = name[2:] if name.startswith("b/") else None
            if cur:
                out.setdefault(cur, [])
        elif line.startswith("--- "):
            if line[4:].strip() == "/dev/null":
                cur = None
        elif line.startswith("@@") and cur:
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            hunk = [int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1), [], []]
            out[cur].append(hunk)
        elif hunk is not None and cur:
            if line.startswith(" "):
                hunk[2].append(line[1:])
                hunk[3].append(line[1:])
            elif line.startswith("-"):
                hunk[2].append(line[1:])
            elif line.startswith("+"):
                hunk[3].append(line[1:])
    return {f: [tuple(h) for h in hs] for f, hs in out.items()}


# ---------------------------------------------------------------------------------------------------------------
# local


GUIDE_EXT_SEGMENT = re.compile(r"^(?:[ABDFHQMSUV]|Z[a-z][a-z0-9]*|S[mshv][a-z0-9]*|Sv\d+x?\d*|X[a-z0-9]+|"
                               r"R-type|I-type|S-type|B-type|U-type|J-type)$")
BRACKET_BEFORE_WRAP = re.compile(r"\[[^\]\n]*\]\s*$")


def name_warnings(tag):
    name = tag[len("norm:"):] if tag.startswith("norm:") else tag
    w = []
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", name):
        w.append("has characters other than letters, digits, '_' and '-'")
    if re.search(r"_(op|acc|sz|enc|mode|rule|tbl|list)\d+$", name):
        w.append("is distinguished by a bare number")
    for seg in name.split("_"):
        if any(c.isupper() for c in seg) and not GUIDE_EXT_SEGMENT.match(seg):
            w.append(f"segment '{seg}' has capitals but does not look like an extension name")
    if "-" in name:
        w.append("has a hyphen: allowed only where the standard's name has a hyphen or a dot")
    if "__" in name or name.endswith("_") or name.startswith("_"):
        w.append("has an empty word")
    return w


def inline_warnings(raw, names):
    """Warnings for the inline norm rule tags named in names, from the raw source."""
    out = []
    for m in normtags.INLINE_RX.finditer(raw):
        if m.group(1) not in names:
            continue
        line = raw.count("\n", 0, m.start()) + 1
        before = raw[m.start() - 1] if m.start() > 0 else "\n"
        if before.isalnum() or before in "_;:}":
            out.append(f"line {line}: {m.group(1)} follows {before!r}, so Asciidoctor will not see the inline norm rule tag")
        # the gotcha: the tagged text wraps right after a bracketed construct
        end = raw.find("#", m.end())
        body = raw[m.end():end] if end != -1 else ""
        for seg in body.split("\n")[:-1]:
            if BRACKET_BEFORE_WRAP.search(seg):
                out.append(f"line {line}: {m.group(1)} wraps right after a bracketed construct "
                           f"({seg.strip()[-30:]!r}); check that build_check.py finds it")
                break
    return out


def all_ids(tree):
    """{id: [where it is defined]} and {file: [(xref id, line)]} across src/.

    An explicit ID has one entry ("file:line") per definition, so one defined twice in the same file counts twice;
    an auto-generated section ID or a section title (which <<Title>> resolves to) has one entry ("file") per file.
    """
    defs, refs = {}, {}
    for f in tree.files():
        raw = tree.read(f)
        if raw is None:
            continue
        explicit = set()
        for i, line in normtags.id_definitions(raw):
            defs.setdefault(i, []).append(f"{f}:{line}")
            explicit.add(i)
        for i in normtags.anchors(raw):
            if i not in explicit:
                defs.setdefault(i, []).append(f)
        refs[f] = normtags.xrefs(raw)
    for f in tree.files(".bib"):
        for i in normtags.bib_ids(tree.read(f) or ""):
            defs.setdefault(i, []).append(f)
    return defs, refs


def unresolved(defs, refs):
    return {(f, ref) for f, rs in refs.items() for ref, _ in rs if ref not in defs}


def cmd_local(a):
    clone = Path(a.clone)
    base = resolve_base(clone, a.rev, a.base)
    old_tree, new_tree = Tree(clone, base), Tree(clone, a.rev)
    files = changed_files(clone, base, a.rev)
    errors, warnings = [], []
    riscv_names = new_tree.read("tagging_normative_rules.adoc") is not None
    print(f"{clone.name}: {new_tree.label()} against base {base[:12]}")
    if not files:
        print("no .adoc file changed")
    for f in files:
        old_raw, new_raw = old_tree.read(f) or "", new_tree.read(f) or ""
        old_src, new_src = normtags.Source(old_raw), normtags.Source(new_raw)
        old_tags = {t["name"]: t for t in old_src.tags}
        new_tags = {t["name"]: t for t in new_src.tags}
        old_mid = {name for name, _ in normtags.midline_anchors(old_raw)}
        fixed = [n for n in new_tags if n not in old_tags and n in old_mid]   # was a mid-line anchor tagging nothing
        added = [n for n in new_tags if n not in old_tags and n not in old_mid]
        removed = [n for n in old_tags if n not in new_tags]
        changed = [n for n in new_tags if n in old_tags and
                   (new_tags[n]["text"] != old_tags[n]["text"] or new_tags[n]["form"] != old_tags[n]["form"])]
        print(f"\n== {f}: {len(old_tags)} -> {len(new_tags)} norm rule tags "
              f"({len(added)} added, {len(removed)} removed, {len(changed)} changed"
              f"{f', {len(fixed)} fixed' if fixed else ''})")
        for n in fixed:
            t = new_tags[n]
            print(f"  * {n} ({t['form']}, line {t['line']}), was a mid-line anchor with no text: {t['text']}")
        for n in added:
            t = new_tags[n]
            print(f"  + {n} ({t['form']}, line {t['line']}): {t['text']}")
        for n in removed:
            print(f"  - {n}: {old_tags[n]['text']}")
        for n in changed:
            o, t = old_tags[n], new_tags[n]
            form = f"{o['form']} -> {t['form']}, " if o["form"] != t["form"] else ""
            print(f"  ~ {n} ({form}line {t['line']})")
            show_text_change(o["text"], t["text"])
        # IDs
        gone = sorted(set(normtags.anchors(old_raw)) - set(normtags.anchors(new_raw)))
        if gone:
            msg = f"{f}: IDs removed or renamed: {', '.join(gone)}"
            (warnings if a.allow_remove else errors).append(msg)
        # prose
        old_p, new_p = normtags.prose(old_raw), normtags.prose(new_raw)
        if old_p != new_p:
            diff = list(difflib.unified_diff(old_p.split("\n"), new_p.split("\n"), "base", "change", n=0, lineterm=""))
            shown = "\n    " + "\n    ".join(diff[2:40]) + ("\n    ..." if len(diff) > 42 else "")
            if prose_key(old_p, xrefs=False) != prose_key(new_p, xrefs=False):
                (warnings if a.allow_text else errors).append(f"{f}: the wording changed, not only the norm rule tags:{shown}")
            else:
                if prose_key(old_p) != prose_key(new_p):
                    msg = f"{f}: cross-references retarget (they go with the IDs removed):"
                    (warnings if a.allow_remove else errors).append(msg + shown)
                if prose_key(old_p, xrefs=False, blanks=True) != prose_key(new_p, xrefs=False, blanks=True):
                    warnings.append(f"{f}: blank lines added or removed, which changes the block structure; "
                                    f"say why in the PR description:{shown}")
        # norm rule tag warnings that are new in this change
        old_w = {strip_line(w) for w in old_src.warnings}
        for w in new_src.warnings:
            if strip_line(w) in old_w or w.startswith("duplicate norm rule tag name"):   # an error below ("defined more than once")
                continue
            (errors if "on an admonition" in w else warnings).append(f"{f}: {w}")   # tags.rb fails on admonition norm rule tags
        for name, (line, reason) in new_src.row_problems.items():
            if name not in old_src.row_problems:
                errors.append(f"{f} line {line}: [[{name}]] cannot cover its table row: {reason}")
        old_hidden = {other for _, other, _ in normtags.hidden_ids(old_raw)}
        for name, other, line in normtags.hidden_ids(new_raw):
            if other not in old_hidden:
                errors.append(f"{f} line {line}: [[{name}]] hides the ID {other}, so cross-references to it break: "
                              f"put it after [[{other}]]")
        for name, line in normtags.midline_anchors(new_raw):
            if name not in old_mid and name not in new_src.row_problems:
                errors.append(f"{f} line {line}: [[{name}]] is not on a line of its own, so it tags nothing "
                              f"(tags.rb gives it empty text)")
        new_inline = {n for n in added + changed if new_tags[n]["form"] == "inline"}
        warnings += [f"{f}: {w}" for w in inline_warnings(new_raw, new_inline)]
        for n in added:
            for w in name_warnings(n) if riscv_names else ():
                warnings.append(f"{f}: new name {n} {w}")
    # cross-references and ID clashes over every source file
    old_defs, old_refs = all_ids(old_tree)
    new_defs, new_refs = all_ids(new_tree)
    for f, ref in sorted(unresolved(new_defs, new_refs) - unresolved(old_defs, old_refs)):
        lines = [str(ln) for r, ln in new_refs[f] if r == ref]
        errors.append(f"{f} line {', '.join(lines)}: <<{ref}>> does not resolve")
    pre = unresolved(new_defs, new_refs) & unresolved(old_defs, old_refs)
    if pre:
        print(f"\n(note: {len(pre)} cross-references that the local check cannot resolve were already in the base: "
              f"{', '.join(sorted({r for _, r in pre})[:8])}{' ...' if len(pre) > 8 else ''})")
    for i, where in sorted(new_defs.items()):
        if len(where) > 1 and len(old_defs.get(i, [])) < len(where):
            errors.append(f"ID {i} is defined more than once: {', '.join(where)}")
    return report(errors, warnings)


XREF_ANY = re.compile(r"<<[^<>\n]*>>")


def prose_key(p, xrefs=True, blanks=False):
    """The prose as lines, for comparison: without blank lines (unless blanks), and unless xrefs, with every <<...>>
    replaced by <<>> and without anchor lines (a removed ID is reported on its own)."""
    lines = p.split("\n")
    if not blanks:
        lines = [ln for ln in lines if ln.strip()]
    if not xrefs:
        lines = [XREF_ANY.sub("<<>>", ln) for ln in lines if not normtags.ANCHOR_LINE_RX.match(ln)]
    return lines


def strip_line(w):
    return re.sub(r"^line \d+: ", "", w)


MAX_FRAGMENTS = 4      # a changed norm rule tag with more differences than this ...
MIN_SIMILARITY = 0.6   # ... or less alike than this is shown as its old and new text whole


def show_text_change(old, new):
    """Print how a norm rule tag's text changed: what it now takes in and leaves out when the change is a moved boundary or a
    few words, or the old and new text whole when most of it is new (fragments of unrelated texts say nothing)."""
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    ops = [op for op in sm.get_opcodes() if op[0] != "equal"]
    if len(ops) > MAX_FRAGMENTS or sm.ratio() < MIN_SIMILARITY:
        print(f"      most of the text is different ({sm.ratio():.0%} alike):")
        print(f"      was: {old}")
        print(f"      now: {new}")
        return
    for op, i1, i2, j1, j2 in ops:
        if op in ("delete", "replace"):
            print(f"      left out: {old[i1:i2]!r}")
        if op in ("insert", "replace"):
            print(f"      taken in: {new[j1:j2]!r}")


def report(errors, warnings):
    print()
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    print("OK" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


# ---------------------------------------------------------------------------------------------------------------
# overlap


def locate(base_lines, hunk_old_lines, hint):
    """First line (1-based) at which hunk_old_lines occur in base_lines, nearest to hint; None if absent."""
    n = len(hunk_old_lines)
    if n == 0:
        return None
    hits = [i + 1 for i in range(len(base_lines) - n + 1) if base_lines[i:i + n] == hunk_old_lines]
    if not hits:
        return None
    return min(hits, key=lambda h: abs(h - hint))


def changed_ranges(hunks, base_text):
    """[(first, last, approx)] base lines touched by each hunk (context lines excluded)."""
    base_lines = base_text.split("\n") if base_text else []
    out = []
    for old_start, old_len, old_lines, new_lines in hunks:
        at = locate(base_lines, old_lines, old_start)
        approx = at is None
        start = old_start if approx else at
        # trim the context: count leading and trailing lines the hunk keeps
        lead = 0
        while lead < min(len(old_lines), len(new_lines)) and old_lines[lead] == new_lines[lead]:
            lead += 1
        trail = 0
        while (trail < min(len(old_lines), len(new_lines)) - lead
               and old_lines[-1 - trail] == new_lines[-1 - trail]):
            trail += 1
        first = start + lead
        last = max(first, start + len(old_lines) - trail - 1)
        out.append((first, last, approx))
    return out


def cmd_overlap(a):
    clones = [Path(c) for c in a.clones]
    base = resolve_base(clones[0], a.rev, a.base)
    base_tree = Tree(clones[0], base)
    changes = {}   # label -> {file: [(first, last, approx)]}
    for c in clones:
        cb = resolve_base(c, a.rev if c == clones[0] else None, a.base)
        d = git(c, "diff", "-U3", cb, *([a.rev] if a.rev and c == clones[0] else []), "--", "*.adoc")
        hunks = diff_hunks(d)
        changes[f"clone {c.name}"] = {f: changed_ranges(h, base_tree.read(f)) for f, h in hunks.items()}
    branches = {git(c, "rev-parse", "--abbrev-ref", "HEAD").strip() for c in clones}
    try:
        if not a.no_prs and not a.author:
            sys.exit("whose open PRs? give --author, set NORMKIT_GH_USER, or use --no-prs")
        pulls = [] if a.no_prs else gh_api.get_pages(f"repos/{a.repo}/pulls?state=open", max_age=a.max_age)
    except gh_api.GitHubError as e:
        sys.exit(str(e))
    mine = [p for p in pulls if p["user"]["login"] == a.author and p["head"]["ref"] not in branches]
    for p in mine:
        try:
            d = gh_api.get_diff(a.repo, p["number"], max_age=a.max_age)
        except gh_api.GitHubError as e:
            print(f"WARNING: #{p['number']}: {e}")
            continue
        hunks = {f: h for f, h in diff_hunks(d).items() if f.endswith(".adoc")}
        changes[f"#{p['number']} ({p['head']['ref']})"] = {f: changed_ranges(h, base_tree.read(f))
                                                         for f, h in hunks.items()}
    print(f"base {base[:12]}; {len(mine)} open PRs by {a.author} besides the clones' own branches")
    found = 0
    labels = list(changes)
    for i, la in enumerate(labels):
        for lb in labels[i + 1:]:
            if not la.startswith("clone") and not lb.startswith("clone"):
                continue   # PR against PR is not this change's business
            for f in sorted(set(changes[la]) & set(changes[lb])):
                for fa, ta, xa in changes[la][f]:
                    for fb, tb, xb in changes[lb][f]:
                        gap = max(fa, fb) - min(ta, tb)
                        if gap <= a.near:
                            found += 1
                            kind = "same lines" if gap <= 0 else f"{gap} line(s) apart"
                            approx = " (approximate: hunk not found in the base)" if xa or xb else ""
                            print(f"  {f}: {la} lines {fa}-{ta} and {lb} lines {fb}-{tb}: {kind}{approx}")
    print("no overlap" if not found else f"{found} overlap(s)")
    return 0


# ---------------------------------------------------------------------------------------------------------------
# posted


def read_draft(path):
    text = re.sub(r"\A(?:<!--.*?-->\s*)+", "", Path(path).read_text(), flags=re.S)      # the licence header
    title, body = None, text
    m = re.match(r"Title:\s*(.*)\n+---\n+", text)
    if m:
        title, body = m.group(1).strip(), text[m.end():]
    return title, body.strip()


def body_problems(body):
    out = []
    lines = body.replace("\r\n", "\n").split("\n")
    in_fence = False
    for n, line in enumerate(lines, 1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.count("`") % 2:
            out.append(f"line {n}: odd number of backticks: {line[:80]!r}")
        for m in re.finditer(r"`[^`\s][^`]*'(?=[\s.,;:)]|$)", line):
            if "`" not in line[m.end():m.end() + 2]:
                out.append(f"line {n}: a code span that ends with ' instead of `: {m.group(0)[:60]!r}")
        if re.search(r"@@@|�", line):
            out.append(f"line {n}: stray characters: {line[:80]!r}")
        if re.search(r"\S {3,}\S", line) and not line.lstrip().startswith("|"):
            out.append(f"line {n}: a run of spaces inside the line (pasted text?): {line[:80]!r}")
        for m in re.finditer(r"(?<![`\w])@([A-Za-z0-9-]+)", re.sub(r"`[^`]*`", "", line)):
            out.append(f"line {n}: @{m.group(1)} will notify that GitHub user")
    if in_fence:
        out.append("an unclosed ``` fence")
    if body and not re.search(r"[.!?:)`|*]\s*$", body.strip()):
        out.append(f"the description ends mid-sentence: {body.strip()[-60:]!r}")
    return out


def compare_body(draft, body):
    out = []
    dn, bn = " ".join(draft.split()), " ".join(body.split())
    ratio = difflib.SequenceMatcher(None, dn, bn, autojunk=False).ratio()
    out.append(f"similarity to the draft: {ratio:.2f} ({len(bn)} characters posted, {len(dn)} in the draft)")
    if len(bn) < 0.7 * len(dn):
        out.append("WARNING: the posted description is much shorter than the draft (truncated paste?)")
    paras = [p for p in re.split(r"\n\s*\n", draft) if p.strip()]
    for p in paras:
        pn = " ".join(p.split())
        best = max((difflib.SequenceMatcher(None, pn, " ".join(q.split()), autojunk=False).ratio()
                    for q in re.split(r"\n\s*\n", body) if q.strip()), default=0)
        if best < 0.6:
            out.append(f"draft paragraph not in the description (best match {best:.2f}): {pn[:90]!r}")
    return out


def changed_line_sets(diff_text):
    out = {}
    for f, hunks in diff_hunks(diff_text).items():
        rem, add = [], []
        for _, _, old_lines, new_lines in hunks:
            sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
            for op, i1, i2, j1, j2 in sm.get_opcodes():
                if op != "equal":
                    rem += old_lines[i1:i2]
                    add += new_lines[j1:j2]
        out[f] = (rem, add)
    return out


def cmd_posted(a):
    errors, warnings = [], []
    try:
        pr = gh_api.get_json(f"repos/{a.repo}/pulls/{a.pr}", max_age=a.max_age)
    except gh_api.GitHubError as e:
        sys.exit(str(e))
    sha = pr["head"]["sha"]
    state = "merged" if pr.get("merged") else pr["state"]
    print(f"#{a.pr} {pr['title']!r}")
    print(f"  {state}{', draft' if pr.get('draft') else ''}; branch {pr['head']['ref']} at {sha[:12]}; "
          f"mergeable_state {pr.get('mergeable_state')} (not the build result)")
    # description
    body = pr.get("body") or ""
    for p in body_problems(body):
        warnings.append(f"description {p}")
    if a.draft:
        title, draft = read_draft(a.draft)
        if title and title != pr["title"]:
            print(f"  title differs from the draft: draft {title!r}")
        for line in compare_body(draft, body):
            (warnings.append(line[len("WARNING: "):]) if line.startswith("WARNING: ") else print(f"  {line}"))
    # diff against the clone
    if a.clone:
        clone = Path(a.clone)
        head = git(clone, "rev-parse", "HEAD").strip()
        dirty = git(clone, "status", "--porcelain", "--untracked-files=no").strip()
        if head != sha:
            known = subprocess.run(["git", "-C", str(clone), "cat-file", "-e", f"{sha}^{{commit}}"]).returncode == 0
            rel = ""
            if known:
                if subprocess.run(["git", "-C", str(clone), "merge-base", "--is-ancestor", sha, head]).returncode == 0:
                    rel = " (the clone is ahead of the PR: push pending?)"
                elif subprocess.run(["git", "-C", str(clone), "merge-base", "--is-ancestor", head, sha]).returncode == 0:
                    rel = " (the PR is ahead of the clone: pull?)"
            warnings.append(f"the clone's HEAD {head[:12]} is not the PR head {sha[:12]}{rel}")
        if dirty:
            warnings.append(f"the clone has uncommitted changes: {dirty.splitlines()[:5]}")
        try:
            remote = changed_line_sets(gh_api.get_diff(a.repo, a.pr, max_age=a.max_age))
        except gh_api.GitHubError as e:
            sys.exit(str(e))
        base = resolve_base(clone, None, a.base)
        local = changed_line_sets(git(clone, "diff", "-U3", base, "HEAD"))
        if remote == local:
            print("  the PR's changed lines are the same as the clone's commits")
        else:
            for f in sorted(set(remote) | set(local)):
                if remote.get(f) != local.get(f):
                    errors.append(f"{f}: the PR's changed lines differ from the clone's (base {base[:12]}..HEAD)")
    # checks
    try:
        runs = gh_api.get_json(f"repos/{a.repo}/commits/{sha}/check-runs?per_page=100", max_age=60)["check_runs"]
        status = gh_api.get_json(f"repos/{a.repo}/commits/{sha}/status", max_age=60)
    except gh_api.GitHubError as e:
        sys.exit(str(e))
    print(f"  checks on {sha[:12]}:")
    if not runs and not status.get("statuses"):
        warnings.append("no check runs reported for the PR head (not started, or awaiting approval to run)")
    bad = ("failure", "cancelled", "timed_out", "action_required", "startup_failure", "stale")
    for r in runs:
        conc = r.get("conclusion") or r.get("status")
        print(f"    {r['name']}: {conc}")
        if conc in bad:
            errors.append(f"check {r['name']!r} {conc}: {r.get('html_url')}")
        elif r.get("status") != "completed":
            warnings.append(f"check {r['name']!r} is still {r.get('status')}")
    for s in status.get("statuses") or []:
        print(f"    {s['context']}: {s['state']}")
        if s["state"] in ("failure", "error"):
            errors.append(f"status {s['context']!r} {s['state']}")
        elif s["state"] == "pending":
            warnings.append(f"status {s['context']!r} is pending")
    return report(errors, warnings)


# ---------------------------------------------------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("local")
    p.add_argument("clone")
    p.add_argument("--rev", help="check this commit instead of the working tree")
    p.add_argument("--base", help="branch or commit to take the merge-base with (default main)")
    p.add_argument("--allow-remove", action="store_true")
    p.add_argument("--allow-text", action="store_true")
    p = sub.add_parser("overlap")
    p.add_argument("clones", nargs="+")
    p.add_argument("--rev", help="for the first clone, a commit instead of the working tree")
    p.add_argument("--base")
    p.add_argument("--author", default=DEFAULT_AUTHOR)
    p.add_argument("--repo", default=DEFAULT_REPO)
    p.add_argument("--near", type=int, default=3, help="report hunks this many lines apart or closer (default 3)")
    p.add_argument("--max-age", type=int, default=600)
    p.add_argument("--no-prs", action="store_true", help="compare the clones with each other only (no GitHub calls)")
    p = sub.add_parser("posted")
    p.add_argument("pr", type=int)
    p.add_argument("--draft")
    p.add_argument("--clone")
    p.add_argument("--base")
    p.add_argument("--repo", default=DEFAULT_REPO)
    p.add_argument("--max-age", type=int, default=300)
    a = ap.parse_args()
    return {"local": cmd_local, "overlap": cmd_overlap, "posted": cmd_posted}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
