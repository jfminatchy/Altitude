"""Essai réel des outils MCP (plane-plus et officiels) contre l'instance locale fusionnée.

    cd ~/apps/plane-plus-mcp && PLANE_API_KEY=... PLANE_BASE_URL=http://localhost:8000 PLANE_WORKSPACE_SLUG=demo \
        uv run python ~/plane-plus-guide/mcp_smoke.py ~/plane-plus-guide/ids.json
"""

import asyncio
import json
import sys

from fastmcp import Client

from plane_mcp.server import get_stdio_mcp


async def main(ids_file: str) -> None:
    ids = json.load(open(ids_file))
    app = ids["plane_plus.cycles"]["project_app"]
    site = ids["plane_plus.cycles"]["project_site"]
    calls = [
        ("plus_cycle", {"action": "list_active"}),
        ("plus_cycle", {"action": "get_settings", "project_id": site}),
        ("plus_wiki", {"action": "tree"}),
        ("plus_work", {"action": "template_list", "project_id": app}),
        ("plus_work", {"action": "timesheet_week"}),
        ("plus_work", {"action": "export_kinds"}),
        ("plus_project", {"action": "states"}),
        ("template", {"action": "list", "project_id": app, "kind": "workitem"}),
        ("collection", {"action": "list"}),
        ("customer", {"action": "list"}),
        ("initiative", {"action": "list"}),
        ("dashboard", {"action": "list"}),
        ("release", {"action": "list"}),
        ("plus_project", {"action": "audit_list"}),
        ("work_log", {"action": "list", "project_id": ids["plane_plus.worklogs"]["worklogs_project_id"], "workitem_id": ids["plane_plus.worklogs"]["worklogs_issue_id"]}),
    ]
    ok = 0
    async with Client(get_stdio_mcp()) as client:
        for name, args in calls:
            result = await client.call_tool(name, args, raise_on_error=False)
            text = " ".join(getattr(block, "text", str(block)) for block in result.content)
            failed = result.is_error or text.startswith("Error")
            ok += not failed
            print(f"{'ÉCHEC' if failed else 'OK   '} {name:13} {args.get('action'):15} {text[:110]!r}")
    print(f"{ok}/{len(calls)} appels réussis")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
