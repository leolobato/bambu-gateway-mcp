# bambu-gateway-mcp Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A standalone Python MCP server that lets an LLM agent discover printers/AMS, configure a print from a model file (returning a handoff URL), and — with explicit in-chat elicitation approval — start the print, all by calling the bambu-gateway HTTP API.

**Architecture:** A thin MCP server (official `mcp` Python SDK's `FastMCP`) over a small `httpx`-based `GatewayClient`. Tools map 1:1 to gateway endpoints; the server holds NO slicing/profile/model logic. `start_print` is the only tool with side effects and is gated by MCP elicitation (an explicit approval prompt in the agent conversation) — it never calls the gateway's print action without an affirmative response.

**Tech Stack:** Python 3.11+ (host has 3.14), `mcp` (official SDK, FastMCP + elicitation), `httpx`, `pydantic`. Tests with `pytest` + `pytest-asyncio`. A `.venv/` in the repo root holds deps.

## Global Constraints

- **Thin wrapper:** every tool is a gateway HTTP call; no domain logic (no slicing, profile resolution, or model parsing) in this repo.
- **No silent prints:** `start_print` MUST obtain an affirmative elicitation response before calling `POST /api/print-sessions/{id}/print`; on decline/cancel/unsupported it returns without printing.
- **No combined configure+print tool.** Configuration (`create_print_session`) and printing (`start_print`) are always separate tools.
- **Config via env:** `GATEWAY_BASE_URL` (required; e.g. `http://10.0.1.9:4844`). `GATEWAY_TOKEN` is accepted but optional — the deployed gateway does not authenticate the `/print` route (per sub-project A's trust model); if set, send it as a bearer header for forward-compat, else omit.
- **Gateway contract (sub-project A, deployed):**
  - `GET /api/printers` → list of printer status objects: `{id, name, machine_model, default_plate_type, online, ...}`.
  - `GET /api/ams` → AMS tray/filament info.
  - `GET /api/slicer/filaments`, `GET /api/slicer/processes` → profile lists.
  - `POST /api/print-sessions` (multipart) → `{job_id, sliced, handoff_url}`. Fields: `file` (.3mf/.stl), `printer_id` (required), `slice` (bool), optional `machine_profile`, `process_profile`, `plate_type`, `plate_id`, `copies`, and JSON strings `filament_profiles`, `process_overrides`, `filament_overrides`. Never prints.
  - `GET /api/print-sessions/{id}` → `{job_id, status, sliced, printer_id, handoff_url}`.
  - `POST /api/print-sessions/{id}/print` → starts the sliced job; 403 if agent-print disabled, 409 if not sliced / non-terminal status, 404 unknown.
- No network calls in unit tests — mock the gateway via `httpx.MockTransport`. Commit messages: subject < 60 chars; body bullets wrapped at 140; backtick identifiers; end with the repo's Co-Authored-By / Claude-Session trailers.

---

### Task 1: Repo scaffold + config + GatewayClient base

**Files:**
- Create: `pyproject.toml`, `README.md`, `.gitignore`, `.env.example`
- Create: `src/bambu_gateway_mcp/__init__.py`, `src/bambu_gateway_mcp/config.py`, `src/bambu_gateway_mcp/gateway.py`
- Create: `tests/__init__.py`, `tests/conftest.py`, `tests/test_config.py`, `tests/test_gateway_base.py`

**Interfaces:**
- Produces:
  - `config.Settings` (pydantic-settings): `gateway_base_url: str`, `gateway_token: str = ""`, `request_timeout: float = 30.0`. `load_settings() -> Settings` reads env.
  - `gateway.GatewayClient(base_url: str, *, token: str = "", transport=None)` with `async def _get(path, params=None) -> Any` and `async def _post(path, *, data=None, files=None, json=None) -> Any`, each raising `GatewayError(status, detail)` on non-2xx and returning parsed JSON. Auth header `Authorization: Bearer {token}` only when token is non-empty.
  - `gateway.GatewayError(Exception)` with `.status: int` and `.detail: str`.

- [ ] **Step 1: Create the package files**

`pyproject.toml`:
```toml
[project]
name = "bambu-gateway-mcp"
version = "0.1.0"
description = "MCP server for agent-driven Bambu prints via bambu-gateway"
requires-python = ">=3.11"
dependencies = [
    "mcp>=1.2.0",
    "httpx>=0.27",
    "pydantic>=2.6",
    "pydantic-settings>=2.2",
]

[project.scripts]
bambu-gateway-mcp = "bambu_gateway_mcp.server:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/bambu_gateway_mcp"]

[dependency-groups]
dev = ["pytest>=8", "pytest-asyncio>=0.23"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
pythonpath = ["src"]
testpaths = ["tests"]
```

`.gitignore`:
```
.venv/
__pycache__/
*.pyc
.env
.superpowers/
dist/
*.egg-info/
```

`.env.example`:
```
GATEWAY_BASE_URL=http://10.0.1.9:4844
# GATEWAY_TOKEN=   # optional; the gateway does not require it today
```

`src/bambu_gateway_mcp/__init__.py`:
```python
"""MCP server exposing bambu-gateway print-session tools to an agent."""
```

`src/bambu_gateway_mcp/config.py`:
```python
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gateway_base_url: str = ""
    gateway_token: str = ""
    request_timeout: float = 30.0


def load_settings() -> Settings:
    return Settings()
```

- [ ] **Step 2: Set up the venv and confirm deps install**

Run:
```bash
cd /Users/leolobato/Documents/Projetos/Personal/3d/bambu_workspace/bambu-gateway-mcp
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]" || .venv/bin/pip install -e . && .venv/bin/pip install pytest pytest-asyncio
```
Expected: installs `mcp`, `httpx`, `pydantic`, `pytest`. If `mcp>=1.2.0` is unavailable for the Python version, install the latest `mcp` and record the resolved version in the report.

- [ ] **Step 3: Write the failing tests**

`tests/conftest.py`:
```python
import httpx
import pytest

from bambu_gateway_mcp.gateway import GatewayClient


def make_client(handler) -> GatewayClient:
    return GatewayClient("http://gw.test", transport=httpx.MockTransport(handler))
```

`tests/test_config.py`:
```python
from bambu_gateway_mcp.config import Settings


def test_settings_reads_env(monkeypatch):
    monkeypatch.setenv("GATEWAY_BASE_URL", "http://10.0.1.9:4844")
    s = Settings()
    assert s.gateway_base_url == "http://10.0.1.9:4844"
    assert s.gateway_token == ""
```

`tests/test_gateway_base.py`:
```python
import httpx
import pytest

from bambu_gateway_mcp.gateway import GatewayClient, GatewayError
from tests.conftest import make_client


@pytest.mark.asyncio
async def test_get_returns_json_and_strips_base():
    def handler(request):
        assert request.url.path == "/api/health"
        return httpx.Response(200, json={"status": "ok"})
    assert await make_client(handler)._get("/api/health") == {"status": "ok"}


@pytest.mark.asyncio
async def test_non_2xx_raises_gateway_error():
    def handler(request):
        return httpx.Response(404, json={"detail": "nope"})
    with pytest.raises(GatewayError) as exc:
        await make_client(handler)._get("/api/x")
    assert exc.value.status == 404
    assert "nope" in exc.value.detail


@pytest.mark.asyncio
async def test_token_sets_bearer_header():
    seen = {}
    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={})
    c = GatewayClient("http://gw.test", token="secret",
                      transport=httpx.MockTransport(handler))
    await c._get("/api/health")
    assert seen["auth"] == "Bearer secret"
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `.venv/bin/pytest -q`
Expected: FAIL (`bambu_gateway_mcp.gateway` not found).

- [ ] **Step 5: Implement `gateway.py`**

`src/bambu_gateway_mcp/gateway.py`:
```python
from __future__ import annotations

from typing import Any

import httpx


class GatewayError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"gateway {status}: {detail}")
        self.status = status
        self.detail = detail


class GatewayClient:
    """Thin async HTTP client for the bambu-gateway API."""

    def __init__(
        self, base_url: str, *, token: str = "", timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    async def _request(self, method: str, path: str, **kw: Any) -> Any:
        url = f"{self._base_url}{path}"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport,
            ) as client:
                resp = await client.request(method, url, headers=self._headers(), **kw)
        except httpx.HTTPError as e:
            raise GatewayError(0, f"unreachable: {e}")
        if resp.status_code // 100 != 2:
            detail = resp.text[:500]
            try:
                body = resp.json()
                detail = str(body.get("detail", detail))
            except Exception:
                pass
            raise GatewayError(resp.status_code, detail)
        if resp.content:
            try:
                return resp.json()
            except ValueError:
                return resp.text
        return None

    async def _get(self, path: str, params: dict | None = None) -> Any:
        return await self._request("GET", path, params=params)

    async def _post(self, path: str, *, data=None, files=None, json=None) -> Any:
        return await self._request("POST", path, data=data, files=files, json=json)
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `.venv/bin/pytest -q`
Expected: PASS (config + 3 gateway-base tests).

- [ ] **Step 7: Write a minimal README**

`README.md`: one paragraph on what it is, the `GATEWAY_BASE_URL` env, `pip install -e .`, and "run: `bambu-gateway-mcp`" (entry point added in Task 6). Keep it short; Task 6 expands it.

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "feat: scaffold bambu-gateway-mcp + gateway HTTP client"
```

---

### Task 2: GatewayClient read methods

**Files:**
- Modify: `src/bambu_gateway_mcp/gateway.py`
- Test: `tests/test_gateway_reads.py`

**Interfaces:**
- Consumes: `GatewayClient._get` (Task 1).
- Produces on `GatewayClient`:
  - `async def list_printers() -> list[dict]` → `GET /api/printers`. **The gateway returns `{"printers": [...]}` (wrapped); unwrap and return the inner list.**
  - `async def get_ams(printer_id: str) -> Any` → `GET /api/ams` with `params={"printer_id": printer_id}`. Returns the raw `{"printer_id": ..., "trays": [...]}` dict (the agent reads `trays`); do NOT unwrap.
  - `async def list_filaments() -> list[dict]` → `GET /api/slicer/filaments`.
  - `async def list_processes() -> list[dict]` → `GET /api/slicer/processes`.

- [ ] **Step 1: Write the failing test**

`tests/test_gateway_reads.py`:
```python
import httpx
import pytest

from tests.conftest import make_client


@pytest.mark.asyncio
async def test_list_printers():
    def handler(request):
        assert request.url.path == "/api/printers"
        # The real gateway wraps the list: {"printers": [...]}
        return httpx.Response(200, json={"printers": [{"id": "S1", "name": "P", "machine_model": "GM020", "default_plate_type": "textured_pei_plate"}]})
    out = await make_client(handler).list_printers()
    assert isinstance(out, list)
    assert out[0]["default_plate_type"] == "textured_pei_plate"


@pytest.mark.asyncio
async def test_get_ams_passes_printer_id():
    seen = {}
    def handler(request):
        assert request.url.path == "/api/ams"
        seen["pid"] = request.url.params.get("printer_id")
        return httpx.Response(200, json={"printer_id": "S1", "trays": []})
    out = await make_client(handler).get_ams("S1")
    assert seen["pid"] == "S1"
    assert out["trays"] == []


@pytest.mark.asyncio
async def test_list_filaments_and_processes():
    def handler(request):
        return httpx.Response(200, json=[{"setting_id": "GFL99"}])
    c = make_client(handler)
    assert (await c.list_filaments())[0]["setting_id"] == "GFL99"
    assert (await c.list_processes())[0]["setting_id"] == "GFL99"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_gateway_reads.py -q`
Expected: FAIL (methods missing).

- [ ] **Step 3: Implement**

Add to `GatewayClient`:
```python
    async def list_printers(self) -> list[dict]:
        data = await self._get("/api/printers")
        # Gateway wraps the list as {"printers": [...]}.
        return data.get("printers", []) if isinstance(data, dict) else data

    async def get_ams(self, printer_id: str):
        return await self._get("/api/ams", params={"printer_id": printer_id})

    async def list_filaments(self) -> list[dict]:
        return await self._get("/api/slicer/filaments")

    async def list_processes(self) -> list[dict]:
        return await self._get("/api/slicer/processes")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests/test_gateway_reads.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: gateway client read methods"
```

---

### Task 3: GatewayClient print-session methods

**Files:**
- Modify: `src/bambu_gateway_mcp/gateway.py`
- Test: `tests/test_gateway_sessions.py`

**Interfaces:**
- Consumes: `GatewayClient._post`/`_get`.
- Produces on `GatewayClient`:
  - `async def create_print_session(*, model_path, printer_id, slice=False, machine_profile="", process_profile="", plate_type="", plate_id=None, copies=None, filament_profiles=None, process_overrides=None, filament_overrides=None) -> dict` → multipart `POST /api/print-sessions`. Reads the file at `model_path`, sends it as `file`; sends `printer_id` and `slice` ("true"/"false") always; sends optional scalar fields only when truthy; JSON-encodes the three dict fields only when non-empty. Returns `{job_id, sliced, handoff_url}`.
  - `async def get_print_session(session_id: str) -> dict` → `GET /api/print-sessions/{session_id}`.
  - `async def start_print(session_id: str) -> dict` → `POST /api/print-sessions/{session_id}/print`.

- [ ] **Step 1: Write the failing test**

`tests/test_gateway_sessions.py`:
```python
import json
import httpx
import pytest

from tests.conftest import make_client


@pytest.mark.asyncio
async def test_create_print_session_multipart(tmp_path):
    model = tmp_path / "m.3mf"
    model.write_bytes(b"PK\x03\x04stl-or-3mf")
    captured = {}

    def handler(request):
        assert request.url.path == "/api/print-sessions"
        assert request.method == "POST"
        body = request.content
        # multipart: assert the key fields appear in the encoded body
        captured["body"] = body
        assert b'name="printer_id"' in body and b"S1" in body
        assert b'name="slice"' in body and b"true" in body
        assert b'name="filament_profiles"' in body
        assert b'name="file"' in body
        return httpx.Response(200, json={"job_id": "J1", "sliced": True,
                                         "handoff_url": "http://gw/print?reprint=J1"})

    out = await make_client(handler).create_print_session(
        model_path=str(model), printer_id="S1", slice=True,
        filament_profiles={"0": {"profile_setting_id": "GFL99", "tray_slot": 2}},
    )
    assert out["job_id"] == "J1" and out["sliced"] is True


@pytest.mark.asyncio
async def test_create_omits_empty_optional_fields(tmp_path):
    model = tmp_path / "m.stl"
    model.write_bytes(b"solid")
    def handler(request):
        body = request.content
        assert b'name="process_overrides"' not in body
        assert b'name="plate_type"' not in body
        return httpx.Response(200, json={"job_id": "J2", "sliced": False, "handoff_url": "u"})
    await make_client(handler).create_print_session(model_path=str(model), printer_id="S1")


@pytest.mark.asyncio
async def test_get_and_start(tmp_path):
    def handler(request):
        if request.method == "GET":
            assert request.url.path == "/api/print-sessions/J1"
            return httpx.Response(200, json={"job_id": "J1", "status": "ready",
                                             "sliced": True, "printer_id": "S1",
                                             "handoff_url": "u"})
        assert request.url.path == "/api/print-sessions/J1/print"
        return httpx.Response(200, json={"job_id": "J1", "status": "uploading"})
    c = make_client(handler)
    assert (await c.get_print_session("J1"))["status"] == "ready"
    assert (await c.start_print("J1"))["status"] == "uploading"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_gateway_sessions.py -q`
Expected: FAIL (methods missing).

- [ ] **Step 3: Implement**

Add to `GatewayClient` (and `import json`, `import os` at top of the file):
```python
    async def create_print_session(
        self, *, model_path: str, printer_id: str, slice: bool = False,
        machine_profile: str = "", process_profile: str = "",
        plate_type: str = "", plate_id: int | None = None,
        copies: int | None = None, filament_profiles: dict | None = None,
        process_overrides: dict | None = None,
        filament_overrides: dict | None = None,
    ) -> dict:
        data: dict[str, str] = {
            "printer_id": printer_id,
            "slice": "true" if slice else "false",
        }
        if machine_profile:
            data["machine_profile"] = machine_profile
        if process_profile:
            data["process_profile"] = process_profile
        if plate_type:
            data["plate_type"] = plate_type
        if plate_id is not None:
            data["plate_id"] = str(plate_id)
        if copies is not None:
            data["copies"] = str(copies)
        if filament_profiles:
            data["filament_profiles"] = json.dumps(filament_profiles)
        if process_overrides:
            data["process_overrides"] = json.dumps(process_overrides)
        if filament_overrides:
            data["filament_overrides"] = json.dumps(filament_overrides)
        with open(model_path, "rb") as fh:
            file_bytes = fh.read()
        filename = os.path.basename(model_path)
        files = {"file": (filename, file_bytes, "application/octet-stream")}
        return await self._post("/api/print-sessions", data=data, files=files)

    async def get_print_session(self, session_id: str) -> dict:
        return await self._get(f"/api/print-sessions/{session_id}")

    async def start_print(self, session_id: str) -> dict:
        return await self._post(f"/api/print-sessions/{session_id}/print")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests/test_gateway_sessions.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: gateway client print-session methods"
```

---

### Task 4: MCP server + non-print tools

**Files:**
- Create: `src/bambu_gateway_mcp/server.py`
- Test: `tests/test_tools.py`

**Interfaces:**
- Consumes: `GatewayClient` (Tasks 1-3), `load_settings` (Task 1).
- Produces:
  - A module-level `mcp = FastMCP("bambu-gateway")` and a module-level `gateway: GatewayClient` built from settings (lazily, so tests can inject a fake).
  - `get_gateway() -> GatewayClient` accessor (returns the module client, or a test-injected one).
  - Tools (each an async function decorated `@mcp.tool()`): `list_printers()`, `get_ams(printer_id: str)`, `list_filaments()`, `list_processes()`, `create_print_session(...)`, `get_print_session(session_id: str)`. Each calls the corresponding `GatewayClient` method and returns its result. `create_print_session` exposes the same params as the client method (model is `model_path: str`).
  - `def main() -> None` — entry point that runs the server over stdio.
- **Important:** also expose plain async helper functions the tests can call directly (the `@mcp.tool()` wrapper can make direct invocation awkward across SDK versions). Implement each tool body as a module-level `async def _tool_name(...)` and register a thin `@mcp.tool()` wrapper that calls it. Tests call the `_tool_name` helpers with a fake gateway injected via `set_gateway(fake)`.

- [ ] **Step 1: Write the failing test**

`tests/test_tools.py`:
```python
import pytest

import bambu_gateway_mcp.server as server


class FakeGateway:
    def __init__(self):
        self.calls = []
    async def list_printers(self):
        self.calls.append(("list_printers",))
        return [{"id": "S1", "name": "P", "machine_model": "GM020", "default_plate_type": "textured_pei_plate"}]
    async def get_ams(self, printer_id):
        self.calls.append(("get_ams", printer_id)); return {"units": []}
    async def list_filaments(self):
        return [{"setting_id": "GFL99"}]
    async def list_processes(self):
        return [{"setting_id": "GP109"}]
    async def create_print_session(self, **kw):
        self.calls.append(("create", kw))
        return {"job_id": "J1", "sliced": kw.get("slice", False), "handoff_url": "u"}
    async def get_print_session(self, session_id):
        return {"job_id": session_id, "status": "ready", "sliced": True, "printer_id": "S1", "handoff_url": "u"}


@pytest.fixture
def fake(monkeypatch):
    fg = FakeGateway()
    server.set_gateway(fg)
    return fg


@pytest.mark.asyncio
async def test_list_printers_tool(fake):
    out = await server._list_printers()
    assert out[0]["default_plate_type"] == "textured_pei_plate"


@pytest.mark.asyncio
async def test_get_ams_tool(fake):
    await server._get_ams("S1")
    assert ("get_ams", "S1") in fake.calls


@pytest.mark.asyncio
async def test_create_session_tool_forwards_params(fake):
    out = await server._create_print_session(model_path="/tmp/m.3mf", printer_id="S1", slice=True)
    assert out["job_id"] == "J1"
    name, kw = fake.calls[-1]
    assert name == "create" and kw["printer_id"] == "S1" and kw["slice"] is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tools.py -q`
Expected: FAIL (`bambu_gateway_mcp.server` missing).

- [ ] **Step 3: Implement `server.py`**

```python
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from .config import load_settings
from .gateway import GatewayClient

mcp = FastMCP("bambu-gateway")

_gateway: GatewayClient | None = None


def set_gateway(client: GatewayClient) -> None:
    global _gateway
    _gateway = client


def get_gateway() -> GatewayClient:
    global _gateway
    if _gateway is None:
        s = load_settings()
        if not s.gateway_base_url:
            raise RuntimeError("GATEWAY_BASE_URL is not set")
        _gateway = GatewayClient(
            s.gateway_base_url, token=s.gateway_token, timeout=s.request_timeout,
        )
    return _gateway


# --- tool bodies (called directly by tests) ---

async def _list_printers() -> list[dict]:
    return await get_gateway().list_printers()

async def _get_ams(printer_id: str):
    return await get_gateway().get_ams(printer_id)

async def _list_filaments() -> list[dict]:
    return await get_gateway().list_filaments()

async def _list_processes() -> list[dict]:
    return await get_gateway().list_processes()

async def _create_print_session(
    *, model_path: str, printer_id: str, slice: bool = False,
    machine_profile: str = "", process_profile: str = "",
    plate_type: str = "", plate_id: int | None = None, copies: int | None = None,
    filament_profiles: dict | None = None, process_overrides: dict | None = None,
    filament_overrides: dict | None = None,
) -> dict:
    return await get_gateway().create_print_session(
        model_path=model_path, printer_id=printer_id, slice=slice,
        machine_profile=machine_profile, process_profile=process_profile,
        plate_type=plate_type, plate_id=plate_id, copies=copies,
        filament_profiles=filament_profiles, process_overrides=process_overrides,
        filament_overrides=filament_overrides,
    )

async def _get_print_session(session_id: str) -> dict:
    return await get_gateway().get_print_session(session_id)


# --- MCP tool registrations (thin wrappers) ---

@mcp.tool()
async def list_printers() -> list[dict]:
    """List the user's configured printers (id, name, machine, default plate, online)."""
    return await _list_printers()

@mcp.tool()
async def get_ams(printer_id: str):
    """Get the AMS tray/filament state for a printer so you can pick tray slots."""
    return await _get_ams(printer_id)

@mcp.tool()
async def list_filaments() -> list[dict]:
    """List available slicer filament profiles (for explicit overrides)."""
    return await _list_filaments()

@mcp.tool()
async def list_processes() -> list[dict]:
    """List available slicer process profiles (for explicit overrides)."""
    return await _list_processes()

@mcp.tool()
async def create_print_session(
    model_path: str, printer_id: str, slice: bool = False,
    machine_profile: str = "", process_profile: str = "",
    plate_type: str = "", plate_id: int | None = None, copies: int | None = None,
    filament_profiles: dict | None = None, process_overrides: dict | None = None,
    filament_overrides: dict | None = None,
) -> dict:
    """Configure a print from a local model file (.3mf/.stl) on a printer.

    Returns {job_id, sliced, handoff_url}. Share handoff_url with the user to
    review/tweak/print in the browser. Does NOT print. Pass slice=true to
    pre-slice (so the handoff lands ready-to-print). filament_profiles maps a
    filament slot index to {"profile_setting_id": ..., "tray_slot": ...}.
    """
    return await _create_print_session(
        model_path=model_path, printer_id=printer_id, slice=slice,
        machine_profile=machine_profile, process_profile=process_profile,
        plate_type=plate_type, plate_id=plate_id, copies=copies,
        filament_profiles=filament_profiles, process_overrides=process_overrides,
        filament_overrides=filament_overrides,
    )

@mcp.tool()
async def get_print_session(session_id: str) -> dict:
    """Get a print session's status (incl. whether it's sliced) and handoff_url."""
    return await _get_print_session(session_id)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests/test_tools.py -q`
Expected: PASS.

If `from mcp.server.fastmcp import FastMCP` fails for the installed `mcp` version, find the correct import (`mcp.server.fastmcp.FastMCP` is standard for `mcp>=1.2`); record the resolved import in the report. Do NOT switch to the third-party `fastmcp` package without noting it.

- [ ] **Step 5: Commit**

```bash
git add -A && git commit -m "feat: MCP server + discovery/configure tools"
```

---

### Task 5: `start_print` tool with elicitation gate

**Files:**
- Modify: `src/bambu_gateway_mcp/server.py`
- Test: `tests/test_start_print.py`

**Interfaces:**
- Consumes: `GatewayClient.start_print`, `GatewayClient.get_print_session` (for the elicitation summary).
- Produces:
  - `async def _start_print(session_id: str, confirm) -> dict` — the testable body. `confirm` is an async callable `() -> bool` that performs the human approval (in production it elicits; in tests it's a stub). It fetches the session summary, calls `confirm()`, and ONLY on `True` calls `gateway.start_print(session_id)`. Returns `{"started": bool, "result"|"reason": ...}`.
  - `@mcp.tool() async def start_print(session_id, ctx)` — wraps `_start_print`, passing a `confirm` that runs MCP elicitation via `ctx`. On elicitation unsupported / declined / cancelled → `confirm` returns `False` (fail safe → no print).

- [ ] **Step 1: Write the failing test**

`tests/test_start_print.py`:
```python
import pytest

import bambu_gateway_mcp.server as server


class FakeGateway:
    def __init__(self):
        self.printed = []
    async def get_print_session(self, session_id):
        return {"job_id": session_id, "status": "ready", "sliced": True,
                "printer_id": "S1", "handoff_url": "u"}
    async def start_print(self, session_id):
        self.printed.append(session_id)
        return {"job_id": session_id, "status": "uploading"}


@pytest.fixture
def fake():
    fg = FakeGateway()
    server.set_gateway(fg)
    return fg


@pytest.mark.asyncio
async def test_start_print_calls_gateway_on_approval(fake):
    async def yes():
        return True
    out = await server._start_print("J1", yes)
    assert out["started"] is True
    assert fake.printed == ["J1"]


@pytest.mark.asyncio
async def test_start_print_skips_on_decline(fake):
    async def no():
        return False
    out = await server._start_print("J1", no)
    assert out["started"] is False
    assert fake.printed == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_start_print.py -q`
Expected: FAIL (`_start_print` missing).

- [ ] **Step 3: Implement the body + elicitation wrapper**

Add to `server.py`:
```python
from typing import Awaitable, Callable

from pydantic import BaseModel


class _ConfirmPrint(BaseModel):
    confirm: bool


async def _start_print(
    session_id: str, confirm: Callable[[], Awaitable[bool]],
) -> dict:
    gw = get_gateway()
    session = await gw.get_print_session(session_id)
    if not session.get("sliced"):
        return {"started": False, "reason": "session is not sliced yet"}
    approved = await confirm()
    if not approved:
        return {"started": False, "reason": "not approved"}
    result = await gw.start_print(session_id)
    return {"started": True, "result": result}


@mcp.tool()
async def start_print(session_id: str, ctx) -> dict:
    """Start printing a configured, sliced session — ASKS YOU TO APPROVE FIRST.

    Prompts for explicit confirmation in this conversation (elicitation) and
    only starts the print on an affirmative response. Declines / unsupported
    clients → nothing is printed.
    """
    session = await get_gateway().get_print_session(session_id)

    async def confirm() -> bool:
        message = (
            f"Start printing session {session_id} "
            f"(printer {session.get('printer_id')}, status {session.get('status')})?"
        )
        try:
            result = await ctx.elicit(message=message, schema=_ConfirmPrint)
        except Exception:
            return False  # elicitation unsupported → fail safe
        action = getattr(result, "action", None)
        data = getattr(result, "data", None)
        return action == "accept" and bool(getattr(data, "confirm", False))

    return await _start_print(session_id, confirm)
```

**Note for the implementer:** the elicitation call signature (`ctx.elicit(message=..., schema=...)` vs `requestedSchema=...`, and the `result.action`/`result.data` shape) varies across `mcp` SDK versions. Verify against the installed version (check `mcp` package's `Context.elicit` signature) and adjust the wrapper ONLY — keep `_start_print` (the tested unit) unchanged. The `try/except → False` keeps it fail-safe if the client doesn't support elicitation.

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest tests/test_start_print.py -q`
Expected: PASS.

- [ ] **Step 5: Run full suite**

Run: `.venv/bin/pytest -q`
Expected: PASS (all tasks' tests).

- [ ] **Step 6: Commit**

```bash
git add -A && git commit -m "feat: elicitation-gated start_print tool"
```

---

### Task 6: Entry point, README, MCP client config

**Files:**
- Modify: `README.md`
- Create: `docs/usage.md`
- Test: `tests/test_entrypoint.py`

**Interfaces:**
- Consumes: `server.main`, `server.mcp`.
- Produces: a verified console entry point and documented client config.

- [ ] **Step 1: Write the failing test**

`tests/test_entrypoint.py`:
```python
import bambu_gateway_mcp.server as server


def test_main_and_tools_registered():
    assert callable(server.main)
    # The FastMCP instance exists and is named.
    assert server.mcp is not None
    assert getattr(server.mcp, "name", "bambu-gateway") == "bambu-gateway"
```

- [ ] **Step 2: Run test to verify it fails (or passes trivially)**

Run: `.venv/bin/pytest tests/test_entrypoint.py -q`
Expected: PASS if Task 4 already satisfies it; if `mcp.name` differs, adjust the assertion to the real attribute. (This task is mostly docs; the test guards the entry point exists.)

- [ ] **Step 3: Write the README + usage doc**

`README.md` — expand to cover:
- What it is (one paragraph): MCP server exposing bambu-gateway print tools.
- Install: `python3 -m venv .venv && .venv/bin/pip install -e .`
- Config: `GATEWAY_BASE_URL` (e.g. `http://10.0.1.9:4844`), optional `GATEWAY_TOKEN`.
- Run: `bambu-gateway-mcp` (stdio).
- The tools list and the typical flow (configure → share handoff_url → optional approve-and-print).
- Safety: `start_print` always asks for confirmation in-chat; nothing prints silently.

`docs/usage.md` — a Claude Code / MCP client config snippet:
```json
{
  "mcpServers": {
    "bambu-gateway": {
      "command": "/Users/leolobato/Documents/Projetos/Personal/3d/bambu_workspace/bambu-gateway-mcp/.venv/bin/bambu-gateway-mcp",
      "env": { "GATEWAY_BASE_URL": "http://10.0.1.9:4844" }
    }
  }
}
```

- [ ] **Step 4: Commit**

```bash
git add -A && git commit -m "docs: README + MCP client config for bambu-gateway-mcp"
```

---

### Task 7: End-to-end verification against the live gateway (10.0.1.9)

**Files:**
- Create: `scripts/smoke.py` (opt-in live check; not part of the unit suite)

**Interfaces:**
- Consumes: `GatewayClient`, the live gateway at `GATEWAY_BASE_URL`.

**SAFETY:** This verification MUST NOT start a real print on the physical printer. Exercise `list_printers`, `get_ams`, and a `create_print_session(slice=false)` (configuration only — no slicing load, no printing) + `get_print_session`. Do NOT call `start_print` against the live gateway here.

- [ ] **Step 1: Write the smoke script**

`scripts/smoke.py`:
```python
"""Opt-in live smoke test against a running bambu-gateway. NEVER prints.

Usage: GATEWAY_BASE_URL=http://10.0.1.9:4844 .venv/bin/python scripts/smoke.py [model.stl]
"""
import asyncio
import os
import sys

from bambu_gateway_mcp.gateway import GatewayClient


async def main() -> int:
    base = os.environ.get("GATEWAY_BASE_URL", "http://10.0.1.9:4844")
    gw = GatewayClient(base)
    printers = await gw.list_printers()
    print(f"printers: {[(p.get('id'), p.get('name'), p.get('default_plate_type')) for p in printers]}")
    if not printers:
        print("no printers configured; cannot continue"); return 1
    pid = printers[0]["id"]
    ams = await gw.get_ams(pid)
    print(f"ams ok for {pid}: {type(ams).__name__}")
    model = sys.argv[1] if len(sys.argv) > 1 else None
    if model:
        sess = await gw.create_print_session(model_path=model, printer_id=pid, slice=False)
        print(f"created session: {sess}")
        status = await gw.get_print_session(sess["job_id"])
        print(f"session status: {status}")
        assert "/print?reprint=" in sess["handoff_url"]
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
```

- [ ] **Step 2: Run the smoke script against the live gateway**

First confirm the gateway version is the print-sessions build:
```bash
curl -s http://10.0.1.9:4844/api/capabilities
```
Expected: JSON with a `version`; the print-sessions endpoints must respond (`curl -s -o /dev/null -w '%{http_code}' http://10.0.1.9:4844/api/print-sessions/nope` → 404, not 405).

Then (provide a small local `.stl` or `.3mf` path; if none is handy, run without the model arg to exercise the read path only):
```bash
GATEWAY_BASE_URL=http://10.0.1.9:4844 .venv/bin/python scripts/smoke.py /path/to/small.stl
```
Expected: prints the printer list (with `default_plate_type`), AMS ok, a created session with a `handoff_url` containing `/print?reprint=`, and `SMOKE OK`. If the gateway is unreachable or returns errors, capture the output and report.

- [ ] **Step 3: Commit**

```bash
git add -A && git commit -m "test: opt-in live smoke against bambu-gateway"
```

---

## Self-Review

**Spec coverage:**
- Thin wrapper, no domain logic → all tasks call gateway endpoints only. ✓
- Tools `list_printers` / `get_ams` / `list_filaments` / `list_processes` → Tasks 2 + 4. ✓
- `create_print_session` (file upload, optional fields, returns handoff) → Tasks 3 + 4. ✓
- `get_print_session` → Tasks 3 + 4. ✓
- `start_print` elicitation-gated, no silent print, no combined configure+print tool → Task 5. ✓
- Config `GATEWAY_BASE_URL` (+ optional token) → Task 1. ✓
- Mocked-gateway tool tests + opt-in live smoke → Tasks 1-5 (unit) + Task 7 (smoke). ✓
- Out of scope (slicing/profile/model logic; gateway crypto approval) → respected. ✓

**Placeholder scan:** No TBD/TODO. Task 4/5 carry explicit "verify the installed SDK's import / elicit signature and adjust the wrapper only" notes — these are real version-robustness instructions with the canonical API given as the default, not hand-waving; the tested units (`_tool` bodies, `_start_print`) are SDK-independent.

**Type consistency:** `GatewayClient` method names and signatures are consistent between the tasks that define (1-3) and consume (4-5) them; `create_print_session` params match across client/tool; `set_gateway`/`get_gateway` used consistently; `_start_print(session_id, confirm)` signature matches its test and its tool wrapper.

**Note for the implementer:** the only SDK-version-sensitive spots are the `FastMCP` import (Task 4) and `ctx.elicit` (Task 5). Both have fail-safe handling and SDK-independent tested cores; verify against the installed `mcp` version and adjust only the thin wrappers.
