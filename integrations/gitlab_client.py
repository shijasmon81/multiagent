"""
GITLAB CLIENT
-------------
Wraps the python-gitlab library. If GITLAB_TOKEN is not set, every method
returns None and callers fall back to mock data — so the system works in
both test (no creds) and production (real creds) modes without code changes.

REAL GITLAB API CONCEPTS:
  - Projects are identified by numeric ID (find it on the project's main page)
  - MRs are called "merge_requests" in the API, accessed via project.mergerequests
  - Diffs come from mr.diffs.list() — each file change is a separate object
  - Inline notes go to mr.discussions.create() with a position dict (file + line)
"""

import os
import gitlab


class GitLabClient:
    def __init__(self):
        token = os.getenv("GITLAB_TOKEN")
        url = os.getenv("GITLAB_URL", "https://gitlab.com")
        self.project_id = os.getenv("GITLAB_PROJECT_ID")
        self.available = bool(token and self.project_id)

        if self.available:
            try:
                self.gl = gitlab.Gitlab(url, private_token=token)
                self.gl.auth()
                self.project = self.gl.projects.get(self.project_id)
                print(f"[GitLabClient] Connected to: {self.project.name_with_namespace}")
            except Exception as e:
                print(f"[GitLabClient] Connection failed: {e} — falling back to mock")
                self.available = False

    def get_open_mrs(self) -> list[dict]:
        """Returns list of open MRs as dicts."""
        if not self.available:
            return []
        mrs = self.project.mergerequests.list(state="opened", get_all=False)
        return [
            {
                "iid": mr.iid,
                "title": mr.title,
                "author": mr.author["username"],
                "source_branch": mr.source_branch,
                "target_branch": mr.target_branch,
                "description": mr.description or "",
                "web_url": mr.web_url,
            }
            for mr in mrs
        ]

    def get_mr_diff(self, mr_iid: int) -> str:
        """Returns unified diff string for an MR."""
        if not self.available:
            return ""
        mr = self.project.mergerequests.get(mr_iid)
        changes = mr.changes()
        lines = []
        for change in changes.get("changes", []):
            lines.append(f"--- a/{change['old_path']}")
            lines.append(f"+++ b/{change['new_path']}")
            lines.append(change.get("diff", ""))
        return "\n".join(lines)

    def get_mr_files(self, mr_iid: int) -> list[str]:
        """Returns list of changed file paths."""
        if not self.available:
            return []
        mr = self.project.mergerequests.get(mr_iid)
        changes = mr.changes()
        return [c["new_path"] for c in changes.get("changes", [])]

    def post_inline_note(self, mr_iid: int, file: str, line: int, note: str) -> bool:
        """Post an inline review note on a specific line."""
        if not self.available:
            return False
        try:
            mr = self.project.mergerequests.get(mr_iid)
            # GitLab requires a position object to place inline notes
            mr.discussions.create({
                "body": note,
                "position": {
                    "position_type": "text",
                    "new_path": file,
                    "new_line": line,
                    "base_sha": mr.diff_refs["base_sha"],
                    "start_sha": mr.diff_refs["start_sha"],
                    "head_sha": mr.diff_refs["head_sha"],
                },
            })
            return True
        except Exception as e:
            print(f"[GitLabClient] Could not post inline note: {e}")
            return False

    def post_mr_comment(self, mr_iid: int, body: str) -> bool:
        """Post a general (non-inline) comment on an MR."""
        if not self.available:
            return False
        try:
            mr = self.project.mergerequests.get(mr_iid)
            mr.notes.create({"body": body})
            return True
        except Exception as e:
            print(f"[GitLabClient] Could not post comment: {e}")
            return False
