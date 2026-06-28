import httpx
import pytest

from bambu_gateway_mcp.gateway import GatewayClient


def make_client(handler) -> GatewayClient:
    return GatewayClient("http://gw.test", transport=httpx.MockTransport(handler))
