#!/usr/bin/env bash
# install.sh — Installe Dexty 4.0.0 dans un projet cible (sans écraser l'existant)
# Usage : ./install.sh /chemin/vers/mon-projet [--onboard|--skip-onboard]
# @hopsyder — Nexus Partners

set -euo pipefail

BOLD="\033[1m"
CYAN="\033[36m"
GREEN="\033[32m"
YELLOW="\033[33m"
RED="\033[31m"
RESET="\033[0m"

say()  { echo -e "${CYAN}◈${RESET} $*"; }
ok()   { echo -e "${GREEN}✓${RESET} $*"; }
warn() { echo -e "${YELLOW}⚠${RESET} $*"; }
err()  { echo -e "${RED}✗${RESET} $*" >&2; }

KIT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION_STR="4.0.0"
[ -f "$KIT_DIR/VERSION" ] && VERSION_STR="$(tr -d '[:space:]' < "$KIT_DIR/VERSION")"

if ! command -v python3 &>/dev/null; then
  err "Erreur : python3 est requis pour installer Dexty $VERSION_STR."
  exit 1
fi

TARGET="${1:-}"
FLAG="${2:-}"

if [ -z "$TARGET" ]; then
  err "Usage : ./install.sh /chemin/vers/mon-projet [--onboard|--skip-onboard]"
  exit 1
fi

if [ ! -d "$TARGET" ]; then
  mkdir -p "$TARGET"
fi

TARGET_ABS="$(cd "$TARGET" && pwd)"
cd "$TARGET_ABS"

say "Installation de ${BOLD}Dexty $VERSION_STR${RESET} dans : ${BOLD}$TARGET_ABS${RESET}"
echo ""

copy_safe() {
  local src="$1" dst="$2"
  if [ ! -e "$src" ]; then
    err "Fichier source manquant dans le kit : $src"
    exit 1
  fi
  if [ -e "$dst" ]; then
    echo "  = $dst (déjà présent, conservé)"
  else
    mkdir -p "$(dirname "$dst")"
    cp -R "$src" "$dst"
    ok "$dst"
  fi
}

copy_safe "$KIT_DIR/VERSION"                          "VERSION"

# Copie uniquement les 8 fiches d'agents canoniques (01 à 08, AUD-019)
mkdir -p "agents"
for f in "$KIT_DIR"/agents/0[1-8]-*.md; do
  [ -f "$f" ] && copy_safe "$f" "agents/$(basename "$f")"
done

copy_safe "$KIT_DIR/docs/MAPPING.md"                  "docs/super-agent/MAPPING.md"
copy_safe "$KIT_DIR/docs/SOURCES.md"                  "docs/super-agent/SOURCES.md"
copy_safe "$KIT_DIR/docs/EVALUATION.md"               "docs/super-agent/EVALUATION.md"
copy_safe "$KIT_DIR/.project-memory"                  ".project-memory"
copy_safe "$KIT_DIR/.claude/hooks/memory-wake.sh"     ".claude/hooks/memory-wake.sh"
copy_safe "$KIT_DIR/.claude/hooks/security-guard.sh"  ".claude/hooks/security-guard.sh"
copy_safe "$KIT_DIR/security/policy.json"             "security/policy.json"
copy_safe "$KIT_DIR/.claude/commands/resume.md"       ".claude/commands/resume.md"
copy_safe "$KIT_DIR/tools"                            "tools"
copy_safe "$KIT_DIR/skills.catalog.json"              "skills.catalog.json"
copy_safe "$KIT_DIR/skills.catalog.json"              ".agents/skills.catalog.json"

# Copie uniquement l'index hiérarchique léger + moteur de routage (~1.4 Mo, jamais les 65 Mo de domains/)
if [ -d "$KIT_DIR/skills-system/index" ] && [ -d "$KIT_DIR/skills-system/runtime" ]; then
  copy_safe "$KIT_DIR/skills-system/index/domain-routing.json" ".agents/skills-index/index/domain-routing.json"
  copy_safe "$KIT_DIR/skills-system/index/domains"             ".agents/skills-index/index/domains"
  copy_safe "$KIT_DIR/skills-system/runtime/resolve_skills.py" ".agents/skills-index/runtime/resolve_skills.py"
fi

if [ ! -e "skills-route.sh" ]; then
  cat > "skills-route.sh" <<'EOF'
#!/usr/bin/env bash
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/skills-route.sh" "$@"
EOF
  chmod +x "skills-route.sh"
  ok "skills-route.sh (délégateur → tools/skills-route.sh)"
