#!/usr/bin/env bash
# hooks/agy-session-start.sh — Hook SessionStart natif Antigravity IDE (Dexty 4.0.0)
# Injecte automatiquement la mémoire .project-memory/ du workspace courant au démarrage de conversation.
# @hopsyder — Nexus Partners

set -euo pipefail

RAW_IN=""
if [ ! -t 0 ]; then
  RAW_IN="$(cat)"
fi
export DEXTY_AGY_STDIN="$RAW_IN"
export DEXTY_PLUGIN_ROOT="${PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

python3 - <<'PY'
import json, os, sys

raw = os.environ.get("DEXTY_AGY_STDIN", "").strip()
if not raw:
    print("{}")
    sys.exit(0)

try:
    ev = json.loads(raw)
except Exception:
    print("{}")
    sys.exit(0)

ws_list = ev.get("workspacePaths") or []
ws = ws_list[0] if ws_list else ev.get("cwd", "")
if not ws or not os.path.isdir(ws):
    print("{}")
    sys.exit(0)

mem_dir = os.path.join(ws, ".project-memory")
if not os.path.isdir(mem_dir):
    print("{}")
    sys.exit(0)

snippets = []
for fn in ("MAP.md", "STATE.md", "REFUSALS.md"):
    fp = os.path.join(mem_dir, fn)
    if os.path.isfile(fp):
        try:
            lines = [ln for ln in open(fp, "r", encoding="utf-8", errors="replace").read().splitlines() if not ln.startswith("<!--")]
            snippets.append(f"### {fn}\n" + "\n".join(lines[:40]))
        except Exception:
            pass

if not snippets:
    print("{}")
    sys.exit(0)

msg = "[Dexty 4.0 Memory Wake]\n" + "\n\n".join(snippets)
print(json.dumps({
    "injectSteps": [
        {
            "systemMessage": {
                "systemMessage": msg
            }
        }
    ]
}, ensure_ascii=False))
PY
