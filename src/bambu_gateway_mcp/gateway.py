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
