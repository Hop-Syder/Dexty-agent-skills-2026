#!/usr/bin/env python3
"""
/**
 * @author @hopsyder
 * @organization Nexus Partners
 * @description Moteur de routage intelligent des Skills (Index hiérarchique + Auto-Discovery du repo dev + Empreintes SHA-256)
 * @created 2026-12-01
 * @site nexus-partners.xyz
 */
"""

import argparse
import fnmatch
import json
import os
import re
from collections import defaultdict
from datetime import datetime, timezone

VENDOR_TOKENS = {
    "clerk", "rayden", "stripe", "supabase", "auth0", "convex", "algolia",
    "inngest", "bullmq", "qstash", "sentry", "datadog", "shopify", "wordpress",
    "cloudflare", "vercel", "netlify", "neon", "drizzle", "prisma", "shadcn",
    "radix", "gsap", "threejs", "playwright", "cypress", "k6", "kubestellar",
    "langchain", "langgraph", "crewai", "pydantic-ai", "mlflow", "dbt",
    "snowflake", "bigquery", "clickhouse", "azure", "gcp", "aws", "odoo",
    "paypal", "plaid", "firebase", "hono", "nestjs", "django", "laravel",
    "junta", "leiloeiros", "angular", "svelte", "sveltekit", "astro", "flutter",
}

CORE_BASELINE_IDS = [
    "documentation-and-adrs",
    "context-engineering",
    "doubt-driven-development",
    "spec-driven-development",
    "planning-and-task-breakdown",
    "incremental-implementation",
]


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def resolve_system_dir(explicit_dir: str | None = None, project_dir: str | None = None) -> str:
    candidates = []
    if explicit_dir:
        candidates.append(explicit_dir)
    env_reg = os.environ.get("AGENT_SKILLS_REGISTRY")
    if env_reg:
        candidates.append(os.path.join(env_reg, "skills-system"))
    if project_dir:
        candidates.append(os.path.join(project_dir, "skills-system"))
        candidates.append(os.path.join(project_dir, ".agents", "skills-index"))
        settings_p = os.path.join(project_dir, ".claude", "settings.json")
        if os.path.isfile(settings_p):
            try:
                st = load_json(settings_p)
                reg = st.get("env", {}).get("AGENT_SKILLS_REGISTRY")
                if reg:
                    candidates.append(os.path.join(reg, "skills-system"))
            except Exception:
                pass
    # Fallback relative to this script: <repo>/skills-system/runtime/resolve_skills.py -> <repo>/skills-system
    script_sys = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    candidates.append(script_sys)

    for c in candidates:
        if c and os.path.isfile(os.path.join(c, "index", "domain-routing.json")):
            return os.path.abspath(c)
    raise FileNotFoundError("Impossible de localiser skills-system/index/domain-routing.json")


def resolve_registry_root(system_dir: str, project_dir: str | None = None) -> str:
    """Retourne le dossier racine contenant réellement skills/ et skills-system/domains/."""
    candidates = []
    env_reg = os.environ.get("AGENT_SKILLS_REGISTRY")
    if env_reg:
        candidates.append(env_reg)
    if project_dir:
        settings_p = os.path.join(project_dir, ".claude", "settings.json")
        if os.path.isfile(settings_p):
            try:
                st = load_json(settings_p)
                reg = st.get("env", {}).get("AGENT_SKILLS_REGISTRY")
                if reg:
                    candidates.append(reg)
            except Exception:
                pass
        candidates.append(project_dir)
    parent = os.path.dirname(system_dir)
    candidates.append(parent)
    script_repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    candidates.append(script_repo)

    for c in candidates:
        if c and os.path.isdir(os.path.join(c, "skills-system", "domains")):
            return os.path.abspath(c)
    for c in candidates:
        if c and os.path.isdir(os.path.join(c, "skills")):
            return os.path.abspath(c)
    return os.path.abspath(parent)


def _extract_tokens_from_file(path: str) -> set[str]:
    if not os.path.isfile(path):
        return set()
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            txt = f.read(65536).lower()
        return set(re.findall(r"[a-z0-9_./@-]{2,}", txt))
    except Exception:
        return set()


