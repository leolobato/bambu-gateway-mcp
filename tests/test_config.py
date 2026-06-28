from bambu_gateway_mcp.config import Settings


def test_settings_reads_env(monkeypatch):
    monkeypatch.setenv("GATEWAY_BASE_URL", "http://10.0.1.9:4844")
    s = Settings()
    assert s.gateway_base_url == "http://10.0.1.9:4844"
    assert s.gateway_token == ""
