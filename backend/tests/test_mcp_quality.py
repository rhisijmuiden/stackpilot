"""Quality rules for the MCP tool list, so it stays usable for AI clients as tools are added.

When one of these fails after adding a tool: give it an area in mmn/services/tool_meta.py, keep its description
short (put long how-to text in mmn/services/mcp_guides.py), and keep lists paged or limited.
"""

from __future__ import annotations

import inspect
import json

from jsonschema import Draft202012Validator

from mmn import mcp_server
from mmn.services import gateway, tool_meta
from mmn.services.mcp_guides import GUIDES, INSTRUCTIONS
from mmn.services.tool_schemas import OUTPUT_ITEMS, OUTPUT_SCHEMAS

MAX_DESCRIPTION = 1400  # characters
BUDGET_EVERYTHING = 50_000  # tokens of the whole tool list (every scope, no profile)
BUDGET_DAILY = 38_000


async def _tools():
    return {t.name: t for t in await mcp_server._builtin_list_tools()}


async def test_every_tool_has_an_area_title_and_description():
    tools = await _tools()
    builtin = {n for n, s in gateway.REGISTRY.items() if s.source is None}
    assert set(tools) == builtin
    missing = sorted(n for n in tools if n not in tool_meta.TOOL_AREA)
    assert not missing, f"give these tools an area in tool_meta._AREA_TOOLS: {missing}"
    unknown = sorted(set(tool_meta.TOOL_AREA) - set(tools))
    assert not unknown, f"tool_meta names tools that do not exist: {unknown}"
    for name, t in tools.items():
        assert t.title, name
        assert t.description and len(t.description) <= MAX_DESCRIPTION, (name, len(t.description or ""))
        assert t.annotations is not None and t.annotations.read_only_hint is not None, name


async def test_risk_and_hints_agree():
    tools = await _tools()
    for name, t in tools.items():
        spec = gateway.REGISTRY[name]
        if spec.risk == "destructive":
            assert t.annotations.destructive_hint is True, name
        if t.annotations.read_only_hint:
            assert spec.risk == "read", name
        assert bool(t.annotations.open_world_hint) == (name in tool_meta.OPEN_WORLD), name


async def test_lists_are_paged_or_limited():
    for name, spec in gateway.REGISTRY.items():
        if spec.source is not None or spec.call is None:
            continue
        fn = inspect.unwrap(spec.call)
        if mcp_server._returns_list(fn):
            t = (await _tools())[name]
            props = t.input_schema["properties"]
            assert "limit" in props, f"{name} returns a list without paging or a limit"


async def test_output_schemas_are_valid():
    tools = await _tools()
    with_schema = [n for n, t in tools.items() if t.output_schema]
    assert len(set(OUTPUT_SCHEMAS) | set(OUTPUT_ITEMS)) >= 30
    for n in set(OUTPUT_SCHEMAS) | set(OUTPUT_ITEMS):
        assert n in tools, n
        assert tools[n].output_schema, n
    for n in with_schema:
        Draft202012Validator.check_schema(tools[n].output_schema)
        # Open schemas: a result with extra fields or a pending approval must stay valid.
        assert not tools[n].output_schema.get("required") or n not in OUTPUT_SCHEMAS, n
        Draft202012Validator(tools[n].output_schema).validate(
            {"status": "pending_approval", "approval_id": "x", "message": "waits"})


async def test_paged_results_match_their_schema():
    for name in OUTPUT_ITEMS:
        t = mcp_server.mcp._tool_manager.get_tool(name)
        assert "cursor" in t.fn_metadata.arg_model.model_fields, f"{name} is not a paged list tool"
        res = t.fn_metadata.convert_result(tool_meta.page([{"id": "a"}, {"id": "b"}], 1, None))
        Draft202012Validator(t.fn_metadata.output_schema).validate(res.structured_content)
        assert res.structured_content["next_cursor"]


async def test_token_budget():
    tools = await _tools()
    compact = [tool_meta.compact_tool(t) for t in tools.values()]
    total = tool_meta.estimate_tokens(compact)
    assert total <= BUDGET_EVERYTHING, f"the tool list grew to ~{total} tokens; shorten descriptions or schemas"
    daily = next(p for p in tool_meta.PRESETS if p.key == "daily")
    prof = tool_meta.clean_profile({"areas": list(daily.areas)})
    picked = [t for t in compact if tool_meta.allows(prof, area=tool_meta.area_of(t.name),
                                                       risk=gateway.REGISTRY[t.name].risk)]
    assert tool_meta.estimate_tokens(picked) <= BUDGET_DAILY
    assert len(INSTRUCTIONS) < 4000


def test_guides_name_existing_tools():
    import re

    names = set(gateway.REGISTRY)
    for area, text in GUIDES.items():
        for word in re.findall(r"`([a-z][a-z0-9_]+)`", text):
            if "_" in word and not word.endswith("_") and word not in ("append_note", "dry_run", "needs_reply",
                                                                       "problems_only", "only_new", "run_on",
                                                                       "command_windows", "pve_maintenance"):
                assert word in names or not word.startswith(("list_", "get_", "run_", "save_", "set_", "create_")), \
                    (area, word)


def test_compact_schema_keeps_meaning():
    schema = {"title": "fArguments", "type": "object", "properties": {
        "title": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "title": "Title"},
        "n": {"default": 5, "title": "N", "type": "integer"},
        "tags": {"anyOf": [{"type": "array", "items": {"type": "string"}}, {"type": "null"}], "default": None}},
        "required": ["n"]}
    out = tool_meta.compact_schema(schema)
    assert out == {"type": "object", "required": ["n"], "properties": {
        "title": {"type": "string"}, "n": {"default": 5, "type": "integer"},
        "tags": {"type": "array", "items": {"type": "string"}}}}
    assert json.dumps(schema)  # the input is left alone
    assert schema["properties"]["title"]["title"] == "Title"
