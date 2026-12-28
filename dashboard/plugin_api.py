"""plugin-audit - Read only dashboard API for the Plugin Audit Space.

Mounted at /api/plugins/plugin-audit/. Reads the local catalog at
/opt/hermes/plugin-catalog/*.yaml — no writes, no outbound calls.
Standalone testable with FastAPI + standard library only.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import APIRouter

router = APIRouter()

# The plugin catalog is Hermes system data, not Spaces data. On this host it
# lives under HERMES_HOME/hermes-agent/plugin-catalog (default
# ~/.hermes/hermes-agent/plugin-catalog), not /opt/hermes/plugin-catalog.
# Override with PLUGIN_AUDIT_CATALOG_DIR.
_CATALOG_DEFAULTS = [
    Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes")) / "hermes-agent" / "plugin-catalog",
    Path("/opt/hermes/plugin-catalog"),
]
CATALOG_DIR = Path(os.environ.get("PLUGIN_AUDIT_CATALOG_DIR")
                   or next((p for p in _CATALOG_DEFAULTS if p.is_dir()), _CATALOG_DEFAULTS[-1]))
# removed.yaml is a blocklist file (plugin names to refuse install), not a plugin.
EXCLUDED_FILES = {"removed.yaml"}


def _yaml_files():
    """Yield (path, data_dict) for every YAML file in the catalog."""
    import yaml
    if not CATALOG_DIR.is_dir():
        return
    for fpath in sorted(CATALOG_DIR.glob("*.yaml")):
        if fpath.name in EXCLUDED_FILES:
            continue
        try:
            with open(fpath, encoding="utf-8") as fh:
                data = yaml.safe_load(fh)
            if isinstance(data, dict):
                yield fpath, data
        except Exception:
            continue


def _compute_summary() -> dict[str, Any]:
    """Run one pass over the catalog; return counts + first 200 plugins."""
    categories: dict[str, int] = {}
    tiers: dict[str, int] = {}
    platforms: dict[str, int] = {}
    plugins_with_tools = 0
    plugins_with_hooks = 0
    total_tools = 0
    total_hooks = 0
    plugins: list[dict[str, Any]] = []

    seen_names: set[str] = set()

    for _fpath, data in _yaml_files():
        name = data.get("name") or data.get("title") or ""

        # De-duplicate same-name entries across multiple YAML files
        if name in seen_names:
            continue
        if not isinstance(name, str):
            name = str(name)
        seen_names.add(name)

        cat = data.get("category", "uncategorized")
        if isinstance(cat, str):
            categories[cat] = categories.get(cat, 0) + 1
        else:
            categories["uncategorized"] = categories.get("uncategorized", 0) + 1

        tier = data.get("tier", "unknown")
        if isinstance(tier, str):
            tiers[tier] = tiers.get(tier, 0) + 1
        else:
            tiers["unknown"] = tiers.get("unknown", 0) + 1

        plats = data.get("platforms", [])
        if isinstance(plats, list):
            for p in plats:
                if isinstance(p, str):
                    platforms[p] = platforms.get(p, 0) + 1
        elif not isinstance(plats, list):
            platforms["any"] = platforms.get("any", 0) + 1

        caps = data.get("capabilities", {})
        if isinstance(caps, dict):
            pt = caps.get("provides_tools", [])
            ph = caps.get("provides_hooks", [])
            n_t = len(pt) if isinstance(pt, list) else 0
            n_h = len(ph) if isinstance(ph, list) else 0
            if n_t > 0:
                plugins_with_tools += 1
                total_tools += n_t
            if n_h > 0:
                plugins_with_hooks += 1
                total_hooks += n_h

        if len(plugins) < 200:
            plugins.append({
                "name": name,
                "version": data.get("version", ""),
                "category": cat,
                "tier": tier,
                "description": (data.get("description", "") or "")[:200],
            })

    total_plugins = sum(categories.values())
    return {
        "ok": True,
        "readonly": True,
        "catalog_path": str(CATALOG_DIR),
        "total_plugins": total_plugins,
        "categories": dict(sorted(categories.items(), key=lambda x: -x[1])),
        "tiers": dict(sorted(tiers.items(), key=lambda x: -x[1])),
        "platforms": dict(sorted(platforms.items(), key=lambda x: -x[1])),
        "plugins_with_tools": plugins_with_tools,
        "plugins_with_hooks": plugins_with_hooks,
        "total_tools_count": total_tools,
        "total_hooks_count": total_hooks,
        "plugins": plugins,
    }


@router.get("/health")
def health() -> dict[str, Any]:
    """Basic health check: is the catalog readable?"""
    present = CATALOG_DIR.is_dir()
    count = 0
    if present:
        # Exclude removed.yaml (blocklist, not a plugin)
        count = len([f for f in CATALOG_DIR.glob("*.yaml") if f.name not in EXCLUDED_FILES])
    return {
        "ok": True,
        "readonly": True,
        "catalog_present": present,
        "catalog_path": str(CATALOG_DIR),
        "yaml_count": count,
        "excluded_files": sorted(EXCLUDED_FILES),
    }


@router.get("/summary")
def summary() -> dict[str, Any]:
    """Full catalog summary: counts by category, tier, platform; first 200 plugins."""
    return _compute_summary()


@router.get("/search")
def search(q: str = "", category: str = "", tier: str = "", limit: int = 100) -> dict[str, Any]:
    """Search the catalog. Returns up to `limit` matching plugins (max 200)."""
    if limit > 200:
        limit = 200

    q_lower = q.strip().lower() if q else None
    results: list[dict[str, Any]] = []

    for _fpath, data in _yaml_files():
        name = (data.get("name") or data.get("title") or "").lower()
        desc = (data.get("description") or "").lower()
        cat = (data.get("category", "") or "").lower()
        tier_val = (data.get("tier", "") or "").lower()

        if q_lower and q_lower not in name and q_lower not in desc:
            continue
        if category and cat != category.lower():
            continue
        if tier and tier_val != tier.lower():
            continue

        results.append({
            "name": data.get("name") or data.get("title") or "",
            "version": data.get("version", ""),
            "category": data.get("category", "uncategorized"),
            "tier": data.get("tier", "unknown"),
            "description": (data.get("description", "") or "")[:200],
        })

        if len(results) >= limit:
            break

    return {
        "ok": True,
        "readonly": True,
        "query": q,
        "category_filter": category,
        "tier_filter": tier,
        "result_count": len(results),
        "plugins": results,
    }
