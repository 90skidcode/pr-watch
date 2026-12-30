<div align="center">

<img src="app/cat.webp" alt="PR watch cat" width="140" height="140" />

# PR watch

**Drafts your GitHub review comments and replies with Claude. Nothing is posted until you click.**

![Python](https://img.shields.io/badge/Python-3.9+-3776AB?logo=python&logoColor=white)
![macOS](https://img.shields.io/badge/macOS-only-000000?logo=apple&logoColor=white)
![GitHub CLI](https://img.shields.io/badge/GitHub_CLI-gh-181717?logo=github&logoColor=white)
![Claude Code](https://img.shields.io/badge/Claude_Code-drafting-D97757?logo=claude&logoColor=white)
![Dependencies](https://img.shields.io/badge/Python_packages-none-2EA44F)

[Architecture](#architecture) · [Getting started](#getting-started) · [Settings](#settings) · [Scripts](#scripts) · [Project structure](#project-structure) · [Desktop app](#desktop-app) · [Privacy](#privacy) · [Contributing](#contributing)

</div>

---

## Overview

PR watch checks the open pull requests in the repos you choose. When one needs you, Claude reads
the code and writes a draft. You read it, edit it, then post or skip it.

### Highlights

- Drafts a review when a PR has a commit you haven't reviewed
- Drafts a reply when someone comments after you, or a line-comment thread is waiting for you
- Asks you to decide when the answer is something only you know, and won't post until you do
- Refuses to post a draft if the PR has closed or has new commits
- Approval before posting is part of the code, not a setting
- All settings live in one `.env` file

## Architecture

```text
GitHub ──gh──▶ server.py ──PR code and comments──▶ Claude Code (read-only)
                   │                                     │
                   │◀───────────── draft ────────────────┘
                   ▼
            data/state.json ──▶ local page or desktop app ──your click──▶ GitHub
```

| Part         | File                              | Role                                                         |
| ------------ | --------------------------------- | ------------------------------------------------------------ |
| Watcher      | `server.py`, `auto_draft.py`      | Checks GitHub, asks Claude for drafts, serves the local page |
| Local page   | `index.html`                      | Read, edit, post or skip drafts in the browser               |
| Desktop app  | `app/page.html`, `app_bridge.py`  | The same, plus alerts and **Approve and merge** (optional)   |

The pages only show and post drafts. `server.py` writes them, so keep it running.

## Getting started

### Prerequisites

- A Mac with Python 3.9 or later, and git
- [GitHub CLI](https://cli.github.com), signed in with access to the repos
- [Claude Code](https://claude.com/claude-code), signed in; drafting uses your own Claude plan
- A local clone of each repo you want to watch

### Setup

```sh
gh auth login          # if you are not signed in yet
cp .env.example .env
```

Fill in `GITHUB_LOGIN` and `REPOS` in `.env`, then check everything:

```sh
python3 install.py     # lists anything that is missing
```

> [!TIP]
> For a first try, set `DRY_RUN=1`. Drafts are written, but Post and Merge send nothing. A draft
> "posted" this way counts as done, so use a separate `DATA_DIR` while trying it out.

> [!NOTE]
> Keep this folder out of Desktop, Documents and Downloads. macOS can stop login items from
> reading those.

### Run

```sh
python3 install.py --login   # start now and at every login
```

Or run it only while the terminal is open:

```sh
python3 server.py
```

Open http://localhost:4780, or your own `PORT`.

> [!IMPORTANT]
> Run only one copy per GitHub account. Two copies would draft the same work twice.

## Settings

Everything is read from `.env`, which is never committed.

| Name            | What it does                                                   | Default               |
| --------------- | -------------------------------------------------------------- | --------------------- |
| `GITHUB_LOGIN`  | The account that reviews and posts                             | Required              |
| `REPOS`         | Repos to watch, as `owner/repo`, separated by commas           | Required              |
| `CLONES_DIR`    | Folder with the clones, each named like its repo               | `~/Projects`          |
| `CLAUDE_PATH`   | Where Claude Code is                                           | `~/.local/bin/claude` |
| `TEAM_RULES`    | Team conventions a review should also check, on one line       | None                  |
| `CHECK_MINUTES` | Minutes between checks                                         | `3`                   |
| `PORT`          | Port of the local page                                         | `4780`                |
| `DATA_DIR`      | Where drafts are kept                                          | `data`                |
| `DRY_RUN`       | `1` = try it out: Post and Merge send nothing                  | `0`                   |

After a change, run `python3 install.py --login` again, or restart `server.py`.

## Scripts

| Script                              | What it does                                             |
| ----------------------------------- | -------------------------------------------------------- |
| `python3 install.py`                | Checks the setup and builds the desktop app page         |
| `python3 install.py --login`        | Also starts PR watch now and at every login              |
| `python3 install.py --remove`       | Stops it and removes the login item; drafts stay         |
| `python3 server.py`                 | Runs the watcher and the local page                      |
| `python3 server.py --page-only`     | Runs the local page without drafting                     |
| `python3 pr_watch.py scan --dry-run` | Lists the work waiting on GitHub without claiming it    |
| `python3 test_pr_watch.py`          | Runs the tests                                           |

You can also double-click `Open PR Drafts.command` to open the local page.

## Project structure

```text
app/
  page.html              desktop app page, before your paths are filled in
  cat.webp               the cat
  build/                 built page, made by install.py (not committed)
data/                    drafts and history (not committed)
.env.example             settings to copy to .env
settings.py              reads and checks .env
pr_watch.py              finds work, saves drafts, posts and merges
auto_draft.py            prepares the code and asks Claude for a draft
server.py                watcher and local page server
index.html               the local page
app_bridge.py            what the desktop app runs
install.py               setup checks, page build and login item
test_pr_watch.py         tests
```

## Desktop app

The optional desktop app adds alerts and an **Approve and merge** button. `install.py` builds its
page at `app/build/index.html`, with your paths filled in. In the Claude desktop app, ask:

> Create a private artifact from app/build/index.html with the desktop and tts capabilities.

Then install the artifact as a Mac app. Keep it private, because it is made for your Mac only.
Run `install.py` and update the artifact again after you move this folder, or change
`GITHUB_LOGIN`, `DATA_DIR` or `app/page.html`.

## Privacy

- Claude gets a temporary copy of the PR's code and comments, with read-only file tools and no
  shell or GitHub access.
- GitHub sign-in stays in `gh`. Never put tokens in `.env`.
- The local page answers only on your own Mac.
- `.env`, `data/` and `app/build/` are ignored by Git. `data/` holds PR text and your drafts.

## Contributing

Run the tests before you commit. They never read your `.env` or contact GitHub:

```sh
python3 test_pr_watch.py
```

Keep names, repos and paths in `.env`, not in the code, and never add a way to post without a
click.

---

<div align="center">
<sub>Private project</sub>
</div>
