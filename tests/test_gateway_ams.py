import json

import httpx
import pytest

from bambu_gateway_mcp.gateway import GatewayError
from tests.conftest import make_client


@pytest.mark.asyncio
async def test_set_ams_filament_posts_setting_id():
    seen = {}
    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"printer_id": "S1", "command": "set_ams_filament:ams0:tray1:GFL99"})
    out = await make_client(handler).set_ams_filament(
        printer_id="S1", ams_id=0, tray_id=1, setting_id="GFL99")
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/printers/S1/ams/0/tray/1/filament"
    assert seen["body"] == {"setting_id": "GFL99"}
    assert out["command"].startswith("set_ams_filament")


@pytest.mark.asyncio
async def test_set_ams_filament_includes_tray_color_when_given():
    seen = {}
    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"printer_id": "S1", "command": "x"})
    # ams_id=255 / tray_id=254 is the external spool.
    await make_client(handler).set_ams_filament(
        printer_id="S1", ams_id=255, tray_id=254, setting_id="GFL99", tray_color="FF0000FF")
    assert seen["body"] == {"setting_id": "GFL99", "tray_color": "FF0000FF"}


@pytest.mark.asyncio
async def test_set_ams_filament_surfaces_gateway_error():
    def handler(request):
        return httpx.Response(404, json={"detail": "Filament profile not found"})
    with pytest.raises(GatewayError):
        await make_client(handler).set_ams_filament(
            printer_id="S1", ams_id=0, tray_id=0, setting_id="NOPE")
