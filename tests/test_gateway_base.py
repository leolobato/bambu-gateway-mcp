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
