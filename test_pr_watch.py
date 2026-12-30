import json, os, subprocess, sys, tempfile, types, unittest, unittest.mock as m

TMP = tempfile.mkdtemp()   # the tests never read your .env
def env_file(**k):
    path = os.path.join(TMP, "env")
    with open(path, "w") as f: f.writelines(f"{a}={b}\n" for a, b in {"GITHUB_LOGIN": "me", "REPOS": "org/one, org/two", "DATA_DIR": TMP, **k}.items())
    return path
os.environ["PR_WATCH_ENV"] = env_file()
import auto_draft, install, pr_watch as w, settings

H = "a" * 40
def pr(**k): return {"number": 1, "title": "t", "draft": False, "state": "open", "html_url": "u",
                     "user": {"login": "dev"}, "base": {"ref": "b"}, "head": {"sha": H},
                     "mergeable": True, "mergeable_state": "clean", **k}
def u(n, t="User"): return {"login": n, "type": t}
def c(i, who, at, body="hi", **k): return {"id": i, "user": who, "created_at": at, "body": body,
                                          "html_url": "u", "path": "f", **k}
ME, DEV = u(w.ME), u("dev")
def types_(*a): return [x["type"] for x in w.find_work("r", *a)]

class Work(unittest.TestCase):
    def test_new_pr_needs_review(self): self.assertEqual(types_(pr(), [], [], []), ["review"])
    def test_draft_pr_ignored(self): self.assertEqual(types_(pr(draft=True), [], [], []), [])
    def test_reviewed_at_head(self):
        self.assertEqual(types_(pr(), [c(1, ME, "1", "at `aaaaaaaa`")], [], []), [])
        r = {"id": 2, "user": ME, "commit_id": H, "submitted_at": "1", "body": "", "html_url": "u"}
        self.assertEqual(types_(pr(), [], [r], []), [])
    def test_old_commit_reviewed_needs_recheck(self):
        self.assertEqual(types_(pr(), [c(1, ME, "1", "at `bbbbbbbb`")], [], []), ["review"])
    def test_only_comments_after_mine(self):
        cs = [c(1, DEV, "1"), c(2, ME, "2", "aaaaaaa"), c(3, DEV, "3"), c(4, u("x", "Bot"), "4")]
        self.assertEqual([x["key"] for x in w.find_work("r", pr(), cs, [], [])], ["comment:3"])
    def test_inline_thread(self):
        t = [c(1, ME, "1"), c(2, DEV, "2", in_reply_to_id=1)]
        x = [y for y in w.find_work("r", pr(), [], [], t) if y["type"] == "inline"]
        self.assertEqual((x[0]["key"], x[0]["reply_to"]), ("inline:2", 1))
        t.append(c(3, ME, "3", in_reply_to_id=1))
        self.assertEqual(types_(pr(), [], [], t), ["review"])

