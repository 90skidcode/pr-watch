"""Settings from the .env file next to this script (or the file named in PR_WATCH_ENV).

Only that file is read, never the shell's own variables: apps and login items do not see those.
`python3 settings.py NAME` prints one setting.
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.environ.get("PR_WATCH_ENV") or os.path.join(HERE, ".env")
NAMES = {"GITHUB_LOGIN", "REPOS", "CLONES_DIR", "CLAUDE_PATH", "TEAM_RULES", "CHECK_MINUTES", "PORT", "DATA_DIR", "DRY_RUN"}


def fail(text):
    raise SystemExit(f"Settings: {text}")


def read(path):
    if not os.path.exists(path):
        fail(f"{path} is missing. Copy .env.example to .env and fill it in.")
    out = {}
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            k, eq, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if not eq or k not in NAMES:
                fail(f"line {n} of {path} is not a known setting: {k[:40]}")
            if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'":
                v = v[1:-1]
            out[k] = v
    return out


def number(name, default, low, high):
    v = _v.get(name) or str(default)
    if not v.isdigit() or not low <= int(v) <= high:
        fail(f"{name} must be a whole number from {low} to {high}.")
    return int(v)


def folder(name, default):
    return os.path.join(HERE, os.path.expanduser(_v.get(name) or default))  # a relative path starts at this folder


_v = read(FILE)
GITHUB_LOGIN = _v.get("GITHUB_LOGIN", "")
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", GITHUB_LOGIN):
    fail("GITHUB_LOGIN must be your GitHub username.")
REPOS = [r.strip() for r in _v.get("REPOS", "").split(",") if r.strip()]
if not REPOS or not all(re.fullmatch(r"[\w-]+/(?!\.+$)[\w.-]+", r, re.A) for r in REPOS):
    fail("REPOS must be a list like owner/repo,owner/other-repo.")
CLONES_DIR = folder("CLONES_DIR", "~/Projects")
CLAUDE_PATH = folder("CLAUDE_PATH", "~/.local/bin/claude")
DATA_DIR = folder("DATA_DIR", "data")
TEAM_RULES = _v.get("TEAM_RULES", "")
CHECK_MINUTES = number("CHECK_MINUTES", 3, 1, 1440)
PORT = number("PORT", 4780, 1024, 65535)
_dry = (_v.get("DRY_RUN") or "0").lower()
if _dry not in ("0", "1", "true", "false"):  # a typo must never turn posting on
    fail("DRY_RUN must be 1 or 0.")
DRY_RUN = _dry in ("1", "true")

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in NAMES:
        fail("name one setting, for example PORT.")
    v = globals()[sys.argv[1]]
    print(",".join(v) if isinstance(v, list) else v)
