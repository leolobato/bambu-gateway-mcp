from __future__ import annotations

import json
import os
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
        self, base_url: str, *, timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport

    async def _request(self, method: str, path: str, **kw: Any) -> Any:
        url = f"{self._base_url}{path}"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport,
            ) as client:
                resp = await client.request(method, url, **kw)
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

    async def list_printers(self) -> list[dict]:
        data = await self._get("/api/printers")
        # Gateway wraps the list as {"printers": [...]}.
        return data.get("printers", []) if isinstance(data, dict) else data

    async def get_ams(self, printer_id: str):
        return await self._get("/api/ams", params={"printer_id": printer_id})

    async def list_filaments(self, *, machine: str = "") -> list[dict]:
        params = {"machine": machine} if machine else None
        return await self._get("/api/slicer/filaments", params=params)

    async def list_processes(self, *, machine: str = "") -> list[dict]:
        params = {"machine": machine} if machine else None
        return await self._get("/api/slicer/processes", params=params)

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
        try:
            with open(model_path, "rb") as fh:
                file_bytes = fh.read()
        except OSError as e:
            raise GatewayError(0, f"cannot read model file {model_path!r}: {e}")
        filename = os.path.basename(model_path)
        files = {"file": (filename, file_bytes, "application/octet-stream")}
        return await self._post("/api/print-sessions", data=data, files=files)

    async def set_ams_filament(
        self, *, printer_id: str, ams_id: int, tray_id: int,
        setting_id: str, tray_color: str | None = None,
    ) -> dict:
        body: dict[str, str] = {"setting_id": setting_id}
        if tray_color:
            body["tray_color"] = tray_color
        path = f"/api/printers/{printer_id}/ams/{ams_id}/tray/{tray_id}/filament"
        return await self._post(path, json=body)

    async def get_print_session(self, session_id: str) -> dict:
        return await self._get(f"/api/print-sessions/{session_id}")

    async def start_print(self, session_id: str) -> dict:
        return await self._post(f"/api/print-sessions/{session_id}/print")
