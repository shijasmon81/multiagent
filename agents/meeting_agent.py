"""
MEETING AGENT
-------------
Prepares you for each meeting by pulling context from long-term memory:
past notes, open action items, client history, team status.
After the meeting it captures action items and stores them.

KEY CONCEPT — Long-term memory as agent context:
  Before every client meeting, the agent searches long-term memory for:
    - What did we promise last time?
    - What action items are still open?
    - Were there past incidents with this client?
    - What's the current team status on this project?
  This is the difference between an agent with memory and a stateless LLM —
  the agent KNOWS the history, not just the current session.

KEY CONCEPT — Vector store for semantic retrieval:
  "Find everything relevant to Project Alpha sprint review" is a semantic query.
  We search the vector store with that phrase and surface relevant past events
  even if they don't contain the exact words.
"""

import json
import anthropic
from memory.short_term import ShortTermMemory
from memory.long_term import LongTermMemory
from memory.vector_store import VectorStore
from tools.mock_calendar import CALENDAR_TOOLS, execute_calendar_tool
import config


class MeetingAgent:
    def __init__(self, short_term: ShortTermMemory, long_term: LongTermMemory, vector_store: VectorStore):
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.short_term = short_term
        self.long_term = long_term
        self.vector_store = vector_store
        self.name = "MeetingAgent"

    def run(self) -> dict:
        print(f"\n[{self.name}] Starting meeting preparation...")

        # Pull cross-session context from long-term memory and vector store
        memory_context = self._build_memory_context()

        # Pull team context from this session (written by TaskAgent and CodeReviewAgent)
        task_briefing = self.short_term.get("task_briefing", "")
        code_review_briefing = self.short_term.get("code_review_briefing", "")

        messages = [
            {
                "role": "user",
                "content": (
                    "You are preparing a senior AI engineer for their meetings today.\n\n"
                    "Your job:\n"
                    "1. Use get_upcoming_meetings to see what's on the calendar\n"
                    "2. Use get_past_meeting_notes to find relevant history for each meeting\n"
                    "3. Use get_open_action_items_from_meetings to surface outstanding commitments\n"
                    "4. For each meeting, produce a pre-meeting brief:\n"
                    "   - Context: what happened last time, open items, client sentiment\n"
                    "   - Watch-outs: things that could go wrong or need careful handling\n"
                    "   - Talking points: what to cover, what to avoid\n"
                    "5. Use log_meeting_action_item for any follow-ups already known before the meeting\n\n"
                    "Be specific and practical — the engineer reads this brief 10 minutes before the call.\n\n"
                    f"CROSS-SESSION MEMORY (from past days):\n{memory_context}\n\n"
                    f"TODAY'S TEAM STATUS:\n{task_briefing[:400]}\n\n"
                    f"TODAY'S CODE REVIEW:\n{code_review_briefing[:400]}"
                ),
            }
        ]

        action_items_logged = []

        # Agentic loop
        while True:
            response = self.client.messages.create(
                model=config.MODEL,
                max_tokens=3000,
                tools=CALENDAR_TOOLS,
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

                    print(f"[{self.name}] Tool call: {block.name}({json.dumps(block.input)[:100]}...)")
                    result = execute_calendar_tool(block.name, block.input)

                    if block.name == "log_meeting_action_item":
                        action_items_logged.append(block.input)
                        # Persist to long-term memory
                        self.long_term.add_action_item(
                            meeting=block.input.get("meeting_id", "unknown"),
                            owner=block.input.get("owner", "you"),
                            action=block.input.get("action", ""),
                            due_date=block.input.get("due_date"),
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

        # Store in vector store — searchable in future sessions
        self.vector_store.store(
            category="meeting_brief",
            content=final_text,
            metadata={"date": "2026-05-10", "action_items_count": len(action_items_logged)},
        )

        self.short_term.set("meeting_briefing", final_text)

        self.long_term.log_event(
            category="meeting_prep",
            summary=f"Meeting briefs prepared. {len(action_items_logged)} action item(s) pre-logged.",
            metadata={"action_items": action_items_logged},
        )

        return {
            "agent": self.name,
            "briefing": final_text,
            "action_items_logged": len(action_items_logged),
        }

    def _build_memory_context(self) -> str:
        """
        Pulls relevant context from long-term memory and vector store.
        This is what gives the agent cross-session awareness.
        """
        lines = []

        # 1. Search vector store for relevant past meeting content
        past_briefs = self.vector_store.search("sprint review client demo project alpha beta")
        if past_briefs:
            lines.append("Semantically relevant past records:")
            for doc in past_briefs[:2]:
                lines.append(f"  [{doc['created_at'][:10]}] {doc['content'][:200]}...")

        # 2. Open action items from long-term memory
        open_items = self.long_term.get_open_action_items()
        if open_items:
            lines.append(f"\nOpen action items ({len(open_items)} total):")
            for item in open_items[:5]:
                lines.append(f"  • [{item['owner']}] {item['action']} (due: {item.get('due_date', 'no date')})")

        # 3. Recent project events
        for project in ["Project Alpha", "Project Beta"]:
            history = self.long_term.get_project_history(project, limit=3)
            if history:
                lines.append(f"\n{project} recent events:")
                for h in history:
                    lines.append(f"  [{h['created_at'][:10]}] {h['event_type']}: {h['detail'][:100]}")

        return "\n".join(lines) if lines else "No prior session history found (first run)."
