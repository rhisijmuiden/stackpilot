"""How big the MCP tool list is per area and per tool profile, for the profile picker in the UI."""

from __future__ import annotations

import json
from typing import Any

from mmn.services import tool_meta

_cache: dict[str, Any] | None = None


async def _tool_sizes() -> dict[str, tuple[str, str, int]]:
    """name -> (area, risk, tokens) of every built-in tool, in the compact form sent to AI clients."""
    from mmn.mcp_server import _builtin_list_tools
    from mmn.services import gateway

    out: dict[str, tuple[str, str, int]] = {}
    for t in await _builtin_list_tools():
        spec = gateway.REGISTRY.get(t.name)
        if spec is None:
            continue
        data = tool_meta.compact_tool(t).model_dump(mode="json", by_alias=True, exclude_none=True)
        out[t.name] = (tool_meta.area_of(t.name) or "core", spec.risk, len(json.dumps(data, separators=(",", ":"))) // 4)
    return out


async def profiles_overview() -> dict[str, Any]:
    global _cache
    if _cache is not None:
        return _cache
    sizes = await _tool_sizes()

    def measure(profile: dict[str, Any] | None) -> dict[str, int]:
        picked = [v for v in sizes.values() if tool_meta.allows(profile, area=v[0], risk=v[1])]
        return {"tools": len(picked), "tokens": sum(v[2] for v in picked)}

    areas = []
    for a in tool_meta.AREAS:
        if a == "hub":
            areas.append({"key": a, "tools": None, "tokens": None, "always": False})
            continue
        own = [v for v in sizes.values() if v[0] == a]
        areas.append({"key": a, "tools": len(own), "read_tools": sum(1 for v in own if v[1] == "read"),
                      "tokens": sum(v[2] for v in own), "always": a == "core"})
    presets = []
    for p in tool_meta.PRESETS:
        prof = tool_meta.clean_profile({"areas": list(p.areas) if p.areas is not None else None})
        ro = tool_meta.clean_profile({"areas": list(p.areas) if p.areas is not None else None, "read_only": True})
        presets.append({"key": p.key, "areas": list(p.areas) if p.areas is not None else None,
                        **measure(prof), "read_only": measure(ro)})
    _cache = {"areas": areas, "presets": presets, "total": measure(None)}
    return _cache