def detect_project_signals(project_dir: str | None, routing: dict) -> dict:
    empty = {
        "detected_detectors": [],
        "domains": [],
        "subdomains": [],
        "triggers": set(),
        "priority_skills": [],
        "files_scanned": 0,
        "stack_summary": [],
    }
    if not project_dir or not os.path.isdir(project_dir):
        return empty

    ignore_dirs = {
        "node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build",
        ".next", "target", ".agents", ".claude", ".project-memory", ".dexty",
        "skills-system", "skills", "upstream", "vendor",
    }
    rel_files = []
    rel_dirs = []
    for dp, dn, fn in os.walk(project_dir):
        dn[:] = [d for d in dn if d not in ignore_dirs]
        rel_dp = os.path.relpath(dp, project_dir)
        depth = 0 if rel_dp == "." else rel_dp.count(os.sep) + 1
        if rel_dp != ".":
            rel_dirs.append(rel_dp.replace(os.sep, "/"))
        for f in fn:
            rf = f if rel_dp == "." else f"{rel_dp}/{f}".replace(os.sep, "/")
            rel_files.append(rf)
        if depth >= 2:
            dn[:] = []

    # 1. package.json (root + depth 1 workspaces like apps/*, packages/*, frontend/, backend/)
    pkg_deps = set()
    for rf in rel_files:
        if os.path.basename(rf) == "package.json":
            try:
                pkg = load_json(os.path.join(project_dir, rf))
                for k in ("dependencies", "devDependencies", "peerDependencies"):
                    if isinstance(pkg.get(k), dict):
                        pkg_deps.update(d.lower() for d in pkg[k].keys())
            except Exception:
                pass

    # 2. Python manifests
    py_deps = set()
    for rf in rel_files:
        bn = os.path.basename(rf)
        if bn in ("requirements.txt", "pyproject.toml", "Pipfile") or fnmatch.fnmatch(bn, "requirements*.txt"):
            toks = _extract_tokens_from_file(os.path.join(project_dir, rf))
            for t in toks:
                py_deps.add(t.split("[")[0].split("=")[0].strip())

    # 3. Rust / Go / PHP manifests
    cargo_deps = set()
    go_deps = set()
    composer_deps = set()
    for rf in rel_files:
        bn = os.path.basename(rf)
        full = os.path.join(project_dir, rf)
        if bn == "Cargo.toml":
            cargo_deps.update(_extract_tokens_from_file(full))
        elif bn == "go.mod":
            go_deps.update(_extract_tokens_from_file(full))
        elif bn == "composer.json":
            try:
                comp = load_json(full)
                for k in ("require", "require-dev"):
                    if isinstance(comp.get(k), dict):
                        composer_deps.update(d.lower() for d in comp[k].keys())
            except Exception:
                pass

    detected_detectors = []
    domains = []
    subdomains = []
    triggers = set()
    priority_skills = []

    for det in routing.get("project_detectors", []):
        m = det.get("match", {})
        matched = False

        for pat in m.get("files_glob", []):
            if any(fnmatch.fnmatch(rf, pat) or fnmatch.fnmatch(os.path.basename(rf), pat) for rf in rel_files):
                matched = True
                break
        if not matched:
            for pat in m.get("dirs_glob", []):
                clean_p = pat.rstrip("/")
                if any(fnmatch.fnmatch(rd, clean_p) or rd == clean_p or rd.startswith(clean_p + "/") for rd in rel_dirs):
                    matched = True
                    break
        if not matched:
            for dep in m.get("package_deps", []):
                if dep.lower() in pkg_deps:
                    matched = True
                    break
        if not matched:
            for dep in m.get("python_deps", []):
                if dep.lower() in py_deps:
                    matched = True
                    break
        if not matched:
            for dep in m.get("cargo_deps", []):
                if dep.lower() in cargo_deps:
                    matched = True
                    break
        if not matched:
            for dep in m.get("go_deps", []):
                if any(dep.lower() in gd for gd in go_deps):
                    matched = True
                    break
        if not matched:
            for dep in m.get("composer_deps", []):
                if dep.lower() in composer_deps:
                    matched = True
                    break

        if matched:
            detected_detectors.append(det["id"])
            for d in det.get("domains", []):
                if d not in domains:
                    domains.append(d)
            for sd in det.get("subdomains", []):
                if sd not in subdomains:
                    subdomains.append(sd)
            triggers.update(t.lower() for t in det.get("triggers", []))
            for ps in det.get("priority_skills", []):
                if ps not in priority_skills:
                    priority_skills.append(ps)

    return {
        "detected_detectors": detected_detectors,
        "domains": domains,
        "subdomains": subdomains,
        "triggers": triggers,
        "priority_skills": priority_skills,
        "files_scanned": len(rel_files),
    }


