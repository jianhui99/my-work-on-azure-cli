# Engineering Logbook: My Work on Azure CLI

> A digital book you can flip through, recording the pull requests I got merged into Azure CLI as a Microsoft vendor.

* **Author**: `@huiii99`, Software Development Engineer, Microsoft vendor via Centific
* **Repositories**: `Azure/azure-cli` and other public repositories in the `Azure` organization
* **Data source**: [GitHub search: merged pull requests](https://github.com/search?q=author%3Ahuiii99+org%3AAzure+is%3Apr+is%3Amerged&type=pullrequests)

This is a personal portfolio and is not affiliated with Microsoft.
Everything in the book comes from public pull requests, and every entry links back to the original on GitHub so it can be checked one by one.

---

## 1. Goal

Show what I have done on Azure CLI as a vendor in a way that is clear and easy to browse.
The main readers are interviewers and my manager.
There is one rule: show only facts that can be verified, and never exaggerate.

---

## 2. Book structure

The book has a cover, a contents spread, one spread per pull request, and an appendix.
On desktop it shows two facing pages at a time, with a 3D page-turn animation.

### 2.1 Cover

* A cloth hardcover with a notebook label on it.
* The label is titled *Engineering Logbook*, followed by fill-in fields: Subject (Azure CLI), Kept by (huiii99, Microsoft vendor via Centific), Entries (number of pull requests and modules), and Period (first and last month).
* An `Open logbook` button. Clicking anywhere on the cover also opens the book.

### 2.2 Contents (spread)

* **Left page**: a short introduction and summary numbers (pull requests, modules, repositories, first and latest merge dates, lines changed).
* **Right page**: all pull requests in merge order, each row showing the entry number, title, module, pull request number, merge date, and page number.
  Module filters (`All`, `Network`, `Storage`, and so on, generated from the data) sit at the top.
  Clicking a row turns straight to that entry.

### 2.3 Pull request entries (one spread each)

* **Left page: the problem**
  * A title block in the style of engineering computation paper: Module, Entry (n of total), Repository, Pull request (links to GitHub), Approved by, and Merged.
  * The pull request title (without the `[Module]` prefix) and the main file changed.
  * Background: the problem or need behind the change (hand-written, see `notes.json`).
* **Right page: the change**
  * What I changed and why (hand-written, see `notes.json`).
  * Change size: files changed, whether test recordings are included, `+additions`, `-deletions`, and the net change.
  * Maintainer approval comments, quoted verbatim when there are any, styled as a reviewer's red-pen mark.

Entries without hand-written notes still show all the factual data.
Write notes for the 5 to 8 most representative pull requests first.

### 2.4 Appendix

* **Left page**: a bar chart of pull requests per module.
* **Right page**: tools and technologies (such as `Python`, `Azure SDK`, `Knack`, `pytest` and test recordings), a link to the source search, and the disclaimer.

### 2.5 Interaction

* Turn pages with the `←` / `→` keys, the buttons below the book, or by clicking the left or right half of the book.
* Every entry has its own URL (such as `#azure-cli-12345`, which includes the repository name so pull request numbers from different repositories never clash).
  It can be shared directly, and reloading stays on the same entry.
  The contents and appendix are at `#contents` and `#appendix`.
* On narrow screens (under 768px wide) or in portrait orientation, one page is shown at a time.
* When the system's reduce motion setting (`prefers-reduced-motion`) is on, pages switch instantly without the turn animation.

---

## 3. Technical design

```text
GitHub REST API ──▶ sync_prs.py ──▶ data/prs.json ─┐
                                                    ├──▶ GitHub Pages
                    hand-written ──▶ data/notes.json ┘

(Sync and deploy both run in GitHub Actions: on every push, every Sunday, or on demand.)
```

* **Data sync**: GitHub Actions runs `sync_prs.py` to generate static JSON, then publishes it together with the page.
  The browser never calls the GitHub API, so visitors cannot hit its rate limits.
  The `GITHUB_TOKEN` that Actions provides is enough to read public pull requests, so no extra secret is needed.
* **Front end**: plain HTML, CSS and JavaScript, with no framework and no build step.
  Page turns use CSS 3D transforms.
* **Deployment**: GitHub Pages with GitHub Actions as the source (`.github/workflows/pages.yml`), publishing the repository root.
  `data/prs.json` is a build output and is not committed.
* **Updates**: newly merged pull requests appear on the page within a week.
  To update right away, run `Sync and deploy` manually from the Actions tab.
  After writing notes, just push: every push also syncs and deploys.

### 3.1 `sync_prs.py`

It uses only the Python standard library and reads a token from the `GITHUB_TOKEN` environment variable.
All the data is public; the token only raises the rate limit.
Unauthenticated requests are limited to 60 per hour, while the script needs about 1 + 3 requests per pull request.

1. **Fetch every merged pull request** (following pagination to the end):
   ```http
   GET /search/issues?q=author:huiii99+org:Azure+is:pr+is:merged&per_page=100
   ```
2. **Fetch the details of each pull request**:
   * `GET /repos/{repo}/pulls/{number}`: `additions`, `deletions`, `changed_files`, `merged_at`.
   * `GET /repos/{repo}/pulls/{number}/files`: picks the main file (the non-test file with the most changed lines, preferring `.py`) and checks for files under `recordings/`.
   * `GET /repos/{repo}/pulls/{number}/reviews`: keeps only reviews whose `state` is `APPROVED` and whose `author_association` is `MEMBER`, `OWNER` or `COLLABORATOR`, skips bots, and keeps one approval per person.
3. **Detect the module**, using the first rule that matches:
   * The `[Module]` or `{Module}` prefix of the title (the azure-cli title convention).
   * The file path `command_modules/<module>/` (azure-cli) or `src/<extension>/` (azure-cli-extensions).
   * `Core` for changes to `azure-cli-core`.
   * Otherwise, the repository name (such as `azure-sdk-for-python`).
4. **Sort by `merged_at`** in ascending order and overwrite `data/prs.json`.

---

## 4. Data format

### 4.1 `data/prs.json` (generated, do not edit by hand)

```json
[
  {
    "repo": "Azure/azure-cli",
    "number": 12345,
    "title": "[Network] az network ...: ...",
    "mergedAt": "2025-12-14",
    "module": "Network",
    "mainFile": "src/azure-cli/azure/cli/command_modules/network/custom.py",
    "filesChanged": 4,
    "additions": 142,
    "deletions": 28,
    "hasTestRecordings": true,
    "approvals": [
      { "author": "<maintainer's GitHub handle>", "quote": "<approval comment verbatim, or an empty string>" }
    ]
  }
]
```

Entry numbers, pull request links and all summary numbers are computed by the page at render time and are not stored.

### 4.2 `data/notes.json` (hand-written)

Keyed by `repository#number`. Add only the pull requests you want to describe in detail:

```json
{
  "Azure/azure-cli#12345": {
    "problem": "The problem users hit or the need behind the change, in 2-3 sentences.",
    "change": "What I changed and why, in 2-3 sentences."
  }
}
```

---

## 5. Project layout

```text
.
├── README.md
├── index.html
├── style.css
├── app.js
├── sync_prs.py
├── test_sync_prs.py
├── .gitignore
├── .github/workflows/
│   └── pages.yml     # sync and deploy to GitHub Pages
└── data/
    ├── prs.json      # generated, not committed
    └── notes.json    # hand-written
```

---

## 6. Usage

### 6.1 Publish to GitHub Pages

1. Push the project to the `main` branch of a public GitHub repository (Pages on free accounts only works with public repositories).
2. In the repository's Settings → Pages, set Source to GitHub Actions.
3. Run `Sync and deploy` once from the Actions tab.
   If the run triggered by the push in step 1 failed because Pages was not enabled yet, just re-run it.
4. The page is at `https://<username>.github.io/<repository>/`.

GitHub disables scheduled workflows in public repositories after 60 days without commits.
Re-enable it from the Actions tab if that happens.

### 6.2 Local preview

```bash
export GITHUB_TOKEN=$(gh auth token)
python3 sync_prs.py          # generate data/prs.json
python3 test_sync_prs.py     # offline checks of the parsing rules, no network
python3 -m http.server       # preview at http://localhost:8000
```

The page loads JSON with `fetch()`, so opening `index.html` straight from disk (`file://`) cannot load the data.
Preview it through a local server instead.

---

## 7. Roadmap

- [x] Write `sync_prs.py` to generate `data/prs.json`.
- [x] Build the flipbook: cover, contents with module filters, entry spreads, appendix, keyboard navigation, shareable URLs, and single-page mode.
- [ ] Write `data/notes.json` for the 5 to 8 most representative pull requests.
- [ ] Push to GitHub, enable Pages (Source: GitHub Actions), and add the link to my resume and LinkedIn.
