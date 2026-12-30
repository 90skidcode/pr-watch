# PR watch

Watches your GitHub pull requests and drafts review comments and replies with Claude. **Nothing reaches GitHub until you click.** That approval step is part of the code, not a setting.

It drafts when a PR has a commit you haven't reviewed, someone comments after you, or a line-comment thread is waiting for you. Drafts go out of date by themselves when the PR changes.

## You need

- A Mac with Python 3.9 or newer, and git
- [GitHub CLI](https://cli.github.com), signed in (`gh auth login`) with access to the repos
- [Claude Code](https://claude.com/claude-code), signed in. Drafting uses your own Claude plan.
- A local clone of each repo you want to watch

Keep this folder out of Desktop, Documents and Downloads: macOS stops login items from reading those.

## Set up

```bash
cp .env.example .env
```

Fill in `GITHUB_LOGIN` and `REPOS`. For a first try, also set `DRY_RUN=1`. Then:

```bash
python3 install.py
```

It lists anything that is missing. When it passes, start PR watch:

```bash
python3 install.py --login
```

This also starts it at every login. Use `python3 server.py` instead to run it only while the terminal is open. Then open http://localhost:4780 (or your `PORT`).

Run only one copy per GitHub account, or both will draft the same work.

## Settings (`.env`)

| Name | Meaning | If left out |
|---|---|---|
| `GITHUB_LOGIN` | The account that reviews and posts | Required |
| `REPOS` | `owner/repo`, separated by commas | Required |
| `CLONES_DIR` | Folder with the clones, each named like its repo | `~/Projects` |
| `CLAUDE_PATH` | Where Claude Code is | `~/.local/bin/claude` |
| `TEAM_RULES` | Conventions a review should also check, on one line | None |
| `CHECK_MINUTES` | Minutes between checks | `3` |
| `PORT` | Port of the local page | `4780` |
| `DATA_DIR` | Where drafts are kept | `data` |
| `DRY_RUN` | `1`: drafts are written, Post and Merge send nothing | `0` |

After a change, run `python3 install.py --login` again. A draft "posted" in a dry run counts as done, so use a separate `DATA_DIR` while trying it out.

## Desktop app (optional)

The app adds alerts and an **Approve and merge** button. `install.py` builds its page, with your paths filled in, at `app/build/index.html`. Ask Claude in the Claude desktop app:

> Create a private artifact from app/build/index.html with the desktop and tts capabilities.

Then install it from Claude as a Mac app. Keep it private: it is made for your Mac only. Update the artifact after you change `GITHUB_LOGIN` or `DATA_DIR`, move this folder, or change `app/page.html`.

The app only shows and posts drafts. `server.py` writes them, so keep it running.

## What happens to your data

- `.env`, `data/` and `app/build/` are never committed. `data/` holds PR text and your drafts.
- Claude gets a temporary copy of the PR's code and conversation, with read-only file tools and no shell, network or GitHub access.
- Tokens stay in `gh`. The local page answers only on this Mac.

## Remove or test

```bash
python3 install.py --remove
```

```bash
python3 test_pr_watch.py
```