def detect_intent_signals(intent: str, routing: dict) -> dict:
    if not intent:
        return {"domains": {}, "subdomains": set(), "tokens": set()}
    text = intent.lower()
    tokens = set(re.findall(r"[a-z0-9_+.-]{2,}", text))
    domain_scores = defaultdict(float)
    matched_subdomains = set()

    for dom, cfg in routing.get("intent_detectors", {}).items():
        for kw in cfg.get("keywords", []):
            if re.search(r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])", text):
                domain_scores[dom] += 2.0
        for sd, kws in cfg.get("subdomains", {}).items():
            for kw in kws:
                if re.search(r"(?<![a-z0-9])" + re.escape(kw.lower()) + r"(?![a-z0-9])", text):
                    domain_scores[dom] += 3.0
                    matched_subdomains.add(sd)

    return {
        "domains": dict(domain_scores),
        "subdomains": matched_subdomains,
        "tokens": tokens,
    }


def resolve(
    system_dir: str,
    project_dir: str | None = None,
    intent: str = "",
    max_skills: int = 12,
    forced_domains: list[str] | None = None,
    include_always: bool = True,
    horizon: str = "2",
    public_app: bool = False,
    sensitive_data: bool = False,
    onboarding_mode: bool = False,
    task_first: bool = False,
) -> dict:
    routing_path = os.path.join(system_dir, "index", "domain-routing.json")
    routing = load_json(routing_path)
    registry_root = resolve_registry_root(system_dir, project_dir)

    proj = detect_project_signals(project_dir, routing) if project_dir else {
        "detected_detectors": [], "domains": [], "subdomains": [], "triggers": set(), "priority_skills": [], "files_scanned": 0
    }
    intent_sig = detect_intent_signals(intent, routing)

    # Determine active domains (up to 4 in onboarding mode, 3 in task mode)
    max_doms = 5 if onboarding_mode else 3
    active_domains = []
    if forced_domains:
        active_domains = [d for d in forced_domains if d in routing["domains"]]
    else:
        dom_rank = defaultdict(float)
        proj_dom_weight = 2.5 if (task_first and intent_sig["domains"]) else 6.0
        for d in proj["domains"]:
            dom_rank[d] += proj_dom_weight
        for d, sc in intent_sig["domains"].items():
            weight = sc * (0.6 if d == "general-shared" and proj["domains"] else (1.5 if task_first else 1.0))
            dom_rank[d] += weight
        if public_app or sensitive_data or horizon == "3":
            dom_rank["qa-testing"] += 4.5
            dom_rank["backend"] += 2.5
        if onboarding_mode:
            dom_rank["product-architecture"] += 4.0

        ranked = sorted(dom_rank.items(), key=lambda x: -x[1])
        if ranked:
            top_d_score = ranked[0][1]
            for d, sc in ranked:
                if sc >= 2.0 and (sc >= top_d_score * 0.22 or d in proj["domains"]):
                    active_domains.append(d)
                if len(active_domains) >= max_doms:
                    break
        if not active_domains:
            active_domains = ["product-architecture", "qa-testing"]

    # Load ONLY micro-indexes of active domains (+ product-architecture/qa-testing/general-shared for baseline/security if needed)
    domains_to_read = list(active_domains)
    if include_always or onboarding_mode:
        for helper_dom in ("product-architecture", "qa-testing", "general-shared"):
            if helper_dom not in domains_to_read:
                domains_to_read.append(helper_dom)

    skills_pool = {}
    loaded_index_bytes = os.path.getsize(routing_path)
    for d in domains_to_read:
        mpath = os.path.join(system_dir, routing["domains"][d]["micro_index"])
        if os.path.isfile(mpath):
            loaded_index_bytes += os.path.getsize(mpath)
            for sk in load_json(mpath).get("skills", []):
                skills_pool[sk["id"]] = sk

    intent_lower = intent.lower()
    active_subdomains = set(proj["subdomains"]) | set(intent_sig["subdomains"])
    if public_app or sensitive_data or horizon == "3":
        active_subdomains.add("appsec-pentest-audit")
        active_subdomains.add("auth-security-payments")

    mandatory_ids = set()
    if onboarding_mode:
        mandatory_ids.update(CORE_BASELINE_IDS)
        mandatory_ids.update({"dispatching-parallel-agents", "subagent-driven-development"})
        if public_app or sensitive_data:
            mandatory_ids.update({
                "security-and-hardening",
                "security-threat-model",
                "security-best-practices",
                "differential-review",
            })
        if sensitive_data or horizon == "3":
            mandatory_ids.add("security-awareness")
        if horizon == "3":
            mandatory_ids.update({
                "observability-and-instrumentation",
                "performance-optimization",
                "agentic-actions-auditor",
            })
            # Ensure devops micro-index is loaded if horizon == 3
            if "devops" not in domains_to_read:
                mpath = os.path.join(system_dir, routing["domains"]["devops"]["micro_index"])
                if os.path.isfile(mpath):
                    loaded_index_bytes += os.path.getsize(mpath)
                    for sk in load_json(mpath).get("skills", []):
                        skills_pool[sk["id"]] = sk

    scored = []
    for sid, sk in skills_pool.items():
        scope = sk.get("scope", "project-matched")
        dom = sk["domain"]
        sub = sk["subdomain"]
        triggers = [t.lower() for t in sk.get("stack_triggers", [])]
        tags = [t.lower() for t in sk.get("tags", [])]

        is_mandatory = sid in mandatory_ids
        if not is_mandatory and dom not in active_domains and scope != "always":
            continue

        explicit_hits = []
        if intent_lower:
            seen_toks = set()
            for tok in [sid] + triggers + tags:
                if tok in seen_toks:
                    continue
                seen_toks.add(tok)
                if len(tok) >= 2 and re.search(r"(?<![a-z0-9])" + re.escape(tok) + r"(?![a-z0-9])", intent_lower):
                    explicit_hits.append(tok)

        project_hits = [t for t in triggers if t in proj["triggers"]]

        if not is_mandatory and scope == "on-demand" and not explicit_hits and sub not in intent_sig["subdomains"]:
            continue

        score = 0.0
        reasons = []

        if is_mandatory:
            score += 20.0
            reasons.append("policy:mandatory")
        if sid in proj["priority_skills"]:
            score += 4.0 if (task_first and intent_lower and not explicit_hits) else 14.0
            reasons.append("auto_detect:priority")
        if project_hits:
            score += (2.0 if (task_first and intent_lower and not explicit_hits) else 4.5) * min(3, len(project_hits))
            reasons.append(f"repo_stack:{','.join(project_hits[:3])}")
        if explicit_hits:
            score += (8.5 if task_first else 6.0) * min(3, len(explicit_hits))
            reasons.append(f"intent:{','.join(explicit_hits[:3])}")
        if sub in active_subdomains:
            score += 5.0
            reasons.append(f"subdomain:{sub}")
        elif dom in active_domains and scope == "project-matched":
            score += 1.0

        if scope == "always" and include_always:
            score += 3.5
            reasons.append("core:always")

        if sk.get("curated"):
            score += 1.5

        score += max(0, 3 - sk.get("priority", 2)) * 1.2

        # Penalize unmentioned vendor skills
        id_parts = set(sid.lower().split("-"))
        vendor_hits = id_parts & VENDOR_TOKENS
        if vendor_hits and not is_mandatory:
            has_vendor_signal = any(
                vt in proj["triggers"]
                or (intent_lower and re.search(r"(?<![a-z0-9])" + re.escape(vt) + r"(?![a-z0-9])", intent_lower))
                for vt in vendor_hits
            )
            if not has_vendor_signal:
                score -= 9.0
                reasons.append(f"penalty:vendor({','.join(sorted(vendor_hits))})")

        if horizon == "1" and not is_mandatory and sid in {
            "security-awareness", "agentic-actions-auditor", "brand-guidelines",
            "canvas-design", "composition-patterns", "xlsx",
        }:
            continue

        if score >= 4.0:
            scored.append((score, sk, reasons))

    scored.sort(key=lambda x: (-x[0], x[1].get("priority", 2), x[1]["id"]))

    selected = []
    always_cap = 8 if onboarding_mode else 2
    always_used = 0
    seen_ids = set()
    selected_bytes = 0

    for sc, sk, reasons in scored:
        sid = sk["id"]
        if sid in seen_ids:
            continue
        if sk.get("scope") == "always" and sid not in mandatory_ids:
            if always_used >= always_cap:
                continue
            always_used += 1

        seen_ids.add(sid)
        rel_path = sk["path"]
        abs_path = os.path.join(registry_root, rel_path)
        fsize = sk.get("size_bytes") or (os.path.getsize(abs_path) if os.path.isfile(abs_path) else 0)
        selected_bytes += fsize

        selected.append({
            "id": sid,
            "agent": sk.get("agent", "build-dev-lead"),
            "domain": sk["domain"],
            "subdomain": sk["subdomain"],
            "scope": sk["scope"],
            "source": sk.get("source", "DEXTY-DOMAINS"),
            "repo": sk.get("repo", "Hop-Syder/Dexty-agent-skills-2026"),
            "path": sk.get("upstream_path") or os.path.dirname(rel_path),
            "entrypoint": f"{sk.get('upstream_path') or os.path.dirname(rel_path)}/SKILL.md",
            "vendored_path": rel_path,
            "commit": sk.get("commit"),
            "sha256": sk["sha256"],
            "curated": bool(sk.get("curated", False)),
            "score": round(sc, 2),
            "reasons": reasons,
            "summary": sk.get("summary", ""),
            "resolved_file": abs_path,
            "size_bytes": fsize,
        })
        if len(selected) >= max_skills:
            break

    full_corpus_bytes = 13800000
    total_loaded = loaded_index_bytes + selected_bytes
    reduction_pct = round(max(0.0, (1.0 - (total_loaded / full_corpus_bytes)) * 100.0), 2)

    return {
        "orchestrator": "Dexty 4.0.0",
        "resolved_at": datetime.now(timezone.utc).isoformat(),
        "registry_root": registry_root,
        "active_domains": active_domains,
        "active_subdomains": sorted(active_subdomains),
        "detected_detectors": proj["detected_detectors"],
        "detected_triggers": sorted(proj["triggers"]),
        "files_scanned": proj["files_scanned"],
        "selected_count": len(selected),
        "skills": selected,
        "active_skills_line": (
            f"Skills actifs : {', '.join(s['id'] for s in selected)}"
            if selected else "Skills actifs : aucun (raisonnement natif)"
        ),
        "metrics": {
            "index_bytes_read": loaded_index_bytes,
            "selected_skill_bytes": selected_bytes,
            "total_context_bytes": total_loaded,
            "full_corpus_bytes": full_corpus_bytes,
            "context_reduction_pct": reduction_pct,
        },
    }


