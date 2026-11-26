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

The book has a cover, a contents spread, an overview spread, one spread per pull request, and a closing spread for the command model updates.
On desktop it shows two facing pages at a time, with a 3D page-turn animation.

### 2.1 Cover

* A cloth hardcover with a notebook label on it.
* The label is titled *Engineering Logbook*, followed by fill-in fields: Subject (Azure CLI), Kept by (huiii99, Microsoft vendor via Centific), Entries (number of pull requests and modules), and Period (first and last month).
* An `Open logbook` button. Clicking anywhere on the cover also opens the book.

### 2.2 Contents (spread)

* **Left page**: a short introduction and summary numbers (merged pull requests, how many have their own entry, command model updates, repositories, first and latest merge dates).
* **Right page**: all entries in merge order, each row showing the entry number, title, module, pull request number, merge date, and page number, followed by one row for the command model updates.
  Module filters (`All`, `Network`, `Compute`, and so on, generated from the data) sit at the top.
  Clicking a row turns straight to that entry.

### 2.3 Overview (spread)

* **Left page**: a bar chart of pull requests per module.
* **Right page**: tools and technologies (such as `Python`, `Azure SDK`, `Knack`, `pytest` and test recordings), a link to the source search, and the disclaimer.

### 2.4 Pull request entries (one spread each)

* **Left page: the facts**
  * A title block in the style of engineering computation paper: Module, Entry (n of total), Pull request (links to GitHub), Merged, Approved by, and Released in.
    Released in comes from the azure-cli release milestone (such as "June 2026"); a release whose date has not come yet shows as Planned for, and other milestones such as "Backlog" are not shown.
  * The pull request title, without the `[Module]` or `{Module}` prefix.
  * Change size: lines added and removed in source code, tests, and test recordings, with the total and the number of files changed.
  * Maintainer approval comments, quoted verbatim when there are any, styled as a reviewer's red-pen mark.
* **Right page: the story**
  * The pull request description as I wrote it on GitHub, with code, lists, tables and images.
    For the azure-cli template, only the Description and Test Results sections are shown; the Testing Guide, the checklist, and lines that only link an issue are left out.
  * Long descriptions scroll within the page, and the bottom edge fades while there is more to read.
  * A hand-written entry in `notes.json` replaces the description when the original is not clear enough.

Pull requests to `Azure/aaz` are mostly generated command models, so they do not get their own entries.
They share one spread after the last entry: an explanation on the left and the full list, linking to GitHub, on the right.

### 2.5 Year in review (only with `?review=1`)

Opening the page with `?review=1` (for example `https://<username>.github.io/<repository>/?review=1`) adds a spread right after the cover for performance reviews.
Without the parameter, the book stays exactly as described above.
The parameter is not private: anyone can add it, so put nothing in `data/review.json` that should not be public.

* **Left page**: pull requests merged per month in the review period, followed by merged pull requests, how many shipped in Azure CLI releases and in how many releases, features, fixes and migrations (judged by the first word of each title), and the maintainers who approved them.
  A `Copy summary` button copies all of this, with the highlights, as plain text for a review form.
* **Right page**: hand-picked highlights from `data/review.json`, each with its title, release, a one-sentence impact, and a link to its entry.

Line counts are left out on purpose: generated code and test recordings make them large without saying much.

### 2.6 Interaction

* Turn pages with the `←` / `→` keys, the buttons below the book, or by clicking the left or right half of the book.
* Every entry has its own URL (such as `#azure-cli-12345`, which includes the repository name so pull request numbers from different repositories never clash).
  It can be shared directly, and reloading stays on the same entry.
  The contents, overview and command model updates are at `#contents`, `#overview` and `#aaz`.
* Jumping several pages at once (for example from the contents) turns the current page and the target page together as one thick block, instead of turning every page in between.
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
* **Incremental sync**: each run downloads the `data/prs.json` currently published on Pages and reuses every entry GitHub has not reported as updated since.
  A normal run only fetches details for new or changed pull requests, which keeps it fast and well within the rate limit as the list grows.
  After changing the entry format or the parsing rules in `sync_prs.py`, bump its `SYNC_VERSION` so the next run rebuilds every entry.

### 3.1 `sync_prs.py`

It uses only the Python standard library and reads a token from the `GITHUB_TOKEN` environment variable.
All the data is public; the token only raises the rate limit.
Unauthenticated requests are limited to 60 per hour, while a full sync needs 1 search request plus up to 4 requests per pull request.

1. **Fetch every merged pull request** (following pagination to the end):
   ```http
   GET /search/issues?q=author:huiii99+org:Azure+is:pr+is:merged&per_page=100
   ```
