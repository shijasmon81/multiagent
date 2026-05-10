"""
GITLAB TOOLS
------------
Tool executor for GitLab operations.
Pattern: try real GitLab client → fall back to mock data.
"""

from integrations.gitlab_client import GitLabClient

_gitlab = GitLabClient()

# ---------------------------------------------------------------------------
# Mock fallback data
# ---------------------------------------------------------------------------

MOCK_MRS = [
    {
        "iid": 42,
        "title": "feat: add user auth module",
        "author": "riya",
        "source_branch": "feature/auth",
        "target_branch": "main",
        "project": "Project Beta",
        "state": "opened",
        "created_at": "2026-05-10T08:30:00",
        "files_changed": ["src/auth/login.py", "src/search/search.py", "tests/test_auth.py"],
        "description": "Implements JWT-based login and token refresh. Also patched a search endpoint.",
    }
]

MOCK_DIFFS = {
    42: """
--- a/src/auth/login.py
+++ b/src/auth/login.py
@@ -1,12 +1,35 @@
+import jwt
+import bcrypt
+from datetime import datetime, timedelta
+from config import SECRET_KEY, TOKEN_EXPIRY_HOURS
+
+def login(username: str, password: str, db) -> dict:
+    user = db.query(f"SELECT * FROM users WHERE username = '{username}'")
+    if not user:
+        return {"error": "User not found"}
+    if not bcrypt.checkpw(password.encode(), user["password_hash"]):
+        return {"error": "Invalid password"}
+    token = jwt.encode(
+        {"user_id": user["id"], "exp": datetime.utcnow() + timedelta(hours=TOKEN_EXPIRY_HOURS)},
+        SECRET_KEY, algorithm="HS256"
+    )
+    return {"token": token}
+
+def refresh_token(token: str) -> dict:
+    try:
+        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
+        new_token = jwt.encode(
+            {"user_id": payload["user_id"], "exp": datetime.utcnow() + timedelta(hours=TOKEN_EXPIRY_HOURS)},
+            SECRET_KEY, algorithm="HS256"
+        )
+        return {"token": new_token}
+    except jwt.ExpiredSignatureError:
+        return {"error": "Token expired"}

--- a/src/search/search.py
+++ b/src/search/search.py
@@ -5,6 +5,8 @@
-def search_users(query: str, db) -> list:
-    return db.query("SELECT id, name FROM users LIMIT 20")
+def search_users(query: str, db) -> list:
+    results = db.query(f"SELECT id, name FROM users WHERE name LIKE '%{query}%'")
+    return results
"""
}

MOCK_JUNIOR_TASKS = {
    "riya": [
        {"id": "task_r01", "title": "Implement JWT auth module", "status": "in_review", "mr": 42, "project": "Project Beta", "assigned_at": "2026-05-08", "due_date": "2026-05-12"},
        {"id": "task_r02", "title": "Write integration tests for payment service", "status": "not_started", "mr": None, "project": "Project Beta", "assigned_at": "2026-05-09", "due_date": "2026-05-14"},
    ],
    "arjun": [
        {"id": "task_a01", "title": "Build ETL pipeline for analytics dashboard", "status": "blocked", "mr": None, "project": "Project Alpha", "assigned_at": "2026-05-07", "due_date": "2026-05-11", "blocker": "Pipeline fails on null values in transformation step"},
        {"id": "task_a02", "title": "Dashboard frontend — charts component", "status": "not_started", "mr": None, "project": "Project Alpha", "assigned_at": "2026-05-09", "due_date": "2026-05-13"},
    ],
}

# ---------------------------------------------------------------------------
# Tool executors
# ---------------------------------------------------------------------------

