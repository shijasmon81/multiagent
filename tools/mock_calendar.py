"""
MOCK CALENDAR & MEETING TOOLS
------------------------------
Simulates a calendar API (Google Calendar / Outlook) and past meeting notes.
In Phase 5 we'll replace this with a real calendar MCP connector.
"""

MOCK_MEETINGS = [
    {
        "id": "meeting_001",
        "title": "Sprint Review — Project Alpha",
        "attendees": ["you", "client.alpha@techcorp.com", "arjun", "pm.team@company.com"],
        "start": "2026-05-10T15:00:00",
        "duration_mins": 60,
        "project": "Project Alpha",
        "agenda": "Demo the analytics dashboard, review sprint velocity, plan next sprint.",
        "type": "client",
    },
    {
        "id": "meeting_002",
        "title": "1:1 with Riya",
        "attendees": ["you", "riya"],
        "start": "2026-05-10T17:00:00",
        "duration_mins": 30,
        "project": "Project Beta",
        "agenda": "Code review feedback on MR !42, career check-in.",
        "type": "internal",
    },
]

MOCK_PAST_MEETING_NOTES = [
    {
        "id": "notes_001",
        "meeting_title": "Sprint Review — Project Alpha (previous)",
        "date": "2026-04-26",
        "project": "Project Alpha",
        "summary": "Client expressed concern about dashboard load times. Agreed to optimize queries before next sprint demo. Action item: engineer to benchmark /analytics endpoint.",
        "action_items": [
            {"owner": "you", "action": "Benchmark /analytics endpoint latency", "status": "open"},
            {"owner": "arjun", "action": "Prototype chart lazy-loading", "status": "in_progress"},
        ],
    },
    {
        "id": "notes_002",
        "meeting_title": "Incident Debrief — Project Beta payment outage",
        "date": "2026-04-15",
        "project": "Project Beta",
        "summary": "Payment service went down after deploy. Root cause: unhandled exception in auth middleware. Client startup.io requested a post-mortem doc and a 30-day SLA commitment.",
        "action_items": [
            {"owner": "you", "action": "Send post-mortem doc to startup.io", "status": "done"},
            {"owner": "riya", "action": "Add exception handling to auth middleware", "status": "in_progress"},
        ],
    },
]


def execute_calendar_tool(tool_name: str, tool_input: dict) -> str:
    if tool_name == "get_upcoming_meetings":
        return _get_upcoming_meetings(**tool_input)
    elif tool_name == "get_past_meeting_notes":
        return _get_past_meeting_notes(**tool_input)
    elif tool_name == "get_open_action_items_from_meetings":
        return _get_open_action_items()
    elif tool_name == "log_meeting_action_item":
        return _log_meeting_action_item(**tool_input)
    return f"Unknown tool: {tool_name}"


def _get_upcoming_meetings(project: str = None) -> str:
    meetings = MOCK_MEETINGS
    if project:
        meetings = [m for m in meetings if m["project"] == project]
    if not meetings:
        return "No upcoming meetings."
    lines = [f"Found {len(meetings)} upcoming meeting(s):\n"]
    for m in meetings:
        lines.append(
            f"[{m['type'].upper()}] {m['title']}\n"
            f"  Time: {m['start']} ({m['duration_mins']} min)\n"
            f"  Attendees: {', '.join(m['attendees'])}\n"
            f"  Agenda: {m['agenda']}\n"
        )
    return "\n".join(lines)


def _get_past_meeting_notes(project: str = None, limit: int = 3) -> str:
    notes = MOCK_PAST_MEETING_NOTES
    if project:
        notes = [n for n in notes if n["project"] == project]
    notes = notes[:limit]
    if not notes:
        return "No past meeting notes found."
    lines = [f"Found {len(notes)} past meeting note(s):\n"]
    for n in notes:
        open_items = [a for a in n["action_items"] if a["status"] != "done"]
        lines.append(
            f"{n['meeting_title']} ({n['date']})\n"
            f"  Summary: {n['summary']}\n"
            f"  Open action items: {len(open_items)}\n"
        )
        for a in open_items:
            lines.append(f"    • [{a['owner']}] {a['action']}")
        lines.append("")
    return "\n".join(lines)


def _get_open_action_items() -> str:
    all_items = []
    for n in MOCK_PAST_MEETING_NOTES:
        for a in n["action_items"]:
            if a["status"] != "done":
                all_items.append(f"  • [{a['owner']}] {a['action']} (from: {n['meeting_title']})")
    if not all_items:
        return "No open action items from past meetings."
    return "Open action items from past meetings:\n" + "\n".join(all_items)


def _log_meeting_action_item(meeting_id: str, owner: str, action: str, due_date: str = None) -> str:
    return (
        f"[MOCK] Action item logged:\n"
        f"  Meeting: {meeting_id} | Owner: {owner}\n"
        f"  Action: {action}\n"
        f"  Due: {due_date or 'no due date'}"
    )


CALENDAR_TOOLS = [
    {
        "name": "get_upcoming_meetings",
        "description": "Get upcoming meetings from the calendar. Optionally filter by project.",
        "input_schema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Filter by project name. Omit for all."}
            },
            "required": [],
        },
    },
    {
        "name": "get_past_meeting_notes",
        "description": "Get notes and action items from past meetings. Use to prep context before a client call.",
        "input_schema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Filter by project. Omit for all."},
                "limit": {"type": "integer", "description": "Max notes to return. Default 3."},
            },
            "required": [],
        },
    },
    {
        "name": "get_open_action_items_from_meetings",
        "description": "Get all open action items that were assigned in past meetings and not yet completed.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "log_meeting_action_item",
        "description": "Log a new action item from a meeting so it is tracked for follow-up.",
        "input_schema": {
            "type": "object",
            "properties": {
                "meeting_id": {"type": "string"},
                "owner": {"type": "string", "description": "Who is responsible (e.g. 'you', 'arjun', 'client')."},
                "action": {"type": "string", "description": "What needs to be done."},
                "due_date": {"type": "string", "description": "Due date YYYY-MM-DD. Optional."},
            },
            "required": ["meeting_id", "owner", "action"],
        },
    },
]
