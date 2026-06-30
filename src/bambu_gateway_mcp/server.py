from __future__ import annotations

from typing import Awaitable, Callable

from mcp.server.fastmcp import Context, FastMCP
from pydantic import BaseModel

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
            s.gateway_base_url, timeout=s.request_timeout,
        )
    return _gateway


# --- tool bodies (called directly by tests) ---

async def _list_printers() -> list[dict]:
    return await get_gateway().list_printers()

async def _get_ams(printer_id: str):
    return await get_gateway().get_ams(printer_id)

async def _machine_for_printer(printer_id: str) -> str:
    """Resolve a printer_id to its slicer machine model (e.g. "GM020")."""
    for p in await get_gateway().list_printers():
        if p.get("id") == printer_id:
            return p.get("machine_model", "")
    raise ValueError(f"unknown printer_id: {printer_id!r}")

async def _list_filaments(printer_id: str = "") -> list[dict]:
    machine = await _machine_for_printer(printer_id) if printer_id else ""
    return await get_gateway().list_filaments(machine=machine)

async def _list_processes(printer_id: str = "") -> list[dict]:
    machine = await _machine_for_printer(printer_id) if printer_id else ""
    return await get_gateway().list_processes(machine=machine)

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


async def _set_ams_filament(
    *, printer_id: str, ams_id: int, tray_id: int,
    setting_id: str, tray_color: str = "",
) -> dict:
    return await get_gateway().set_ams_filament(
        printer_id=printer_id, ams_id=ams_id, tray_id=tray_id,
        setting_id=setting_id, tray_color=tray_color or None,
    )


class _ConfirmPrint(BaseModel):
    confirm: bool


async def _start_print(
    session_id: str, confirm: Callable[[], Awaitable[bool]],
    *, session: dict | None = None,
) -> dict:
    gw = get_gateway()
    if session is None:
        session = await gw.get_print_session(session_id)
    if not session.get("sliced"):
        return {"started": False, "reason": "session is not sliced yet"}
    approved = await confirm()
    if not approved:
        return {"started": False, "reason": "not approved"}
    result = await gw.start_print(session_id)
    return {"started": True, "result": result}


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
async def list_filaments(printer_id: str = "") -> list[dict]:
    """List available slicer filament profiles (for explicit overrides).

    Pass printer_id to return only profiles compatible with that printer —
    strongly recommended, as the unfiltered catalogue spans every vendor and
    is very large.
    """
    return await _list_filaments(printer_id)

@mcp.tool()
async def list_processes(printer_id: str = "") -> list[dict]:
    """List available slicer process profiles (for explicit overrides).

    Pass printer_id to return only profiles compatible with that printer —
    strongly recommended, as the unfiltered catalogue spans every vendor and
    is very large.
    """
    return await _list_processes(printer_id)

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


@mcp.tool()
async def set_ams_filament(
    printer_id: str, ams_id: int, tray_id: int,
    setting_id: str, tray_color: str = "",
) -> dict:
    """Assign a slicer filament profile to one AMS tray on a printer.

    setting_id comes from list_filaments (pass printer_id there to filter). The
    gateway resolves the filament type, temperatures, and default colour from
    the profile, so only setting_id is required. tray_color is an optional
    8-char "RRGGBBAA" hex (no leading "#") to override the profile default and
    keep the spool's real on-screen colour.

    tray_id is the per-AMS slot 0..3 (NOT a global slot). For the external
    spool pass ams_id=255 and tray_id=254. After success, re-poll get_ams to
    see the updated tray state.
    """
    return await _set_ams_filament(
        printer_id=printer_id, ams_id=ams_id, tray_id=tray_id,
        setting_id=setting_id, tray_color=tray_color,
    )


@mcp.tool()
async def start_print(session_id: str, ctx: Context) -> dict:
    """Start printing a configured, sliced session — ASKS YOU TO APPROVE FIRST.

    Prompts for explicit confirmation in this conversation (elicitation) and
    only starts the print on an affirmative response. Declines / unsupported
    clients → nothing is printed.

    Set REQUIRE_PRINT_CONFIRMATION=false (config) to skip the elicitation for
    clients that don't support it — start_print then prints directly. The
    not-sliced guard still applies.
    """
    session = await get_gateway().get_print_session(session_id)

    if not load_settings().require_print_confirmation:
        async def confirm() -> bool:
            return True

        return await _start_print(session_id, confirm, session=session)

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

    return await _start_print(session_id, confirm, session=session)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
