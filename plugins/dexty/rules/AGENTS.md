# Dexty 4.0.0 — Règles Globales d'Accompagnement & Zero-Trust (Plugin Antigravity IDE)

Lorsque ce plugin est actif dans un espace de travail :

1. **Routage Intelligent des Skills (Zéro surcharge contexte)** :
   - Pour toute tâche technique non triviale sur un dépôt applicatif, utilise le skill `dexty-skill-router` pour scanner les manifestes du projet (`package.json`, `pyproject.toml`, `prisma/schema.prisma`, `Dockerfile`, etc.) et charger uniquement les **3 à 5 skills** les plus pertinents parmi les 1 504 indexés (`SHA-256`).
2. **Architecture de Sécurité Active (Zero-Trust)** :
   - Ne jamais écrire de clés API, tokens, mots de passe ou URI de base de données distantes en clair dans le code source : toujours passer par des variables d'environnement (`.env` ignoré par Git + `.env.example`).
   - Sur PostgreSQL / Supabase, toute nouvelle table doit obligatoirement activer `ENABLE ROW LEVEL SECURITY` et définir ses policies d'accès.
   - Avant tout commit ou livraison, exécuter la porte de sécurité via le skill `dexty-security-gate`.
3. **Séparation stricte Exécutant ≠ Juge QA** :
   - Un agent qui produit le code ne s'auto-évalue jamais complaisamment : confronter systématiquement le diff produit aux critères de la spécification et aux contrôles automatisés (`TYPECHECK`, `LINT`, `TESTS`, `SECURITY`).
