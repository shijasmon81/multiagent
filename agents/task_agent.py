"""
TASK AGENT
----------
Specialist agent for managing junior developers.
Tracks tasks, detects blockers, unblocks juniors, and gives the
Orchestrator a status snapshot of the team.

Phase 3 additions:
  - Reads junior_history before acting: "Arjun has been blocked 3 times this week"
  - Writes events back to junior_history after acting: pattern builds over time
  - This cross-session awareness changes how the agent responds — repeated blockers
    get escalated, not just unblocked silently
"""

import json
import anthropic
from memory.short_term import ShortTermMemory
from memory.long_term import LongTermMemory
from tools.mock_gitlab import TASK_TOOLS, execute_task_tool
import config


class TaskAgent:
    def __init__(self, short_term: ShortTermMemory, long_term: LongTermMemory):
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.short_term = short_term
        self.long_term = long_term
        self.name = "TaskAgent"

    def run(self) -> dict:
        print(f"\n[{self.name}] Starting junior task review...")

        comms_briefing = self.short_term.get("comms_briefing", "")

        # Phase 3: pull cross-session history for each known junior
        arjun_history = self.long_term.get_junior_pattern_summary("arjun")
        riya_history = self.long_term.get_junior_pattern_summary("riya")

        messages = [
            {
                "role": "user",
                "content": (
                    "You are a task management assistant for a senior AI engineer "
                    "who manages junior developers across multiple projects.\n\n"
                    "Your job:\n"
                    "1. Use get_junior_tasks to see the full task board\n"
                    "2. Use get_blocked_juniors to find who is stuck\n"
                    "3. For each blocked junior, use unblock_junior with specific technical guidance\n"
                    "   — but consider their history: repeated blockers may need a pairing session,\n"
                    "     not just another written answer\n"
                    "4. Return a team status summary with:\n"
                    "   - Who is blocked and what guidance you sent\n"
                    "   - Who has tasks in review or in progress\n"
                    "   - Who has capacity\n"
                    "   - Pattern warnings (if someone keeps getting stuck on the same things)\n\n"
                    f"JUNIOR HISTORY FROM PAST SESSIONS:\n"
                    f"Arjun:\n{arjun_history}\n\n"
                    f"Riya:\n{riya_history}\n\n"
                    f"TODAY'S COMMS CONTEXT:\n{comms_briefing[:400]}"
                ),
            }
        ]

        pending_assignments = []

        while True:
            response = self.client.messages.create(
                model=config.MODEL,
                max_tokens=2048,
                tools=TASK_TOOLS,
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

                    print(f"[{self.name}] Tool call: {block.name}({json.dumps(block.input)})")

                    if block.name == "assign_task":
                        autonomy = config.AUTONOMY.get("assign_task", "confirm")
                        if autonomy == "confirm":
                            pending_assignments.append(block.input)
                            result = (
                                f"[PENDING APPROVAL] Task for {block.input.get('junior')} "
                                f"queued: {block.input.get('title')}"
                            )
                        else:
                            result = execute_task_tool(block.name, block.input)
                    else:
                        result = execute_task_tool(block.name, block.input)

                    # Phase 3: write events to junior history
                    if block.name == "unblock_junior":
                        junior = block.input.get("junior", "unknown")
                        self.long_term.log_junior_event(
                            junior=junior,
                            event_type="blocked",
                            detail=f"Blocked on task — guidance sent: {block.input.get('guidance', '')[:120]}",
                            project=None,
                        )

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })
                messages.append({"role": "user", "content": tool_results})

        final_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                final_text = block.text
                break

        self.short_term.set("task_briefing", final_text)
        self.short_term.set("pending_assignments", pending_assignments)

        self.long_term.log_event(
            category="task_review",
            summary=f"Task review complete. {len(pending_assignments)} assignment(s) pending approval.",
            metadata={"pending_assignments": pending_assignments},
        )

        return {
            "agent": self.name,
            "briefing": final_text,
            "pending_assignments": pending_assignments,
        }
