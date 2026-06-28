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


@pytest.mark.asyncio
async def test_start_print_refuses_unsliced_session():
    class UnslicedGateway:
        def __init__(self):
            self.printed = []
        async def get_print_session(self, session_id):
            return {"job_id": session_id, "status": "pending", "sliced": False,
                    "printer_id": "S1", "handoff_url": "u"}
        async def start_print(self, session_id):
            self.printed.append(session_id)
            return {"job_id": session_id, "status": "uploading"}

    gw = UnslicedGateway()
    server.set_gateway(gw)

    async def yes():
        return True

    out = await server._start_print("J1", yes)
    assert out["started"] is False
    assert gw.printed == []
