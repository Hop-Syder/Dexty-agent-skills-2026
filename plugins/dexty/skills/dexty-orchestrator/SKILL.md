---
name: dexty-orchestrator
description: >-
  Bootstrap Dexty 4.0 in an application project or generate a state-of-the-art multi-agent execution plan
  (Memory -> PM Spec -> Security Threat Model -> TDD Build -> Independent QA Judge). Activate when planning
  features, bootstrapping Dexty in a repo, or coordinating the 8 specialized agents.
---

# Dexty Orchestrator (Accompagnement Règles de l'Art)

Utilise ce skill pour guider le développeur étape par étape dans son IDE, de l'idée jusqu'à la mise en production sécurisée.

## Actions clés

1. **Générer une feuille de route multi-agents + sélection de skills sur une tâche** :
   ```bash
   "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/dexty" -C "$(pwd)" plan "<description de la fonctionnalité>"
   ```
2. **Installer la structure complète Dexty 4.0 dans un nouveau projet d'app (~2,2 Mo)** :
   ```bash
   "/mnt/d/Projets/Nos Agents/dexty-agent-skills-v3.5.1/install.sh" "$(pwd)" --skip-onboard
   ```
3. **Séquence stricte des rôles Dexty** :
   - **① PM** : Spécification & critères d'acceptation avant de coder.
   - **③ Security Lead** : Modèle de menaces STRIDE / OWASP & règles RLS si auth/paiement/BDD.
   - **④ Build / Dev Lead** : Petits incréments TDD (`Rouge -> Vert -> Refactor`).
   - **⑥ QA / Evaluator** : Juge indépendant qui évalue le résultat contre la spec sans modifier `src/*`.
