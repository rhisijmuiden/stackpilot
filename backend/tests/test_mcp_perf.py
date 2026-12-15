"""How much database work one MCP tool call costs (security phase 0+1 added a gate before every call).

Counts the SQL statements and transactions of one read call (``list_customers``) end to end: authentication,
the security gate (honeytokens, connection lock, strict mode, rate limits), the policy (kill switch, policies,
floor), the tool itself and the audit entry."""

from __future__ import annotations

import pytest
from sqlalchemy import event
from test_customers import _call
from test_mcp import _init

from mmn.db import get_engine


class Counter:
    def __init__(self) -> None:
        self.statements = 0
        self.transactions = 0
        self.sql: list[str] = []

    def stmt(self, conn, cursor, statement, *a) -> None:
        self.statements += 1
        self.sql.append(" ".join(statement.split())[:120])

    def begin(self, conn) -> None:
        self.transactions += 1


async def _measure(client, token, tool: str, args: dict, *, cold: bool) -> Counter:
    from mmn.services import floor

    if cold:
        floor.reset_strict_cache()  # strict mode is cached for 10 s; cold = the first call after that
    eng = get_engine().sync_engine
    c = Counter()
    event.listen(eng, "before_cursor_execute", c.stmt)
    event.listen(eng, "begin", c.begin)
    try:
        _, err = await _call(client, token, tool, args)
        assert err is None, err
    finally:
        event.remove(eng, "before_cursor_execute", c.stmt)
        event.remove(eng, "begin", c.begin)
    return c


@pytest.fixture
def real_gate(monkeypatch):
    # The security gate as in production: floor, rate limits.
    monkeypatch.delenv("MMN_TEST_DISABLE_FLOOR", raising=False)
    monkeypatch.delenv("MMN_TEST_DISABLE_LIMITS", raising=False)


async def test_read_call_db_work(admin_client, client, real_gate, capsys):
    r = await admin_client.post("/api/tokens", json={"name": "perf-ai", "scopes": ["read"]})
    assert r.status_code == 201, r.text
    token = r.json()["token"]
    await _init(client, token)
    await _call(client, token, "list_customers", {})  # warm up (caches, prepared statements)
    cold = await _measure(client, token, "list_customers", {}, cold=True)
    warm = await _measure(client, token, "list_customers", {}, cold=False)
    with capsys.disabled():
        for label, c in (("cold", cold), ("warm", warm)):
            print(f"\nlist_customers ({label}): {c.statements} SQL statements, {c.transactions} transactions")
            for s in c.sql:
                print("   ", s)
    # The tool itself needs 4 queries and the audit entry 1; authentication 2 (security settings, token), gate +
    # policy 3 (security settings, global and token policy; +2 when the strict mode cache is cold). Before the
    # bundling in v0.34.0 this was 15 statements (17 cold) in 6 transactions.
    assert warm.statements <= 10 and warm.transactions <= 4
    assert cold.statements <= 12
