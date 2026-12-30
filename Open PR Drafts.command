#!/bin/bash
# Double-click to open the PR approval page. Keep this window open while you use it.
cd "$(dirname "$0")" || exit 1
port=$(python3 settings.py PORT) || exit 1
if ! curl -s -o /dev/null "http://localhost:$port/"; then
  (sleep 1; open "http://localhost:$port/") &
  exec python3 server.py
fi
open "http://localhost:$port/"
