#!/usr/bin/env python3
"""Sets PR watch up on this Mac.

  python3 install.py            check everything and build the desktop app's page
  python3 install.py --login    also start it now and at every login
  python3 install.py --remove   stop it and remove the login item (settings and drafts stay)
"""
import base64, json, os, plistlib, shlex, shutil, subprocess, sys

LABEL = "local.pr-watch"
PLIST = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
LOG = os.path.expanduser("~/Library/Logs/pr-watch.log")
PATH = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"  # login items and apps start without the shell's PATH
HERE = os.path.dirname(os.path.abspath(__file__))
BUILT = os.path.join(HERE, "app", "build", "index.html")


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, env={**os.environ, "PATH": PATH})


def problems(s):
    """What still has to be fixed, in plain words."""
    out = []
    if not shutil.which("git", path=PATH):
        out.append("git is not installed.")
    if not shutil.which("gh", path=PATH):
        out.append("The GitHub CLI is not installed: https://cli.github.com")
    elif run("gh", "auth", "token", "--user", s.GITHUB_LOGIN).returncode:
        out.append(f"gh is not signed in as {s.GITHUB_LOGIN}. Run: gh auth login")
    if not os.access(s.CLAUDE_PATH, os.X_OK):
        out.append(f"Claude Code is not at {s.CLAUDE_PATH}. Set CLAUDE_PATH in .env.")
    for repo in s.REPOS:
        clone = os.path.join(s.CLONES_DIR, repo.split("/")[1])
        url = run("git", "-C", clone, "remote", "get-url", "origin").stdout.strip().removesuffix(".git")
        if not url:
            out.append(f"No clone of {repo} at {clone}.")
        elif not url.lower().replace(":", "/").endswith("/" + repo.lower()):
            out.append(f"{clone} is not a clone of {repo}.")
    return out


def page(s):
    """The app's page with this Mac's paths filled in."""
    js = lambda x: json.dumps(x).replace("<", "\\u003c")
    home, state = os.path.expanduser("~") + "/", os.path.join(s.DATA_DIR, "state.json")
    with open(os.path.join(HERE, "app", "page.html"), encoding="utf-8") as f:
        html = f.read()
    with open(os.path.join(HERE, "app", "cat.webp"), "rb") as f:
        cat = base64.b64encode(f.read()).decode()
    for k, v in (("__STATE_FILE__", js("~/" + state[len(home):] if state.startswith(home) else state)),
                 ("__BRIDGE__", js(f"{shlex.quote(sys.executable)} {shlex.quote(os.path.join(HERE, 'app_bridge.py'))}")),
                 ("__LOGIN__", js(s.GITHUB_LOGIN)), ("__CAT__", cat)):
        html = html.replace(k, v)
    return html


def login_item():
    return {"Label": LABEL, "ProgramArguments": [sys.executable, os.path.join(HERE, "server.py")], "WorkingDirectory": HERE,
            "EnvironmentVariables": {"PATH": PATH}, "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30,
            "StandardOutPath": LOG, "StandardErrorPath": LOG}


def stop():
    run("launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}")


def main(args):
    if args == ["--remove"]:
        stop()
        if os.path.exists(PLIST):
            os.remove(PLIST)
        return print("Stopped. Your settings and drafts are still here.")
    if args not in ([], ["--login"]):
        sys.exit(__doc__)
    import settings as s
    bad = problems(s)
    if bad:
        sys.exit("Fix these first:\n" + "\n".join(f"- {b}" for b in bad))
    os.makedirs(os.path.dirname(BUILT), exist_ok=True)
    with open(BUILT, "w", encoding="utf-8") as f:
        f.write(page(s))
    print(f"All checks passed.\nDesktop app page: {BUILT}")
    if not args:
        return print("Start it with: python3 server.py   (or python3 install.py --login to start it at every login)")
    stop()
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, "wb") as f:
        plistlib.dump(login_item(), f)
    r = run("launchctl", "bootstrap", f"gui/{os.getuid()}", PLIST)
    if r.returncode:
        sys.exit(f"The login item did not start: {r.stderr.strip()}")
    print(f"Running now and at every login: http://localhost:{s.PORT}\nLog: {LOG}")


if __name__ == "__main__":
    main(sys.argv[1:])
