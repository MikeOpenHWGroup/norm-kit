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
"""Read-only access to the public GitHub REST API, through curl, with no login.

Every response is saved under <project>/tmp/gh/ and reused while it is younger than max_age seconds,
because unauthenticated calls are limited to 60 an hour.

Usage as a script (prints the response):
  gh_api.py [--diff] [--max-age N] <api path or URL>
e.g.
  gh_api.py repos/riscv/riscv-isa-manual/pulls/3498
  gh_api.py --diff repos/riscv/riscv-isa-manual/pulls/3498
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "shared"))
from projectroot import ROOT  # noqa: E402

API = "https://api.github.com/"
DIFF = "application/vnd.github.v3.diff"
JSON = "application/vnd.github+json"


CACHE = ROOT / "tmp" / "gh"


class GitHubError(Exception):
    pass


def get(path, accept=JSON, max_age=600):
    """GET an API path (or full URL) and return the body as text."""
    url = path if path.startswith("http") else API + path.lstrip("/")
    key = hashlib.sha256(f"{accept} {url}".encode()).hexdigest()[:20]
    CACHE.mkdir(parents=True, exist_ok=True)
    body, meta = CACHE / f"{key}.body", CACHE / f"{key}.json"
    if body.is_file() and meta.is_file() and time.time() - body.stat().st_mtime < max_age:
        return body.read_text()
    headers = CACHE / f"{key}.headers"
    r = subprocess.run(["curl", "-sS", "-L", "-H", f"Accept: {accept}", "-H", "X-GitHub-Api-Version: 2022-11-28",
                        "-D", str(headers), "-o", str(body), "-w", "%{http_code}", url],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise GitHubError(f"curl failed for {url}: {r.stderr.strip()}")
    code = int(r.stdout.strip() or 0)
    hdr = {}
    for line in headers.read_text(errors="replace").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            hdr[k.strip().lower()] = v.strip()
    meta.write_text(json.dumps({"url": url, "accept": accept, "status": code,
                                "ratelimit_remaining": hdr.get("x-ratelimit-remaining")}))
    if code != 200:
        text = body.read_text(errors="replace")
        body.unlink()
        raise GitHubError(f"HTTP {code} for {url} (rate limit remaining {hdr.get('x-ratelimit-remaining')}): {text[:200]}")
    remaining = hdr.get("x-ratelimit-remaining")
    if remaining is not None and int(remaining) < 10:
        print(f"WARNING: only {remaining} unauthenticated GitHub API calls left this hour", file=sys.stderr)
    return body.read_text()


def get_json(path, max_age=600):
    return json.loads(get(path, JSON, max_age))


def get_pages(path, max_age=600, per_page=100, limit=10):
    """GET a list endpoint, following ?page= until a short page."""
    out = []
    sep = "&" if "?" in path else "?"
    for page in range(1, limit + 1):
        items = get_json(f"{path}{sep}per_page={per_page}&page={page}", max_age)
        out += items
        if len(items) < per_page:
            break
    return out


def get_diff(repo, pr, max_age=600):
    return get(f"repos/{repo}/pulls/{pr}", DIFF, max_age)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--diff", action="store_true", help="ask for the diff media type")
    ap.add_argument("--max-age", type=int, default=600)
    ap.add_argument("path")
    a = ap.parse_args()
    try:
        print(get(a.path, DIFF if a.diff else JSON, a.max_age))
    except GitHubError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
