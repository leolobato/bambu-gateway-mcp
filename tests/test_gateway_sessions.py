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
