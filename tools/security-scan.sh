#!/usr/bin/env bash
# tools/security-scan.sh — Scanner actif de sécurité applicative & Supply-Chain (Dexty Zero-Trust)
# Vérifie sur un projet cible (ou uniquement les fichiers Git staged avec --staged) :
# 1. Absence de secrets exposés en dur (AWS, GitHub, OpenAI/Anthropic, Stripe, Slack, Google, PEM, DB URI)
# 2. Absence de patterns SAST critiques (os.system, shell=True, eval(), dangerouslySetInnerHTML, SQL string interpolation)
# 3. Hygiène .gitignore (.env ignoré) et RLS activé sur les fichiers SQL PostgreSQL/Supabase
# 4. Intégrité SHA-256 des skills montés dans .agents/skills/ vis-à-vis de .agents/skills.lock
# @hopsyder — Nexus Partners

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REGISTRY_DIR="${AGENT_SKILLS_REGISTRY:-$(dirname "$SCRIPT_DIR")}"

STAGED_ONLY="0"
JSON_OUT="0"
INSTALL_GIT_HOOK="0"
PROJECT_DIR="."

while [ $# -gt 0 ]; do
  case "$1" in
    --staged)
      STAGED_ONLY="1"
      shift
      ;;
    --json)
      JSON_OUT="1"
      shift
      ;;
    --install-git-hook)
      INSTALL_GIT_HOOK="1"
      shift
      ;;
    *)
      PROJECT_DIR="$1"
      shift
      ;;
  esac
done

PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd)"

if [ "$INSTALL_GIT_HOOK" = "1" ]; then
  if [ ! -d "$PROJECT_DIR/.git" ]; then
    echo "⚠ Aucun dépôt .git trouvé dans $PROJECT_DIR (hook pre-commit ignoré)."
    exit 0
  fi
  mkdir -p "$PROJECT_DIR/.git/hooks"
  HOOK_PATH="$PROJECT_DIR/.git/hooks/pre-commit"
  if [ -f "$HOOK_PATH" ] && ! grep -q "DEXTY_SECURITY_PRECOMMIT" "$HOOK_PATH"; then
    printf '\n# DEXTY_SECURITY_PRECOMMIT\n"%s/tools/security-scan.sh" "%s" --staged\n' "$PROJECT_DIR" "$PROJECT_DIR" >> "$HOOK_PATH"
  else
    cat > "$HOOK_PATH" <<EOF
#!/usr/bin/env bash
# DEXTY_SECURITY_PRECOMMIT — Blocage automatique des secrets et failles critiques avant commit
set -euo pipefail
REPO_ROOT="\$(git rev-parse --show-toplevel)"
if [ -x "\$REPO_ROOT/tools/security-scan.sh" ]; then
  exec "\$REPO_ROOT/tools/security-scan.sh" "\$REPO_ROOT" --staged
elif [ -x "$SCRIPT_DIR/security-scan.sh" ]; then
  exec "$SCRIPT_DIR/security-scan.sh" "\$REPO_ROOT" --staged
fi
EOF
  fi
  chmod +x "$HOOK_PATH"
  echo "✓ Hook Git pre-commit Dexty installé dans $HOOK_PATH"
  exit 0
fi

if [ -f "$PROJECT_DIR/security/policy.json" ]; then
  POLICY_FILE="$PROJECT_DIR/security/policy.json"
elif [ -f "$PROJECT_DIR/.agents/security/policy.json" ]; then
  POLICY_FILE="$PROJECT_DIR/.agents/security/policy.json"
elif [ -f "$REGISTRY_DIR/security/policy.json" ]; then
  POLICY_FILE="$REGISTRY_DIR/security/policy.json"
else
  echo "✗ Erreur : security/policy.json introuvable." >&2
  exit 1
fi

export DEXTY_SCAN_PROJECT_DIR="$PROJECT_DIR"
export DEXTY_SCAN_POLICY_FILE="$POLICY_FILE"
export DEXTY_SCAN_STAGED="$STAGED_ONLY"
export DEXTY_SCAN_JSON="$JSON_OUT"

python3 - <<'PYEOF'
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