def to_lock_entries(resolved_skills: list[dict], fallback_commit: str | None = None) -> list[dict]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    entries = []
    for s in resolved_skills:
        commit_val = s["commit"] or fallback_commit
        entries.append({
            "id": s["id"],
            "agent": s["agent"],
            "domain": s["domain"],
            "subdomain": s["subdomain"],
            "source": s["source"],
            "repo": s["repo"],
            "path": s["path"],
            "entrypoint": s["entrypoint"],
            "commit": commit_val,
            "sha256": s["sha256"],
            "vendored_path": s["vendored_path"],
            "local_path": f".agents/skills/{s['id']}",
            "curated": s["curated"],
            "routing_score": s["score"],
            "routing_reasons": s["reasons"],
            "selected_at": today,
            "installed_at": None,
            "scan_status": "PENDING",
            "scan_score": None,
        })
    return entries


def main():
    parser = argparse.ArgumentParser(description="Moteur de routage intelligent des Skills Dexty (Index hiérarchique + Auto-Discovery)")
    parser.add_argument("--system-dir", default=None, help="Chemin vers skills-system (auto-résolu sinon)")
    parser.add_argument("--project-dir", default=None, help="Dossier du projet développeur à scanner automatiquement")
    parser.add_argument("--intent", default="", help="Intention, description ou stack déclaré")
    parser.add_argument("--max", type=int, default=8, help="Nombre maximal de skills retournés")
    parser.add_argument("--domains", default="", help="Forcer des domaines séparés par virgule")
    parser.add_argument("--no-always", action="store_true", help="Désactiver l'inclusion des skills transverses always")
    parser.add_argument("--horizon", default="2", choices=["1", "2", "3"])
    parser.add_argument("--public", action="store_true")
    parser.add_argument("--sensitive", action="store_true")
    parser.add_argument("--onboarding", action="store_true", help="Mode onboarding projet (inclut socle Dexty + garde-fous sécurité)")
    parser.add_argument("--write-lock", default=None, help="Écrire directement .agents/skills.lock à ce chemin")
    parser.add_argument("--project-name", default="Mon Projet")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    sys_dir = resolve_system_dir(args.system_dir, args.project_dir)
    forced = [d.strip() for d in args.domains.split(",") if d.strip()] if args.domains else None

    res = resolve(
        system_dir=sys_dir,
        project_dir=args.project_dir,
        intent=args.intent,
        max_skills=args.max,
        forced_domains=forced,
        include_always=not args.no_always,
        horizon=args.horizon,
        public_app=args.public,
        sensitive_data=args.sensitive,
        onboarding_mode=args.onboarding,
    )

    if args.write_lock:
        import tempfile
        lock_path = os.path.abspath(args.write_lock)
        os.makedirs(os.path.dirname(lock_path), exist_ok=True)
        lock_payload = {
            "version": "4.0.0",
            "orchestrator": "Dexty 4.0.0",
            "organization": "Nexus Partners",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "project": args.project_name,
            "auto_discovery": {
                "detectors": res["detected_detectors"],
                "active_domains": res["active_domains"],
                "active_subdomains": res["active_subdomains"],
                "files_scanned": res["files_scanned"],
            },
            "policy": {
                "strict_locking": True,
                "auto_update": False,
                "min_security_score": 85,
                "require_sha256": True,
                "target_directory": ".agents/skills",
            },
            "skills": to_lock_entries(res["skills"], fallback_commit="19ebb2117424e992d4c298ba39d61815a1ae7994"),
        }
        fd, tmp_p = tempfile.mkstemp(dir=os.path.dirname(lock_path), suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as tf:
            json.dump(lock_payload, tf, ensure_ascii=False, indent=2)
        os.replace(tmp_p, lock_path)

    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"◈ Domaines actifs     : {', '.join(res['active_domains'])}")
        print(f"◈ Auto-détection repo : {', '.join(res['detected_detectors']) or 'aucun manifeste détecté'} ({res['files_scanned']} fichiers inspectés)")
        print(f"◈ {res['active_skills_line']}")
        print(
            f"◈ Empreinte contexte  : {res['metrics']['selected_skill_bytes']:,} octets de skills montés "
            f"(réduction -{res['metrics']['context_reduction_pct']}% vs corpus complet)"
        )
        for s in res["skills"]:
            print(
                f"  • [{s['domain']}/{s['subdomain']}] {s['id']} "
                f"(score={s['score']}, sha256={s['sha256'][:12]}…, {', '.join(s['reasons'])})"
            )


if __name__ == "__main__":
    main()
