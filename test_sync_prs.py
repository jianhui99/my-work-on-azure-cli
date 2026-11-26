"""Offline checks for the parsing helpers in sync_prs.py. Run: python3 test_sync_prs.py"""

from sync_prs import detect_module, pick_approvals, pick_main_file


def file(name, changes):
    return {"filename": name, "changes": changes}


def review(login, state="APPROVED", role="MEMBER", body="", user_type="User"):
    return {"user": {"login": login, "type": user_type}, "state": state, "author_association": role, "body": body}


assert detect_module("Azure/azure-cli", "[Network] `az network vnet`: Fix", []) == "Network"
assert detect_module("Azure/azure-cli", "{Core} Refactor loader", []) == "Core"
assert detect_module("Azure/azure-cli", "Fix typo", ["src/azure-cli/azure/cli/command_modules/vm/custom.py"]) == "vm"
assert detect_module("Azure/azure-cli", "Fix typo", ["src/azure-cli-core/azure/cli/core/_profile.py"]) == "Core"
assert detect_module("Azure/azure-cli-extensions", "Fix typo", ["src/aks-preview/setup.py"]) == "aks-preview"
assert detect_module("Azure/azure-cli", "Fix typo", ["src/azure-cli/setup.py"]) == "azure-cli"
assert detect_module("Azure/azure-sdk-for-python", "Fix typo", ["README.md"]) == "azure-sdk-for-python"

files = [
    file("src/x/tests/latest/recordings/test_a.yaml", 900),
    file("src/x/tests/latest/test_a.py", 300),
    file("src/x/HISTORY.rst", 50),
    file("src/x/custom.py", 40),
]
assert pick_main_file(files) == "src/x/custom.py"
assert pick_main_file([file("src/x/tests/test_a.py", 5)]) == "src/x/tests/test_a.py"
assert pick_main_file([]) is None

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

print("ok")
