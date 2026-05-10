import os
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MODEL = "claude-sonnet-4-6"

# Autonomy levels — controls whether agents act or ask for approval
AUTONOMY = {
    "summarize": "auto",       # always run without asking
    "flag_urgent": "auto",     # always run without asking
    "draft_reply": "confirm",  # ask before drafting a response
    "send_reply": "confirm",   # always ask before sending anything
    "assign_task": "confirm",  # ask before assigning to a junior
}