fi

if [ ! -e "skills-sync.sh" ]; then
  cat > "skills-sync.sh" <<'EOF'
#!/usr/bin/env bash
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/skills-sync.sh" "$@"
EOF
  chmod +x "skills-sync.sh"
  ok "skills-sync.sh (délégateur → tools/skills-sync.sh)"
fi

if [ ! -e "skills-check.sh" ]; then
  cat > "skills-check.sh" <<'EOF'
#!/usr/bin/env bash
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/skills-check.sh" "$@"
EOF
  chmod +x "skills-check.sh"
  ok "skills-check.sh (délégateur → tools/skills-check.sh)"
fi

if [ ! -e "security-scan.sh" ]; then
  cat > "security-scan.sh" <<'EOF'
#!/usr/bin/env bash
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/security-scan.sh" "$@"
EOF
  chmod +x "security-scan.sh"
  ok "security-scan.sh (délégateur → tools/security-scan.sh)"
fi

if [ ! -e "wake.sh" ]; then
  cat > "wake.sh" <<'EOF'
#!/usr/bin/env bash
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.claude/hooks/memory-wake.sh" "$@"
EOF
  chmod +x "wake.sh"
  ok "wake.sh (délégateur universel → .claude/hooks/memory-wake.sh)"
fi

if [ ! -e "dexty" ]; then
  cat > "dexty" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$ROOT_DIR/tools/dexty-cli.py" "$@"
EOF
  chmod +x "dexty"
  ok "dexty (orchestrateur CLI → doctor | plan | route | audit | gate | init | status)"
fi

if [ -f "AGENTS.md" ]; then
  if grep -qE "(DEXTY_AGENTS_SESSION_RULES|Super-agent.*instructions de session)" "AGENTS.md"; then
    echo "  = AGENTS.md (instructions Dexty déjà présentes, aucune duplication)"
  else
    printf '\n' >> "AGENTS.md"
    cat "$KIT_DIR/AGENTS.md" >> "AGENTS.md"
    ok "AGENTS.md (complété avec les instructions Dexty)"
  fi
else
  copy_safe "$KIT_DIR/AGENTS.md" "AGENTS.md"
fi

if [ -f "CLAUDE.md" ]; then
  if ! grep -q '^@AGENTS.md' "CLAUDE.md"; then
    echo '@AGENTS.md' >> "CLAUDE.md"
    ok "CLAUDE.md (complété)"
  else
    echo "  = CLAUDE.md (déjà configuré)"
  fi
else
  copy_safe "$KIT_DIR/CLAUDE.md" "CLAUDE.md"
fi

mkdir -p ".claude"
if [ ! -f ".claude/settings.json" ]; then
  copy_safe "$KIT_DIR/.claude/settings.json" ".claude/settings.json"
fi

KIT_DIR_ENV="$KIT_DIR" python3 - <<'PY'
import json, os, tempfile

p = ".claude/settings.json"
with open(p, "r", encoding="utf-8") as f:
    s = json.load(f)

hook = {"type": "command", "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/memory-wake.sh"}
starts = s.setdefault("hooks", {}).setdefault("SessionStart", [])
if not any(hook in g.get("hooks", []) for g in starts):
    starts.append({"hooks": [hook]})

pre_hook = {"type": "command", "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/security-guard.sh pre"}
pre_list = s.setdefault("hooks", {}).setdefault("PreToolUse", [])
if not any(pre_hook in g.get("hooks", []) for g in pre_list):
    pre_list.append({"matcher": "Bash|Write|Edit|MultiEdit|Read|NotebookEdit", "hooks": [pre_hook]})

post_hook = {"type": "command", "command": "\"$CLAUDE_PROJECT_DIR\"/.claude/hooks/security-guard.sh post"}
post_list = s.setdefault("hooks", {}).setdefault("PostToolUse", [])
if not any(post_hook in g.get("hooks", []) for g in post_list):
    post_list.append({"matcher": "Read|Bash|WebFetch", "hooks": [post_hook]})

env = s.setdefault("env", {})
env["AGENT_SKILLS_REGISTRY"] = os.environ["KIT_DIR_ENV"]

fd, tmp_path = tempfile.mkstemp(dir=".claude", suffix=".tmp")
with os.fdopen(fd, "w", encoding="utf-8") as tf:
    json.dump(s, tf, indent=2, ensure_ascii=False)
