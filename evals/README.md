# Evaluations for the Stackpilot MCP server

`stackpilot_mcp_eval.xml` holds 10 realistic questions that an AI can only answer by combining several
Stackpilot tools (customers, nodes, guests, customer context). They are read-only: answering them changes
nothing. They measure whether an AI client picks the right tools with the current tool list, descriptions,
guides and tool profiles. Run them after changes to tools, descriptions or profiles.

The offline rules (every tool has an area and a title, descriptions stay short, lists are paged, output schemas
are valid, the tool list stays within its token budget) run in CI: `backend/tests/test_mcp_quality.py`.

## Running

Use the evaluation harness of Anthropic's `mcp-builder` skill (`scripts/evaluation.py`) with an API token that has
the `read` scope (create one under AI gateway → API tokens; a "Read only" tool profile is fine):

```bash
pip install anthropic "mcp>=1.8,<2"
export ANTHROPIC_API_KEY=...
python evaluation.py evals/stackpilot_mcp_eval.xml -t http \
  -u https://stackpilot.example.com/mcp \
  -H "Authorization: Bearer mmn_..." \
  -o eval-report.md
```

The report shows per question whether the answer was right, how many tool calls it took and which tools were
used. Compare it with an earlier run (for example with tool profile "Everything" and "Daily management").

The answers are production facts of December 2026. When the environment really changes (a renamed cluster, a
new contact), update the answer in the XML.
