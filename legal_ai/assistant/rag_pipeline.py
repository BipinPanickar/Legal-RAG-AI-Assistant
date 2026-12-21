"""Read-only legal research. No connection to private case records."""

from functools import lru_cache
from .case_classifier import classify_case
from .generation import simplify, SummaryUnavailable
from .retrieval import CRISIS, retrieve, is_urgent, normalize


class LegalRAG:
    def ask(self, query, *, use_ai=False, use_semantic=False):
        notes, mode, reason = retrieve(query, use_semantic)
        alert = CRISIS if is_urgent(normalize(query)) else ""
        result = dict(
            status="unsupported" if reason else "success",
            search=mode,
            sources=[n.public() for n in notes],
            notice=alert,
            ai_summary="",
            classification=None,
            answer=reason or "",
            warning="",
        )
        if reason:
            return result
        result["classification"] = classify_case(query)
        result["answer"] = "\n\n".join(
            f"[{i}] {n.title}\n{n.summary}" for i, n in enumerate(notes, 1)
        )
        if use_ai:
            try:
                result["ai_summary"] = simplify(notes[0])
            except SummaryUnavailable as exc:
                result.update(status="partial", warning=str(exc))
        return result


@lru_cache(maxsize=1)
def get_rag_instance():
    return LegalRAG()
