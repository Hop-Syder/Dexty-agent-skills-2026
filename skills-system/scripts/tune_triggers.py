#!/usr/bin/env python3
"""
/**
 * @author @hopsyder
 * @organization Nexus Partners
 * @description Outil d'ajustement des stack_triggers, priority et scope dans master-index.json + micro-index + manual-overrides.json
 * @created 2026-12-01
 * @site nexus-partners.xyz
 */
"""

import argparse
import json
import os
import tempfile


def atomic_write_json(path: str, data: dict) -> None:
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp_p = tempfile.mkstemp(dir=d, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as tf:
        json.dump(data, tf, indent=2, ensure_ascii=False)
    os.replace(tmp_p, path)


def main():
    parser = argparse.ArgumentParser(description="Ajuster les triggers/priorité d'un skill dans skills-system")
    parser.add_argument("--skill", required=True, help="ID exact du skill")
    parser.add_argument("--add-triggers", default="", help="Triggers à ajouter séparés par virgule")
    parser.add_argument("--remove-triggers", default="", help="Triggers à retirer séparés par virgule")
    parser.add_argument("--priority", type=int, choices=[1, 2, 3], default=None)
    parser.add_argument("--scope", choices=["always", "project-matched", "on-demand"], default=None)
    args = parser.parse_args()

    system_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    master_path = os.path.join(system_dir, "index", "master-index.json")
    routing_path = os.path.join(system_dir, "index", "domain-routing.json")
    overrides_path = os.path.join(system_dir, "scripts", "manual-overrides.json")

    with open(master_path, "r", encoding="utf-8") as f:
        master = json.load(f)
    with open(routing_path, "r", encoding="utf-8") as f:
        routing = json.load(f)
    overrides = {}
    if os.path.isfile(overrides_path):
        with open(overrides_path, "r", encoding="utf-8") as f:
            overrides = json.load(f)

    target = next((s for s in master["skills"] if s["id"] == args.skill), None)
    if not target:
        raise SystemExit(f"Skill introuvable dans master-index.json: {args.skill}")

    add_list = [t.strip().lower() for t in args.add_triggers.split(",") if t.strip()]
    rem_set = {t.strip().lower() for t in args.remove_triggers.split(",") if t.strip()}

    triggers = [t for t in target.get("stack_triggers", []) if t.lower() not in rem_set]
    for t in add_list:
        if t not in triggers:
            triggers.append(t)
    target["stack_triggers"] = triggers

    if args.priority is not None:
        target["priority"] = args.priority
    if args.scope is not None:
        target["scope"] = args.scope

    dom = target["domain"]
    micro_path = os.path.join(system_dir, routing["domains"][dom]["micro_index"])
    with open(micro_path, "r", encoding="utf-8") as f:
        micro = json.load(f)
    for ms in micro["skills"]:
        if ms["id"] == args.skill:
            ms["stack_triggers"] = target["stack_triggers"]
            ms["priority"] = target["priority"]
            ms["scope"] = target["scope"]
            break

    ov_entry = overrides.get(args.skill, {
        "domain": target["domain"],
        "subdomain": target["subdomain"],
        "secondary_domains": target.get("secondary_domains", []),
    })
    ov_entry["priority"] = target["priority"]
    ov_entry["scope"] = target["scope"]
    ov_entry["stack_triggers"] = target["stack_triggers"]
    overrides[args.skill] = ov_entry

    atomic_write_json(master_path, master)
    atomic_write_json(micro_path, micro)
    atomic_write_json(overrides_path, overrides)
    print(f"✓ [{args.skill}] mis à jour -> triggers={target['stack_triggers']}, priority={target['priority']}, scope={target['scope']}")


if __name__ == "__main__":
    main()
