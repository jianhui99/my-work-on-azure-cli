"""Offline checks for the parsing helpers in sync_prs.py. Run: python3 test_sync_prs.py"""

import json
import tempfile
from pathlib import Path

from sync_prs import (
    SIGNED_IMAGE, SYNC_VERSION, count_lines, detect_module, extract_description,
    is_reusable, load_cache, pick_approvals,
)


def file(name, additions, deletions=0):
    return {"filename": name, "additions": additions, "deletions": deletions}


def review(login, state="APPROVED", role="MEMBER", body="", user_type="User"):
    return {"user": {"login": login, "type": user_type}, "state": state, "author_association": role, "body": body}


# Module detection
assert detect_module("Azure/azure-cli", "[Network] `az network vnet`: Fix", []) == "Network"
assert detect_module("Azure/azure-cli", "{Core} Refactor loader", []) == "Core"
assert detect_module("Azure/azure-cli", "Fix typo", ["src/azure-cli/azure/cli/command_modules/vm/custom.py"]) == "vm"
assert detect_module("Azure/azure-cli", "Fix typo", ["src/azure-cli-core/azure/cli/core/_profile.py"]) == "Core"
assert detect_module("Azure/azure-cli-extensions", "Fix typo", ["src/aks-preview/setup.py"]) == "aks-preview"
assert detect_module("Azure/azure-cli", "Fix typo", ["src/azure-cli/setup.py"]) == "azure-cli"
assert detect_module("Azure/aaz", "feat: upgrade api version", ["Commands/network/readme.md"]) == "aaz"

# Line counts by kind
assert count_lines([
    file("src/azure-cli-core/azure/cli/core/azlogging.py", 30, 1),
    file("src/azure-cli-core/azure/cli/core/tests/test_azlogging.py", 132),
    file("src/x/tests/latest/recordings/test_a.yaml", 900, 10),
    file("src/x/HISTORY.rst", 3),
]) == {
    "code": {"added": 33, "removed": 1},
    "tests": {"added": 132, "removed": 0},
    "recordings": {"added": 900, "removed": 10},
}

# Description extraction from the azure-cli template
template_body = """**Related command**
`az login`

**Description**
<!-- Explain the change -->
Fixes https://github.com/Azure/CLIPS/issues/21

Log files may contain secrets. **Bold** stays.

**Testing Guide**
cd /mnt/c/Users/someone/work

**Test Results**
| Test | Before | After |
|---|---|---|

**History Notes**


---

This checklist is used to make sure that common guidelines for a pull request are followed.
- [ ] The PR title and description has followed the guideline.
"""
assert extract_description(template_body) == (
    "Log files may contain secrets. **Bold** stays.\n\n"
    "**Test Results**\n\n| Test | Before | After |\n|---|---|---|"
)
assert extract_description("**Description**\n\n**Testing Guide**\nsteps") == ""
assert extract_description(None) == ""
# Without the template, the whole body is kept, including separators and issue references inside sentences.
free_body = "## Summary\nFixes #12 by caching results.\n\n---\n\nMore details."
assert extract_description(free_body) == free_body
assert extract_description("Close #7\n\nUpgrade the API version.") == "Upgrade the API version."

# Expiring attachment URLs are rewritten to the permanent ones
signed = ('<img src="https://private-user-images.githubusercontent.com/243723033/649144776-'
          'c3bdea62-07bf-49af-8f28-34ae8b091429.png?jwt=abc.def.ghi">')
assert SIGNED_IMAGE.sub(r"https://github.com/user-attachments/assets/\1", signed) == (
    '<img src="https://github.com/user-attachments/assets/c3bdea62-07bf-49af-8f28-34ae8b091429">'
)

# Approvals
reviews = [
    review("a", body="Looks good"),
    review("a"),
    review("b", state="COMMENTED", body="nit"),
    review("c", role="CONTRIBUTOR"),
    review("ci-bot", user_type="Bot"),
    {"user": None, "state": "APPROVED", "author_association": "MEMBER", "body": ""},
    review("d", body="  LGTM \n"),
]
assert pick_approvals(reviews) == [{"author": "a", "quote": "Looks good"}, {"author": "d", "quote": "LGTM"}]

# Cache
item = {"updated_at": "2026-06-02T10:00:00Z"}
assert is_reusable({"updatedAt": "2026-06-02T10:00:00Z", "syncVersion": SYNC_VERSION}, item)
assert not is_reusable({"updatedAt": "2026-06-01T10:00:00Z", "syncVersion": SYNC_VERSION}, item)
assert not is_reusable({"updatedAt": "2026-06-02T10:00:00Z", "syncVersion": SYNC_VERSION - 1}, item)
assert not is_reusable(None, item)

with tempfile.TemporaryDirectory() as tmp:
    cache_file = Path(tmp) / "prs.json"
    assert load_cache(cache_file) == {}
    cache_file.write_text("")
    assert load_cache(cache_file) == {}
    cache_file.write_text('{"not": "a list"}')
    assert load_cache(cache_file) == {}
    cache_file.write_text(json.dumps([{"repo": "Azure/azure-cli", "number": 1, "title": "t"}]))
    assert load_cache(cache_file) == {"Azure/azure-cli#1": {"repo": "Azure/azure-cli", "number": 1, "title": "t"}}

print("ok")
