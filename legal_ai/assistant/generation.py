"""Summarise approved public notes or authenticated library passages only."""

import json
import re

from .config import GROQ_MODEL, setting
from .library import NOTES, ACTS

FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "public_note",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"summary": {"type": "string"}},
            "additionalProperties": False,
            "required": ["summary"],
        },
    },
}

INSTRUCTIONS = (
    "Explain only the supplied public statutory note in simple Indian English. "
    "Write one or two short neutral sentences. Preserve restrictions, uncertainty, names of roles "
    "and time conditions. Do not add examples, advice, legal citations, numbers, procedures, "
    "names or any other facts. Do not mention the citation, article or section number. "
    "No markdown. The app displays citations separately."
)


class SummaryUnavailable(Exception):
    """Safe public error, without request or account information."""


def validate(raw, note):
    result = json.loads(raw)
    if not isinstance(result, dict) or set(result) != {"summary"}:
        raise ValueError
    summary = result["summary"]
    if not isinstance(summary, str) or not 25 <= len(summary.strip()) <= 550:
        raise ValueError
    if re.search(
        r"[<>#\[\]{}*]|https?:|\b(?:s(?:ec(?:tion)?)?\.?\s*\d|ipc|bns|bnss|guaranteed|must file|you should|shall definitely|penalty|jail|imprisonment|subsection|article|act of \d)",
        summary,
        re.I,
    ):
        raise ValueError
    if set(re.findall(r"\d+", summary)) - set(re.findall(r"\d+", note.summary)):
        raise ValueError
    return " ".join(summary.split())


def simplify(note):
    if note not in NOTES:
        raise SummaryUnavailable("Only public library notes can be summarised.")
    return request_summary(note, "\n".join((ACTS[note.act][0], note.title, note.summary)))


def explain_public_passage(hit):
    """Only an actual, active release passage is eligible. Never send the question or a judgment."""
    from types import SimpleNamespace
    from .knowledge import OFFICIAL, connect, original

    meta = OFFICIAL.get(hit["code"])
    unavailable = (
        "AI summaries are limited to verified government legislation. This result stays local."
    )
    if not meta or meta["kind"] not in {"Constitution", "Legislation"}:
        raise SummaryUnavailable(unavailable)
    with connect() as db:
        source = db.execute(
            """SELECT p.body FROM parts p JOIN documents d ON d.id=p.doc
            WHERE p.doc=? AND p.page=? AND p.body=? AND d.code=? AND d.digest=? AND d.status='active'""",
            (hit["doc"], hit["page"], hit["body"], hit["code"], meta["digest"]),
        ).fetchone()
        if not source:
            raise SummaryUnavailable(unavailable)
        original(db, hit["doc"])
    return request_summary(
        SimpleNamespace(summary=source["body"]), meta["title"] + "\n" + source["body"]
    )


def request_summary(note, content):
    key = setting("GROQ_API_KEY")
    if not key:
        raise SummaryUnavailable("Groq is not configured. Showing the local note.")
    try:
        from groq import Groq

        # Only curated public strings. Never send the user text, identities or records.
        with Groq(
            api_key=key, base_url="https://api.groq.com", max_retries=0, timeout=18.0
        ) as client:
            reply = client.chat.completions.create(
                model=GROQ_MODEL,
                temperature=0,
                max_completion_tokens=900,
                messages=[
                    {"role": "system", "content": INSTRUCTIONS},
                    {"role": "user", "content": content},
                ],
                response_format=FORMAT,
                reasoning_effort="low",
            )
        choice = reply.choices[0]
        if choice.finish_reason != "stop":
            raise ValueError
        return validate(choice.message.content, note)
    except (ValueError, KeyError, IndexError, AttributeError, TypeError):
        raise SummaryUnavailable(
            "The AI response could not be verified. Showing the local note."
        ) from None
    except Exception as exc:
        message = {
            401: "Groq authentication failed.",
            403: "Groq access denied.",
            404: "The configured Groq model is unavailable.",
            429: "Groq request limit reached.",
        }.get(getattr(exc, "status_code", None), "Groq is temporarily unavailable.")
        raise SummaryUnavailable(message + " Showing the local note.") from None
