"""
Entry point. Run this each morning to get your daily briefing.

  python main.py
"""

from agents.orchestrator import Orchestrator


def main():
    orchestrator = Orchestrator()
    orchestrator.run_daily_briefing()


if __name__ == "__main__":
    main()
