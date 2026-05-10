"""
GITLAB MCP SERVER
-----------------
A proper MCP (Model Context Protocol) server that exposes GitLab tools.

WHAT IS MCP?
  MCP is the protocol Claude uses to talk to external tools — the same protocol
  powering all the tools in Claude Code (file reading, bash, web fetch, etc.).
  It's JSON-RPC 2.0 over stdio (stdin/stdout).

HOW IT WORKS:
  1. This server runs as a subprocess
  2. Claude Code (or our Orchestrator) sends JSON-RPC requests over stdin
  3. This server executes the tool and writes the JSON-RPC response to stdout
  4. The client reads stdout and passes the result back to Claude

  ┌─────────────┐   JSON-RPC over stdio   ┌─────────────────┐
  │  Claude /   │ ──────────────────────► │  gitlab_server  │
  │ Orchestrator│ ◄────────────────────── │  (this file)    │
  └─────────────┘                         └─────────────────┘

PROTOCOL MESSAGES:
  initialize      → server declares its name, version, capabilities
  tools/list      → server lists all tools it exposes
  tools/call      → server executes a tool and returns result
  notifications/* → server can push events to the client (not used here)

Run this server standalone:
  python mcp_servers/gitlab_server.py

Connect it to Claude Code by adding to .claude/settings.json:
  {
    "mcpServers": {
      "gitlab": {
        "command": "python",
        "args": ["mcp_servers/gitlab_server.py"],
        "env": { "GITLAB_TOKEN": "...", "GITLAB_PROJECT_ID": "..." }
      }
    }
  }

Once connected, Claude Code can use get_open_mrs, get_mr_diff, etc.
as built-in tools — just like it uses Bash or Read.
"""

import asyncio
import json
import sys
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types

from integrations.gitlab_client import GitLabClient
from tools.mock_gitlab import (
    _get_open_mrs, _get_mr_diff, _post_inline_note,
    _approve_mr, _request_mr_changes,
)

# ---------------------------------------------------------------------------
# Server setup
# ---------------------------------------------------------------------------

app = Server("gitlab-multiagent")
_gitlab = GitLabClient()


# ---------------------------------------------------------------------------
# Tool registry — what this server exposes to Claude
# ---------------------------------------------------------------------------

@app.list_tools()
async def list_tools() -> list[types.Tool]:
    """
    Called by the client on startup (tools/list).
    Returns the schema of every tool this server provides.
    The client (Claude or our Orchestrator) reads this to know what's available.
    """
    return [
        types.Tool(
            name="get_open_mrs",
            description="List all open GitLab Merge Requests. Falls back to mock if not configured.",
            inputSchema={
                "type": "object",
                "properties": {
                    "project": {"type": "string", "description": "Filter by project name. Omit for all."}
                },
                "required": [],
            },
        ),
        types.Tool(
            name="get_mr_diff",
            description="Fetch the full unified diff for a GitLab Merge Request.",
            inputSchema={
                "type": "object",
                "properties": {
                    "mr_iid": {"type": "integer", "description": "The MR internal ID."}
                },
                "required": ["mr_iid"],
            },
        ),
        types.Tool(
            name="post_inline_note",
            description="Post an inline review note on a specific file and line in an MR diff.",
            inputSchema={
                "type": "object",
                "properties": {
                    "mr_iid": {"type": "integer"},
                    "file": {"type": "string"},
                    "line": {"type": "integer"},
                    "note": {"type": "string"},
                    "severity": {"type": "string", "enum": ["critical", "major", "minor", "suggestion"]},
                },
                "required": ["mr_iid", "file", "line", "note", "severity"],
            },
        ),
        types.Tool(
            name="request_mr_changes",
            description="Request changes on a GitLab MR — blocks merge until author revises.",
            inputSchema={
                "type": "object",
                "properties": {
                    "mr_iid": {"type": "integer"},
                    "summary": {"type": "string"},
                },
                "required": ["mr_iid", "summary"],
            },
        ),
        types.Tool(
            name="approve_mr",
            description="Approve a GitLab MR. Only call when the code is clean.",
            inputSchema={
                "type": "object",
                "properties": {
                    "mr_iid": {"type": "integer"},
                    "message": {"type": "string"},
                },
                "required": ["mr_iid", "message"],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    """
    Called by the client when Claude invokes a tool (tools/call).
    Executes the tool and returns the result as TextContent.
    The result goes back to Claude as a tool_result block.
    """
    try:
        if name == "get_open_mrs":
            result = _get_open_mrs(**arguments)
        elif name == "get_mr_diff":
            result = _get_mr_diff(**arguments)
        elif name == "post_inline_note":
            result = _post_inline_note(**arguments)
        elif name == "request_mr_changes":
            result = _request_mr_changes(**arguments)
        elif name == "approve_mr":
            result = _approve_mr(**arguments)
        else:
            result = f"Unknown tool: {name}"
    except Exception as e:
        result = f"Tool error: {e}"

    return [types.TextContent(type="text", text=result)]


# ---------------------------------------------------------------------------
# Entry point — runs the server over stdio
# ---------------------------------------------------------------------------

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
