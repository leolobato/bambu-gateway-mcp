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
    async def list_filaments(self, *, machine=""):
        self.calls.append(("list_filaments", machine))
        return [{"setting_id": "GFL99"}]
    async def list_processes(self, *, machine=""):
        self.calls.append(("list_processes", machine))
        return [{"setting_id": "GP109"}]
    async def create_print_session(self, **kw):
        self.calls.append(("create", kw))
        return {"job_id": "J1", "sliced": kw.get("slice", False), "handoff_url": "u"}
    async def get_print_session(self, session_id):
        return {"job_id": session_id, "status": "ready", "sliced": True, "printer_id": "S1", "handoff_url": "u"}
    async def set_ams_filament(self, *, printer_id, ams_id, tray_id, setting_id, tray_color=None):
        self.calls.append(("set_ams_filament", printer_id, ams_id, tray_id, setting_id, tray_color))
        return {"printer_id": printer_id, "command": "set_ams_filament"}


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
async def test_list_processes_unfiltered_by_default(fake):
    await server._list_processes()
    assert ("list_processes", "") in fake.calls


@pytest.mark.asyncio
async def test_list_processes_resolves_printer_to_machine(fake):
    await server._list_processes(printer_id="S1")
    assert ("list_processes", "GM020") in fake.calls


@pytest.mark.asyncio
async def test_list_filaments_resolves_printer_to_machine(fake):
    await server._list_filaments(printer_id="S1")
    assert ("list_filaments", "GM020") in fake.calls


@pytest.mark.asyncio
async def test_list_processes_unknown_printer_raises(fake):
    with pytest.raises(ValueError):
        await server._list_processes(printer_id="NOPE")


@pytest.mark.asyncio
async def test_create_session_tool_forwards_params(fake):
    out = await server._create_print_session(model_path="/tmp/m.3mf", printer_id="S1", slice=True)
    assert out["job_id"] == "J1"
    name, kw = fake.calls[-1]
    assert name == "create" and kw["printer_id"] == "S1" and kw["slice"] is True


@pytest.mark.asyncio
async def test_set_ams_filament_tool_forwards(fake):
    out = await server._set_ams_filament(printer_id="S1", ams_id=0, tray_id=1, setting_id="GFL99")
    assert out["command"] == "set_ams_filament"
    # Empty tray_color is normalised to None on the wire.
    assert ("set_ams_filament", "S1", 0, 1, "GFL99", None) in fake.calls


@pytest.mark.asyncio
async def test_set_ams_filament_tool_passes_tray_color(fake):
    await server._set_ams_filament(
        printer_id="S1", ams_id=0, tray_id=1, setting_id="GFL99", tray_color="FF0000FF")
    assert ("set_ams_filament", "S1", 0, 1, "GFL99", "FF0000FF") in fake.calls
