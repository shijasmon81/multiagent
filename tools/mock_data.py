"""
COMMS TOOLS
-----------
Tool executor for email and Slack.
Pattern: try real client → fall back to mock data if not configured.
Claude sees the same tool definitions regardless of which backend runs.
"""

from integrations.email_client import EmailClient
from integrations.slack_client import SlackClient

# Instantiated once — checks credentials at startup
_email = EmailClient()
_slack = SlackClient()

# ---------------------------------------------------------------------------
# Mock fallback data (used when real clients are not configured)
# ---------------------------------------------------------------------------

MOCK_EMAILS = [
    {
        "id": "email_001",
        "from": "client.alpha@techcorp.com",
        "subject": "Sprint review meeting — moved to 3pm today",
        "body": "Hi, just wanted to confirm the sprint review is now at 3pm today instead of 4pm. Please ensure the demo is ready.",
        "project": "Project Alpha",
        "received_at": "2026-05-10T08:15:00",
        "read": False,
        "priority": "high",
    },
    {
        "id": "email_002",
        "from": "junior.riya@company.com",
        "subject": "MR ready for review — auth module",
        "body": "Hi, I've pushed the auth module changes to the feature/auth branch. MR !42 is open on GitLab. Could you review when you get a chance?",
        "project": "Project Beta",
        "received_at": "2026-05-10T08:45:00",
        "read": False,
        "priority": "medium",
    },
    {
        "id": "email_003",
        "from": "pm.team@company.com",
        "subject": "Weekly status report template",
        "body": "Please fill in the weekly status report by EOD Friday. Template attached.",
        "project": "General",
        "received_at": "2026-05-10T07:00:00",
        "read": False,
        "priority": "low",
    },
    {
        "id": "email_004",
        "from": "client.beta@startup.io",
        "subject": "URGENT: Production API returning 500 errors",
        "body": "Our users are getting 500 errors on the /payments endpoint since the last deploy. Need this fixed ASAP.",
        "project": "Project Beta",
        "received_at": "2026-05-10T09:05:00",
        "read": False,
        "priority": "critical",
    },
]

MOCK_SLACK_MESSAGES = [
    {
        "id": "slack_001",
        "channel": "#project-alpha",
        "from": "arjun (junior)",
        "message": "Hey, I'm stuck on the data pipeline — the transformation step is failing for null values. Should I add null checks or is there a better pattern?",
        "received_at": "2026-05-10T09:10:00",
        "read": False,
        "needs_response": True,
    },
    {
        "id": "slack_002",
        "channel": "#general",
        "from": "hr-bot",
        "message": "Reminder: Submit your timesheet by 5pm today.",
        "received_at": "2026-05-10T08:00:00",
        "read": False,
        "needs_response": False,
    },
    {
        "id": "slack_003",
        "channel": "#project-beta",
        "from": "riya (junior)",
        "message": "Also wanted to mention — I noticed a potential SQL injection risk in the search endpoint. Added a comment in the MR.",
        "received_at": "2026-05-10T08:50:00",
        "read": False,
        "needs_response": True,
    },
    {
        "id": "slack_004",
        "channel": "#project-alpha",
        "from": "client.alpha@techcorp.com",
        "message": "Quick question — will the new dashboard be ready for the 3pm demo?",
        "received_at": "2026-05-10T09:20:00",
        "read": False,
        "needs_response": True,
    },
]

# ---------------------------------------------------------------------------
# Tool executor — tries real client first, falls back to mock
# ---------------------------------------------------------------------------

def execute_tool(tool_name: str, tool_input: dict) -> str:
    if tool_name == "get_emails":
        return _get_emails(**tool_input)
    elif tool_name == "get_slack_messages":
        return _get_slack_messages(**tool_input)
    elif tool_name == "mark_message_read":
        return _mark_message_read(**tool_input)
    elif tool_name == "flag_urgent":
        return _flag_urgent(**tool_input)
    return f"Unknown tool: {tool_name}"