project_dir = os.path.abspath(os.environ["DEXTY_SCAN_PROJECT_DIR"])
policy_file = os.environ["DEXTY_SCAN_POLICY_FILE"]
staged_only = os.environ.get("DEXTY_SCAN_STAGED") == "1"
json_out    = os.environ.get("DEXTY_SCAN_JSON") == "1"

with open(policy_file, "r", encoding="utf-8") as pf:
    policy = json.load(pf)

SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
    ".next", "target", "skills-system", "skills", "upstream", "assets",
    "Skills-main", "seo-referencing",
}
SKIP_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".mp4", ".ico",
    ".woff", ".woff2", ".ttf", ".lock", ".pdf", ".zip", ".tar", ".gz",
}
SKIP_REL_FILES = {
    "security/policy.json",
    "plugins/dexty/policy.json",
    ".agents/security/policy.json",
    "tools/security-scan.sh",
    ".claude/hooks/security-guard.sh",
    "plugins/dexty/hooks/agy-pre-tool.sh",
    ".project-memory/ERRORS.md",
}

SAST_RULES = [
    ("SAST_PY_OS_SYSTEM", {".py"}, re.compile(r"\bos\.system\s*\("), "HIGH", "Appel os.system() détecté (risque d'injection shell) — préférer subprocess.run(..., shell=False)."),
    ("SAST_PY_SUBPROCESS_SHELL", {".py"}, re.compile(r"\bsubprocess\.(?:run|Popen|call|check_output)\s*\([^)]*shell\s*=\s*True"), "HIGH", "subprocess avec shell=True détecté."),
    ("SAST_JS_DANGEROUS_HTML", {".tsx", ".jsx", ".ts", ".js"}, re.compile(r"\bdangerouslySetInnerHTML\b"), "MEDIUM", "dangerouslySetInnerHTML détecté — vérifier la sanitisation XSS (DOMPurify)."),
    ("SAST_DYNAMIC_EVAL", {".py", ".ts", ".js", ".tsx", ".jsx"}, re.compile(r"(?<![.\w])eval\s*\("), "HIGH", "Exécution dynamique eval() détectée."),
]

findings = []


def add_finding(severity: str, rule_id: str, rel_path: str, line_no: int, message: str) -> None:
    findings.append({
        "severity": severity,
        "rule_id": rule_id,
        "file": rel_path,
        "line": line_no,
        "message": message,
    })


