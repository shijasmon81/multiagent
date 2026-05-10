"""
CODE REVIEW AGENT
-----------------
Specialist agent that reviews PRs from junior developers.
Fetches open PRs, reads the full diff, spots issues (security, logic, style),
posts inline comments, and either requests changes or approves.

KEY CONCEPT — Structured reasoning over code:
  Claude reads the raw diff and reasons about it — security vulnerabilities,
  logic errors, missing tests, style issues. This is tool use applied to
  a domain (code review) where the "tool" is reading and the "output" is judgment.

KEY CONCEPT — Autonomy: security issues always need your eyes
  The agent can post minor/suggestion comments automatically.
  But "request_changes" (blocks the merge) requires your confirmation
  unless the issue is a security vulnerability — those are always escalated.
"""

import json
import anthropic
from memory.short_term import ShortTermMemory
from memory.long_term import LongTermMemory
from tools.mock_gitlab import GITLAB_TOOLS, execute_gitlab_tool
import config


class CodeReviewAgent:
    def __init__(self, short_term: ShortTermMemory, long_term: LongTermMemory):
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.short_term = short_term
        self.long_term = long_term
        self.name = "CodeReviewAgent"

    def run(self) -> dict:
        print(f"\n[{self.name}] Starting code review...")

        messages = [
            {
                "role": "user",
                "content": (
                    "You are a senior AI engineer doing a thorough code review "
                    "of your junior developers' GitLab Merge Requests.\n\n"
                    "Your job:\n"
                    "1. Use get_open_mrs to find all open Merge Requests\n"
                    "2. For each MR, use get_mr_diff to read the full code changes\n"
                    "3. Analyze carefully for:\n"
                    "   - Security vulnerabilities (SQL injection, auth issues, secrets in code)\n"
                    "   - Logic errors or edge cases not handled\n"
                    "   - Missing or insufficient tests\n"
                    "   - Code style and best practices\n"
                    "4. Use post_inline_note for each issue found (be specific: file, line, severity)\n"
                    "5. Use request_mr_changes if there are critical/major issues\n"
                    "   OR use approve_mr if the code is clean\n\n"
                    "Be a good mentor — explain WHY something is a problem and HOW to fix it. "
                    "Comments should teach, not just criticize."
                ),
            }
        ]

        security_issues = []
        review_comments = []

        # Agentic loop
        while True:
            response = self.client.messages.create(
                model=config.MODEL,
                max_tokens=4096,
                tools=GITLAB_TOOLS,
                messages=messages,
            )

            print(f"[{self.name}] Claude stop_reason: {response.stop_reason}")
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                break

            if response.stop_reason == "tool_use":
                tool_results = []

                for block in response.content:
                    if block.type != "tool_use":
                        continue

                    print(f"[{self.name}] Tool call: {block.name}({json.dumps(block.input)[:120]}...)")

                    # Track security issues separately — they always get escalated
                    if block.name == "post_inline_note":
                        review_comments.append(block.input)
                        if block.input.get("severity") == "critical":
                            security_issues.append(block.input)

                    result = execute_gitlab_tool(block.name, block.input)

                    # Phase 3: persist to junior history so future sessions know patterns
                    if block.name == "request_mr_changes":
                        self.long_term.log_junior_event(
                            junior="riya",
                            event_type="mr_rejected",
                            detail=f"MR !42 changes requested: {block.input.get('summary', '')[:120]}",
                            project="Project Beta",
                        )
                    if block.name == "post_inline_note" and block.input.get("severity") == "critical":
                        self.long_term.log_junior_event(
                            junior="riya",
                            event_type="security_issue",
                            detail=f"{block.input.get('file')}:{block.input.get('line')} — {block.input.get('note', '')[:100]}",
                            project="Project Beta",
                        )

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })

                messages.append({"role": "user", "content": tool_results})

        # Extract final text
        final_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                final_text = block.text
                break

        # Share with Orchestrator
        self.short_term.set("code_review_briefing", final_text)
        self.short_term.set("security_issues", security_issues)

        self.long_term.log_event(
            category="code_review",
            summary=f"Reviewed PRs. {len(review_comments)} comment(s), {len(security_issues)} security issue(s).",
            metadata={"security_issues": security_issues, "total_comments": len(review_comments)},
        )

        return {
            "agent": self.name,
            "briefing": final_text,
            "security_issues": security_issues,
            "total_comments": len(review_comments),
        }