def _get_emails(unread_only: bool = True) -> str:
    # Try real Gmail
    if _email.available:
        real_emails = _email.get_unread_emails(limit=10)
        if real_emails:
            lines = [f"[LIVE] Found {len(real_emails)} unread email(s):\n"]
            for e in real_emails:
                lines.append(
                    f"[{e.get('priority', 'medium').upper()}] {e['subject']}\n"
                    f"  From: {e['from']} | At: {e['received_at']}\n"
                    f"  Preview: {e['body'][:120]}\n"
                )
            return "\n".join(lines)

    # Fall back to mock
    emails = [e for e in MOCK_EMAILS if not e["read"]] if unread_only else MOCK_EMAILS
    if not emails:
        return "No emails found."
    lines = [f"[MOCK] Found {len(emails)} email(s):\n"]
    for e in emails:
        lines.append(
            f"[{e['priority'].upper()}] {e['subject']}\n"
            f"  From: {e['from']} | Project: {e['project']} | At: {e['received_at']}\n"
            f"  Preview: {e['body'][:120]}\n"
        )
    return "\n".join(lines)


def _get_slack_messages(channel: str = None, unread_only: bool = True) -> str:
    # Try real Slack
    if _slack.available:
        real_msgs = _slack.get_recent_messages(channel_name=channel, limit=20)
        if real_msgs:
            lines = [f"[LIVE] Found {len(real_msgs)} Slack message(s):\n"]
            for m in real_msgs:
                needs = "[NEEDS REPLY]" if m["needs_response"] else ""
                lines.append(
                    f"{needs} {m['channel']} | {m['from']}\n"
                    f"  {m['message'][:150]}\n"
                )
            return "\n".join(lines)

    # Fall back to mock
    messages = MOCK_SLACK_MESSAGES
    if unread_only:
        messages = [m for m in messages if not m["read"]]
    if channel:
        messages = [m for m in messages if m["channel"] == channel]
    if not messages:
        return "No Slack messages found."
    lines = [f"[MOCK] Found {len(messages)} Slack message(s):\n"]
    for m in messages:
        needs = "[NEEDS REPLY]" if m["needs_response"] else ""
        lines.append(f"{needs} {m['channel']} | {m['from']}\n  {m['message'][:150]}\n")
    return "\n".join(lines)


def _mark_message_read(message_id: str) -> str:
    if _email.available and message_id.startswith("email_"):
        _email.mark_read(message_id)
        return f"Marked {message_id} as read (live Gmail)."
    for e in MOCK_EMAILS:
        if e["id"] == message_id:
            e["read"] = True
            return f"Marked email {message_id} as read (mock)."
    for m in MOCK_SLACK_MESSAGES:
        if m["id"] == message_id:
            m["read"] = True
            return f"Marked Slack message {message_id} as read (mock)."
    return f"Message {message_id} not found."


def _flag_urgent(message_id: str, reason: str) -> str:
    return f"Flagged {message_id} as urgent. Reason: {reason}"


# ---------------------------------------------------------------------------
# Tool definitions (Claude sees these — unchanged from Phase 1)
# ---------------------------------------------------------------------------

COMMS_TOOLS = [
    {
        "name": "get_emails",
        "description": "Fetch emails from the inbox. Use this to check for new messages, client requests, or junior updates.",
        "input_schema": {
            "type": "object",
            "properties": {
                "unread_only": {
                    "type": "boolean",
                    "description": "If true, return only unread emails. Default true.",
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_slack_messages",
        "description": "Fetch Slack messages. Optionally filter by channel.",
        "input_schema": {
            "type": "object",
            "properties": {
                "channel": {"type": "string", "description": "Channel name e.g. #project-alpha. Omit for all."},
                "unread_only": {"type": "boolean", "description": "Return only unread. Default true."},
            },
            "required": [],
        },
    },
    {
        "name": "mark_message_read",
        "description": "Mark an email or Slack message as read after processing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string", "description": "ID of the message to mark as read."}
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "flag_urgent",
        "description": "Flag a message as urgent so it surfaces at the top of the daily briefing.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["message_id", "reason"],
        },
    },
]