class Drafts(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp(); self.calls = []; self.pr = pr()
        self.file = os.path.join(d, "b")
        with open(self.file, "w") as f: f.write("text")
        self.merge_fails = False
        def api(path, payload=None, method="POST"):
            if self.merge_fails and path.endswith("/merge"): raise w.Stop("405")
            if payload: self.calls.append((path, payload)); return {"html_url": "posted"}
            return self.pr
        for p in (m.patch.object(w, "STATE", os.path.join(d, "s")), m.patch.object(w, "api", api),
                  m.patch("builtins.print")):
            p.start(); self.addCleanup(p.stop)
    def make(self, *types):
        with w.state() as s:
            for i, t in enumerate(types):
                s[f"k{i}"] = {"status": "claimed", "at": 0, "item": {
                    "type": t, "key": f"k{i}", "repo": w.REPOS[0], "pr": 1, "title": "t", "author": "dev", "base": "b",
                    "head": H, "url": "u", **({"reply_to": 9} if t == "inline" else {})}}
        w.draft(types_ns(key=[f"k{i}" for i in range(len(types))], body_file=self.file))
        with w.state() as s: return next(reversed(s["drafts"]))
    def status(self, did):
        with w.state() as s: return s["drafts"][did]["status"]
    def test_posts_once_with_the_edited_text(self):
        d = self.make("review", "comment"); w.post_draft(d, "edited")
        with self.assertRaises(w.Stop): w.post_draft(d, "edited")
        self.assertEqual(self.calls, [(f"repos/{w.REPOS[0]}/issues/1/comments", {"body": "edited"})])
        with w.state() as s: self.assertEqual(s["k1"]["status"], "posted")
    def test_inline_goes_to_thread(self):
        w.post_draft(self.make("inline"), "x"); self.assertIn("/pulls/1/comments/9/replies", self.calls[0][0])
    def test_inline_needs_own_draft(self):
        with self.assertRaises(w.Stop): self.make("review", "inline")
    def test_refuses_stale_closed_empty_unknown(self):
        d = self.make("review")
        for body, did, p in (("x", d, pr(head={"sha": "b"})), ("x", d, pr(state="closed")), (" ", d, pr()), ("x", "no", pr())):
            self.pr = p
            with self.assertRaises(w.Stop): w.post_draft(did, body)
        self.assertEqual((self.calls, self.status(d)), ([], "waiting"))
    def test_skip_then_cannot_post(self):
        d = self.make("review"); w.skip_draft(d)
        with self.assertRaises(w.Stop): w.post_draft(d, "x")
        self.assertEqual(self.calls, [])
    def test_dry_run_sends_nothing(self):
        w.post_draft(self.make("review"), "x", dry_run=True); self.assertEqual(self.calls, [])
    def test_merge_approves_then_merges_once(self):
        d = self.make("review", "comment"); r = w.merge_draft(d, "ok"); p = f"repos/{w.REPOS[0]}/pulls/1"
        self.assertIsNone(r["problem"])
        self.assertEqual(self.calls, [(p + "/reviews", {"event": "APPROVE", "body": "ok", "commit_id": H}),
                                      (p + "/merge", {"sha": H, "merge_method": "merge"})])
        with self.assertRaises(w.Stop): w.merge_draft(d, "ok")
        self.assertEqual(len(self.calls), 2)
    def test_merge_refusals_send_nothing(self):
        d = self.make("review")
        bad = [dict(state="closed"), dict(head={"sha": "b"}), dict(draft=True), dict(base={"ref": "main"}), dict(user=ME),
               dict(mergeable=None, mergeable_state="unknown")] + \
              [dict(mergeable=x != "dirty", mergeable_state=x) for x in ("dirty", "unstable", "blocked", "behind")]
        with m.patch.object(w.time, "sleep"):
            for k in bad:
                self.pr = pr(**k)
                with self.assertRaises(w.Stop, msg=str(k)): w.merge_draft(d, "ok")
        self.pr = pr()
        for body in (" ", "[YOU DECIDE: x]"):
            with self.assertRaises(w.Stop): w.merge_draft(d, body)
        self.assertEqual((self.calls, self.status(d)), ([], "waiting"))
    def test_merge_not_for_inline(self):
        with self.assertRaises(w.Stop): w.merge_draft(self.make("inline"), "ok")
        self.assertEqual(self.calls, [])
    def test_failed_merge_keeps_the_approval(self):
        self.merge_fails = True; d = self.make("review"); r = w.merge_draft(d, "ok")
        self.assertIn("Approved, but", r["problem"])
        with w.state() as s: self.assertEqual((s["drafts"][d]["status"], s["drafts"][d]["merged"]), ("posted", False))
    def test_merge_dry_run_sends_nothing(self):
        w.merge_draft(self.make("review"), "ok", dry_run=True); self.assertEqual(self.calls, [])
    def test_open_question_blocks_posting(self):
        with self.assertRaises(w.Stop): w.post_draft(self.make("review"), "Date: [YOU DECIDE: when?]")
        self.assertEqual(self.calls, [])
    def test_claim_only_once(self):
        work = [{"key": "z", "type": "comment", "head": H}]
        self.assertEqual((len(w.claim(work, True)), len(w.claim(work)), len(w.claim(work))), (1, 1, 0))
    def test_outdated(self):
        d = self.make("comment")
        with w.state() as s: w.retire_outdated(s, [{"key": "k0", "head": H}])
        self.assertEqual(self.status(d), "waiting")
        with w.state() as s: w.retire_outdated(s, [{"key": "k0", "head": "new"}]); self.assertNotIn("k0", s)
        self.assertEqual(self.status(d), "outdated")
    def test_claims_expire_but_drafts_do_not(self):
        s = {"k": {"status": "claimed", "at": 0}, "d": {"status": "drafted", "at": 0}}
        self.assertFalse(w.is_free(s, "k", 3600)); self.assertTrue(w.is_free(s, "k", 3 * 3600))
        self.assertFalse(w.is_free(s, "d", 1e9))

class Auto(unittest.TestCase):
    ITEMS = [{"key": "r", "type": "review", "head": H}, {"key": "c", "type": "comment", "head": H}]
    def run_with(self, results):
        saved, skipped = [], []
        with m.patch.object(w, "save_draft", lambda k, b: saved.append(k)), m.patch.object(w, "skip", lambda a: skipped.extend(a.keys)):
            auto_draft.apply(self.ITEMS, results)
        return saved, skipped
    def test_good_answer(self):
        self.assertEqual(self.run_with([{"action": "draft", "keys": ["r"], "body": "at `aaaaaaaa`"}, {"action": "skip", "keys": ["c"]}]), ([["r"]], ["c"]))
    def test_bad_answers_save_nothing(self):
        for bad in ([], [{"action": "skip", "keys": ["r", "c"]}], [{"action": "draft", "keys": ["r", "c"], "body": "no commit id"}],
                    [{"action": "draft", "keys": ["r", "c", "other"], "body": "aaaaaaaa"}]):
            with self.assertRaises(w.Stop): self.run_with(bad)

class Settings(unittest.TestCase):
    def get(self, name, **k):
        r = subprocess.run([sys.executable, os.path.join(settings.HERE, "settings.py"), name], capture_output=True, text=True,
                           env={**os.environ, "PR_WATCH_ENV": env_file(**k)})
        return r.stdout.strip() if not r.returncode else r.stderr.strip()
    def test_values_and_defaults(self):
        self.assertEqual(self.get("REPOS"), "org/one,org/two"); self.assertEqual(self.get("PORT"), "4780")
        self.assertEqual(self.get("PORT", PORT="'5000'"), "5000"); self.assertEqual(self.get("DRY_RUN", DRY_RUN="1"), "True")
        self.assertEqual(self.get("DRY_RUN"), "False")
        self.assertEqual(self.get("DATA_DIR", DATA_DIR=""), os.path.join(settings.HERE, "data"))
    def test_mistakes_stop_it(self):
        for k in (dict(GITHUB_LOGIN=""), dict(REPOS=""), dict(REPOS="one"), dict(REPOS="org/.."), dict(PORT="80"), dict(PORT="x"),
                  dict(DRY_RUN="yes"), dict(DRY_RUN="1 # try"), dict(CHECK_MINUTES="0"), dict(TYPO="1")):
            self.assertTrue(self.get("PORT", **k).startswith("Settings:"), k)
    def test_missing_file(self):
        r = subprocess.run([sys.executable, os.path.join(settings.HERE, "app_bridge.py"), "live"], capture_output=True, text=True,
                           env={**os.environ, "PR_WATCH_ENV": TMP + "/none"})
        self.assertIn("missing", json.loads(r.stdout)["error"])
    def test_prompt_and_page_are_filled_in(self):
        self.assertIn("login is `me`", auto_draft.PROMPT); page = install.page(settings)
        for text in (auto_draft.PROMPT, page):
            for k in ("__LOGIN__", "__RULES__", "__CAT__", "__BRIDGE__", "__STATE_FILE__"): self.assertNotIn(k, text)
        self.assertIn('ME = "me"', page)

types_ns = lambda **k: types.SimpleNamespace(**k)
unittest.main()
