# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

An MCP (stdio) server that exposes the [bambu-gateway](https://github.com/leolobato/bambu-gateway) print-session HTTP API to an LLM agent, enabling agent-driven Bambu Lab 3D printer control. This server holds no printer logic of its own — it is a thin MCP-to-HTTP bridge over a separate `bambu-gateway` instance (typically `http://10.0.1.9:4844`).

## Commands

Uses a `.venv` and an editable install. Prefix Python invocations with `.venv/bin/`.

```bash
pip install -e .                      # install (also creates the `bambu-gateway-mcp` entrypoint)
.venv/bin/pytest                      # run all tests
.venv/bin/pytest tests/test_tools.py  # single file
.venv/bin/pytest tests/test_tools.py::test_name -x   # single test
bambu-gateway-mcp                     # run the server (listens on stdio for an MCP client)
```

Live smoke against a real gateway (read-only, **never** prints):

```bash
GATEWAY_BASE_URL=http://10.0.1.9:4844 .venv/bin/python scripts/smoke.py [model.stl]
```

Config is via env / `.env` (see `config.py` → `Settings`): `GATEWAY_BASE_URL` (required), `REQUEST_TIMEOUT`. The gateway enforces no inbound auth, so there is no token/credential setting.

## Architecture

Three modules under `src/bambu_gateway_mcp/`:

- **`gateway.py`** — `GatewayClient`, a thin async `httpx` wrapper over the gateway REST API. Each call opens its own `AsyncClient`. Non-2xx responses raise `GatewayError(status, detail)` (detail pulled from the JSON `detail` field when present; status `0` means unreachable or unreadable model file). Constructor accepts a `transport=` for injecting `httpx.MockTransport` in tests.
- **`server.py`** — `FastMCP("bambu-gateway")` instance plus the tool registrations. The `GatewayClient` is a module-level singleton accessed via `get_gateway()` (lazily built from settings) and overridable via `set_gateway()`.
- **`config.py`** — `pydantic-settings` `Settings`, loaded from `.env`.

### The tool-body / wrapper split (important)

Each tool exists twice in `server.py`:
- a private `async def _tool_name(...)` containing the actual logic, and
- a `@mcp.tool()`-decorated public wrapper that calls it.

**Tests call the `_`-prefixed bodies directly** — the MCP decorator layer is not exercised in unit tests. When adding or changing a tool, keep the logic in the `_` body and keep the wrapper a thin pass-through, otherwise tests will diverge from the registered tool's behavior.

### `start_print` and elicitation (safety-critical)

By default `start_print` must never print without explicit user approval. The design separates approval from transport so it can be tested:
- `_start_print(session_id, confirm, *, session=None)` takes a `confirm: Callable[[], Awaitable[bool]]`. It refuses if the session is not `sliced`, calls `confirm()`, and only POSTs the print on `True`.
- The `@mcp.tool()` wrapper builds `confirm` from `ctx.elicit(...)` (FastMCP `Context`, injected as a parameter). **Any elicitation exception → return `False` (fail safe)** — clients that don't support elicitation never trigger a print.
- The `require_print_confirmation` setting (env `REQUIRE_PRINT_CONFIRMATION`, default `True`) gates this. When `False`, the wrapper skips elicitation entirely and passes a `confirm` that returns `True` — for clients that can't elicit. This is a deliberate opt-out, so the not-sliced guard in `_start_print` is the only remaining safety check.

When touching this path, preserve: the not-sliced guard, the fail-safe `except`, the `require_print_confirmation` opt-out routing through `_start_print` (so the not-sliced guard still runs), and the single session fetch passed into `_start_print(session=...)` to avoid a double round-trip.

## Tests

`tests/conftest.py` provides `make_client(handler)` which builds a `GatewayClient` backed by `httpx.MockTransport` — assert on the outgoing request and return canned responses; no network or real gateway needed. `pytest` is configured (`pyproject.toml`) with `asyncio_mode = "auto"` (no `@pytest.mark.asyncio` needed) and `pythonpath = ["src"]`.
