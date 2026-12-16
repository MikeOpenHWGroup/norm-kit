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
"""Report the short forms of the terms of docs/terminology.md in the project's prose (principle 2).

Usage:  python3 tools/termcheck.py [FILE ...]

With no FILE, it checks the live prose files (PROSE_FILES, and every Python script of the skills and tools/).
It reports, with file, line and the text around it:
- "rule" or "rules" not preceded by "norm";
- the noun "tag" or "tags" not preceded by "norm rule";
- "rules file" and "norm tag", as a reminder of the full terms;
- "normative rule", which is allowed only where it defines the term (listed in the allowlist).
It exits 1 if it reports anything.

What is not prose is not checked: in Markdown, fenced code blocks, code spans, HTML comments and link targets; in
Python, the code itself (only comments and string literals are read), a string literal that is a bare key or value
or a regular expression, and HTML tags, CSS names and dotted names in a string; in both, quotes (a quote keeps its
wording), quoted single words, skill names, file names and paths (a word with a "/" that ends with "/" or names a
file).
In docs/terminology.md, the section *Replaced names* lists the old names on purpose and is not checked.

Other meanings of the words are allowed through tools/termcheck-allow.yaml: a list of phrases, each for every file
or for the files named in its `files`. A short form inside an allowed phrase on the same line (as written, before
anything is blanked) is not reported.
"""
import fnmatch
import io
import re
import sys
import tokenize
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ALLOW = Path(__file__).resolve().with_name("termcheck-allow.yaml")
PROSE_FILES = (
    ".claude/skills/norm-rules/SKILL.md",
    ".claude/skills/norm-rules/references.md",
    ".claude/skills/norm-rules/profiles/cv32e40p.md",
    ".claude/skills/norm-rules/profiles/riscv-isa.md",
    ".claude/skills/tag-compare/SKILL.md",
    ".claude/skills/tag-compare/profiles/cv32e40p.md",
    ".claude/skills/tag-compare/profiles/riscv-isa.md",
    ".claude/skills/dv-plan/SKILL.md",
    ".claude/skills/tag-pr/SKILL.md",
    ".claude/skills/tag-pr/profiles/riscv-isa.md",
    ".claude/skills/tag-pr/templates/pr-description.md",
    ".claude/skills/tag-pr/templates/removal-issue.md",
    ".claude/skills/tag-pr/templates/tracker.md",
    ".claude/skills/tag-pr/examples/hypervisor/README.md",
    "CLAUDE.md",
    "README.md",
    "CONTRIBUTING.md",
    "examples/rv32e/README.md",
    "examples/cv32e40p-hwloop/README.md",
    "docs/terminology.md",
)
PYTHON_GLOBS = (".claude/skills/*/scripts/*.py", ".claude/skills/*/scripts/*/*.py", "tools/*.py")
SKIP_SECTION = {"docs/terminology.md": "## Replaced names"}

SHORT_FORMS = (
    (re.compile(r"\bnorm[ -]tags?\b", re.I), "say \"norm rule tag\""),
    (re.compile(r"(?<!norm )\brules?[ -]files?\b", re.I), "say \"norm rules file\""),
    (re.compile(r"\bnormative rules?\b", re.I), "say \"norm rule\" (\"normative rule\" only where it defines the term)"),
    (re.compile(r"(?<!norm )(?<!normative )\brules?\b(?![ -]files?\b)", re.I), "say \"norm rule\""),
    (re.compile(r"(?<!norm rule )(?<!norm )\btags?\b", re.I), "say \"norm rule tag\" (the noun)"),
)
FENCE_RX = re.compile(r"^\s*(```|~~~)")
CODE_SPAN_RX = re.compile(r"(`+)(?:(?!\1).)+?\1")
LINK_TARGET_RX = re.compile(r"\]\([^)]*\)")
QUOTED_WORD_RX = re.compile(r"(['\"])[\w.\-/:*<>]+\1")
PATH_RX = re.compile(r"[\w.<>*{}\-]*/[\w.<>*{}\-/]*")
FILE_NAME_RX = re.compile(r"\b[\w\-]+\.(?:py|rb|md|yaml|adoc|rst|sh|html|json|txt|mk)\b")
SKILL_NAME_RX = re.compile(r"\b(?:norm-rules|tag-compare|tag-pr|dv-plan)\b")
BARE_LITERAL_RX = re.compile(r"[\w.\-/:*<>]*")
QUOTE_RX = re.compile(r"\"[^\"\n]{1,200}\"|\u201c[^\u201d\n]{1,200}\u201d")
REGEX_RX = re.compile(r"\\[bswdBSWD]|\(\?")
HTML_TAG_RX = re.compile(r"</?[a-z][^<>]*>")
CSS_RX = re.compile(r"--[\w-]+|(?<![\w])(?:\.[a-z][\w-]*)+|\b[A-Za-z_][\w-]*(?:\.[A-Za-z_][\w-]*)+")


def mask(text, rx, keep=None):
    """Replace each match of rx by spaces (or keep it when keep(match) is true), keeping the columns."""
    return rx.sub(lambda m: m.group(0) if keep and keep(m) else " " * len(m.group(0)), text)


def is_path(m):
    word = m.group(0)
    return word.endswith("/") or "." in word.rsplit("/", 1)[-1] or word.startswith(("http", "www"))