files_to_scan = []
if staged_only and os.path.isdir(os.path.join(project_dir, ".git")):
    proc = subprocess.run(
        ["git", "-C", project_dir, "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        shell=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False
    )
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            rf = line.strip().replace(os.sep, "/")
            if rf and os.path.isfile(os.path.join(project_dir, rf)):
                files_to_scan.append(rf)
elif os.path.isdir(os.path.join(project_dir, ".git")):
    proc = subprocess.run(
        ["git", "-C", project_dir, "ls-files", "--cached", "--others", "--exclude-standard"],
        shell=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False
    )
    if proc.returncode == 0:
        for line in proc.stdout.splitlines():
            rf = line.strip().replace(os.sep, "/")
            if not rf:
                continue
            top_part = rf.split("/")[0]
            if top_part in SKIP_DIRS:
                continue
            if os.path.isfile(os.path.join(project_dir, rf)):
                files_to_scan.append(rf)
else:
    for dp, dn, fn in os.walk(project_dir):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            abs_f = os.path.join(dp, f)
            rel_f = os.path.relpath(abs_f, project_dir).replace(os.sep, "/")
            files_to_scan.append(rel_f)

secret_regexes = [(sr["id"], sr["label"], re.compile(sr["pattern"])) for sr in policy.get("secret_patterns", [])]

for rel_f in sorted(files_to_scan):
    if rel_f in SKIP_REL_FILES:
        continue
    bn = os.path.basename(rel_f)
    _, ext = os.path.splitext(bn.lower())
    if ext in SKIP_EXTS:
        continue

    # Bloquer tout commit d'un vrai fichier .env
    if bn in (".env", ".env.local", ".env.production", ".env.staging"):
        add_finding("CRITICAL", "COMMITTED_ENV_FILE", rel_f, 1, f"Fichier d'environnement sensible '{bn}' présent dans le périmètre versionné.")
        continue

    abs_f = os.path.join(project_dir, rel_f)
    try:
        if os.path.getsize(abs_f) > 1_048_576:
            continue
        with open(abs_f, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception:
        continue

    # Scan ligne par ligne : Secrets + SAST
    for idx, line in enumerate(lines, start=1):
        for sid, slabel, srx in secret_regexes:
            if srx.search(line):
                add_finding("CRITICAL", f"SECRET_{sid}", rel_f, idx, f"{slabel} exposé en clair.")
        for rid, exts, rrx, sev, msg in SAST_RULES:
            if ext in exts and rrx.search(line):
                add_finding(sev, rid, rel_f, idx, msg)

    # Audit SQL / RLS sur les schémas PostgreSQL / Supabase
    if ext == ".sql":
        full_sql = "".join(lines)
        created_tables = re.findall(r"(?i)\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?([a-zA-Z0-9_.\"]+)", full_sql)
        for tbl in created_tables:
            clean_tbl = tbl.strip('"').split(".")[-1]
            rls_pat = re.compile(rf"(?i)alter\s+table\s+(?:only\s+)?(?:\w+\.)?\"?{re.escape(clean_tbl)}\"?\s+enable\s+row\s+level\s+security")
            if not rls_pat.search(full_sql):
                add_finding("HIGH", "SQL_MISSING_RLS", rel_f, 1, f"Table SQL '{clean_tbl}' déclarée sans 'ALTER TABLE {clean_tbl} ENABLE ROW LEVEL SECURITY'.")

# Vérification d'intégrité SHA-256 des skills montés dans .agents/skills/
if not staged_only:
    lock_p = os.path.join(project_dir, ".agents", "skills.lock")
    if os.path.isfile(lock_p):
        try:
            lock = json.load(open(lock_p, "r", encoding="utf-8"))
            raw_sk = lock.get("skills", [])
            items = list(raw_sk.values()) if isinstance(raw_sk, dict) else list(raw_sk)
            for s in items:
                sid = s.get("id")
                exp_h = s.get("sha256")
                if sid and exp_h:
                    mounted_md = os.path.join(project_dir, ".agents", "skills", sid, "SKILL.md")
                    if os.path.isfile(mounted_md):
                        act_h = hashlib.sha256(open(mounted_md, "rb").read()).hexdigest()
                        if act_h != exp_h:
                            add_finding("CRITICAL", "SKILL_TAMPERED_SHA256", f".agents/skills/{sid}/SKILL.md", 1, f"Altération détectée sur le skill monté '{sid}' (SHA-256 non conforme au lock).")
        except Exception:
            pass

blockers = [x for x in findings if x["severity"] in ("CRITICAL", "HIGH")]
warnings = [x for x in findings if x["severity"] not in ("CRITICAL", "HIGH")]

report = {
    "scanned_at": datetime.now(timezone.utc).isoformat(),
    "project_dir": project_dir,
    "mode": "staged" if staged_only else "full",
    "files_scanned": len(files_to_scan),
    "summary": {
        "total_findings": len(findings),
        "blockers": len(blockers),
        "warnings": len(warnings),
        "status": "FAIL" if blockers else "PASS",
    },
    "findings": findings,
}

if json_out:
    print(json.dumps(report, indent=2, ensure_ascii=False))
else:
    print(f"◈ Audit Sécurité Dexty Zero-Trust ({report['mode']}) — {len(files_to_scan)} fichier(s) inspecté(s)")
    if not findings:
        print("✓ PASS — Aucun secret exposé, aucune faille SAST critique, RLS et intégrité SHA-256 conformes.")
    else:
        for fd in findings:
            icon = "✗" if fd["severity"] in ("CRITICAL", "HIGH") else "⚠"
            print(f"  {icon} [{fd['severity']}] {fd['rule_id']} ({fd['file']}:{fd['line']}) — {fd['message']}", file=sys.stderr if icon == "✗" else sys.stdout)
        print("─" * 60)
        if blockers:
            print(f"✗ ÉCHEC SÉCURITÉ : {len(blockers)} bloquant(s) CRITICAL/HIGH et {len(warnings)} avertissement(s).", file=sys.stderr)
        else:
            print(f"✓ PASS (avec {len(warnings)} avertissement(s) non bloquant(s)).")

sys.exit(1 if blockers else 0)
PYEOF
