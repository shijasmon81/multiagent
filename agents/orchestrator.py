"""
ORCHESTRATOR AGENT
------------------
Phase 4 additions:
  1. LLM Router — Claude decides which agents to run (replaces keyword matching)
  2. Parallel execution — CommsAgent runs while memory is preloaded
  3. Real integrations — agents pick up live data when credentials are set
"""

import json
import anthropic
from concurrent.futures import ThreadPoolExecutor, as_completed
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown

from memory.short_term import ShortTermMemory
from memory.long_term import LongTermMemory
from memory.vector_store import VectorStore
from agents.comms_agent import CommsAgent
from agents.task_agent import TaskAgent
from agents.code_review_agent import CodeReviewAgent
from agents.meeting_agent import MeetingAgent
import config

console = Console()


class Orchestrator:
    def __init__(self):
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.short_term = ShortTermMemory()
        self.long_term = LongTermMemory()
        self.vector_store = VectorStore()
        self._seed_history_if_empty()

    def run_daily_briefing(self) -> None:
        console.print(Panel(
            "[bold cyan]AI Engineer Daily Briefing[/bold cyan]\n"
            "[dim]Multi-Agent System — Phase 4[/dim]",
            expand=False
        ))

        results = {}

        # ---------------------------------------------------------------
        # STEP 1: Communication triage — always runs first
        # ---------------------------------------------------------------
        console.print("\n[bold yellow]Step 1:[/bold yellow] Communication Triage")
        comms_agent = CommsAgent(self.short_term, self.long_term)
        results["comms"] = comms_agent.run()

        # ---------------------------------------------------------------
        # STEP 2: LLM Router — Claude decides which agents run next
        #
        # KEY CONCEPT: Instead of brittle keyword matching, we pass the
        # comms briefing to Claude and ask it to decide. Claude returns
        # a structured JSON list of agents to run and why.
        # This makes routing robust to phrasing changes and new signals.
        # ---------------------------------------------------------------
        console.print("\n[bold yellow]Step 2:[/bold yellow] LLM Routing Decision")
        routing = self._llm_route(results["comms"]["briefing"])
        console.print(f"  [dim]Router decision: {routing}[/dim]")

        # ---------------------------------------------------------------
        # STEP 3: Run specialist agents based on routing decision
        # Parallel execution: if both TaskAgent and CodeReviewAgent are
        # needed, run them simultaneously in a thread pool.
        # ---------------------------------------------------------------
        agents_to_run = routing.get("agents", [])

        if len(agents_to_run) > 1:
            console.print(f"\n[bold yellow]Step 3:[/bold yellow] Running {len(agents_to_run)} agents in parallel")
            results.update(self._run_parallel(agents_to_run))
        elif agents_to_run:
            console.print(f"\n[bold yellow]Step 3:[/bold yellow] Running {agents_to_run[0]}")
            results.update(self._run_sequential(agents_to_run))
        else:
            console.print("\n[dim]Step 3: Router found no specialist agents needed.[/dim]")

        # Human-in-the-loop: task assignment approvals
        if "tasks" in results:
            pending = results["tasks"].get("pending_assignments", [])
            if pending:
                console.print(f"\n[bold yellow]⏸  {len(pending)} task assignment(s) need your approval.[/bold yellow]")
                for a in pending:
                    console.print(
                        f"  Assign to [cyan]{a['junior']}[/cyan]: "
                        f"[white]{a['title']}[/white] (due {a.get('due_date', '?')})"
                    )
                answer = input("\nApprove all? (y/n): ")
                if answer.strip().lower() == "y":
                    console.print("[green]Approved.[/green]")
                    self.long_term.log_event("task_assignment", f"Approved {len(pending)} assignments.", {"assignments": pending})

        # Security escalation
        if "code_review" in results:
            security = results["code_review"].get("security_issues", [])
            if security:
                console.print(f"\n[bold red]🔒 {len(security)} security issue(s) found — manual review required.[/bold red]")
                self.long_term.log_project_event("Project Beta", "incident", f"{len(security)} security issues in MR. Blocked.")

        # ---------------------------------------------------------------
        # STEP 4: Meeting prep — always runs last (uses all prior context)
        # ---------------------------------------------------------------
        console.print("\n[bold yellow]Step 4:[/bold yellow] Meeting Preparation")
        meeting_agent = MeetingAgent(self.short_term, self.long_term, self.vector_store)
        results["meetings"] = meeting_agent.run()

        # ---------------------------------------------------------------
        # Final synthesis
        # ---------------------------------------------------------------
        console.print("\n[bold yellow]Synthesizing...[/bold yellow]")
        summary = self._synthesize_all(results)

        console.print(Panel(
            Markdown(summary),
            title="[bold green]Your Daily Briefing[/bold green]",
            border_style="green",
        ))

        self.vector_store.store(
            category="daily_briefing",
            content=summary,
            metadata={"date": "2026-05-10", "agents_run": list(results.keys())},
        )
        self.long_term.log_event("daily_briefing", "Phase 4 briefing complete.", {"agents_run": list(results.keys())})

        console.print(
            "\n[dim]Session complete. Agents: "
            + ", ".join(results.keys())
            + ". Memory persisted.[/dim]"
        )

    # -----------------------------------------------------------------------
    # LLM ROUTER
    # The key upgrade from Phase 3: Claude reads the comms briefing and
    # returns a JSON object deciding which specialists to invoke.
    # -----------------------------------------------------------------------

    def _llm_route(self, comms_briefing: str) -> dict:
        """
        Ask Claude to decide which specialist agents are needed.
        Returns: {"agents": ["task", "code_review"], "reasoning": "..."}

        WHY THIS IS BETTER THAN KEYWORD MATCHING:
          Keywords miss: "please look at my changes" (no "mr !" or "review")
          Keywords over-trigger: any message containing "review" as a word
          Claude understands intent, not just presence of specific strings.
        """
        response = self.client.messages.create(
            model=config.MODEL,
            max_tokens=256,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "You are a routing agent. Based on this communication briefing, "
                        "decide which specialist agents should run next.\n\n"
                        "Available agents:\n"
                        "  - task: manage junior developer tasks and blockers\n"
                        "  - code_review: review open GitLab MRs from juniors\n\n"
                        "Rules:\n"
                        "  - Include 'task' if there are junior developers with questions, blockers, or task updates\n"
                        "  - Include 'code_review' if there are open MRs waiting for review\n"
                        "  - Return ONLY valid JSON, no other text\n\n"
                        'Example: {"agents": ["task", "code_review"], "reasoning": "Arjun is blocked, Riya has an open MR"}\n\n'
                        f"BRIEFING:\n{comms_briefing}"
                    ),
                }
            ],
        )

        try:
            text = response.content[0].text.strip()
            # Strip markdown code fences if Claude wrapped the JSON
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            return json.loads(text)
        except (json.JSONDecodeError, IndexError):
            # Safe fallback if Claude returns unexpected format
            return {"agents": ["task", "code_review"], "reasoning": "Router parse error — running all agents"}

    # -----------------------------------------------------------------------
    # Parallel execution using ThreadPoolExecutor
    #
    # KEY CONCEPT: Each agent is independent after CommsAgent writes its
    # briefing to short_term memory. TaskAgent and CodeReviewAgent both read
    # short_term["comms_briefing"] but don't write to the same keys, so they
    # can run concurrently without race conditions.
    # -----------------------------------------------------------------------

    def _run_parallel(self, agents: list[str]) -> dict:
        results = {}
        agent_map = {
            "task": lambda: TaskAgent(self.short_term, self.long_term).run(),
            "code_review": lambda: CodeReviewAgent(self.short_term, self.long_term).run(),
        }

        with ThreadPoolExecutor(max_workers=len(agents)) as pool:
            futures = {
                pool.submit(agent_map[name]): name
                for name in agents
                if name in agent_map
            }
            for future in as_completed(futures):
                name = futures[future]
                try:
                    results[name if name != "code_review" else "code_review"] = future.result()
                    console.print(f"  [green]✓[/green] {name} complete")
                except Exception as e:
                    console.print(f"  [red]✗[/red] {name} failed: {e}")

        # Map agent names to result keys
        mapped = {}
        if "task" in results:
            mapped["tasks"] = results["task"]
        if "code_review" in results:
            mapped["code_review"] = results["code_review"]
        return mapped

    def _run_sequential(self, agents: list[str]) -> dict:
        results = {}
        if "task" in agents:
            results["tasks"] = TaskAgent(self.short_term, self.long_term).run()
        if "code_review" in agents:
            results["code_review"] = CodeReviewAgent(self.short_term, self.long_term).run()
        return results

    # -----------------------------------------------------------------------
    # Final synthesis
    # -----------------------------------------------------------------------

    def _synthesize_all(self, results: dict) -> str:
        parts = []
        if "comms" in results:
            parts.append(f"## Communications\n{results['comms']['briefing']}")
        if "tasks" in results:
            parts.append(f"## Team Status\n{results['tasks']['briefing']}")
        if "code_review" in results:
            parts.append(f"## Code Review\n{results['code_review']['briefing']}")
        if "meetings" in results:
            parts.append(f"## Meeting Prep\n{results['meetings']['briefing']}")

        response = self.client.messages.create(
            model=config.MODEL,
            max_tokens=1500,
            messages=[{
                "role": "user",
                "content": (
                    "Summarize this daily briefing for a senior AI engineer. "
                    "Tight, actionable, readable in 90 seconds. Markdown:\n\n"
                    "## 🔴 Urgent\n## 👥 Team Status\n## 🔍 Code Review\n"
                    "## 📅 Meetings Today\n## 📋 Low Priority\n## ✅ Top 5 Actions\n\n"
                    "Actions ordered by urgency. Name people, MR numbers, endpoints.\n\n"
                    f"REPORTS:\n{chr(10).join(parts)}"
                ),
            }],
        )
        return response.content[0].text

    # -----------------------------------------------------------------------
    # Seed history
    # -----------------------------------------------------------------------

    def _seed_history_if_empty(self) -> None:
        if self.long_term.recall("history_seeded"):
            return
        for junior, event_type, detail, project in [
            ("arjun", "blocked", "Stuck on async data fetching patterns", "Project Alpha"),
            ("arjun", "blocked", "Confused about pandas groupby with multi-index", "Project Alpha"),
            ("riya", "security_issue", "String concatenation in SQL query on search endpoint", "Project Beta"),
            ("riya", "mr_rejected", "MR !38 — missing input validation on API endpoint", "Project Beta"),
            ("riya", "mr_approved", "MR !35 — clean pagination logic", "Project Beta"),
        ]:
            self.long_term.log_junior_event(junior, event_type, detail, project)

        for project, event_type, detail in [
            ("Project Beta", "incident", "Payment outage Apr 15 — unhandled exception in auth middleware"),
            ("Project Beta", "client_feedback", "Client startup.io requested post-mortem and 30-day SLA"),
            ("Project Alpha", "client_feedback", "Client TechCorp concerned about dashboard load times"),
            ("Project Alpha", "open_item", "Benchmark /analytics endpoint latency — committed to client"),
        ]:
            self.long_term.log_project_event(project, event_type, detail)

        self.vector_store.store(
            category="meeting_brief",
            content="Project Alpha sprint review Apr 26: Client expressed dashboard performance concerns. Committed to optimizing /analytics queries. Arjun to prototype lazy-loading. Next review May 10.",
            metadata={"date": "2026-04-26"},
        )
        self.vector_store.store(
            category="incident",
            content="Project Beta payment outage Apr 15: Auth middleware unhandled exception. Riya assigned to fix. Client startup.io escalated.",
            metadata={"date": "2026-04-15"},
        )
        self.long_term.remember("history_seeded", True)
        print("[Orchestrator] Historical context seeded.")
