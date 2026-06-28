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
