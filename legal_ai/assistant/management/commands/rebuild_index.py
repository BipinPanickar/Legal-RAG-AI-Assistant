from django.core.management.base import BaseCommand
from assistant.vectors import load_encoder, rebuild, semantic, VECTOR_PATH, NOTES


class Command(BaseCommand):
    requires_system_checks = []
    help = "Rebuild and verify the local section index with the cached MiniLM model."

    def handle(self, *args, **options):
        encoder = load_encoder()
        rebuild(encoder)
        import faiss
        from assistant.vectors import encode, read_matrix, TEXTS

        idx = faiss.IndexFlatIP(384)
        idx.add(read_matrix(VECTOR_PATH))
        _, matches = idx.search(encode(encoder, TEXTS), 1)
        if list(matches[:, 0]) != list(range(len(NOTES))):
            raise ValueError("Section identity check failed")
        self.stdout.write(f"Verified {len(NOTES)} section vectors in {VECTOR_PATH.name}")
        semantic.encoder, semantic.index = encoder, idx
        for q in [
            "Who can file a domestic violence complaint?",
            "What is mutual consent divorce?",
            "How do I register a Hindu marriage?",
        ]:
            scores = semantic.scores(q)
            top = max(scores, key=scores.get)
            self.stdout.write(f"{q} -> {top.act} {top.section} {scores[top]:.3f}")
