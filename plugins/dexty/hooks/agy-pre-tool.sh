#!/usr/bin/env bash
# hooks/agy-pre-tool.sh — Hook PreToolUse Zero-Trust natif Antigravity IDE (Dexty 4.0.0)
# Respecte le contrat JSON camelCase Antigravity : retourne {"decision":"deny","reason":"..."} ou {"decision":"allow"}
# @hopsyder — Nexus Partners

set -euo pipefail

RAW_IN=""
if [ ! -t 0 ]; then
  RAW_IN="$(cat)"
fi
export DEXTY_AGY_STDIN="$RAW_IN"
export DEXTY_PLUGIN_ROOT="${PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

python3 - <<'PY'
import fnmatch, json, os, re, sys

raw = os.environ.get("DEXTY_AGY_STDIN", "").strip()
plugin_root = os.environ.get("DEXTY_PLUGIN_ROOT", "")

if not raw:
    print(json.dumps({"decision": "allow"}))
    sys.exit(0)

try:
    ev = json.loads(raw)
except Exception:
    print(json.dumps({"decision": "allow"}))
    sys.exit(0)

policy_path = os.path.join(plugin_root, "policy.json")
if not os.path.isfile(policy_path):
    print(json.dumps({"decision": "allow"}))
    sys.exit(0)

policy = json.load(open(policy_path, "r", encoding="utf-8"))

tc = ev.get("toolCall") or {}
tname = str(tc.get("name") or "").lower()
targs = tc.get("args") if isinstance(tc.get("args"), dict) else {}

def deny(rule_id: str, reason: str):
    print(json.dumps({
        "decision": "deny",
        "reason": f"[Dexty Zero-Trust · {rule_id}] {reason}"
    }, ensure_ascii=False))
    sys.exit(0)

# 1. Commandes shell (run_command)
if tname == "run_command":
    cmd = str(targs.get("CommandLine") or "")
    for rule in policy.get("dangerous_bash_patterns", []):
        if re.search(rule["pattern"], cmd):
            deny(rule["id"], rule["reason"])
    for srule in policy.get("secret_patterns", []):
        if re.search(srule["pattern"], cmd):
            deny(f"SECRET_IN_CMD_{srule['id']}", f"{srule['label']} détecté en clair dans la commande.")

# 2. Fichiers (read_file, write_file, edit_file)
fpath = str(targs.get("Path") or "").strip()
if fpath:
    bn = os.path.basename(fpath)
    is_template = bn in (".env.example", ".env.sample", ".env.template")
    if not is_template:
        for pat in policy.get("protected_paths", []):
            if fnmatch.fnmatch(bn, pat) or fnmatch.fnmatch(fpath, f"*/{pat}"):
                deny("PROTECTED_SECRET_FILE", f"Accès direct interdit au fichier sensible '{bn}'.")

    if tname in ("write_file", "edit_file") and not fpath.endswith(("policy.json", "security-scan.sh", "security-guard.sh", "run_audit_tests.sh", "ERRORS.md")):
        content = "\n".join(str(targs.get(k) or "") for k in ("Content", "Replacement"))
        if content:
            for srule in policy.get("secret_patterns", []):
                if re.search(srule["pattern"], content):
                    deny(f"HARDCODED_SECRET_{srule['id']}", f"{srule['label']} détecté en clair. Utilise une variable d'environnement (.env + .env.example).")

print(json.dumps({"decision": "allow"}))
PY
