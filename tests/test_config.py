from bambu_gateway_mcp.config import Settings


def test_settings_reads_env(monkeypatch):
    monkeypatch.setenv("GATEWAY_BASE_URL", "http://10.0.1.9:4844")
    s = Settings()
    assert s.gateway_base_url == "http://10.0.1.9:4844"


def test_require_print_confirmation_defaults_true(monkeypatch):
    monkeypatch.delenv("REQUIRE_PRINT_CONFIRMATION", raising=False)
    assert Settings(_env_file=None).require_print_confirmation is True


def test_require_print_confirmation_reads_env(monkeypatch):
    monkeypatch.setenv("REQUIRE_PRINT_CONFIRMATION", "false")
    assert Settings().require_print_confirmation is False
