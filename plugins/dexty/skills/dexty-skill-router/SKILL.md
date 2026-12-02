---
name: dexty-skill-router
description: >-
  Auto-detect the developer repository stack (Next.js, FastAPI, Prisma, Drizzle, Supabase, Docker, etc.)
  and route or mount the exact SHA-256 verified skills from the 1,504-skill hierarchical domain index
  without bloating the context window. Activate when starting work on an app repository or selecting skills.
---

# Dexty Skill Router (Auto-Discovery & SHA-256 Mounting)

Utilise ce skill pour scanner n'importe quel projet applicatif ouvert dans l'IDE et identifier ou monter dans `.agents/skills/` les **3 à 8 skills** les plus adaptés parmi les **1 504 skills** vérifiés `SHA-256`.

## Procédure

1. **Diagnostiquer et résoudre les skills sans rien écrire** :
   ```bash
   AGENT_SKILLS_REGISTRY="/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1" \
     bash "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/skills-route.sh" \
     --project-dir "$(pwd)" \
     --intent "<objectif_tache>" \
     --max 5
   ```
2. **Monter les skills vérifiés `SHA-256` dans le projet courant (`.agents/skills/`)** :
   ```bash
   AGENT_SKILLS_REGISTRY="/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1" \
     bash "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/skills-route.sh" \
     --project-dir "$(pwd)" \
     --intent "<objectif_tache>" \
     --max 8 \
     --mount
   ```
3. **Lire uniquement les `SKILL.md` sélectionnés** via `read_file` et annoncer :
   `Skills actifs : <skill-1>, <skill-2>, ...`
