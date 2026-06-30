"""Tests for the registered start_print MCP tool wrapper.

Drives the tool via tool.run(arguments, context=stub_ctx) using the Tool
object retrieved from mcp._tool_manager.get_tool('start_print').  This
exercises the full registered wrapper path (including context injection) rather
than the bare _start_print body.
"""

import asyncio
import pytest

import bambu_gateway_mcp.server as server
from bambu_gateway_mcp.server import mcp


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class FakeGateway:
    def __init__(self):
        self.printed = []

    async def get_print_session(self, session_id):
        return {
            "job_id": session_id,
            "status": "ready",
            "sliced": True,
            "printer_id": "S1",
            "handoff_url": "u",
        }

    async def start_print(self, session_id):
        self.printed.append(session_id)
        return {"job_id": session_id, "status": "uploading"}


class _ElicitData:
    def __init__(self, confirm: bool):
        self.confirm = confirm


class _ElicitResult:
    def __init__(self, action: str, confirm: bool = True):
        self.action = action
        self.data = _ElicitData(confirm)


class StubContext:
    """Minimal fake Context that supports elicit()."""

    def __init__(self, action: str, confirm: bool = True):
        self._action = action
        self._confirm = confirm

    async def elicit(self, *, message: str, schema):
        return _ElicitResult(self._action, self._confirm)


class NoElicitContext:
    """Fake Context for a client that does not support elicitation."""

    async def elicit(self, *, message: str, schema):
        raise RuntimeError("elicitation not supported")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def fake():
    fg = FakeGateway()
    server.set_gateway(fg)
    return fg


# ---------------------------------------------------------------------------
# Schema / injection tests
# ---------------------------------------------------------------------------

def test_start_print_ctx_not_in_input_schema():
    """After the Context annotation fix, 'ctx' must not appear in the
    tool's client-visible input schema."""
    tool = mcp._tool_manager.get_tool("start_print")
    props = tool.parameters.get("properties", {})
    assert "ctx" not in props, (
        f"'ctx' leaked into start_print input schema: {props}"
    )
    required = tool.parameters.get("required", [])
    assert "ctx" not in required, (
        f"'ctx' is required in start_print schema: {required}"
    )


def test_start_print_context_kwarg_is_ctx():
    """FastMCP should detect 'ctx' as the context kwarg when annotated Context."""
    tool = mcp._tool_manager.get_tool("start_print")
    assert tool.context_kwarg == "ctx", (
        f"Expected context_kwarg='ctx', got {tool.context_kwarg!r}"
    )


def test_start_print_session_id_still_required():
    """session_id must remain a required input param."""
    tool = mcp._tool_manager.get_tool("start_print")
    required = tool.parameters.get("required", [])
    assert "session_id" in required


# ---------------------------------------------------------------------------
# Behavioral tests via tool.run()
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_print_tool_accept_prints(fake):
    """tool.run with accept+confirm=True should call gateway.start_print."""
    tool = mcp._tool_manager.get_tool("start_print")
    stub = StubContext(action="accept", confirm=True)
    result = await tool.run({"session_id": "J1"}, context=stub)
    assert result["started"] is True
    assert "J1" in fake.printed


@pytest.mark.asyncio
async def test_start_print_tool_decline_does_not_print(fake):
    """tool.run with action='decline' should not call gateway.start_print."""
    tool = mcp._tool_manager.get_tool("start_print")
    stub = StubContext(action="decline")
    result = await tool.run({"session_id": "J1"}, context=stub)
    assert result["started"] is False
    assert fake.printed == []


@pytest.mark.asyncio
async def test_start_print_tool_confirm_false_does_not_print(fake):
    """tool.run with accept but confirm=False should not print."""
    tool = mcp._tool_manager.get_tool("start_print")
    stub = StubContext(action="accept", confirm=False)
    result = await tool.run({"session_id": "J1"}, context=stub)
    assert result["started"] is False
    assert fake.printed == []


@pytest.mark.asyncio
async def test_start_print_failsafe_when_elicitation_unsupported(fake):
    """Default (confirmation required): an unsupported elicit must not print."""
    tool = mcp._tool_manager.get_tool("start_print")
    result = await tool.run({"session_id": "J1"}, context=NoElicitContext())
    assert result["started"] is False
    assert fake.printed == []


@pytest.mark.asyncio
async def test_start_print_skips_confirmation_when_disabled(fake, monkeypatch):
    """With REQUIRE_PRINT_CONFIRMATION=false, prints without elicitation."""
    monkeypatch.setenv("REQUIRE_PRINT_CONFIRMATION", "false")
    tool = mcp._tool_manager.get_tool("start_print")
    result = await tool.run({"session_id": "J1"}, context=NoElicitContext())
    assert result["started"] is True
    assert "J1" in fake.printed


@pytest.mark.asyncio
async def test_start_print_still_refuses_unsliced_when_disabled(fake, monkeypatch):
    """Disabling confirmation must NOT bypass the not-sliced guard."""
    monkeypatch.setenv("REQUIRE_PRINT_CONFIRMATION", "false")

    class UnslicedGateway(FakeGateway):
        async def get_print_session(self, session_id):
            d = await super().get_print_session(session_id)
            d["sliced"] = False
            return d

    server.set_gateway(UnslicedGateway())
    tool = mcp._tool_manager.get_tool("start_print")
    result = await tool.run({"session_id": "J1"}, context=NoElicitContext())
    assert result["started"] is False
