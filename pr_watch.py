#!/usr/bin/env python3
"""Finds PR work (reviews due, comments awaiting an answer) and saves drafts for approval.

  scan [--dry-run]                     list new work as JSON and claim it for this run
  draft --key K [--key K2] --body-file F   save a draft for the approval page
  skip KEY...                          never raise these again
  release KEY...                       give claimed work back to the next run
  status                               show the saved state

Posting is not a command here: only the approval page (server.py) and the
desktop app (app_bridge.py) post, when the user clicks.
"""
import argparse, contextlib, fcntl, hashlib, json, os, subprocess, sys, time
import settings

STATE = os.path.join(settings.DATA_DIR, "state.json")  # {"<key>": {...}, "drafts": {"<id>": {...}}}
ME, REPOS = settings.GITHUB_LOGIN, settings.REPOS
CLAIM_HOURS = 2    # work claimed by a run that died is raised again after this
MAX_REVIEWS = 3    # per run; the rest wait for the next run


class Stop(Exception):
    """A problem to show the user as is."""


def gh_env():
    # Pin the account: `gh auth switch` elsewhere must not change who posts.
    token = subprocess.run(["gh", "auth", "token", "--user", ME],
                           capture_output=True, text=True, check=True).stdout.strip()
    return {**os.environ, "GH_TOKEN": token}


def api(path, payload=None, method="POST"):
    cmd = ["gh", "api", path]
    if payload is None:
        cmd += ["--paginate", "--slurp"]
    else:
        cmd += ["--method", method, "--input", "-"]
    r = subprocess.run(cmd, input=None if payload is None else json.dumps(payload),
                       capture_output=True, text=True, env=gh_env())
    if r.returncode:
        raise Stop(f"GitHub call failed: {path}\n{r.stderr.strip()}")
    data = json.loads(r.stdout)
    if payload is None:
        return [x for page in data for x in page] if isinstance(data[0], list) else data[0]
    return data


