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
"""Run the real riscv-isa-manual build (Docker) on a change and compare its norm rule tags with the base's.

  build_check.py <clone> [--rev REV] [--base REF | --no-base] [--targets "build check-xrefs"] [--label NAME]
  build_check.py --compare-only <label>        re-run the comparison on a finished build

The build never runs in the clone itself. It runs in a scratch clone under <project>/tmp/build/<label>/repo
(label: the clone's directory name, by default), made with `git clone --shared` at HEAD (or --rev) plus, without
--rev, the clone's uncommitted changes. docs-resources is copied in from a cache under tmp/build/docs-resources/<sha>,
cloned once from GitHub at the commit the spec pins. The diagram cache stays in tmp/build/<label>/diagram-cache
between runs. So the clone gets no build/, no .diagram-cache and no submodule checkout.

The default targets are the Makefile's `build` (PDF, HTML, EPUB, norm rule tags JSON, normative-rules JSON and HTML, and the
xref-fallback check) and `check-xrefs` (the "possible invalid reference" check); make runs with -k so that one
failing target does not hide the others. The Makefile passes --failure-level=WARN, so any Asciidoctor warning fails it.

Then it reports:
  - every Asciidoctor WARNING/ERROR and 'possible invalid reference' line in the log;
  - the norm rule tag diff from tags.rb itself: build/riscv-spec-norm-tags.json against the base's (the merge-base with main,
    built once per commit with the build-tags target and cached as tmp/build/base-<sha12>);
  - where shared/normtags.py (used by pr_check.py and compare_tags.py) disagrees with tags.rb: norm rule tags one sees and the
    other does not, and norm rule tags whose text differs by more than punctuation and markup.

Exit status: 1 if make failed, a new norm rule tag is missing from tags.rb, or tags.rb reports a norm rule tag the source has not.
"""
import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pr_check import git, resolve_base  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
import normtags  # noqa: E402
from projectroot import ROOT  # noqa: E402

BUILD = ROOT / "tmp" / "build"
DOCS_RESOURCES_URL = "https://github.com/riscv/docs-resources"
TAGS_JSON = "build/riscv-spec-norm-tags.json"
LOG_RX = re.compile(r"(asciidoctor: (WARNING|ERROR|FAILED)|possible invalid reference|^make(\[\d+\])?: \*\*\*|"
                    r"Error \d+|Traceback|ERROR:)")


def run(cmd, cwd=None, log=None, env=None):
    """Run cmd; append its output to log (a Path) if given; return the exit status."""
    if log is None:
        return subprocess.run(cmd, cwd=cwd, env=env).returncode
    with open(log, "a") as fh:
        fh.write(f"\n$ {' '.join(cmd)}\n")
        fh.flush()
        return subprocess.run(cmd, cwd=cwd, env=env, stdout=fh, stderr=subprocess.STDOUT).returncode


def docs_resources(sha):
    cache = BUILD / "docs-resources" / sha
    if not (cache / "global-config.adoc").is_file():
        if cache.exists():
            shutil.rmtree(cache)
        cache.parent.mkdir(parents=True, exist_ok=True)
        if run(["git", "clone", "-q", DOCS_RESOURCES_URL, str(cache)]) != 0:
            sys.exit("cannot clone docs-resources")
        if run(["git", "-C", str(cache), "checkout", "-q", "--detach", sha]) != 0:
            sys.exit(f"docs-resources has no commit {sha}")
    return cache


