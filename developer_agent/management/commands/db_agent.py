import os

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Run a developer-only LangChain SQL database agent."

    def add_arguments(self, parser):
        parser.add_argument(
            "prompt",
            nargs="*",
            help="Optional one-shot prompt. Without this, the command starts an interactive shell.",
        )

    def handle(self, *args, **options):
        if not os.getenv("GOOGLE_API_KEY") and not os.getenv("GEMINI_API_KEY"):
            raise CommandError("GOOGLE_API_KEY or GEMINI_API_KEY is required to run db_agent.")

        from developer_agent.agent import MODEL_NAME, build_developer_sql_agent

        agent = build_developer_sql_agent()
        prompt_parts = options.get("prompt") or []

        self.stdout.write(
            self.style.WARNING(
                f"Developer SQL agent started with {MODEL_NAME}. Mutating SQL requires typing EXECUTE."
            )
        )

        if prompt_parts:
            self._run_prompt(agent, " ".join(prompt_parts))
            return

        self.stdout.write("Type a database prompt, or type exit/quit to stop.")
        while True:
            prompt = input("db-agent> ").strip()
            if prompt.lower() in {"exit", "quit"}:
                return
            if not prompt:
                continue
            self._run_prompt(agent, prompt)

    def _run_prompt(self, agent, prompt):
        events = agent.stream(
            {"messages": [("user", prompt)]},
            stream_mode="values",
        )
        last_message = None
        for event in events:
            messages = event.get("messages") or []
            if messages:
                last_message = messages[-1]

        if last_message is None:
            self.stdout.write("No response returned.")
            return

        content = getattr(last_message, "content", last_message)
        self.stdout.write(str(content))