def clean(text, python=False):
    """The prose of one line: code spans, link targets, quotes, names and paths blanked; in Python also HTML tags,
    CSS names and dotted names."""
    if python:
        text = mask(text, HTML_TAG_RX)
        text = mask(text, CSS_RX)
    text = mask(text, CODE_SPAN_RX)
    text = mask(text, QUOTE_RX)
    text = mask(text, LINK_TARGET_RX)
    text = mask(text, QUOTED_WORD_RX)
    text = mask(text, FILE_NAME_RX)
    text = mask(text, SKILL_NAME_RX)
    return PATH_RX.sub(lambda m: " " * len(m.group(0)) if is_path(m) else m.group(0), text)


def markdown_lines(path, text):
    """(line number, line, prose) of a Markdown file: no fenced code, no HTML comments, no skipped section."""
    skip = SKIP_SECTION.get(path)
    in_fence = in_comment = in_skip = False
    for n, line in enumerate(text.splitlines(), 1):
        if skip and line.startswith("## "):
            in_skip = line.strip() == skip
        if in_skip:
            continue
        if FENCE_RX.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        out = ""
        rest = line
        while rest:
            if in_comment:
                end = rest.find("-->")
                if end < 0:
                    out += " " * len(rest)
                    rest = ""
                else:
                    out += " " * (end + 3)
                    rest = rest[end + 3:]
                    in_comment = False
            else:
                start = rest.find("<!--")
                if start < 0:
                    out += rest
                    rest = ""
                else:
                    out += rest[:start]
                    rest = rest[start:]
                    in_comment = True
        yield n, out, clean(out)


def python_lines(text):
    """(line number, line, prose) of a Python file: its comments and string literals, line by line; a string that
    is a bare key or value, or a regular expression, is skipped."""
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        return
    source = text.split("\n")
    fstart = None
    depth = 0
    for tok in tokens:
        # Python 3.12 splits an f-string into tokens: read it whole from the source, from its start to its end
        if tok.type == getattr(tokenize, "FSTRING_START", -1):
            if depth == 0:
                fstart = tok.start
            depth += 1
            continue
        if tok.type == getattr(tokenize, "FSTRING_END", -1):
            depth -= 1
            if depth == 0:
                (r0, c0), (r1, c1) = fstart, tok.end
                chunk = "\n".join(source[r0 - 1:r1])
                chunk = chunk[c0:len(chunk) - (len(source[r1 - 1]) - c1)]
                yield from string_lines(r0, chunk)
            continue
        if depth:
            continue
        if tok.type == tokenize.COMMENT:
            body = tok.string.lstrip("#")
            yield tok.start[0], body, clean(body, python=True)
        elif tok.type == tokenize.STRING:
            yield from string_lines(tok.start[0], tok.string)


def string_lines(start, literal):
    """(line number, line, prose) of one string literal; an f-string's replacement fields stand as "x"."""
    prefix = re.match(r"[A-Za-z]*", literal).group(0)
    body = re.sub(r"^[A-Za-z]*('''|\"\"\"|'|\")", "", literal)
    body = re.sub(r"('''|\"\"\"|'|\")$", "", body)
    if "f" in prefix.lower():
        body = re.sub(r"\{[^{}]*\}", "x", body)
    if BARE_LITERAL_RX.fullmatch(body.strip()) or REGEX_RX.search(body):
        return
    for i, line in enumerate(body.split("\n")):
        yield start + i, line, clean(line, python=True)


def load_allow():
    entries = yaml.safe_load(ALLOW.read_text()) if ALLOW.is_file() else []
    return [(re.compile(re.escape(e["phrase"]), re.I), e.get("files")) for e in entries or []]


def allowed_spans(rel, line, allow):
    spans = []
    for rx, files in allow:
        if files and not any(fnmatch.fnmatch(rel, f) for f in files):
            continue
        spans.extend(m.span() for m in rx.finditer(line))
    return spans


def check_file(path, allow):
    """Return the findings (rel, line number, column, message, line) of one file."""
    path = Path(path)
    try:
        rel = str(path.resolve().relative_to(ROOT))
    except ValueError:
        rel = str(path)
    text = path.read_text()
    lines = python_lines(text) if path.suffix == ".py" else markdown_lines(rel, text)
    findings = []
    for n, raw, prose in lines:
        spans = allowed_spans(rel, raw, allow)
        taken = []
        for rx, message in SHORT_FORMS:
            for m in rx.finditer(prose):
                s, e = m.span()
                if any(a <= s and e <= b for a, b in spans) or any(a <= s < b for a, b in taken):
                    continue
                taken.append((s, e))
                findings.append((rel, n, s + 1, f"{m.group(0)!r}: {message}", prose.strip()))
    return findings


def default_files():
    files = [ROOT / f for f in PROSE_FILES]
    for g in PYTHON_GLOBS:
        files.extend(sorted(p for p in ROOT.glob(g) if p.parent.name != "shared"))     # shared/ holds copies of tools/
    return [f for f in files if f.is_file()]


def main(argv):
    allow = load_allow()
    files = [Path(a) for a in argv] or default_files()
    findings = []
    for f in files:
        findings.extend(check_file(f, allow))
    for rel, n, col, message, line in findings:
        print(f"{rel}:{n}:{col}: {message}\n    {line}")
    print(f"termcheck: {len(findings)} short form(s) in {len(files)} file(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
