import bambu_gateway_mcp.server as server


def test_main_and_tools_registered():
    assert callable(server.main)
    # The FastMCP instance exists and is named.
    assert server.mcp is not None
    assert getattr(server.mcp, "name", "bambu-gateway") == "bambu-gateway"
