#!/usr/bin/env python3
"""
/**
 * @author @hopsyder
 * @organization Nexus Partners
 * @description Constructeur déterministe des index hiérarchiques (master-index.json + 7 micro-index par domaine) avec empreintes SHA-256
 * @created 2026-12-01
 * @site nexus-partners.xyz
 */
"""

import argparse
import hashlib
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone

CURATED_DOMAIN_MAP = {
    "idea-refine": ("product-architecture", "product-strategy-analytics", "project-matched", 1),
    "spec-driven-development": ("product-architecture", "planning-specs-git-workflow", "always", 1),
    "constraint-driven-development": ("product-architecture", "planning-specs-git-workflow", "project-matched", 1),
    "planning-and-task-breakdown": ("product-architecture", "planning-specs-git-workflow", "always", 1),
    "documentation-and-adrs": ("product-architecture", "system-architecture-ddd", "always", 1),
    "doc-coauthoring": ("general-shared", "documentation-knowledge", "on-demand", 2),
    "frontend-ui-engineering": ("frontend", "ui-ux-accessibility", "project-matched", 1),
    "api-and-interface-design": ("backend", "api-rest-graphql-trpc", "project-matched", 1),
    "brand-guidelines": ("frontend", "css-tailwind-design-systems", "project-matched", 2),
    "frontend-design": ("frontend", "ui-ux-accessibility", "project-matched", 1),
    "canvas-design": ("frontend", "animation-3d-canvas", "on-demand", 2),
    "security-and-hardening": ("backend", "auth-security-payments", "project-matched", 1),
    "security-threat-model": ("qa-testing", "appsec-pentest-audit", "project-matched", 1),
    "security-best-practices": ("qa-testing", "appsec-pentest-audit", "project-matched", 1),
    "differential-review": ("qa-testing", "appsec-pentest-audit", "project-matched", 1),
    "security-awareness": ("qa-testing", "appsec-pentest-audit", "project-matched", 2),
    "incremental-implementation": ("product-architecture", "planning-specs-git-workflow", "always", 1),
    "test-driven-development": ("qa-testing", "unit-tdd-testing", "project-matched", 1),
    "requesting-code-review": ("product-architecture", "code-quality-review-refactor", "project-matched", 1),
    "code-simplification": ("product-architecture", "code-quality-review-refactor", "project-matched", 1),
    "debugging-and-error-recovery": ("qa-testing", "performance-load-debugging", "project-matched", 1),
    "code-review-and-quality": ("product-architecture", "code-quality-review-refactor", "project-matched", 1),
    "ci-cd-and-automation": ("devops", "cicd-gitops-automation", "project-matched", 1),
    "shipping-and-launch": ("devops", "cicd-gitops-automation", "project-matched", 1),
    "observability-and-instrumentation": ("devops", "observability-monitoring", "project-matched", 1),
    "performance-optimization": ("qa-testing", "performance-load-debugging", "project-matched", 1),
    "vercel-deploy": ("devops", "cicd-gitops-automation", "project-matched", 1),
    "skill-creator": ("general-shared", "agent-skills-meta", "on-demand", 2),
    "xlsx": ("general-shared", "office-creative-media", "on-demand", 2),
    "postgres-best-practices": ("backend", "databases-orm-sql-nosql", "project-matched", 1),
    "brainstorming": ("product-architecture", "product-strategy-analytics", "project-matched", 2),
    "react-best-practices": ("frontend", "react-nextjs", "project-matched", 1),
    "composition-patterns": ("frontend", "react-nextjs", "project-matched", 1),
    "context-engineering": ("general-shared", "agent-skills-meta", "always", 1),
    "doubt-driven-development": ("product-architecture", "code-quality-review-refactor", "always", 1),
    "dispatching-parallel-agents": ("general-shared", "agent-skills-meta", "project-matched", 1),
    "subagent-driven-development": ("general-shared", "agent-skills-meta", "project-matched", 1),
    "agentic-actions-auditor": ("devops", "cicd-gitops-automation", "project-matched", 1),
    "grilling": ("product-architecture", "planning-specs-git-workflow", "project-matched", 1),
    "domain-modeling": ("product-architecture", "system-architecture-ddd", "project-matched", 1),
    "wayfinder": ("product-architecture", "planning-specs-git-workflow", "project-matched", 1),
    "codebase-design": ("product-architecture", "system-architecture-ddd", "project-matched", 1),
    "diagnosing-bugs": ("qa-testing", "performance-load-debugging", "project-matched", 1),
    "improve-codebase-architecture": ("product-architecture", "system-architecture-ddd", "project-matched", 1),
    "seo-referencing": ("general-shared", "marketing-seo-growth", "on-demand", 1),
    "no-ai-design-slop": ("frontend", "ui-ux-accessibility", "project-matched", 1),
    "build-awwwards-quality-sites": ("frontend", "animation-3d-canvas", "on-demand", 1),
    "workflow-ship-change": ("devops", "cicd-gitops-automation", "project-matched", 1),
}

STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "when", "use", "using",
    "skill", "skills", "guide", "patterns", "best", "practices", "pro", "expert",
    "builder", "helper", "tool", "tools", "workflow", "system", "code", "dev",
}


def atomic_write_json(path: str, payload: dict) -> None:
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp_p = tempfile.mkstemp(dir=d, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as tf:
        json.dump(payload, tf, indent=2, ensure_ascii=False)
    os.replace(tmp_p, path)


def sha256_and_size(path: str) -> tuple[str, int]:
    with open(path, "rb") as f:
        data = f.read()
    return hashlib.sha256(data).hexdigest(), len(data)


def extract_frontmatter_and_summary(md_path: str, fallback_id: str) -> tuple[str, str, list[str]]:
    with open(md_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read(8192)

    name = fallback_id
    desc = ""
    tags = []

    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    body = text
    if fm_match:
        fm = fm_match.group(1)
        body = text[fm_match.end():]
        m_name = re.search(r"^name:\s*['\"]?([^'\"\n]+)['\"]?", fm, re.MULTILINE)
        if m_name:
            name = m_name.group(1).strip()
        m_desc = re.search(r"^description:\s*['\"]?([^'\"\n]+)['\"]?", fm, re.MULTILINE)
        if m_desc:
            desc = m_desc.group(1).strip()
        m_tags = re.search(r"^tags:\s*\[([^\]]+)\]", fm, re.MULTILINE)
        if m_tags:
            tags = [t.strip().strip("'\"") for t in m_tags.group(1).split(",") if t.strip()]

    if not desc or len(desc) < 15:
        for line in body.splitlines():
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("<!--") or s.startswith(">") or s.startswith("-") or s.startswith("|"):
                continue
            desc = re.sub(r"\s+", " ", s)[:220]
            if len(desc) >= 15:
                break

    if not desc:
        desc = f"Operational guidance and implementation rules for {fallback_id.replace('-', ' ')}."

    return name, desc, tags


def infer_triggers(sid: str, subdomain: str, extra_tags: list[str]) -> list[str]:
    tokens = []
    for part in re.split(r"[-_/]", f"{sid}-{subdomain}"):
        p = part.lower().strip()
        if len(p) >= 2 and p not in STOPWORDS and p not in tokens:
            tokens.append(p)
    for t in extra_tags:
        tl = t.lower().strip()
        if tl and tl not in tokens:
            tokens.append(tl)
    return tokens[:10]


def build_indexes(repo_root: str, seed_index_path: str | None = None) -> dict:
    system_dir = os.path.join(repo_root, "skills-system")
    domains_dir = os.path.join(system_dir, "domains")
    index_dir = os.path.join(system_dir, "index")
    routing_path = os.path.join(index_dir, "domain-routing.json")
    overrides_path = os.path.join(system_dir, "scripts", "manual-overrides.json")
    catalog_path = os.path.join(repo_root, "skills.catalog.json")

    with open(routing_path, "r", encoding="utf-8") as f:
        routing = json.load(f)

    overrides = {}
    if os.path.isfile(overrides_path):
        with open(overrides_path, "r", encoding="utf-8") as f:
            overrides = json.load(f)

    seed_by_relpath = {}
    seed_by_id = {}
    if seed_index_path and os.path.isfile(seed_index_path):
        with open(seed_index_path, "r", encoding="utf-8") as f:
            seed_data = json.load(f)
        for s in seed_data.get("skills", []):
            seed_by_relpath[s["path"]] = s
            seed_by_id[s["id"]] = s

    curated_by_id = {}
    if os.path.isfile(catalog_path):
        with open(catalog_path, "r", encoding="utf-8") as f:
            cat_data = json.load(f)
        for cs in cat_data.get("skills", []):
            curated_by_id[cs["id"]] = cs

    records_by_id = {}

    # 1. Scan all SKILL.md inside skills-system/domains/
    all_domain_skill_files = []
    for dp, dn, fn in os.walk(domains_dir):
        dn.sort()
        if "SKILL.md" in fn:
            rel_md = os.path.relpath(os.path.join(dp, "SKILL.md"), repo_root).replace(os.sep, "/")
            all_domain_skill_files.append(rel_md)

    for rel_md in sorted(all_domain_skill_files):
        parts = rel_md.split("/")
        # parts: ['skills-system', 'domains', '<domain>', '<subdomain>', ..., 'SKILL.md']
        if len(parts) < 6:
            continue
        dom = parts[2]
        sub = parts[3]
        skill_rel_parts = parts[4:-1]

        # Skip nested sub-pack templates inside a parent skill directory that ALREADY has its own SKILL.md
        parent_has_skill = False
        for idx in range(1, len(skill_rel_parts)):
            ancestor_md = "/".join(parts[:4 + idx] + ["SKILL.md"])
            if os.path.isfile(os.path.join(repo_root, ancestor_md)):
                parent_has_skill = True
                break
        if parent_has_skill:
            continue

        seed = seed_by_relpath.get(rel_md)
        sid = seed["id"] if seed else "-".join(skill_rel_parts).lower()

        abs_md = os.path.join(repo_root, rel_md)
        digest, fsize = sha256_and_size(abs_md)

        if seed:
            name = seed.get("name", sid)
            summary = seed.get("summary", "")
            stack_triggers = list(seed.get("stack_triggers", []))
            tags = list(seed.get("tags", []))
            secondary_domains = list(seed.get("secondary_domains", []))
            scope = seed.get("scope", routing["domains"][dom]["default_scope"])
            priority = int(seed.get("priority", 2))
        else:
            name, summary, tags = extract_frontmatter_and_summary(abs_md, sid)
            stack_triggers = infer_triggers(sid, sub, tags)
            secondary_domains = []
            scope = routing["domains"][dom]["default_scope"]
            priority = 2

        default_agent = routing["domains"].get(dom, {}).get("default_agent", "build-dev-lead")

        rec = {
            "id": sid,
            "name": name,
            "domain": dom,
            "subdomain": sub,
            "secondary_domains": secondary_domains,
            "agent": default_agent,
            "source": "DEXTY-DOMAINS",
            "repo": "Hop-Syder/Dexty-agent-skills-2026",
            "commit": "19ebb2117424e992d4c298ba39d61815a1ae7994",
            "stack_triggers": stack_triggers,
            "tags": tags,
            "scope": scope,
            "priority": priority,
            "summary": summary,
            "path": rel_md,
            "sha256": digest,
            "size_bytes": fsize,
            "curated": False,
        }
        records_by_id[sid] = rec

    # 2. Overlay / merge the 48 curated Dexty skills from skills.catalog.json (canonical SHA-256 + commit)
    for cid, cs in curated_by_id.items():
        vendored_rel = cs.get("vendored_path", f"skills/{cid}/SKILL.md")
        abs_v = os.path.join(repo_root, vendored_rel)
        if not os.path.isfile(abs_v):
            continue
        digest, fsize = sha256_and_size(abs_v)

        mapped = CURATED_DOMAIN_MAP.get(cid)
        if mapped:
            dom, sub, c_scope, c_prio = mapped
        elif cid in records_by_id:
            dom = records_by_id[cid]["domain"]
            sub = records_by_id[cid]["subdomain"]
            c_scope = records_by_id[cid]["scope"]
            c_prio = 1
        else:
            dom, sub, c_scope, c_prio = ("product-architecture", "planning-specs-git-workflow", "project-matched", 1)

        existing = records_by_id.get(cid, {})
        merged_triggers = []
        for t in list(cs.get("triggers", [])) + list(existing.get("stack_triggers", [])):
            tl = str(t).strip().lower()
            if tl and tl not in merged_triggers:
                merged_triggers.append(tl)

        merged_tags = []
        for tg in list(cs.get("tags", [])) + list(existing.get("tags", [])):
            tgl = str(tg).strip().lower()
            if tgl and tgl not in merged_tags:
                merged_tags.append(tgl)

        agent_norm = cs.get("agent", routing["domains"][dom]["default_agent"])
        if agent_norm == "workflow-ux":
            agent_norm = "workflow-ux-owner"

        records_by_id[cid] = {
            "id": cid,
            "name": cid,
            "domain": dom,
            "subdomain": sub,
            "secondary_domains": existing.get("secondary_domains", []),
            "agent": agent_norm,
            "source": cs.get("source", "DEXTY"),
            "repo": cs.get("repo", "Hop-Syder/Dexty-agent-skills-2026"),
            "upstream_path": cs.get("path", f"skills/{cid}"),
            "commit": cs.get("commit"),
            "stack_triggers": merged_triggers,
            "tags": merged_tags,
            "scope": c_scope,
            "priority": c_prio,
            "summary": cs.get("description") or existing.get("summary", ""),
            "path": vendored_rel,
            "domain_fallback_path": existing.get("path") if existing and existing.get("path") != vendored_rel else None,
            "sha256": digest,
            "size_bytes": fsize,
            "curated": True,
        }

    # 3. Apply manual overrides if any
    for oid, ov in overrides.items():
        if oid in records_by_id:
            r = records_by_id[oid]
            if "domain" in ov and ov["domain"] in routing["domains"]:
                r["domain"] = ov["domain"]
            if "subdomain" in ov:
                r["subdomain"] = ov["subdomain"]
            if "secondary_domains" in ov:
                r["secondary_domains"] = ov["secondary_domains"]
            if "priority" in ov:
                r["priority"] = int(ov["priority"])
            if "scope" in ov:
                r["scope"] = ov["scope"]
            if "stack_triggers" in ov:
                for t in ov["stack_triggers"]:
                    tl = t.lower().strip()
                    if tl and tl not in r["stack_triggers"]:
                        r["stack_triggers"].append(tl)

    all_skills = sorted(records_by_id.values(), key=lambda x: (x["domain"], x["subdomain"], x["priority"], x["id"]))

    domain_counts = Counter()
    subdomain_counts = Counter()
    scope_counts = Counter()
    by_domain = defaultdict(list)
    total_corpus_bytes = 0

    for s in all_skills:
        domain_counts[s["domain"]] += 1
        subdomain_counts[f"{s['domain']}/{s['subdomain']}"] += 1
        scope_counts[s["scope"]] += 1
        by_domain[s["domain"]].append(s)
        total_corpus_bytes += s["size_bytes"]

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Write 7 micro-indexes
    for dom, dom_cfg in routing["domains"].items():
        micro_rel = dom_cfg["micro_index"]
        micro_abs = os.path.join(system_dir, micro_rel)
        d_skills = by_domain.get(dom, [])
        atomic_write_json(micro_abs, {
            "version": "2.0.0",
            "generated_at": today,
            "domain": dom,
            "label": dom_cfg["label"],
            "count": len(d_skills),
            "skills": d_skills,
        })

    # Write master-index.json
    master_abs = os.path.join(index_dir, "master-index.json")
    master_payload = {
        "version": "2.0.0",
        "generated_at": today,
        "author": "@hopsyder — Nexus Partners",
        "total_active_skills": len(all_skills),
        "curated_skills_count": sum(1 for s in all_skills if s.get("curated")),
        "domain_only_skills_count": sum(1 for s in all_skills if not s.get("curated")),
        "total_corpus_bytes": total_corpus_bytes,
        "domain_counts": dict(sorted(domain_counts.items())),
        "subdomain_counts": dict(sorted(subdomain_counts.items())),
        "scope_counts": dict(sorted(scope_counts.items())),
        "skills": all_skills,
    }
    atomic_write_json(master_abs, master_payload)
    return master_payload


def main():
    parser = argparse.ArgumentParser(description="Construit master-index.json et les 7 micro-index par domaine avec SHA-256")
    parser.add_argument("--repo-root", default=os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
    parser.add_argument("--seed-index", default=None, help="Chemin optionnel vers un master-index.json existant pour préserver les résumés riches")
    args = parser.parse_args()

    res = build_indexes(os.path.abspath(args.repo_root), args.seed_index)
    print(
        f"✓ Index générés : {res['total_active_skills']} skills uniques "
        f"({res['curated_skills_count']} curés + {res['domain_only_skills_count']} domaines) · "
        f"corpus SHA-256 vérifié = {res['total_corpus_bytes']:,} octets."
    )


if __name__ == "__main__":
    main()
