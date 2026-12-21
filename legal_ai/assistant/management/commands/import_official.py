"""Import a pinned, locally downloaded release. No URL input, network or private documents."""

from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from assistant.knowledge import OFFICIAL, ingest, connect, Problem, original


class Command(BaseCommand):
    help = "Check and index the official PDFs from a directory containing CODE.pdf files."

    def add_arguments(self, parser):
        parser.add_argument("directory", type=Path)
        parser.add_argument("--codes", nargs="+", choices=list(OFFICIAL))

    def handle(self, *args, **options):
        errors = []
        for key in options["codes"] or OFFICIAL:
            try:
                path = options["directory"] / (key + ".pdf")
                doc, created = ingest(path.read_bytes(), code=key)
                with connect() as db:
                    original(db, doc)
                    count = db.execute("SELECT count(*) FROM parts WHERE doc=?", (doc,)).fetchone()[
                        0
                    ]
                self.stdout.write(
                    f"{key} {'imported' if created else 'unchanged'} — {count} searchable passages"
                )
            except (OSError, Problem) as exc:
                errors.append(f"{key}: {exc}")
        if errors:
            raise CommandError(" / ".join(errors))
