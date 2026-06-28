# bambu-gateway-mcp

An MCP server that exposes the [bambu-gateway](https://github.com/leolobato/bambu-gateway) print-session HTTP API to an LLM agent, enabling agent-driven Bambu Lab 3D printer control.

## Setup

```bash
pip install -e .
cp .env.example .env
# Edit .env and set GATEWAY_BASE_URL to your bambu-gateway instance
```

## Configuration

| Variable | Default | Description |
|---|---|---|
| `GATEWAY_BASE_URL` | — | URL of the bambu-gateway instance, e.g. `http://10.0.1.9:4844` |
| `GATEWAY_TOKEN` | *(empty)* | Optional bearer token if the gateway requires auth |

## Running

```bash
bambu-gateway-mcp
```

*(Entry point is wired up in Task 6.)*
