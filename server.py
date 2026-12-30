#!/usr/bin/env python3
"""Drafts comments as PRs need them (auto_draft.py), and serves the local approval page.

--page-only: no drafting, just the page."""
import json, os, secrets, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import auto_draft, pr_watch as w, settings

PORT, DRY = settings.PORT, settings.DRY_RUN
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
TOKEN = secrets.token_urlsafe(24)  # only our own page knows it, so other sites cannot click Post
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data, kind="application/json"):
        body = data.encode() if isinstance(data, str) else json.dumps(data).encode()
        self.send_response(code)
        for k, v in (("Content-Type", f"{kind}; charset=utf-8"), ("Content-Length", str(len(body))),
                     ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                      "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS:
            return self.reply(403, {"error": "Wrong host"})
        if self.path == "/":
            with open(PAGE) as f:
                return self.reply(200, f.read().replace("__TOKEN__", TOKEN), "text/html")
        if self.path == "/api/drafts" and self.headers.get("X-Token") == TOKEN:
            with w.state() as s:
                drafts = sorted(s["drafts"].values(), key=lambda d: d.get("done_at", d["at"]), reverse=True)
            return self.reply(200, {"drafts": drafts, "dry": DRY})
        self.reply(404, {"error": "Not found. Reload the page."})

    def do_POST(self):
        if self.headers.get("Host") not in HOSTS or self.headers.get("X-Token") != TOKEN:
            return self.reply(403, {"error": "The server restarted. Reload the page."})
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if self.path == "/api/post":
                return self.reply(200, {"url": w.post_draft(d["id"], d["body"], DRY)})
            if self.path == "/api/skip":
                w.skip_draft(d["id"])
                return self.reply(200, {})
            self.reply(404, {"error": "Not found"})
        except w.Stop as e:
            self.reply(409, {"error": str(e)})
        except Exception as e:
            self.log_error("%r", e)
            self.reply(500, {"error": "Something went wrong. Check the PR on GitHub before trying again."})

    def log_request(self, *a):
        pass


if __name__ == "__main__":
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(f"Port {PORT} is in use; the page is probably already running.")
    print(f"PR review page: http://localhost:{PORT}" + (" (test mode)" if DRY else ""), flush=True)
    if "--page-only" not in sys.argv:
        threading.Thread(target=auto_draft.forever, daemon=True).start()
    srv.serve_forever()