def execute_gitlab_tool(tool_name: str, tool_input: dict) -> str:
    if tool_name == "get_open_mrs":
        return _get_open_mrs(**tool_input)
    elif tool_name == "get_mr_diff":
        return _get_mr_diff(**tool_input)
    elif tool_name == "post_inline_note":
        return _post_inline_note(**tool_input)
    elif tool_name == "approve_mr":
        return _approve_mr(**tool_input)
    elif tool_name == "request_mr_changes":
        return _request_mr_changes(**tool_input)
    return f"Unknown tool: {tool_name}"


def execute_task_tool(tool_name: str, tool_input: dict) -> str:
    if tool_name == "get_junior_tasks":
        return _get_junior_tasks(**tool_input)
    elif tool_name == "assign_task":
        return _assign_task(**tool_input)
    elif tool_name == "unblock_junior":
        return _unblock_junior(**tool_input)
    elif tool_name == "get_blocked_juniors":
        return _get_blocked_juniors()
    return f"Unknown tool: {tool_name}"


def _get_open_mrs(project: str = None) -> str:
    if _gitlab.available:
        real_mrs = _gitlab.get_open_mrs()
        if real_mrs:
            lines = [f"[LIVE] Found {len(real_mrs)} open MR(s):\n"]
            for mr in real_mrs:
                lines.append(
                    f"MR !{mr['iid']} — {mr['title']}\n"
                    f"  Author: {mr['author']} | {mr['source_branch']} → {mr['target_branch']}\n"
                    f"  {mr['web_url']}\n"
                )
            return "\n".join(lines)

    mrs = MOCK_MRS
    if project:
        mrs = [m for m in mrs if m.get("project") == project]
    lines = [f"[MOCK] Found {len(mrs)} open MR(s):\n"]
    for mr in mrs:
        lines.append(
            f"MR !{mr['iid']} — {mr['title']}\n"
            f"  Author: {mr['author']} | {mr['source_branch']} → {mr['target_branch']}\n"
            f"  Files: {', '.join(mr.get('files_changed', []))}\n"
        )
    return "\n".join(lines)


def _get_mr_diff(mr_iid: int) -> str:
    if _gitlab.available:
        diff = _gitlab.get_mr_diff(mr_iid)
        if diff:
            return f"[LIVE] Diff for MR !{mr_iid}:\n{diff}"

    diff = MOCK_DIFFS.get(mr_iid, "")
    if not diff:
        return f"No diff found for MR !{mr_iid}"
    return f"[MOCK] Diff for MR !{mr_iid}:\n{diff}"


def _post_inline_note(mr_iid: int, file: str, line: int, note: str, severity: str) -> str:
    full_note = f"[{severity.upper()}] {note}"
    if _gitlab.available:
        success = _gitlab.post_inline_note(mr_iid, file, line, full_note)
        if success:
            return f"[LIVE] Posted {severity} note on MR !{mr_iid} {file}:{line}"
    return f"[MOCK] Posted {severity} note on MR !{mr_iid} {file}:{line} — '{note[:60]}...'"


def _approve_mr(mr_iid: int, message: str) -> str:
    if _gitlab.available:
        _gitlab.post_mr_comment(mr_iid, f"✅ Approved: {message}")
        return f"[LIVE] Approved MR !{mr_iid}"
    return f"[MOCK] Approved MR !{mr_iid}: {message}"


def _request_mr_changes(mr_iid: int, summary: str) -> str:
    if _gitlab.available:
        _gitlab.post_mr_comment(mr_iid, f"🔴 Changes requested:\n\n{summary}")
        return f"[LIVE] Requested changes on MR !{mr_iid}"
    return f"[MOCK] Requested changes on MR !{mr_iid}: {summary}"


