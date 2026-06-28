"""Opt-in live smoke test against a running bambu-gateway. NEVER prints.

Usage: GATEWAY_BASE_URL=http://10.0.1.9:4844 .venv/bin/python scripts/smoke.py [model.stl]
"""
import asyncio
import os
import sys

from bambu_gateway_mcp.gateway import GatewayClient


async def main() -> int:
    base = os.environ.get("GATEWAY_BASE_URL", "http://10.0.1.9:4844")
    gw = GatewayClient(base)
    printers = await gw.list_printers()
    print(f"printers: {[(p.get('id'), p.get('name'), p.get('default_plate_type')) for p in printers]}")
    if not printers:
        print("no printers configured; cannot continue"); return 1
    pid = printers[0]["id"]
    ams = await gw.get_ams(pid)
    print(f"ams ok for {pid}: {type(ams).__name__}")
    model = sys.argv[1] if len(sys.argv) > 1 else None
    if model:
        sess = await gw.create_print_session(model_path=model, printer_id=pid, slice=False)
        print(f"created session: {sess}")
        status = await gw.get_print_session(sess["job_id"])
        print(f"session status: {status}")
        assert "/print?reprint=" in sess["handoff_url"]
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
