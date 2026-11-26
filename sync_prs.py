#!/usr/bin/env python3
"""Fetch merged pull requests by AUTHOR in the ORG organization and write data/prs.json.

Entries already in data/prs.json are reused when GitHub reports no update since and they were
built by the current SYNC_VERSION, so a normal run only fetches new or changed pull requests.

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
# Bump whenever the entry format or the parsing rules below change, so cached entries are rebuilt.
SYNC_VERSION = 2

API = "https://api.github.com"
MAINTAINER_ROLES = {"MEMBER", "OWNER", "COLLABORATOR"}
# azure-cli titles start with [Module] for user-facing changes and {Module} for internal ones.
TITLE_MODULE = re.compile(r"^\s*[\[{]([^\]}]+)[\]}]")
TEST_PATH = re.compile(r"(^|/)tests?/|(^|/)test_[^/]*$|_test\.py$")
# Section headings of the azure-cli pull request template, and the ones worth showing.
TEMPLATE_HEADING = re.compile(r"^\*\*(Related command|Description|Testing Guide|Test Results|History Notes)\*\*\s*$", re.M)
SHOWN_SECTIONS = ("Description", "Test Results")
ISSUE_LINK_LINE = re.compile(r"^\s*(fix(e[sd])?|close[sd]?|resolve[sd]?):?\s+\S+\s*$\n?", re.M | re.I)
# Rendered attachments point at signed URLs that expire after minutes; the original URL re-signs on every visit.
SIGNED_IMAGE = re.compile(r"https://private-user-images\.githubusercontent\.com/\d+/\d+-([0-9a-f-]{36})\.\w+\?jwt=[^\"']+")


def request(url, token, payload=None):
    req = urllib.request.Request(url, data=payload and json.dumps(payload).encode(), headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": "engineering-logbook-sync",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.read().decode(), response.headers.get("Link", "")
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
        text, link = request(url, token)
        data = json.loads(text)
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


def count_lines(files):
    """Added and removed lines split into source code, tests, and recorded test responses."""
    lines = {kind: {"added": 0, "removed": 0} for kind in ("code", "tests", "recordings")}
    for f in files:
        name = f["filename"]
        kind = "recordings" if "/recordings/" in name else "tests" if TEST_PATH.search(name) else "code"
        lines[kind]["added"] += f["additions"]
        lines[kind]["removed"] += f["deletions"]
    return lines


def extract_description(body):
    """The author's own description: the kept template sections, or the whole body when there is no template."""
    text = re.sub(r"<!--.*?-->", "", body or "", flags=re.S)
    text = re.split(r"^This checklist is used", text, maxsplit=1, flags=re.M)[0]
    text = re.sub(r"\n\s*-{3,}\s*$", "", text.rstrip())
    headings = list(TEMPLATE_HEADING.finditer(text))
    if headings:
        sections = []
        for heading, following in zip(headings, headings[1:] + [None]):
            name = heading.group(1)
            content = text[heading.end():following.start() if following else len(text)].strip()
            if name in SHOWN_SECTIONS and content:
                sections.append(content if name == "Description" else f"**{name}**\n\n{content}")
        text = "\n\n".join(sections)
    return ISSUE_LINK_LINE.sub("", text).strip()


def render_markdown(markdown, repo, token):
    if not markdown:
        return ""
    html, _ = request(f"{API}/markdown", token, {"text": markdown, "mode": "gfm", "context": repo})
    return SIGNED_IMAGE.sub(r"https://github.com/user-attachments/assets/\1", html).strip()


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


def repo_of(item):
    return item["repository_url"].removeprefix(f"{API}/repos/")


def load_cache(path):
    """Entries from a previous run keyed by repo#number, or {} when there is nothing usable."""
    try:
        return {f"{e['repo']}#{e['number']}": e for e in json.loads(path.read_text(encoding="utf-8"))}
    except FileNotFoundError:
        return {}
    except (ValueError, TypeError, KeyError) as err:
        print(f"Ignoring unreadable {path}, fetching everything: {err!r}", file=sys.stderr)
        return {}


def is_reusable(entry, item):
    return bool(entry) and entry.get("syncVersion") == SYNC_VERSION and entry.get("updatedAt") == item["updated_at"]


def fetch_pr(item, token):
    repo = repo_of(item)
    base = f"{API}/repos/{repo}/pulls/{item['number']}"
    pr = json.loads(request(base, token)[0])
    files = sorted(paginate(f"{base}/files?per_page=100", token), key=lambda f: -f["changes"])
    reviews = paginate(f"{base}/reviews?per_page=100", token)
    return {
        "repo": repo,
        "number": pr["number"],
        "title": pr["title"],
        "mergedAt": pr["merged_at"],
        "module": detect_module(repo, pr["title"], [f["filename"] for f in files]),
        "milestone": (pr.get("milestone") or {}).get("title"),
        "filesChanged": pr["changed_files"],
        "lines": count_lines(files),
        "descriptionHtml": render_markdown(extract_description(pr["body"]), repo, token),
        "approvals": pick_approvals(reviews),
        "updatedAt": item["updated_at"],
        "syncVersion": SYNC_VERSION,
    }


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GITHUB_TOKEN first, for example: export GITHUB_TOKEN=$(gh auth token)")

    query = urllib.parse.urlencode({"q": f"author:{AUTHOR} org:{ORG} is:pr is:merged", "per_page": 100})
    items = list(paginate(f"{API}/search/issues?{query}", token))
    print(f"Found {len(items)} merged pull requests by {AUTHOR} in {ORG}.", file=sys.stderr)
    if len(items) >= 1000:
        print("Warning: the search API returns at most 1000 results, so some may be missing.", file=sys.stderr)

    cache = load_cache(OUTPUT)
    entries = []
    fetched = 0
    for i, item in enumerate(items, 1):
        entry = cache.get(f"{repo_of(item)}#{item['number']}")
        if not is_reusable(entry, item):
            print(f"[{i}/{len(items)}] {item['html_url']}", file=sys.stderr)
            entry = fetch_pr(item, token)
            fetched += 1
        entries.append(entry)
    entries.sort(key=lambda entry: entry["mergedAt"])
    print(f"Fetched {fetched} new or updated pull requests, reused {len(entries) - fetched}.", file=sys.stderr)

    # Write to a temp file first so a failed run never leaves a half-written prs.json.
    OUTPUT.parent.mkdir(exist_ok=True)
    temp = OUTPUT.with_suffix(".json.tmp")
    temp.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(OUTPUT)
    print(f"Wrote {len(entries)} pull requests to {OUTPUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
