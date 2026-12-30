#!/usr/bin/env python3
"""What the "PR watch" desktop app runs. Prints one JSON object.

  live        open PRs and what is waiting on each
  post|merge|skip   {"id", "body"} on stdin; runs only when the user clicks in the app
"""
import json, os, sys
os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"  # apps start without the shell's PATH
try:
    import pr_watch as w, settings
except SystemExit as e:  # a problem in .env
    print(json.dumps({"error": str(e)}))
    sys.exit()


def live():
    found = w.gather()
    with w.state() as s:
        saved = {k: v.get("status") for k, v in s.items() if k != "drafts"}
    prs = []
    for repo, pr, work in found:
        prs.append({
            "repo": repo, "pr": pr["number"], "title": pr["title"], "author": pr["user"]["login"],
            "url": pr["html_url"], "draft": pr["draft"], "updated": pr["updated_at"], "head": pr["head"]["sha"],
            "work": [{"key": i["key"], "type": i["type"], "from": i.get("from"), "link": i.get("link"),
                      "text": (i.get("body") or (i["thread"][-1]["body"] if "thread" in i else ""))[:300],
                      "drafted": saved.get(i["key"]) == "drafted", "drafting": saved.get(i["key"]) == "claimed"}
                     for i in work if saved.get(i["key"]) not in ("posted", "skipped")]})
    return {"prs": prs}


def main(cmd):
    if cmd == "live":
        return live()
    d = json.load(sys.stdin)
    if cmd == "post":
        return {"url": w.post_draft(d["id"], d["body"], settings.DRY_RUN), "dry": settings.DRY_RUN}
    if cmd == "merge":
        return {**w.merge_draft(d["id"], d["body"], settings.DRY_RUN), "dry": settings.DRY_RUN}
    if cmd == "skip":
        w.skip_draft(d["id"])
        return {}
    raise w.Stop("Unknown command")


if __name__ == "__main__":
    try:
        out = main(sys.argv[1] if len(sys.argv) > 1 else "")
    except w.Stop as e:
        out = {"error": str(e)}
    except Exception as e:
        out = {"error": f"Something went wrong ({type(e).__name__}). Check the PR on GitHub before trying again."}
    print(json.dumps(out))