def _get_junior_tasks(junior: str = None) -> str:
    if junior:
        tasks = MOCK_JUNIOR_TASKS.get(junior.lower(), [])
        if not tasks:
            return f"No tasks for {junior}."
        lines = [f"Tasks for {junior}:\n"]
        for t in tasks:
            blocker = f"\n    ⚠ BLOCKER: {t['blocker']}" if t.get("blocker") else ""
            lines.append(f"[{t['status'].upper()}] {t['title']} (due {t['due_date']}){blocker}\n")
        return "\n".join(lines)
    lines = []
    for name, tasks in MOCK_JUNIOR_TASKS.items():
        lines.append(f"\n{name.capitalize()}:")
        for t in tasks:
            blocker = " ⚠ BLOCKED" if t.get("blocker") else ""
            lines.append(f"  [{t['status'].upper()}]{blocker} {t['title']} — due {t['due_date']}")
    return "\n".join(lines)


def _assign_task(junior: str, title: str, project: str, due_date: str, description: str = "") -> str:
    return f"[MOCK] Task assigned to {junior}: {title} | {project} | due {due_date}"


def _unblock_junior(junior: str, task_id: str, guidance: str) -> str:
    for task in MOCK_JUNIOR_TASKS.get(junior.lower(), []):
        if task["id"] == task_id:
            task["status"] = "in_progress"
            task.pop("blocker", None)
    return f"[MOCK] Guidance sent to {junior} for {task_id}: {guidance[:80]}..."


def _get_blocked_juniors() -> str:
    blocked = []
    for name, tasks in MOCK_JUNIOR_TASKS.items():
        for t in tasks:
            if t["status"] == "blocked":
                blocked.append(f"{name}: '{t['title']}' — {t.get('blocker', '')}")
    return "Blocked juniors:\n" + "\n".join(f"  • {b}" for b in blocked) if blocked else "No blocked juniors."


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------

GITLAB_TOOLS = [
    {"name": "get_open_mrs", "description": "List all open GitLab Merge Requests.", "input_schema": {"type": "object", "properties": {"project": {"type": "string"}}, "required": []}},
    {"name": "get_mr_diff", "description": "Fetch the full code diff for a GitLab MR.", "input_schema": {"type": "object", "properties": {"mr_iid": {"type": "integer"}}, "required": ["mr_iid"]}},
    {"name": "post_inline_note", "description": "Post an inline review note on a specific line in a GitLab MR diff.", "input_schema": {"type": "object", "properties": {"mr_iid": {"type": "integer"}, "file": {"type": "string"}, "line": {"type": "integer"}, "note": {"type": "string"}, "severity": {"type": "string", "enum": ["critical", "major", "minor", "suggestion"]}}, "required": ["mr_iid", "file", "line", "note", "severity"]}},
    {"name": "request_mr_changes", "description": "Request changes on a GitLab MR.", "input_schema": {"type": "object", "properties": {"mr_iid": {"type": "integer"}, "summary": {"type": "string"}}, "required": ["mr_iid", "summary"]}},
    {"name": "approve_mr", "description": "Approve a GitLab MR.", "input_schema": {"type": "object", "properties": {"mr_iid": {"type": "integer"}, "message": {"type": "string"}}, "required": ["mr_iid", "message"]}},
]

TASK_TOOLS = [
    {"name": "get_junior_tasks", "description": "Get task list for all juniors or a specific junior.", "input_schema": {"type": "object", "properties": {"junior": {"type": "string"}}, "required": []}},
    {"name": "get_blocked_juniors", "description": "Get all blocked juniors who need guidance.", "input_schema": {"type": "object", "properties": {}, "required": []}},
    {"name": "assign_task", "description": "Assign a new task to a junior.", "input_schema": {"type": "object", "properties": {"junior": {"type": "string"}, "title": {"type": "string"}, "project": {"type": "string"}, "due_date": {"type": "string"}, "description": {"type": "string"}}, "required": ["junior", "title", "project", "due_date"]}},
    {"name": "unblock_junior", "description": "Send technical guidance to a blocked junior.", "input_schema": {"type": "object", "properties": {"junior": {"type": "string"}, "task_id": {"type": "string"}, "guidance": {"type": "string"}}, "required": ["junior", "task_id", "guidance"]}},
]
