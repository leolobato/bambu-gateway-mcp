# MCP Client Configuration

To use bambu-gateway-mcp with an MCP client (Claude Code, Cursor, etc.), add the following configuration to your client's MCP servers settings:

## Claude Code

Add to your `.claude/mcp.json` or MCP configuration:

```json
{
  "mcpServers": {
    "bambu-gateway": {
      "command": "/Users/leolobato/Documents/Projetos/Personal/3d/bambu_workspace/bambu-gateway-mcp/.venv/bin/bambu-gateway-mcp",
      "env": { "GATEWAY_BASE_URL": "http://10.0.1.9:4844" }
    }
  }
}
```

Replace:
- `GATEWAY_BASE_URL` with your bambu-gateway instance URL
- `GATEWAY_TOKEN` (optional) if your gateway requires authentication

## Usage

Once configured, your MCP client will have access to all bambu-gateway-mcp tools. See the [main README](../README.md) for tool descriptions and typical workflow.
