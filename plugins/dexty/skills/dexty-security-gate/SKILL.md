---
name: dexty-security-gate
description: >-
  Run Dexty Zero-Trust security audits (hardcoded secrets, SAST dangerous patterns, PostgreSQL RLS enforcement,
  SHA-256 skill integrity, and Git pre-commit guardrails) and quality gates on any project in the IDE.
  Activate before committing, deploying, or when auditing project security.
---

# Dexty Security Gate (Zero-Trust SAST / Secrets / RLS)

Utilise ce skill pour vérifier mécaniquement la sécurité et la conformité d'un projet ouvert dans l'IDE.

## Commandes d'audit et de porte bloquante

1. **Diagnostic complet Doctor (/100)** :
   ```bash
   "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/dexty" -C "$(pwd)" doctor
   ```
2. **Scan SAST, Secrets, PostgreSQL RLS et intégrité `SHA-256`** :
   ```bash
   "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/security-scan.sh" "$(pwd)"
   ```
3. **Porte bloquante complète avant livraison ou commit (`gate`)** :
   ```bash
   "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/dexty" -C "$(pwd)" gate
   ```
4. **Activer le hook Git `pre-commit` sur le dépôt courant** :
   ```bash
   "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/security-scan.sh" "$(pwd)" --install-git-hook
   ```