2. **Fetch the details of each pull request**:
   * `GET /repos/{repo}/pulls/{number}`: title, body, `changed_files`, `merged_at` and the milestone.
   * `GET /repos/{repo}/pulls/{number}/files`: splits added and removed lines into source code, tests (`test/`, `tests/`, `test_*`, `*_test.py`) and test recordings (`recordings/`).
   * `GET /repos/{repo}/pulls/{number}/reviews`: keeps only reviews whose `state` is `APPROVED` and whose `author_association` is `MEMBER`, `OWNER` or `COLLABORATOR`, skips bots, and keeps one approval per person.
   * `POST /markdown`: renders the extracted description to sanitized HTML.
     Embedded images are rewritten from their short-lived signed URLs back to the permanent `github.com/user-attachments` links.
3. **Detect the module**, using the first rule that matches:
   * The `[Module]` or `{Module}` prefix of the title (the azure-cli title convention).
   * The file path `command_modules/<module>/` (azure-cli) or `src/<extension>/` (azure-cli-extensions).
   * `Core` for changes to `azure-cli-core`.
   * Otherwise, the repository name (such as `azure-sdk-for-python`).
4. **Reuse unchanged entries**: steps 2 and 3 are skipped for pull requests already in `data/prs.json` whose `updatedAt` still matches the search result's `updated_at` and whose `syncVersion` matches the script's `SYNC_VERSION`.
5. **Sort by `mergedAt`** in ascending order and overwrite `data/prs.json`.

---

## 4. Data format

### 4.1 `data/prs.json` (generated, do not edit by hand)

```json
[
  {
    "repo": "Azure/azure-cli",
    "number": 12345,
    "title": "[Network] az network ...: ...",
    "mergedAt": "2025-12-14T08:31:52Z",
    "module": "Network",
    "milestone": "January 2026 (2026-01-06)",
    "filesChanged": 4,
    "lines": {
      "code": { "added": 30, "removed": 1 },
      "tests": { "added": 132, "removed": 0 },
      "recordings": { "added": 0, "removed": 0 }
    },
    "descriptionHtml": "<p dir=\"auto\">The description, rendered by GitHub.</p>",
    "approvals": [
      { "author": "<maintainer's GitHub handle>", "quote": "<approval comment verbatim, or an empty string>" }
    ],
    "updatedAt": "2025-12-15T02:10:07Z",
    "syncVersion": 2
  }
]
```

Entry numbers, pull request links and all summary numbers are computed by the page at render time and are not stored.

### 4.2 `data/notes.json` (hand-written)

Optional. Keyed by `repository#number`, and only needed for pull requests whose own description you want to replace:

```json
{
  "Azure/azure-cli#12345": {
    "problem": "The problem users hit or the need behind the change, in 2-3 sentences.",
    "change": "What I changed and why, in 2-3 sentences."
  }
}
```

### 4.3 `data/review.json` (hand-written, used only with `?review=1`)

```json
{
  "period": { "from": "2026-01", "to": "2026-12" },
  "highlights": [
    { "pr": "Azure/azure-cli#12345", "impact": "One sentence on what changed for users or the team." }
  ]
}
```

* `period` limits every number on the review spread to pull requests merged in those months; months still to come are not drawn.
  Without a valid period, the last 12 months are used.
* `highlights` are shown in the order given.
  Entries that do not match a merged pull request are skipped with a warning in the browser console.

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
    ├── notes.json    # hand-written, optional
    └── review.json   # hand-written, for ?review=1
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
python3 sync_prs.py          # generate or update data/prs.json
python3 test_sync_prs.py     # offline checks of the parsing rules, no network
python3 -m http.server       # preview at http://localhost:8000
```

If Python reports `CERTIFICATE_VERIFY_FAILED` (common with the python.org installer on macOS), run `Install Certificates.command` from its Applications folder, or prefix the sync with `SSL_CERT_FILE=/etc/ssl/cert.pem`.

The page loads JSON with `fetch()`, so opening `index.html` straight from disk (`file://`) cannot load the data.
Preview it through a local server instead.

---

## 7. Roadmap

- [x] Write `sync_prs.py` to generate `data/prs.json`.
- [x] Build the flipbook: cover, contents with module filters, overview, entry spreads, keyboard navigation, shareable URLs, and single-page mode.
- [x] Show each pull request's own description, test results and release on its entry.
- [x] Add the year-in-review spread behind `?review=1`.
- [ ] Rewrite unclear descriptions in `data/notes.json` where needed.
- [ ] Review the drafted highlights in `data/review.json` and set the review period.
- [ ] Push to GitHub, enable Pages (Source: GitHub Actions), and add the link to my resume and LinkedIn.