os.replace(tmp_path, p)
PY
ok ".claude/settings.json (hooks SessionStart + PreToolUse + PostToolUse Zero-Trust enregistrés)"

chmod +x ".claude/hooks/memory-wake.sh" ".claude/hooks/security-guard.sh" "tools/onboard.sh" "tools/skills-sync.sh" "tools/skills-check.sh" "tools/skills-route.sh" "tools/security-scan.sh" "tools/dexty-cli.py" 2>/dev/null || chmod +x ".claude/hooks/memory-wake.sh" "tools/onboard.sh" "tools/skills-sync.sh" "tools/skills-check.sh"

# Si le projet cible est déjà un dépôt Git, enregistrer le garde-fou pre-commit automatiquement
if [ -d ".git" ] && [ -x "tools/security-scan.sh" ]; then
  bash "tools/security-scan.sh" "$TARGET_ABS" --install-git-hook >/dev/null && ok ".git/hooks/pre-commit (garde-fou anti-secrets Dexty activé)"
fi

mkdir -p ".agents/skills"
if [ ! -e ".claude/skills" ] && [ ! -L ".claude/skills" ]; then
  ln -s "../.agents/skills" ".claude/skills"
  ok ".agents/skills ← .claude/skills (lien créé)"
else
  echo "  = .claude/skills (lien déjà présent)"
fi

echo ""
say "Structure Dexty $VERSION_STR installée."
echo ""
echo -e "${BOLD}${CYAN}Équipe des 8 Agents Chefs installée dans ${GREEN}agents/${RESET} :${RESET}"
echo -e "  ${BOLD}① Product Manager${RESET}      → ${GREEN}@agents/01-product-manager.md${RESET}  (Besoin, spec, découpage MVP)"
echo -e "  ${BOLD}② Workflow / UX Owner${RESET}  → ${GREEN}@agents/02-workflow-ux-owner.md${RESET}  (Parcours, UI & contrats API)"
echo -e "  ${BOLD}③ Security Lead${RESET}        → ${GREEN}@agents/03-security-lead.md${RESET}        (Menaces, revue & durcissement)"
echo -e "  ${BOLD}④ Build / Dev Lead${RESET}     → ${GREEN}@agents/04-build-dev-lead.md${RESET}       (Code TDD, implémentation)"
echo -e "  ${BOLD}⑤ DevOps / Release${RESET}     → ${GREEN}@agents/05-devops-release.md${RESET}       (CI/CD, déploiement & perf)"
echo -e "  ${BOLD}⑥ QA / Evaluator${RESET}       → ${GREEN}@agents/06-qa-evaluator.md${RESET}         (Évaluation neutre & indépendante)"
echo -e "  ${BOLD}⑦ Data / ML${RESET}            → ${GREEN}@agents/07-data-ml.md${RESET}              (BDD PostgreSQL, SQL, ML)"
echo -e "  ${BOLD}⑧ Project Memory${RESET}       → ${GREEN}@agents/08-project-memory.md${RESET}       (Gardien vision & mémoire)"
echo ""
echo -e "${BOLD}${YELLOW}Astuce Dexty :${RESET} Pour déléguer une tâche, commence par : ${CYAN}@agents/01-product-manager.md voici mon idée...${RESET}"
echo ""

case "$FLAG" in
  --onboard)
    say "Lancement de l'onboarding (--onboard)…"
    echo ""
    bash "$TARGET_ABS/tools/onboard.sh" "$TARGET_ABS"
    ;;
  --skip-onboard)
    warn "Onboarding reporté (--skip-onboard)."
    echo "   Pour configurer le projet : bash tools/onboard.sh $TARGET_ABS"
    ;;
  *)
    if [ -t 0 ]; then
      echo ""
      read -rp "Lancer l'onboarding interactif maintenant (7 questions) ? [O/n] " LAUNCH_ONBOARD
      LAUNCH_ONBOARD="${LAUNCH_ONBOARD:-O}"
      if [[ "$LAUNCH_ONBOARD" =~ ^[OoYy] ]]; then
        bash "$TARGET_ABS/tools/onboard.sh" "$TARGET_ABS"
      else
        warn "Onboarding reporté. Lance : bash tools/onboard.sh $TARGET_ABS"
      fi
    else
      say "Mode non-interactif détecté : lance 'install.sh $TARGET_ABS --onboard' ou 'bash tools/onboard.sh $TARGET_ABS' pour configurer le projet."
    fi
    ;;
esac