@contextlib.contextmanager
def state():
    os.makedirs(os.path.dirname(STATE), mode=0o700, exist_ok=True)
    with open(STATE + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        s = {}
        if os.path.exists(STATE):
            with open(STATE) as f:
                s = json.load(f)
        s.setdefault("drafts", {})
        yield s
        with open(STATE + ".tmp", "w") as f:
            json.dump(s, f, indent=1)
        os.replace(STATE + ".tmp", STATE)


def is_free(s, key, now):
    e = s.get(key)
    return e is None or (e["status"] == "claimed" and now - e["at"] > CLAIM_HOURS * 3600)


def find_work(repo, pr, comments, reviews, inline):
    """Pure: work on one PR, before the saved state is applied."""
    n, head, out = pr["number"], pr["head"]["sha"], []
    mine = lambda x: (x["user"] or {}).get("login") == ME
    human = lambda x: (x["user"] or {}).get("type") == "User" and not mine(x)
    base = {"repo": repo, "pr": n, "title": pr["title"], "author": pr["user"]["login"],
            "base": pr["base"]["ref"], "head": head, "url": pr["html_url"]}

    reviewed = any(mine(r) and r["commit_id"] == head for r in reviews) or \
        any(mine(x) and head[:7] in (x["body"] or "") for x in comments + reviews)
    if not pr["draft"] and not reviewed:
        out.append({**base, "type": "review", "key": f"review:{repo}#{n}@{head}"})

    talk = [{**c, "at": c["created_at"], "k": "comment"} for c in comments] + \
           [{**r, "at": r["submitted_at"], "k": "review-body"} for r in reviews
            if r.get("submitted_at") and r["body"]]
    last_mine = max((x["at"] for x in talk if mine(x)), default="")
    for x in sorted(talk, key=lambda x: x["at"]):
        if human(x) and x["at"] > last_mine:
            out.append({**base, "type": "comment", "key": f"{x['k']}:{x['id']}",
                        "from": x["user"]["login"], "body": x["body"], "link": x["html_url"]})

    threads = {}
    for c in sorted(inline, key=lambda c: c["created_at"]):
        threads.setdefault(c.get("in_reply_to_id") or c["id"], []).append(c)
    for root, cs in threads.items():
        if human(cs[-1]):
            out.append({**base, "type": "inline", "key": f"inline:{cs[-1]['id']}",
                        "reply_to": root, "path": cs[0]["path"], "line": cs[0].get("line"),
                        "from": cs[-1]["user"]["login"], "link": cs[-1]["html_url"],
                        "thread": [{"from": (c["user"] or {}).get("login"), "body": c["body"]}
                                   for c in cs]})
    return out


def retire_outdated(s, work):
    """Drop waiting drafts that no longer fit: answered elsewhere, PR closed, or new commits."""
    now_due = {w["key"]: w["head"] for w in work}
    for d in s["drafts"].values():
        if d["status"] == "waiting" and any(now_due.get(k) != d["head"] for k in d["keys"]):
            d["status"] = "outdated"
            for k in d["keys"]:
                s.pop(k, None)


def gather():
    """Every open PR with the work found on it, before the saved state is applied."""
    out = []
    for repo in REPOS:
        for pr in api(f"repos/{repo}/pulls?state=open&per_page=100"):
            p = f"repos/{repo}/pulls/{pr['number']}"
            out.append((repo, pr, find_work(
                repo, pr, api(f"repos/{repo}/issues/{pr['number']}/comments?per_page=100"),
                api(f"{p}/reviews?per_page=100"), api(f"{p}/comments?per_page=100"))))
    return out


def claim(work, dry_run=False):
    """Mark new work as taken, so only one run drafts it, and return it."""
    now, picked, reviews = time.time(), [], 0
    with state() as s:
        if not dry_run:
            retire_outdated(s, work)
        for w in work:
            if not is_free(s, w["key"], now):
                continue
            if w["type"] == "review":
                if reviews == MAX_REVIEWS:
                    continue
                reviews += 1
            picked.append(w)
            if not dry_run:
                s[w["key"]] = {"status": "claimed", "at": now, "item": w}
    return picked


def scan(a):
    picked = claim([w for _, _, ws in gather() for w in ws], a.dry_run)
    print(json.dumps(picked, indent=1, ensure_ascii=False) if picked else "NO_WORK")


def save_draft(keys, body):
    body = body.strip()
    if not body:
        raise Stop("The draft is empty.")
    with state() as s:
        for k in keys:
            if s.get(k, {}).get("status") != "claimed" or "item" not in s[k]:
                raise Stop(f"Not claimed by a scan: {k}")
        items = [s[k]["item"] for k in keys]
        if len({(i["repo"], i["pr"], i["head"]) for i in items}) != 1:
            raise Stop("One draft can only cover one PR at one commit.")
        if len(items) > 1 and any(i["type"] == "inline" for i in items):
            raise Stop("A line-comment thread needs its own draft.")
        at, i = time.time(), items[0]
        did = hashlib.sha1(f"{keys}{at}".encode()).hexdigest()[:12]
        s["drafts"][did] = {
            "id": did, "status": "waiting", "at": at, "keys": keys, "body": body,
            **{f: i[f] for f in ("repo", "pr", "title", "author", "head", "url")},
            "reply_to": i.get("reply_to"), "items": items}
        for k in keys:
            s[k] = {"status": "drafted", "at": at}
    return did


def draft(a):
    with open(a.body_file) as f:
        print(f"Saved for approval: {save_draft(a.key, f.read())}")


def waiting(s, did):
    d = s["drafts"].get(did)
    if not d or d["status"] != "waiting":
        raise Stop("This draft is no longer waiting. Refresh the page.")
    return d


def check_body(body):
    body = body.strip()
    if not body:
        raise Stop("The comment is empty.")
    if "[YOU DECIDE" in body:
        raise Stop("Not posted: fill in the [YOU DECIDE: ...] part first, using Edit.")
    return body


def live_pr(d):
    """The PR as it is now. Stops if the draft no longer fits it."""
    if d["repo"] not in REPOS:
        raise Stop(f"Not a watched repo: {d['repo']}")
    pr = api(f"repos/{d['repo']}/pulls/{d['pr']}")
    if pr["state"] != "open":
        raise Stop("Not posted: this PR is no longer open.")
    if pr["head"]["sha"] != d["head"]:
        raise Stop(f"Not posted: the PR has new commits ({pr['head']['sha'][:8]}). "
                   "The next check will write a fresh draft.")
    return pr


def mark_posted(s, d, body, url, **extra):
    d.update(status="posted", body=body, posted_url=url, done_at=time.time(), **extra)
    for k in d["keys"]:
        s[k] = {"status": "posted", "at": time.time(), "url": url}


def post_draft(did, body, dry_run=False):
    """Called by the approval page only, with the text the user saw when they clicked."""
    body = check_body(body)
    with state() as s:  # held while posting, so nothing can be posted twice
        d = waiting(s, did)
        live_pr(d)
        path = f"repos/{d['repo']}/pulls/{d['pr']}/comments/{d['reply_to']}/replies" if d["reply_to"] \
            else f"repos/{d['repo']}/issues/{d['pr']}/comments"
        url = d["url"] if dry_run else api(path, {"body": body})["html_url"]
        mark_posted(s, d, body, url)
        return url


def merge_draft(did, body, dry_run=False):
    """Called by the app only, after the user confirms: approve with this text, then merge.

    Returns {"url", "problem"}; problem is set when the approval went out but the merge did not."""
    body = check_body(body)
    with state() as s:
        d = waiting(s, did)
        if d["reply_to"]:
            raise Stop("A line-comment reply can't approve a PR. Post it on its own.")
        for wait in (1, 2, 3, 0):  # GitHub works out mergeability in the background
            pr = live_pr(d)
            if pr["mergeable"] is not None or not wait:
                break
            time.sleep(wait)
        if pr["user"]["login"] == ME:
            raise Stop("Nothing was sent: GitHub does not let you approve your own PR.")
        if pr["base"]["ref"] != d["items"][0]["base"]:
            raise Stop(f"Nothing was sent: the PR now merges into {pr['base']['ref']}. Check it on GitHub.")
        if pr["draft"] or not pr["mergeable"] or pr["mergeable_state"] not in ("clean", "has_hooks"):
            why = "it is still a draft" if pr["draft"] else {
                "dirty": "it has merge conflicts", "unstable": "some checks are failing or still running",
                "blocked": "the branch rules block it", "behind": "its branch is behind the base branch",
            }.get(pr["mergeable_state"], "GitHub is still checking if it can merge. Try again in a minute")
            raise Stop(f"Nothing was sent: this PR can't merge yet, {why}.")
        path, problem = f"repos/{d['repo']}/pulls/{d['pr']}", None
        url = d["url"]
        if not dry_run:
            url = api(f"{path}/reviews", {"event": "APPROVE", "body": body, "commit_id": d["head"]})["html_url"]
            try:  # sha: GitHub refuses if a commit landed in between
                api(f"{path}/merge", {"sha": d["head"], "merge_method": "merge"}, "PUT")
            except Exception as e:  # the approval is out, so it must be saved whatever happened here
                problem = f"Approved, but the merge did not go through. Check the PR on GitHub. {e if isinstance(e, Stop) else ''}".strip()
        mark_posted(s, d, body, url, approved=True, merged=not problem)
        return {"url": url, "problem": problem}


def skip_draft(did):
    with state() as s:
        d = waiting(s, did)
        d.update(status="skipped", done_at=time.time())
        for k in d["keys"]:
            s[k] = {"status": "skipped", "at": time.time()}


def skip(a):
    with state() as s:
        for k in a.keys:
            if s.get(k, {}).get("status") not in ("posted", "drafted"):
                s[k] = {"status": "skipped", "at": time.time()}


def release(a):
    with state() as s:
        for k in a.keys:
            if s.get(k, {}).get("status") == "claimed":
                del s[k]


def status(a):
    with state() as s:
        print(json.dumps(s, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(required=True)
    p = sub.add_parser("scan"); p.set_defaults(f=scan); p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("draft"); p.set_defaults(f=draft)
    p.add_argument("--key", required=True, action="append"); p.add_argument("--body-file", required=True)
    for name, f in (("skip", skip), ("release", release)):
        p = sub.add_parser(name); p.set_defaults(f=f); p.add_argument("keys", nargs="+")
    p = sub.add_parser("status"); p.set_defaults(f=status)
    a = ap.parse_args()
    try:
        a.f(a)
    except Stop as e:
        sys.exit(f"STOP: {e}")
