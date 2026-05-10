# AI Engineer Daily Life — Multi-Agent System

A multi-agent system built to mimic the daily workflow of an AI engineer managing multiple projects and junior developers. Built phase by phase to learn the core concepts of agentic AI: agent coordination, function calling, memory, autonomy levels, real API integrations, and the MCP protocol.

---

## What it does

Every morning, run `python main.py` and the system:

1. **Triages your inbox** — reads emails and Slack, flags urgent items, categorizes by project
2. **Reviews your team** — checks junior task status, detects blockers, sends technical guidance automatically
3. **Reviews open MRs** — reads GitLab diffs, posts inline review notes, flags security issues
4. **Preps your meetings** — pulls past meeting notes, open action items, and project history into a pre-meeting brief
5. **Synthesizes everything** — produces one tight daily briefing with prioritized actions

---

## Architecture

```
main.py
└── Orchestrator
      ├── ShortTermMemory  (in-session, shared across all agents)
      ├── LongTermMemory   (SQLite, persists across days)
      ├── VectorStore      (FTS5 semantic search)
      │
      ├── Step 1 ──► CommsAgent          (email + Slack triage)
      ├── Step 2 ──► LLM Router          (Claude decides which agents run)
      ├── Step 3 ──► TaskAgent    ─┐     (parallel execution)
      │             CodeReviewAgent┘
      └── Step 4 ──► MeetingAgent        (uses all prior context)
                          │
                    Final synthesis ──► Daily briefing
```

### Agent coordination

The Orchestrator owns all memory objects and passes them to each specialist agent. Agents share context through `ShortTermMemory` — CommsAgent writes its briefing, TaskAgent reads it. The Orchestrator never does domain work itself; it only routes and synthesizes.

### LLM Router

Instead of brittle keyword matching, the Orchestrator passes the comms briefing to Claude and asks which specialist agents to run. Claude returns a structured JSON routing decision:

```json
{"agents": ["task", "code_review"], "reasoning": "Arjun is blocked, Riya has an open MR"}
```

### Agentic loop (function calling)

Every specialist agent runs the same loop:

```python
messages = [{"role": "user", "content": task_prompt}]
while True:
    response = client.messages.create(tools=TOOLS, messages=messages)
    messages.append({"role": "assistant", "content": response.content})
    if response.stop_reason == "end_turn": break
    if response.stop_reason == "tool_use":
        results = [execute_tool(b.name, b.input) for b in response.content]
        messages.append({"role": "user", "content": results})
```

Claude decides which tools to call, in what order, and when it's done — you never hardcode the sequence.

---

## Project structure

```
multiagent/
├── main.py                      # Entry point
├── config.py                    # Model, autonomy levels
│
├── agents/
│   ├── orchestrator.py          # LLM router + parallel execution + synthesis
│   ├── comms_agent.py           # Email + Slack triage agent
│   ├── task_agent.py            # Junior task management agent
│   ├── code_review_agent.py     # GitLab MR review agent
│   └── meeting_agent.py         # Meeting prep + action item agent
│
├── memory/
│   ├── short_term.py            # In-session context (cleared on exit)
│   ├── long_term.py             # SQLite — junior history, project events, action items
│   └── vector_store.py          # SQLite FTS5 semantic search
│
├── integrations/                # Real API clients — fall back to mock if unconfigured
│   ├── gitlab_client.py         # python-gitlab wrapper
│   ├── email_client.py          # Gmail IMAP
│   └── slack_client.py          # Slack SDK
│
├── tools/                       # Tool executors: try real client → mock fallback
│   ├── mock_data.py             # Comms tools (email + Slack)
│   ├── mock_gitlab.py           # GitLab + junior task tools
│   └── mock_calendar.py         # Calendar + meeting tools
│
├── mcp_servers/
│   └── gitlab_server.py         # MCP server exposing GitLab tools over stdio
│
└── data/                        # Auto-created at runtime
    ├── memory.db                # Long-term memory (SQLite)
    └── vector_store.db          # Vector store (SQLite FTS5)
```

---

## Setup

### 1. Clone and install dependencies

```bash
git clone <your-repo-url>
cd multiagent
pip install -r requirements.txt
```

### 2. Configure credentials

```bash
cp .env.example .env
```

Edit `.env` with your credentials:

```env
ANTHROPIC_API_KEY=sk-ant-...

# GitLab — create token at gitlab.com/profile/personal_access_tokens (scope: api)
GITLAB_URL=https://gitlab.com
GITLAB_TOKEN=glpat-...
GITLAB_PROJECT_ID=12345678

# Gmail — use an App Password (myaccount.google.com > Security > App passwords)
GMAIL_EMAIL=you@gmail.com
GMAIL_APP_PASSWORD=abcd efgh ijkl mnop

# Slack — Bot Token from api.slack.com/apps
SLACK_BOT_TOKEN=xoxb-...
SLACK_TEST_CHANNEL=general
```

