"""
COMMS AGENT
-----------
Specialist agent responsible for one domain: communication triage.
It reads emails and Slack, categorizes them, flags urgent items,
and returns a structured briefing to the Orchestrator.

KEY CONCEPT — Agentic loop with tool use:
  Claude doesn't just answer once. It goes in a loop:
    1. Claude reads the task
    2. Claude decides to call a tool (get_emails, get_slack_messages, etc.)
    3. We execute the tool and feed the result back to Claude
    4. Claude decides: call another tool? or produce a final answer?
  This loop runs until Claude says "I'm done" (stop_reason == "end_turn").

KEY CONCEPT — Function calling protocol:
  We pass Claude a list of tool definitions (COMMS_TOOLS).
  Claude returns tool_use blocks instead of text when it wants to call a tool.
  We execute the tool, return a tool_result block, and Claude continues.
"""

import json
import anthropic
from memory.short_term import ShortTermMemory
from memory.long_term import LongTermMemory
from tools.mock_data import COMMS_TOOLS, execute_tool
import config


class CommsAgent:
    def __init__(self, short_term: ShortTermMemory, long_term: LongTermMemory):
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.short_term = short_term
        self.long_term = long_term
        self.name = "CommsAgent"

    def run(self) -> dict:
        """
        Entry point called by the Orchestrator.
        Runs the agentic tool-use loop and returns a triage summary.
        """
        print(f"\n[{self.name}] Starting communication triage...")

        # Seed the conversation with our task instruction
        messages = [
            {
                "role": "user",
                "content": (
                    "You are a communication triage assistant for a senior AI engineer "
                    "who manages multiple projects and junior developers.\n\n"
                    "Your job:\n"
                    "1. Fetch all unread emails using get_emails\n"
                    "2. Fetch all unread Slack messages using get_slack_messages\n"
                    "3. Flag anything critical or urgent using flag_urgent\n"
                    "4. Mark each message as read after processing using mark_message_read\n"
                    "5. Return a structured briefing with these sections:\n"
                    "   - URGENT (needs immediate attention)\n"
                    "   - JUNIOR UPDATES (questions, PRs, blockers from juniors)\n"
                    "   - CLIENT MESSAGES (from clients)\n"
                    "   - LOW PRIORITY (can wait)\n\n"
                    "Be concise. Group by project where possible."
                ),
            }
        ]

        # ---------------------------------------------------------------
        # AGENTIC LOOP — runs until Claude stops calling tools
        # ---------------------------------------------------------------
        urgent_items = []

        while True:
            response = self.client.messages.create(
                model=config.MODEL,
                max_tokens=2048,
                tools=COMMS_TOOLS,
                messages=messages,
            )

            print(f"[{self.name}] Claude stop_reason: {response.stop_reason}")

            # Add Claude's response to the message history (short-term memory)
            messages.append({"role": "assistant", "content": response.content})

            # If Claude is done — no more tool calls
            if response.stop_reason == "end_turn":
                break

            # If Claude wants to call tools, execute them and feed results back
            if response.stop_reason == "tool_use":
                tool_results = []

                for block in response.content:
                    if block.type != "tool_use":
                        continue

                    print(f"[{self.name}] Tool call: {block.name}({json.dumps(block.input)})")

                    result = execute_tool(block.name, block.input)

                    # Track urgent flags in our short-term memory
                    if block.name == "flag_urgent":
                        urgent_items.append(block.input)

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    })

                # Feed all tool results back to Claude as a user turn
                messages.append({"role": "user", "content": tool_results})

        # ---------------------------------------------------------------
        # Extract the final text response from Claude
        # ---------------------------------------------------------------
        final_text = ""
        for block in response.content:
            if hasattr(block, "text"):
                final_text = block.text
                break

        # Store in short-term memory so the Orchestrator can access it
        self.short_term.set("comms_briefing", final_text)
        self.short_term.set("urgent_items", urgent_items)

        # Log to long-term memory — persists across sessions
        self.long_term.log_event(
            category="comms_triage",
            summary=f"Triaged communications. {len(urgent_items)} urgent item(s) flagged.",
            metadata={"urgent_items": urgent_items},
        )

        return {
            "agent": self.name,
            "briefing": final_text,
            "urgent_count": len(urgent_items),
        }
