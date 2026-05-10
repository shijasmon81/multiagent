"""
SHORT-TERM MEMORY
-----------------
Lives only for the duration of one session (one run of the orchestrator).
Stores the conversation history that gets passed to Claude on every API call.
This is what lets Claude "remember" what it already processed earlier in the same session.

Think of it like RAM — fast, immediately accessible, gone when the process ends.
"""


class ShortTermMemory:
    def __init__(self):
        # The message list Claude expects: [{"role": "user"|"assistant", "content": "..."}]
        self._messages: list[dict] = []
        # Quick-access store for structured facts discovered this session
        self._context: dict = {}

    def add_message(self, role: str, content: str) -> None:
        self._messages.append({"role": role, "content": content})

    def get_messages(self) -> list[dict]:
        return self._messages.copy()

    def set(self, key: str, value) -> None:
        self._context[key] = value

    def get(self, key: str, default=None):
        return self._context.get(key, default)

    def snapshot(self) -> dict:
        return dict(self._context)

    def clear(self) -> None:
        self._messages.clear()
        self._context.clear()
