from django.core.management.base import BaseCommand
from assistant.official_index import build


class Command(BaseCommand):
    help = "Recreate the local numeric index and hash manifest from all verified official PDFs."

    def handle(self, *args, **options):
        build(self.stdout.write)
