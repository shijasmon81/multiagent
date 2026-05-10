"""
SLACK CLIENT
------------
Uses the official slack_sdk. Bot token gives read access to channels
the bot has been invited to.

SLACK API CONCEPTS:
  - Bot token (xoxb-...) is for bot actions — reading messages, posting
  - conversations.history API: fetch messages from a channel by ID
  - conversations.list API: list all channels the bot can see
  - users.info API: resolve user IDs to real names
  - Rate limits: Slack Tier 3 = 50 requests/min. We paginate carefully.

BOT SETUP (do this once):
  api.slack.com/apps → Create App → OAuth & Permissions → Bot Token Scopes:
    channels:history, channels:read, groups:history, users:read
  → Install to Workspace → copy Bot Token (xoxb-...)
  → In Slack: /invite @YourBot in each channel you want it to read
"""

import os
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError


class SlackClient:
    def __init__(self):
        token = os.getenv("SLACK_BOT_TOKEN")
        self.test_channel = os.getenv("SLACK_TEST_CHANNEL", "general")
        self.available = bool(token)
        self._user_cache: dict[str, str] = {}

        if self.available:
            try:
                self.client = WebClient(token=token)
                # Verify the token works
                result = self.client.auth_test()
                print(f"[SlackClient] Connected as @{result['user']} in {result['team']}")
            except SlackApiError as e:
                print(f"[SlackClient] Auth failed: {e.response['error']} — falling back to mock")
                self.available = False

    def get_recent_messages(self, channel_name: str = None, limit: int = 20) -> list[dict]:
        """
        Fetch recent messages from a channel.
        channel_name: without # prefix. Defaults to SLACK_TEST_CHANNEL env var.
        """
        if not self.available:
            return []
        try:
            channel_id = self._resolve_channel(channel_name or self.test_channel)
            if not channel_id:
                return []

            result = self.client.conversations_history(channel=channel_id, limit=limit)
            messages = []
            for msg in result.get("messages", []):
                # Skip bot messages and system messages
                if msg.get("subtype") or not msg.get("text"):
                    continue
                username = self._resolve_user(msg.get("user", "unknown"))
                messages.append({
                    "id": f"slack_{msg['ts'].replace('.', '_')}",
                    "channel": f"#{channel_name or self.test_channel}",
                    "from": username,
                    "message": msg["text"],
                    "received_at": msg["ts"],
                    "read": False,
                    "needs_response": self._looks_like_question(msg["text"]),
                })
            return messages
        except SlackApiError as e:
            print(f"[SlackClient] Error fetching messages: {e.response['error']}")
            return []

    def get_all_channels(self) -> list[dict]:
        """List all public channels the bot can see."""
        if not self.available:
            return []
        try:
            result = self.client.conversations_list(types="public_channel")
            return [
                {"id": c["id"], "name": c["name"], "num_members": c.get("num_members", 0)}
                for c in result.get("channels", [])
            ]
        except SlackApiError as e:
            print(f"[SlackClient] Error listing channels: {e.response['error']}")
            return []

    def post_message(self, channel_name: str, text: str) -> bool:
        """Post a message to a channel."""
        if not self.available:
            return False
        try:
            channel_id = self._resolve_channel(channel_name)
            if not channel_id:
                return False
            self.client.chat_postMessage(channel=channel_id, text=text)
            return True
        except SlackApiError as e:
            print(f"[SlackClient] Error posting message: {e.response['error']}")
            return False

    def _resolve_channel(self, name: str) -> str | None:
        """Convert channel name → channel ID."""
        clean = name.lstrip("#")
        try:
            result = self.client.conversations_list(types="public_channel,private_channel")
            for ch in result.get("channels", []):
                if ch["name"] == clean:
                    return ch["id"]
        except SlackApiError:
            pass
        return None

    def _resolve_user(self, user_id: str) -> str:
        """Convert Slack user ID (U...) → display name, with caching."""
        if user_id in self._user_cache:
            return self._user_cache[user_id]
        try:
            result = self.client.users_info(user=user_id)
            name = result["user"]["profile"].get("display_name") or result["user"]["real_name"]
            self._user_cache[user_id] = name
            return name
        except SlackApiError:
            return user_id

    def _looks_like_question(self, text: str) -> bool:
        signals = ["?", "help", "stuck", "blocked", "can you", "could you", "how do"]
        return any(s in text.lower() for s in signals)