> **Credentials are optional.** If any are missing, that integration falls back to mock data automatically. `ANTHROPIC_API_KEY` is the only required credential.

### 3. Run

```bash
python main.py
```

---

## Real integrations setup

### GitLab

1. Go to `gitlab.com → Settings → Access Tokens`
2. Create token with `api` and `read_repository` scopes
3. Find your project ID on the project's main page (under the project name)

### Gmail

Gmail requires an App Password (regular password won't work with IMAP):

1. Enable 2-Step Verification on your Google account
2. Go to `myaccount.google.com → Security → App passwords`
3. Create an app password, copy the 16-character code

### Slack

1. Go to `api.slack.com/apps` → Create New App → From scratch
2. Under **OAuth & Permissions → Bot Token Scopes**, add:
   - `channels:history`, `channels:read`, `groups:history`, `users:read`
3. Install to workspace, copy the Bot Token (`xoxb-...`)
4. Invite the bot to channels: `/invite @YourBotName`

---

## MCP Server

The `mcp_servers/gitlab_server.py` is a standalone MCP (Model Context Protocol) server — the same protocol Claude Code uses for all its built-in tools (Bash, Read, Edit, etc.).

Run it standalone:

```bash
python mcp_servers/gitlab_server.py
```

Connect it to Claude Code by adding to `.claude/settings.json`:

```json
{
  "mcpServers": {
    "gitlab": {
      "command": "python",
      "args": ["mcp_servers/gitlab_server.py"],
      "env": {
        "GITLAB_TOKEN": "glpat-...",
        "GITLAB_PROJECT_ID": "12345678"
      }
    }
  }
}
```

Once connected, Claude Code can call `get_open_mrs`, `get_mr_diff`, and `post_inline_note` as native tools in any conversation.

---

## Autonomy levels

Configured in `config.py`. Controls whether agents act automatically or pause for your approval:

```python
AUTONOMY = {
    "summarize": "auto",       # always runs silently
    "flag_urgent": "auto",     # always runs silently
    "draft_reply": "confirm",  # pauses and asks before drafting
    "send_reply": "confirm",   # always asks before sending
    "assign_task": "confirm",  # asks before assigning to a junior
}
```

Change any value from `"confirm"` to `"auto"` to make that action fully autonomous.

---

## Memory system

| Type | Storage | Lifetime | Used for |
|---|---|---|---|
| Short-term | In-process dict | One session | Passing context between agents in the same run |
| Long-term | SQLite (`memory.db`) | Permanent | Junior history, project events, action items |
| Vector store | SQLite FTS5 (`vector_store.db`) | Permanent | Semantic search over past meeting briefs and events |

On first run, the system seeds one week of fake history (junior blockers, past incidents, meeting notes) so the memory features are immediately demonstrable.

---

## Concepts covered

| Concept | Where it lives in the code |
|---|---|
| Orchestrator + specialist agents | `agents/orchestrator.py`, all agent files |
| Agentic loop (function calling) | `while True` loop in every agent's `run()` method |
| Tool definitions | `COMMS_TOOLS`, `GITLAB_TOOLS`, `TASK_TOOLS`, `CALENDAR_TOOLS` |
| Short-term memory | `memory/short_term.py` — shared across all agents via dependency injection |
| Long-term memory | `memory/long_term.py` — junior history, project events, action items |
| Semantic search | `memory/vector_store.py` — SQLite FTS5 with BM25 ranking |
| LLM Router | `orchestrator._llm_route()` — Claude returns JSON routing decision |
| Human-in-the-loop | `config.AUTONOMY` + `input()` gates in orchestrator |
| Parallel execution | `concurrent.futures.ThreadPoolExecutor` in orchestrator |
| Real API integration | `integrations/` — each client checks credentials, falls back to mock |
| MCP protocol | `mcp_servers/gitlab_server.py` — JSON-RPC over stdio |

---

## Built with

- [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) — Claude API
- [python-gitlab](https://python-gitlab.readthedocs.io/) — GitLab API
- [slack_sdk](https://slack.dev/python-slack-sdk/) — Slack API
- [mcp](https://github.com/modelcontextprotocol/python-sdk) — MCP server SDK
- [rich](https://rich.readthedocs.io/) — terminal output
- SQLite (built-in) — long-term memory and vector store