def prepare(clone, commit, worktree_diff, label):
    """Make tmp/build/<label>/repo at commit (plus the diff), with docs-resources in place. Return its path."""
    top = BUILD / label
    repo = top / "repo"
    if repo.exists():
        shutil.rmtree(repo)
    top.mkdir(parents=True, exist_ok=True)
    (top / "diagram-cache").mkdir(exist_ok=True)
    if run(["git", "clone", "-q", "--shared", "--no-checkout", str(Path(clone).resolve()), str(repo)]) != 0:
        sys.exit(f"cannot clone {clone}")
    if run(["git", "-C", str(repo), "checkout", "-q", "--detach", commit]) != 0:
        sys.exit(f"cannot check out {commit}")
    if worktree_diff:
        patch = top / "worktree.patch"
        patch.write_text(worktree_diff)
        if run(["git", "-C", str(repo), "apply", "--whitespace=nowarn", str(patch)]) != 0:
            sys.exit("cannot apply the clone's uncommitted changes")
    m = re.search(r"commit ([0-9a-f]{40})\tdocs-resources", git(repo, "ls-tree", "HEAD", "docs-resources"))
    if not m:
        sys.exit("the spec does not pin a docs-resources commit")
    dr = repo / "docs-resources"
    if dr.exists():
        shutil.rmtree(dr)
    shutil.copytree(docs_resources(m.group(1)), dr, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    return repo


def make(repo, targets, log):
    env = dict(os.environ, PWD=str(repo))
    start = time.time()
    status = run(["make", "-k", *targets, "DIAGRAM_CACHE_DIR=../diagram-cache"], cwd=repo, log=log, env=env)
    return status, time.time() - start


def build_base(clone, base):
    label = f"base-{base[:12]}"
    tags = BUILD / label / "repo" / TAGS_JSON
    if tags.is_file():
        return tags, "cached"
    repo = prepare(clone, base, None, label)
    log = BUILD / label / "make.log"
    log.write_text("")
    status, secs = make(repo, ["build-tags"], log)
    if status != 0 or not tags.is_file():
        sys.exit(f"the base build failed: see {log}")
    return tags, f"built in {secs / 60:.1f} min"


# ---------------------------------------------------------------------------------------------------------------
# Comparison


ATTR_LIST_RX = re.compile(r"\[(?:%|[a-z-]+=|source\b|wavedrom\b|bytefield\b|separator=)[^\]\n]*\]")


def same_text(form, source, converted):
    """How alike the text of a norm rule tag is in the source and from tags.rb, from 0 to 1. tags.rb gives a row
    norm rule tag as a table with the header row, so only the end of its text is compared."""
    a, b = key(source), key(converted)
    if a == b or (form == "row" and a and b.endswith(a)):
        return 1.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def key(text):
    """Text reduced to letters and digits, so that markup, punctuation, entities and cross-references do not count.

    Cross-references are left out because tags.rb adds the text that the document shows for a text-less <<ref>> (before
    December 2026 it dropped one from a paragraph norm rule tag, and left an inline norm rule tag's as escaped source).
    """
    text = ATTR_LIST_RX.sub(" ", text)                       # tags.rb keeps a block's attribute lines (since December 2026)
    text = re.sub(r"(?<!\\)\{\w[\w-]*\}", " ", text)            # ... and resolves attribute references
    text = re.sub(r"(<<|&lt;&lt;).*?(>>|&gt;&gt;)", " ", text)
    text = re.sub(r"&#?\w+;", " ", text)
    text = re.sub(r"\b(csr|insn|ext|qty|anchor|xref|footnote|link|image|kbd|pass)(:+)", " ", text)
    return re.sub(r"[^0-9A-Za-z]+", "", text).lower()


def source_tags(repo):
    """{norm rule tag name: (file, line, form, source text)} from normtags over every .adoc file under src/."""
    out = {}
    for p in sorted((repo / "src").rglob("*.adoc")):
        src = normtags.Source(p.read_text(errors="replace"))
        for t in src.tags:
            out.setdefault(t["name"], (str(p.relative_to(repo)), t["line"], t["form"], t["text"]))
    return out


def compare(repo, base_json, out):
    errors = []
    tags = json.loads((repo / TAGS_JSON).read_text())["tags"]
    print(f"\ntags.rb: {len(tags)} norm rule tags in the book", file=out)
    new_names = set()
    if base_json:
        base = json.loads(Path(base_json).read_text())["tags"]
        added = sorted(set(tags) - set(base))
        removed = sorted(set(base) - set(tags))
        changed = sorted(n for n in set(tags) & set(base) if tags[n] != base[n])
        new_names = set(added) | set(changed)
        print(f"against the base: {len(added)} added, {len(removed)} removed, {len(changed)} changed", file=out)
        for n in added:
            print(f"  + {n}: {tags[n]}", file=out)
        for n in sorted(new_names):
            if not tags[n].strip():
                print(f"WARNING: tags.rb gives {n} empty text: right only for a diagram, and only before December 2026", file=out)
        for n in removed:
            print(f"  - {n}: {base[n]}", file=out)
        for n in changed:
            print(f"  ~ {n}", file=out)
            sm = difflib.SequenceMatcher(None, base[n], tags[n], autojunk=False)
            for op, i1, i2, j1, j2 in sm.get_opcodes():
                if op in ("delete", "replace"):
                    print(f"      left out: {base[n][i1:i2]!r}", file=out)
                if op in ("insert", "replace"):
                    print(f"      taken in: {tags[n][j1:j2]!r}", file=out)
    src = source_tags(repo)
    only_src = sorted(set(src) - set(tags))
    only_rb = sorted(set(tags) - set(src))
    differ = []
    diagrams = 0
    for n in sorted(set(src) & set(tags)):
        if src[n][3].startswith("include::"):
            diagrams += 1   # an included diagram: tags.rb gives its source, or no text before December 2026
            continue
        if src[n][2] == "row" and not tags[n].strip():
            # tags.rb from before December 2026, or a row it refuses
            print(f"  no text for the row norm rule tag {n} ({src[n][0]} line {src[n][1]}): the docs-resources commit "
                  f"that the spec pins may be too old for row norm rule tags", file=out)
            if n in new_names or not base_json:
                errors.append(f"tags.rb gives the row norm rule tag {n} no text")
            continue
        ratio = same_text(src[n][2], src[n][3], tags[n])
        if ratio < 0.9:
            differ.append((ratio, n))
    print(f"\nnormtags.py against tags.rb: {len(src)} norm rule tags in the source, {len(only_src)} that tags.rb does not report,"
          f" {len(only_rb)} that normtags.py does not find, {len(differ)} whose text differs (similarity < 0.90);"
          f" {diagrams} norm rule tags on included diagrams, whose text is not compared",
          file=out)
    for n in only_src:
        f, line, form, text = src[n]
        new = " (NEW in this change)" if n in new_names or not base_json else ""
        print(f"  not in tags.rb: {n} ({f} line {line}, {form}){new}: {text[:100]}", file=out)
        if new:
            errors.append(f"{n} is in the source but tags.rb does not report it")
    for n in only_rb:
        print(f"  not found by normtags.py: {n}: {tags[n][:100]}", file=out)
        if n in new_names:
            errors.append(f"tags.rb reports {n}, which normtags.py does not find in the source")
    for ratio, n in sorted(differ):
        f, line, form, text = src[n]
        print(f"  text differs ({ratio:.2f}): {n} ({f} line {line}, {form})\n"
              f"      source:  {text[:160]}\n      tags.rb: {tags[n][:160]}", file=out)
    return errors


def log_problems(log):
    out = []
    for line in Path(log).read_text(errors="replace").splitlines():
        if LOG_RX.search(line) and not line.lstrip().startswith(("docker run", "$ ", "cd ")):   # skip echoed commands
            out.append(line.strip())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clone", nargs="?")
    ap.add_argument("--rev", help="build this commit instead of HEAD plus the uncommitted changes")
    ap.add_argument("--base", help="branch or commit to take the merge-base with (default: newest main)")
    ap.add_argument("--no-base", action="store_true", help="skip the base build and the norm rule tag diff")
    ap.add_argument("--targets", default="build check-xrefs")
    ap.add_argument("--label")
    ap.add_argument("--compare-only", metavar="LABEL")
    a = ap.parse_args()

    if a.compare_only:
        top = BUILD / a.compare_only
        meta = json.loads((top / "run.json").read_text())
        errors = compare(top / "repo", meta.get("base_json"), sys.stdout)
        for e in errors:
            print(f"ERROR: {e}")
        return 1 if errors else 0
    if not a.clone:
        ap.error("give a clone (or --compare-only LABEL)")

    clone = Path(a.clone).resolve()
    label = a.label or clone.name
    commit = git(clone, "rev-parse", a.rev or "HEAD").strip()
    diff = None if a.rev else git(clone, "diff", "--binary", "HEAD")
    top = BUILD / label
    print(f"{clone.name}: {commit[:12]}{' plus uncommitted changes' if diff else ''}; build in {top}")

    base_json, base_note = None, ""
    if not a.no_base:
        base = resolve_base(clone, a.rev, a.base)
        base_json, base_note = build_base(clone, base)
        print(f"base {base[:12]}: norm rule tags {base_note}")

    repo = prepare(clone, commit, diff, label)
    log = top / "make.log"
    log.write_text("")
    (top / "run.json").write_text(json.dumps({"clone": str(clone), "commit": commit, "uncommitted": bool(diff),
                                              "targets": a.targets, "base_json": str(base_json) if base_json else None,
                                              "started": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=1))
    status, secs = make(repo, a.targets.split(), log)
    print(f"make -k {a.targets}: exit {status} after {secs / 60:.1f} min; log {log}")
    errors = []
    if status != 0:
        errors.append(f"make failed (exit {status})")
    problems = log_problems(log)
    if problems:
        print(f"\n{len(problems)} problem line(s) in the log:")
        for p in problems[:60]:
            print(f"  {p}")
    built = sorted((repo / "build").glob("*")) if (repo / "build").is_dir() else []
    print("\nbuilt: " + ", ".join(f"{p.name} ({p.stat().st_size // 1024} KiB)" for p in built if p.is_file()))
    if (repo / TAGS_JSON).is_file():
        errors += compare(repo, base_json, sys.stdout)
    else:
        errors.append(f"no {TAGS_JSON}")
    print()
    for e in errors:
        print(f"ERROR: {e}")
    print("OK" if not errors else f"{len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
