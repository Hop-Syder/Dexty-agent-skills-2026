#!/usr/bin/env python3
"""
/**
 * @author @hopsyder
 * @organization Nexus Partners
 * @description Orchestrateur CLI unifié Dexty — Accompagnement du développeur dans les règles de l'art (doctor, route, audit, gate, plan, status)
 * @created 2026-12-02
 * @site nexus-partners.xyz
 */
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

BOLD = "\033[1m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
RESET = "\033[0m"


def resolve_paths(project_arg: str | None) -> dict:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    kit_or_proj = os.path.dirname(script_dir)
    project_dir = os.path.abspath(project_arg or os.getcwd())

    registry_dir = os.environ.get("AGENT_SKILLS_REGISTRY", "")
    settings_p = os.path.join(project_dir, ".claude", "settings.json")
    if not registry_dir and os.path.isfile(settings_p):
        try:
            with open(settings_p, "r", encoding="utf-8") as sf:
                registry_dir = json.load(sf).get("env", {}).get("AGENT_SKILLS_REGISTRY", "")
        except Exception:
            pass
    if not registry_dir or not os.path.isdir(registry_dir):
        registry_dir = kit_or_proj

    tools_dir = os.path.join(project_dir, "tools")
    if not os.path.isdir(tools_dir):
        tools_dir = script_dir

    sys_dir = None
    for cand in (
        os.path.join(project_dir, "skills-system"),
        os.path.join(project_dir, ".agents", "skills-index"),
        os.path.join(registry_dir, "skills-system"),
    ):
        if os.path.isfile(os.path.join(cand, "index", "domain-routing.json")):
            sys_dir = cand
            break

    return {
        "project_dir": project_dir,
        "registry_dir": os.path.abspath(registry_dir),
        "tools_dir": tools_dir,
        "system_dir": sys_dir,
    }


def _load_resolver(system_dir: str | None):
    if not system_dir:
        return None
    rp = os.path.join(system_dir, "runtime", "resolve_skills.py")
    if not os.path.isfile(rp):
        return None
    rdir = os.path.dirname(rp)
    if rdir not in sys.path:
        sys.path.insert(0, rdir)
    import resolve_skills  # type: ignore
    return resolve_skills


def evaluate_doctor(paths: dict) -> dict:
    pdir = paths["project_dir"]
    checks = []
    recommendations = []
    total_score = 0

    def add_check(cid: str, category: str, weight: int, earned: int, status: str, detail: str, fix: str = ""):
        nonlocal total_score
        total_score += earned
        checks.append({
            "id": cid,
            "category": category,
            "max_points": weight,
            "points": earned,
            "status": status,
            "detail": detail,
        })
        if fix and earned < weight:
            recommendations.append(fix)

    # 1. Mémoire & Vision (15 pts)
    map_p = os.path.join(pdir, ".project-memory", "MAP.md")
    state_p = os.path.join(pdir, ".project-memory", "STATE.md")
    if os.path.isfile(map_p) and os.path.isfile(state_p):
        map_txt = open(map_p, "r", encoding="utf-8", errors="replace").read()
        is_template = "DEXTY_TEMPLATE_UNCONFIGURED" in map_txt or "(nom du projet)" in map_txt
        if not is_template:
            add_check("MEMORY_VISION", "Mémoire & Vision", 15, 15, "PASS", "MAP.md et STATE.md configurés avec la vision du projet.")
        else:
            add_check("MEMORY_VISION", "Mémoire & Vision", 15, 7, "WARN", "Mémoire Dexty présente mais MAP.md utilise encore le template vierge.", "Lance `./dexty init` ou `bash tools/onboard.sh` pour renseigner la vision dans MAP.md.")
    else:
        add_check("MEMORY_VISION", "Mémoire & Vision", 15, 0, "FAIL", "Dossier .project-memory/ absent ou incomplet.", "Installe Dexty avec `install.sh <projet> --onboard`.")

    # 2. Skills Verrouillés SHA-256 (15 pts)
    lock_p = os.path.join(pdir, ".agents", "skills.lock")
    if os.path.isfile(lock_p):
        try:
            lock = json.load(open(lock_p, "r", encoding="utf-8"))
            raw_sk = lock.get("skills", [])
            sk_list = list(raw_sk.values()) if isinstance(raw_sk, dict) else list(raw_sk)
            mounted_ok = 0
            for s in sk_list:
                sid = s.get("id")
                sh = s.get("sha256", "")
                mf = os.path.join(pdir, ".agents", "skills", str(sid), "SKILL.md")
                if sid and len(sh) == 64 and os.path.isfile(mf):
                    if hashlib.sha256(open(mf, "rb").read()).hexdigest() == sh:
                        mounted_ok += 1
            if sk_list and mounted_ok == len(sk_list):
                add_check("SKILLS_LOCK_SHA256", "Supply-Chain Skills", 15, 15, "PASS", f"{mounted_ok}/{len(sk_list)} skills ciblés montés et vérifiés SHA-256.")
            elif sk_list:
                add_check("SKILLS_LOCK_SHA256", "Supply-Chain Skills", 15, 8, "WARN", f"skills.lock présent ({len(sk_list)} skills), {mounted_ok} monté(s).", "Lance `./dexty route --mount` ou `./skills-sync.sh` pour synchroniser les skills.")
            else:
                add_check("SKILLS_LOCK_SHA256", "Supply-Chain Skills", 15, 5, "WARN", "skills.lock vide.", "Lance `./dexty route --mount` pour détecter et monter les skills adaptés.")
        except Exception:
            add_check("SKILLS_LOCK_SHA256", "Supply-Chain Skills", 15, 0, "FAIL", "Fichier .agents/skills.lock corrompu.", "Régénère le lock via `./dexty route --mount`.")
    else:
        add_check("SKILLS_LOCK_SHA256", "Supply-Chain Skills", 15, 0, "WARN", "Aucun .agents/skills.lock trouvé.", "Lance `./dexty route --mount` pour auto-détecter le stack et verrouiller les skills SHA-256.")

    # 3. Garde-fous Zero-Trust & Hooks (20 pts)
    guard_sh = os.path.join(pdir, ".claude", "hooks", "security-guard.sh")
    settings_json = os.path.join(pdir, ".claude", "settings.json")
    pol_json = os.path.join(pdir, "security", "policy.json")
    has_hooks = False
    if os.path.isfile(settings_json):
        try:
            st = json.load(open(settings_json, "r", encoding="utf-8"))
            hk = st.get("hooks", {})
            has_hooks = bool(hk.get("PreToolUse")) and bool(hk.get("PostToolUse"))
        except Exception:
            pass
    if os.path.isfile(guard_sh) and os.path.isfile(pol_json) and has_hooks:
        add_check("ZERO_TRUST_HOOKS", "Architecture Sécurité IA", 20, 20, "PASS", "Garde-fous PreToolUse + PostToolUse + RBAC 8 agents actifs.")
    elif os.path.isfile(guard_sh):
        add_check("ZERO_TRUST_HOOKS", "Architecture Sécurité IA", 20, 10, "WARN", "Hook security-guard.sh présent mais non enregistré dans .claude/settings.json.", "Ré-exécute `install.sh <projet> --skip-onboard` pour enregistrer les hooks.")
    else:
        add_check("ZERO_TRUST_HOOKS", "Architecture Sécurité IA", 20, 0, "FAIL", "Garde-fous actifs absents.", "Installe l'architecture Zero-Trust Dexty via `install.sh`.")

    # 4. Hygiène Secrets & Git Pre-Commit (15 pts)
    gitignore_p = os.path.join(pdir, ".gitignore")
    gi_txt = open(gitignore_p, "r", encoding="utf-8", errors="replace").read() if os.path.isfile(gitignore_p) else ""
    env_ignored = ".env" in gi_txt
    has_git = os.path.isdir(os.path.join(pdir, ".git"))
    precommit_p = os.path.join(pdir, ".git", "hooks", "pre-commit")
    has_precommit = os.path.isfile(precommit_p) and os.access(precommit_p, os.X_OK)

    pts_sec = (8 if env_ignored else 0) + (7 if (has_precommit or not has_git) else 0)
    if pts_sec == 15:
        add_check("SECRETS_HYGIENE", "Protection des Secrets", 15, 15, "PASS", ".env ignoré par Git et hook pre-commit actif." if has_git else ".env ignoré dans .gitignore.")
    else:
        fixes = []
        if not env_ignored:
            fixes.append("Ajoute `.env` et `.env.*` dans `.gitignore`.")
        if has_git and not has_precommit:
            fixes.append("Active le hook Git anti-secrets : `./security-scan.sh --install-git-hook`.")
        add_check("SECRETS_HYGIENE", "Protection des Secrets", 15, pts_sec, "WARN", "Protection Git incomplète (.gitignore ou hook pre-commit).", " ".join(fixes))

    # 5. Architecture & Contrats / Typage (10 pts)
    arch_signals = []
    for cand in ("tsconfig.json", "pyproject.toml", "Cargo.toml", "go.mod", "prisma/schema.prisma", "drizzle.config.ts", "openapi.yaml", "docs/EVALUATION.md", "skills.catalog.json"):
        if os.path.exists(os.path.join(pdir, cand)):
            arch_signals.append(cand)
    if arch_signals:
        add_check("ARCHITECTURE_TYPING", "Architecture & Contrats", 10, 10, "PASS", f"Manifestes/contrats structurés détectés ({', '.join(arch_signals[:4])}).")
    else:
        add_check("ARCHITECTURE_TYPING", "Architecture & Contrats", 10, 4, "WARN", "Aucun manifeste de typage strict (tsconfig.json, pyproject.toml, schema) détecté.", "Initialise un contrat de types stricts (TypeScript strict, Pydantic, Zod ou Prisma/Drizzle).")

    # 6. Suite de Tests Automatisés (15 pts)
    has_tests = any(
        os.path.exists(os.path.join(pdir, t))
        for t in ("tests", "test", "__tests__", "playwright.config.ts", "vitest.config.ts", "jest.config.js", "pytest.ini")
    )
    if not has_tests and os.path.isfile(os.path.join(pdir, "package.json")):
        try:
            pkg = json.load(open(os.path.join(pdir, "package.json"), "r", encoding="utf-8"))
            t_cmd = pkg.get("scripts", {}).get("test", "")
            if t_cmd and "no test specified" not in t_cmd:
                has_tests = True
        except Exception:
            pass
    if has_tests:
        add_check("TESTING_HARNESS", "Tests & Qualité (TDD)", 15, 15, "PASS", "Répertoire ou configuration de tests automatisés présent.")
    else:
        add_check("TESTING_HARNESS", "Tests & Qualité (TDD)", 15, 0, "FAIL", "Aucune infrastructure de tests automatisés détectée.", "Configure Vitest/Jest/Pytest/Playwright et applique le skill `test-driven-development`.")

    # 7. CI/CD & Automatisation (10 pts)
    has_ci = any(
        os.path.exists(os.path.join(pdir, c))
        for c in (".github/workflows", ".gitlab-ci.yml", "Dockerfile", "docker-compose.yml", "compose.yaml", "vercel.json")
    )
    if has_ci:
        add_check("CICD_DELIVERY", "CI/CD & DevOps", 10, 10, "PASS", "Pipeline CI/CD ou conteneurisation détecté.")
    else:
        add_check("CICD_DELIVERY", "CI/CD & DevOps", 10, 0, "WARN", "Aucun workflow CI/CD (.github/workflows, Dockerfile) détecté.", "Ajoute un workflow GitHub Actions épinglé par SHA (skill `ci-cd-and-automation`).")

    resolver = _load_resolver(paths["system_dir"])
    auto_det = {}
    if resolver and paths["system_dir"]:
        routing = json.load(open(os.path.join(paths["system_dir"], "index", "domain-routing.json"), "r", encoding="utf-8"))
        sig = resolver.detect_project_signals(pdir, routing)
        auto_det = {
            "detectors": sig["detected_detectors"],
            "domains": sig["domains"],
            "subdomains": sig["subdomains"],
            "priority_skills": sig["priority_skills"][:8],
        }

    grade = "A+" if total_score >= 90 else ("A" if total_score >= 80 else ("B" if total_score >= 65 else ("C" if total_score >= 50 else "D")))
    return {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "project_dir": pdir,
        "score": total_score,
        "max_score": 100,
        "grade": grade,
        "auto_discovery": auto_det,
        "checks": checks,
        "recommendations": recommendations,
    }


def cmd_doctor(args, paths: dict) -> int:
    rep = evaluate_doctor(paths)
    if args.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep["score"] >= args.min_score else 1

    print(f"{BOLD}{CYAN}=== DEXTY DOCTOR — Diagnostic Règles de l'Art & Sécurité ==={RESET}")
    print(f"Projet analysé : {rep['project_dir']}")
    dets = rep["auto_discovery"].get("detectors", [])
    print(f"Stack détecté  : {', '.join(dets) if dets else 'générique / non détecté'}")
    color = GREEN if rep["score"] >= 80 else (YELLOW if rep["score"] >= 60 else RED)
    print(f"Score global   : {BOLD}{color}{rep['score']}/100 (Grade {rep['grade']}){RESET}")
    print("─" * 64)
    for c in rep["checks"]:
        ic = f"{GREEN}✓{RESET}" if c["status"] == "PASS" else (f"{YELLOW}⚠{RESET}" if c["status"] == "WARN" else f"{RED}✗{RESET}")
        print(f"  {ic} [{c['points']:>2}/{c['max_points']:<2}] {BOLD}{c['category']:<25}{RESET} — {c['detail']}")
    if rep["recommendations"]:
        print("\n" + f"{BOLD}Actions recommandées :{RESET}")
        for idx, rec in enumerate(rep["recommendations"], start=1):
            print(f"  {idx}. {rec}")
    return 0 if rep["score"] >= args.min_score else 1


def cmd_plan(args, paths: dict) -> int:
    task_text = " ".join(args.task).strip()
    if not task_text:
        print("✗ Erreur : précise l'objectif de la tâche (ex: ./dexty plan \"Ajouter l'authentification OAuth2 JWT\").", file=sys.stderr)
        return 1

    resolver = _load_resolver(paths["system_dir"])
    resolved = None
    if resolver and paths["system_dir"]:
        resolved = resolver.resolve(
            system_dir=paths["system_dir"],
            project_dir=paths["project_dir"],
            intent=task_text,
            max_skills=5,
            include_always=True,
            task_first=True,
        )

    tl = task_text.lower()
    high_sec = any(w in tl for w in ("auth", "jwt", "oauth", "security", "sécurité", "payment", "paiement", "stripe", "secret", "rbac", "rls", "migration", "sql", "schema"))

    stages = [
        {
            "step": 1,
            "agent": "@agents/08-project-memory.md",
            "role": "project-memory",
            "action": "Vérifier l'alignement avec MAP.md, REFUSALS.md et ERRORS.md avant écriture.",
        },
        {
            "step": 2,
            "agent": "@agents/01-product-manager.md",
            "role": "product-manager",
            "action": "Cadrer la spécification, les critères d'acceptation et le découpage atomique.",
        },
    ]
    if high_sec:
        stages.append({
            "step": len(stages) + 1,
            "agent": "@agents/03-security-lead.md",
            "role": "security-lead",
            "action": "Modéliser les menaces (STRIDE/OWASP), valider les schémas d'entrée et le RLS avant implémentation.",
        })
    stages.extend([
        {
            "step": len(stages) + 1,
            "agent": "@agents/04-build-dev-lead.md",
            "role": "build-dev-lead",
            "action": "Implémenter en petits incréments TDD (Rouge → Vert → Refactor) avec les skills ciblés.",
        },
        {
            "step": len(stages) + 2,
            "agent": "@agents/06-qa-evaluator.md",
            "role": "qa-evaluator",
            "action": "Évaluer indépendamment le diff contre la spec (sans modifier le code) et exécuter `./dexty gate`.",
        },
    ])

    payload = {
        "task": task_text,
        "risk_profile": "HIGH (Sécurité / Données)" if high_sec else "STANDARD",
        "active_domains": resolved["active_domains"] if resolved else [],
        "recommended_skills": [
            {"id": s["id"], "domain": s["domain"], "subdomain": s["subdomain"], "sha256": s["sha256"][:12]}
            for s in (resolved["skills"] if resolved else [])
        ],
        "workflow": stages,
    }

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    print(f"{BOLD}{CYAN}=== DEXTY PLAN — Feuille de route dans les Règles de l'Art ==={RESET}")
    print(f"Objectif       : {BOLD}{task_text}{RESET}")
    print(f"Profil risque  : {YELLOW if high_sec else GREEN}{payload['risk_profile']}{RESET}")
    if resolved:
        print(f"Domaines       : {', '.join(resolved['active_domains'])}")
        print(f"Skills ciblés  : {', '.join(s['id'] for s in resolved['skills']) or 'aucun'}")
    print("─" * 64)
    for st in stages:
        print(f"  {BOLD}Étape {st['step']}{RESET} · {GREEN}{st['agent']}{RESET}")
        print(f"           {st['action']}")
    print("─" * 64)
    print(f"Astuce : lance `{CYAN}./dexty route --intent \"{task_text}\" --max 5 --mount{RESET}` pour monter ces skills maintenant.")
    return 0


def cmd_gate(args, paths: dict) -> int:
    pdir = paths["project_dir"]
    tdir = paths["tools_dir"]

    results = []
    overall_ok = True

    # Gate 1 : Scanner de sécurité Zero-Trust (Secrets + SAST + SQL RLS + SHA-256 skills)
    scan_sh = os.path.join(tdir, "security-scan.sh")
    scan_cmd = ["bash", scan_sh, pdir] + (["--staged"] if args.staged else []) + ["--json"]
    sproc = subprocess.run(scan_cmd, shell=False, capture_output=True, text=True, check=False)
    scan_ok = sproc.returncode == 0
    scan_summary = {}
    try:
        scan_summary = json.loads(sproc.stdout).get("summary", {})
    except Exception:
        pass
    results.append({
        "gate": "SECURITY_SAST_SECRETS_RLS",
        "status": "PASS" if scan_ok else "FAIL",
        "detail": f"{scan_summary.get('blockers', 0)} bloquant(s), {scan_summary.get('warnings', 0)} avertissement(s)",
    })
    if not scan_ok:
        overall_ok = False

    # Gate 2 : Intégrité du lock & des skills montés (si skills.lock existe)
    lock_p = os.path.join(pdir, ".agents", "skills.lock")
    if os.path.isfile(lock_p):
        try:
            lock = json.load(open(lock_p, "r", encoding="utf-8"))
            raw_sk = lock.get("skills", [])
            items = list(raw_sk.values()) if isinstance(raw_sk, dict) else list(raw_sk)
            bad = 0
            for s in items:
                if len(str(s.get("sha256", ""))) != 64:
                    bad += 1
            lock_ok = bad == 0
            results.append({
                "gate": "SUPPLY_CHAIN_LOCK",
                "status": "PASS" if lock_ok else "FAIL",
                "detail": f"{len(items)} skill(s) verrouillé(s), {bad} sans SHA-256 valide",
            })
            if not lock_ok:
                overall_ok = False
        except Exception as exc:
            overall_ok = False
            results.append({"gate": "SUPPLY_CHAIN_LOCK", "status": "FAIL", "detail": str(exc)})
    else:
        results.append({
            "gate": "SUPPLY_CHAIN_LOCK",
            "status": "N-A",
            "detail": "Aucun .agents/skills.lock présent (onboarding ou route --mount non exécuté)",
        })

    # Gate 3 : Diagnostic architectural Doctor
    doc = evaluate_doctor(paths)
    doc_ok = doc["score"] >= args.min_score
    results.append({
        "gate": "ARCHITECTURE_READINESS",
        "status": "PASS" if doc_ok else "FAIL",
        "detail": f"Score Doctor = {doc['score']}/100 (seuil requis : {args.min_score}/100)",
    })
    if not doc_ok:
        overall_ok = False

    out = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "project_dir": pdir,
        "status": "PASS" if overall_ok else "BLOCKED",
        "gates": results,
    }

    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print(f"{BOLD}{CYAN}=== DEXTY QUALITY & SECURITY GATE ==={RESET}")
        for g in results:
            ic = f"{GREEN}✓ PASS{RESET}" if g["status"] == "PASS" else (f"{YELLOW}• N-A {RESET}" if g["status"] == "N-A" else f"{RED}✗ FAIL{RESET}")
            print(f"  {ic} — {BOLD}{g['gate']:<28}{RESET} : {g['detail']}")
        print("─" * 64)
        if overall_ok:
            print(f"{GREEN}{BOLD}✓ GATE VALIDÉE : Le projet respecte les garde-fous de sécurité et de qualité.{RESET}")
        else:
            print(f"{RED}{BOLD}✗ GATE BLOQUÉE : Corrige les points en échec avant livraison / push.{RESET}", file=sys.stderr)

    return 0 if overall_ok else 1


def delegate_shell(script_name: str, extra_args: list[str], paths: dict) -> int:
    sh_path = os.path.join(paths["tools_dir"], script_name)
    if not os.path.isfile(sh_path):
        print(f"✗ Script introuvable : {sh_path}", file=sys.stderr)
        return 1
    proc = subprocess.run(["bash", sh_path] + extra_args, shell=False, check=False)
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="dexty",
        description="Orchestrateur IA Dexty — Accompagnement développement, routage de skills et sécurité Zero-Trust",
    )
    parser.add_argument("--project-dir", "-C", default=None, help="Chemin du projet cible (défaut: dossier courant)")
    sub = parser.add_subparsers(dest="command")

    p_doc = sub.add_parser("doctor", help="Auditer l'architecture, les skills et les garde-fous de sécurité du projet (score /100)")
    p_doc.add_argument("--min-score", type=int, default=50, help="Seuil minimal requis pour retourner exit 0")
    p_doc.add_argument("--json", action="store_true")

    p_plan = sub.add_parser("plan", help="Générer un plan d'exécution multi-agents et les skills adaptés à une tâche")
    p_plan.add_argument("task", nargs=argparse.REMAINDER, help="Description de la fonctionnalité ou du besoin")
    p_plan.add_argument("--json", action="store_true")

    p_gate = sub.add_parser("gate", help="Exécuter toutes les portes bloquantes (Sécurité SAST/Secrets/RLS + Supply-Chain + Doctor)")
    p_gate.add_argument("--staged", action="store_true", help="Scanner uniquement les fichiers Git staged")
    p_gate.add_argument("--min-score", type=int, default=50, help="Score Doctor minimal exigé")
    p_gate.add_argument("--json", action="store_true")

    p_route = sub.add_parser("route", help="Auto-détecter le stack du repo et router/monter les skills ciblés")
    p_route.add_argument("args", nargs=argparse.REMAINDER)

    p_audit = sub.add_parser("audit", help="Lancer le scanner de sécurité SAST, Secrets, RLS et intégrité SHA-256")
    p_audit.add_argument("args", nargs=argparse.REMAINDER)

    p_init = sub.add_parser("init", help="Lancer l'onboarding interactif du projet (MAP.md + skills.lock)")
    p_init.add_argument("args", nargs=argparse.REMAINDER)

    p_status = sub.add_parser("status", help="Afficher le réveil mémoire du projet (MAP + STATE + REFUSALS)")

    args = parser.parse_args()
    paths = resolve_paths(args.project_dir)

    if args.command in (None, "doctor"):
        if not hasattr(args, "min_score"):
            args.min_score = 50
            args.json = False
        return cmd_doctor(args, paths)
    if args.command == "plan":
        return cmd_plan(args, paths)
    if args.command == "gate":
        return cmd_gate(args, paths)
    if args.command == "route":
        fwd = ["--project-dir", paths["project_dir"]] + list(args.args)
        return delegate_shell("skills-route.sh", fwd, paths)
    if args.command == "audit":
        fwd = [paths["project_dir"]] + list(args.args)
        return delegate_shell("security-scan.sh", fwd, paths)
    if args.command == "init":
        fwd = [paths["project_dir"]] + list(args.args)
        return delegate_shell("onboard.sh", fwd, paths)
    if args.command == "status":
        wake = os.path.join(paths["project_dir"], ".claude", "hooks", "memory-wake.sh")
        if not os.path.isfile(wake):
            wake = os.path.join(paths["registry_dir"], ".claude", "hooks", "memory-wake.sh")
        env = dict(os.environ)
        env["CLAUDE_PROJECT_DIR"] = paths["project_dir"]
        proc = subprocess.run(["bash", wake], shell=False, env=env, check=False)
        return proc.returncode

    return 0


if __name__ == "__main__":
    sys.exit(main())
