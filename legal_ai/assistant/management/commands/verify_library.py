"""Verify the stored release against the checked-in manifest, independently of any network."""

from django.core.management.base import BaseCommand, CommandError
from assistant.knowledge import OFFICIAL, connect, original, Problem, validate_source


class Command(BaseCommand):
    help = "Check SQLite consistency, original PDFs, provenance, page counts and active search coverage."

    def handle(self, *args, **options):
        release = set()
        pages = active = count = 0
        try:
            with connect(True) as db:
                if (
                    db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                    or db.execute("PRAGMA foreign_key_check").fetchall()
                ):
                    raise CommandError("SQLite integrity check failed.")
                db.execute("INSERT INTO lookup(lookup,rank) VALUES('integrity-check',1)")
                for item in db.execute(
                    "SELECT id,title,code,status,count,edition,digest FROM documents"
                ):
                    doc = item["id"]
                    original(db, doc)
                    all_pages = db.execute(
                        "SELECT page,content,method FROM pages WHERE doc=? ORDER BY page", (doc,)
                    ).fetchall()
                    if [p["page"] for p in all_pages] != list(range(1, item["count"] + 1)):
                        raise CommandError(f"Missing pages in document {doc}.")
                    if item["code"]:
                        manifest = OFFICIAL.get(item["code"])
                        if (
                            not manifest
                            or any(item[k] != manifest[k] for k in ("digest", "title"))
                            or item["edition"] != manifest["date"]
                        ):
                            raise CommandError(f"Source mismatch for document {doc}.")
                        validate_source(manifest, [(p["content"], p["method"]) for p in all_pages])
                        release.add(item["code"])
                    n, covered = db.execute(
                        "SELECT count(*),count(DISTINCT page) FROM parts WHERE doc=?", (doc,)
                    ).fetchone()
                    if item["status"] == "active":
                        if covered != item["count"]:
                            raise CommandError(f"Index coverage failed for document {doc}.")
                        active += 1
                        pages += covered
                        count += n
                    elif n:
                        raise CommandError(f"Inactive document {doc} has searchable rows.")
        except Problem as exc:
            raise CommandError(str(exc)) from None
        if release != set(OFFICIAL):
            raise CommandError("Missing sources: " + ", ".join(sorted(set(OFFICIAL) - release)))
        self.stdout.write(
            f"{len(release)} official PDFs verified. {active} active documents, {pages} pages, {count} passages."
        )
