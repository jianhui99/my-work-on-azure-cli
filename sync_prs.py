#!/usr/bin/env python3
"""Fetch merged pull requests by AUTHOR in the ORG organization and write data/prs.json.

Usage:
    export GITHUB_TOKEN=$(gh auth token)
    python3 sync_prs.py
"""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

AUTHOR = "huiii99"
ORG = "Azure"
OUTPUT = Path(__file__).resolve().parent / "data" / "prs.json"

API = "https://api.github.com"
MAINTAINER_ROLES = {"MEMBER", "OWNER", "COLLABORATOR"}
# azure-cli titles start with [Module] for user-facing changes and {Module} for internal ones.
TITLE_MODULE = re.compile(r"^\s*[\[{]([^\]}]+)[\]}]")
TEST_PATH = re.compile(r"(^|/)(tests?|recordings)/|(^|/)test_[^/]*$|_test\.py$")


def request(url, token):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "engineering-logbook-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response), response.headers.get("Link", "")
    except urllib.error.HTTPError as err:
        if err.code in (403, 429) and err.headers.get("X-RateLimit-Remaining") == "0":
            reset = datetime.fromtimestamp(int(err.headers.get("X-RateLimit-Reset", "0")), timezone.utc)
            raise SystemExit(f"GitHub rate limit used up while requesting {url}. It resets at {reset:%H:%M} UTC.")
        detail = err.read().decode(errors="replace")[:300]
        raise SystemExit(f"GitHub API returned {err.code} for {url}: {detail}")
    except urllib.error.URLError as err:
        raise SystemExit(f"Could not reach GitHub for {url}: {err.reason}")


def paginate(url, token):
    """Yield the items of every page, following the Link header."""
    while url:
        data, link = request(url, token)
        yield from data["items"] if isinstance(data, dict) else data
        next_page = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = next_page.group(1) if next_page else None


def detect_module(repo, title, paths):
    """Title prefix first, then the first path (most changed first) that names a module, then the repo."""
    prefix = TITLE_MODULE.match(title)
    if prefix:
        return prefix.group(1).strip()
    for path in paths:
        if match := re.search(r"command_modules/([^/]+)/", path):
            return match.group(1)
        if "azure-cli-core/" in path:
            return "Core"
        if repo.endswith("/azure-cli-extensions") and (match := re.match(r"src/([^/]+)/", path)):
            return match.group(1)
    return repo.split("/")[1]


def pick_main_file(files):
    """The non-test file with the most changed lines, preferring Python sources."""
    candidates = [f for f in files if not TEST_PATH.search(f["filename"])] or files
    python = [f for f in candidates if f["filename"].endswith(".py")] or candidates
    return max(python, key=lambda f: f["changes"])["filename"] if python else None


def pick_approvals(reviews):
    """One approval per maintainer, keeping a non-empty comment over a later empty one."""
    approvals = {}
    for review in reviews:
        user = review.get("user") or {}
        login = user.get("login")
        if (not login or user.get("type") == "Bot" or review.get("state") != "APPROVED"
                or review.get("author_association") not in MAINTAINER_ROLES):
            continue
        quote = (review.get("body") or "").strip()
        if quote or login not in approvals:
            approvals[login] = quote
    return [{"author": author, "quote": quote} for author, quote in approvals.items()]


def fetch_pr(item, token):
    repo = item["repository_url"].removeprefix(f"{API}/repos/")
    base = f"{API}/repos/{repo}/pulls/{item['number']}"
    pr, _ = request(base, token)
    files = sorted(paginate(f"{base}/files?per_page=100", token), key=lambda f: -f["changes"])
    reviews = paginate(f"{base}/reviews?per_page=100", token)
    return {
        "repo": repo,
        "number": pr["number"],
        "title": pr["title"],
        "mergedAt": pr["merged_at"][:10],
        "module": detect_module(repo, pr["title"], [f["filename"] for f in files]),
        "mainFile": pick_main_file(files),
        "filesChanged": pr["changed_files"],
        "additions": pr["additions"],
        "deletions": pr["deletions"],
        "hasTestRecordings": any("/recordings/" in f["filename"] for f in files),
        "approvals": pick_approvals(reviews),
    }, pr["merged_at"]


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN first, for example: export GITHUB_TOKEN=$(gh auth token)")

    query = urllib.parse.urlencode({"q": f"author:{AUTHOR} org:{ORG} is:pr is:merged", "per_page": 100})
    items = list(paginate(f"{API}/search/issues?{query}", token))
    print(f"Found {len(items)} merged pull requests by {AUTHOR} in {ORG}.", file=sys.stderr)
    if len(items) >= 1000:
        print("Warning: the search API returns at most 1000 results, so some may be missing.", file=sys.stderr)

    results = []
    for i, item in enumerate(items, 1):
        print(f"[{i}/{len(items)}] {item['html_url']}", file=sys.stderr)
        results.append(fetch_pr(item, token))
    results.sort(key=lambda result: result[1])
    entries = [entry for entry, _ in results]

    # Write to a temp file first so a failed run never leaves a half-written prs.json.
    OUTPUT.parent.mkdir(exist_ok=True)
    temp = OUTPUT.with_suffix(".json.tmp")
    temp.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(OUTPUT)
    print(f"Wrote {len(entries)} pull requests to {OUTPUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
