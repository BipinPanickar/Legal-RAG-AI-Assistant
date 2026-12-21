from django.core.management.base import BaseCommand, CommandError
from assistant.config import GROQ_MODEL
from assistant.rag_pipeline import get_rag_instance


class Command(BaseCommand):
    help = "Make one real Groq request with the public note for section 12."

    def handle(self, *args, **options):
        result = get_rag_instance().ask("Who can file a domestic violence complaint?", use_ai=True)
        if (
            not result["ai_summary"]
            or result["status"] != "success"
            or result["sources"][0]["section"] != "12"
        ):
            raise CommandError(result["warning"] or "The summary check failed.")
        self.stdout.write(f"Groq OK ({GROQ_MODEL}) · DV section 12")
        self.stdout.write(result["ai_summary"])
