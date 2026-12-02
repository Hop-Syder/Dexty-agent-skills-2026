# Dexty 4.0 — Plugin Antigravity IDE

Bundle officiel **Dexty 4.0.0** (Nexus Partners) pour Google Antigravity IDE.

## Contenu du plugin
- **Règles globales (`rules/AGENTS.md`)** : routage minimaliste des skills, interdiction des secrets en clair, obligation PostgreSQL RLS et séparation Exécutant ≠ Juge QA.
- **Hooks temps réel (`hooks.json`)** :
  - `SessionStart` (`hooks/agy-session-start.sh`) : injecte automatiquement `.project-memory/` (`MAP.md`, `STATE.md`, `REFUSALS.md`) si présent dans le workspace.
  - `PreToolUse` (`hooks/agy-pre-tool.sh`) : bloque en temps réel (`decision: "deny"`) l'écriture de clés API/secrets en clair, l'accès direct à `.env` et les commandes shell destructrices.
- **3 Skills natifs** :
  - `dexty-skill-router` : Auto-Discovery du stack repo et montage `SHA-256` depuis les 1 504 skills.
  - `dexty-security-gate` : Diagnostic `doctor` (/100), scan SAST/Secrets/RLS et `gate` bloquante.
  - `dexty-orchestrator` : Planification multi-agents dans les règles de l'art et installation projet.
