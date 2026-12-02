#!/usr/bin/env bash
# tools/skills-route.sh — CLI de routage intelligent et montage dynamique de skills ciblés (Dexty 4.0.0)
# Scanne automatiquement le dépôt cible (Next.js, FastAPI, Supabase, Docker, Prisma, Drizzle, etc.),
# résout les skills optimaux depuis les micro-index par domaine (sans lire ni copier les 65 Mo),
# et optionnellement met à jour .agents/skills.lock + monte les skills vérifiés SHA-256 dans .agents/skills/.
# @hopsyder — Nexus Partners

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REGISTRY_DIR="${AGENT_SKILLS_REGISTRY:-$(dirname "$SCRIPT_DIR")}"

if [ -f "$SCRIPT_DIR/../skills-system/runtime/resolve_skills.py" ]; then
  RESOLVER="$SCRIPT_DIR/../skills-system/runtime/resolve_skills.py"
elif [ -f "$SCRIPT_DIR/../.agents/skills-index/runtime/resolve_skills.py" ]; then
  RESOLVER="$SCRIPT_DIR/../.agents/skills-index/runtime/resolve_skills.py"
elif [ -f "$REGISTRY_DIR/skills-system/runtime/resolve_skills.py" ]; then
  RESOLVER="$REGISTRY_DIR/skills-system/runtime/resolve_skills.py"
else
  echo "✗ Erreur : moteur resolve_skills.py introuvable." >&2
  exit 1
fi

MOUNT_FLAG="0"
PROJECT_DIR="."
PASSTHROUGH=()

while [ $# -gt 0 ]; do
  case "$1" in
    --mount)
      MOUNT_FLAG="1"
      shift
      ;;
    --project-dir)
      PROJECT_DIR="$2"
      PASSTHROUGH+=("--project-dir" "$2")
      shift 2
      ;;
    *)
      PASSTHROUGH+=("$1")
      shift
      ;;
  esac
done

PROJECT_DIR_ABS="$(cd "$PROJECT_DIR" && pwd)"

# Si --project-dir n'a pas été passé explicitement, on passe PROJECT_DIR_ABS
HAS_PROJ="0"
for a in "${PASSTHROUGH[@]:-}"; do
  [ "$a" = "--project-dir" ] && HAS_PROJ="1"
done
if [ "$HAS_PROJ" = "0" ]; then
  PASSTHROUGH+=("--project-dir" "$PROJECT_DIR_ABS")
fi

if [ "$MOUNT_FLAG" = "1" ]; then
  LOCK_TARGET="$PROJECT_DIR_ABS/.agents/skills.lock"
  python3 "$RESOLVER" "${PASSTHROUGH[@]}" --write-lock "$LOCK_TARGET"
  echo ""
  bash "$SCRIPT_DIR/skills-sync.sh" "$PROJECT_DIR_ABS"
else
  python3 "$RESOLVER" "${PASSTHROUGH[@]}"
fi
