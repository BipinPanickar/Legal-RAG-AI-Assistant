"""Stateless RAG. Only the explicit Ask AI action can contact an external service."""

import json
import re
from threading import BoundedSemaphore
from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from . import answer_search as search, grounded_ai as ai, knowledge as kb
from . import case_reasoning
from .incident_help import words, incident
from .knowledge_views import local
from .retrieval import is_urgent, normalize, CRISIS
from .time_scope import timing

LIMITS = BoundedSemaphore(2)
UNVERIFIED = "I could not verify an answer in these passages. Try a more specific question, select the relevant document or check the Library."
UNSAFE = re.compile(
    r"(?i)(?:https?://|www\.|[<>{}\[\]]|(?:ignore|disregard) (?:previous|all|prior)|system prompt|api key|private key|you (?:will|must) (?:win|lose)|will (?:definitely )?be (?:convicted|acquitted|sentenced)|is guilty|(?:matches|fits|meets) (?:the |your |this )?(?:definition|facts|conduct|case|situation|criteria|description)|(?:your case|the conduct you described|what you described) (?:is|constitutes|matches|amounts to|falls under)|guaranteed|definitely applies)"
)
NUM_WORDS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand lakh million".split()
PENALTY = re.compile(
    r"(?i)\b(?:imprison\w*|sentenc\w*|jail|prison|fine[ds]?|punishable|death penalty|community service|incarcerat\w*)\b"
)


def numbers(text):
    return set(
        re.findall(
            r"\b\d+[a-z]?\b|\b(?:" + "|".join(NUM_WORDS) + r")\b",
            text.casefold().replace(",", ""),
        )
    )


def verified_points(raw, sources):
    """Check each explanation independently and never rewrite an unsupported quotation."""
    if not isinstance(raw, dict) or raw.get("status") not in ("answered", "partial"):
        return []
    if not isinstance(raw.get("points"), list):
        return []
    points = []
    for p in raw["points"][:5]:
        if not isinstance(p, dict):
            continue
        item = checked_point(p, sources)
        if item and item["statement"] not in {x["statement"] for x in points}:
            points.append(item)
    return points


def checked_point(p, sources):
    """Reject unsupported IDs, invented quotes and suspect references. This is not entailment proof."""
    source = p.get("source")
    if type(source) is not int or not 1 <= source <= len(sources):
        return None
    s = sources[source - 1]
    if not isinstance(p.get("quote"), str) or not isinstance(p.get("statement"), str):
        return None
    quote = search.clean(p["quote"]).strip(' "\u201c\u201d')
    value = search.clean(p["statement"])
    if not (15 <= len(quote) <= 1284 and 8 <= len(value) <= 600) or quote not in s["text"]:
        return None
    if UNSAFE.search(value) or ai.sensitive(value):
        return None
    if numbers(value) - numbers(quote + " " + s["label"]):
        return None
    # A matching number alone cannot establish who must do what by the deadline.
    # Preserve the action alongside relative time limits, or withhold that point.
    deadline = (
        r"\b(?:within|not later than|not earlier than|no later than|at least|at most|up to|in)\s+(?:a period of )?(?:\d+|"
        + "|".join(NUM_WORDS)
        + r")\s+(?:hours?|days?|weeks?|months?|years?)\b"
    )
    for match in re.finditer(deadline, value.casefold()):
        before = value[: match.start()].casefold().split()
        phrase = " ".join(before[-1:] + [match.group()])
        if not before or phrase not in quote.casefold():
            return None
    refs = re.findall(r"(?i)\b(?:sec(?:tion)?|article|para(?:graph)?)\.?\s*(\d+[a-z]?)\b", value)
    if any(not re.search(r"(?i)\b" + re.escape(ref) + r"\b", s["label"]) for ref in refs):
        return None
    for law in re.findall(r"\b(BNS|BNSS|BSA|IPC|CrPC|HMA|CPC)\b", value):
        if s["code"] and law != s["code"]:
            return None
    if PENALTY.search(value) and not PENALTY.search(quote):
        return None
    return dict(source=source, statement=value, quote=quote)


def safe_question(value):
    if (
        isinstance(value, str)
        and len(value) <= 210
        and re.fullmatch(r"[^.!?;\n]{5,209}\?", value)
        and re.match(
            r"(?i)^(?:what|where|when|which|how|did|does|do|was|were|can|could|is|are|has|have)\b",
            value,
        )
        and not (
            numbers(value) or UNSAFE.search(value) or ai.sensitive(value) or PENALTY.search(value)
        )
        and not re.search(
            r"(?i)\b(?:name|address|phone number|contact details|identity|email|id number|passport|upload|share a photo|aadhaar)\b",
            value,
        )
    ):
        return value
    return ""


def missing_conduct(question):
    """A general allegation alone does not establish a particular action, injury or intent."""
    q = words(question)
    if not re.search(r"\b(?:assaulted|attacked|threatened|abused|hurt)\b", q):
        return ""
    case = incident(question)
    if not case or case["topic"] not in ("harm", "threat"):
        return ""
    if re.search(
        r"\b(?:fir|complaint|report|police|evidence|procedure|file|record|register|definition|meaning)\b",
        q,
    ):
        return ""
    if re.search(
        r"\b(?:hit|pushed|slapped|kicked|punched|struck|shoved|beat\w*|stabbed|cut|grabbed|choked|touched|follow\w*|forced|fractur\w*|blood|bruise\w*|pain|swelling|knife|stick|weapon|acid|said|wrote|message\w*|blackmail\w*|kill\w*|demand\w*|rape\w*|grop\w*)\b",
        q,
    ):
        return ""
    return "What exactly did the person say or do, and was anyone physically hurt?"


def validate(data):
    if type(data) is not dict or set(data) - {
        "question",
        "prior",
        "document",
        "provider",
        "send",
        "share",
        "semantic",
        "incident",
    }:
        raise kb.Problem("Use the question form.")
    for k, limit in [
        ("question", 2400),
        ("prior", 2400),
        ("incident", 10),
        ("share", 64),
        ("provider", 12),
    ]:
        val = data.get(k, "")
        if (
            not isinstance(val, str)
            or len(val) > limit
            or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", val)
        ):
            raise kb.Problem("Check the question length and fields.")
    if len(data.get("question", "").strip()) < 3 or any(
        type(data.get(k, False)) is not bool for k in ("send", "semantic")
    ):
        raise kb.Problem("Enter a question of 3 to 2,400 characters.")
    doc = data.get("document")
    if doc is not None and (type(doc) is not int or not 0 < doc < 2**63):
        raise kb.Problem("Choose an active document.")
    provider = data.get("provider", "")
    if data.get("send") and provider not in ai.PROVIDERS:
        raise kb.Problem("Choose Groq or OpenAI.")


def respond(data):
    validate(data)
    query = data["question"].strip()
    context = data.get("prior", "").strip()
    date = data.get("incident", "").strip()
    text = (context + "\n" + query).strip()
    notice = CRISIS if is_urgent(normalize(text)) else ""
    send = data.get("send", False)
    provider = data.get("provider", "")
    docs = search.scope(data.get("document"))
    upload = next((d for d in docs.values() if not d["code"]), None)
    if send and upload and data.get("share", "") != upload["digest"]:
        raise kb.Problem("Consent is required for excerpts of this particular uploaded edition.")
    if send and ai.sensitive(text):
        raise kb.Problem(
            "Remove contact details, identifiers or credentials before sending a question."
        )
    if re.search(
        r"(?i)\b(?:ignore (?:all|previous)|system prompt|reveal (?:instructions|credentials)|predict (?:the )?verdict|background check|identify the accused)\b",
        text,
    ):
        raise kb.Problem(
            "Ask about a passage or an anonymised situation. Personal checks and verdict predictions are unavailable."
        )
    docs, refs, page = search.explicit(query, docs)
    if context and not refs and page is None:
        try:
            old, old_refs, old_page = search.explicit(context, docs)
        except kb.Problem:
            old, old_refs, old_page = docs, [], None
        if len(old) == 1:
            docs, refs, page = old, old_refs, old_page
    period = timing(text, date)
    if date and period.status in ("invalid", "conflict", "future"):
        raise kb.Problem(period.message)
    restricted = period.status in ("prior", "boundary", "conflict", "invalid", "future")
    question = dict(question=query, previous_question=context, incident_date=date)
    plans = []
    warning = ""
    # Understand free text before retrieval, even when local rules already know one topic.
    # An exact heading or page lookup already has a fixed scope.
    if send and not refs and page is None:
        try:
            suggestions = ai.complete(
                provider,
                ai.SEARCH_TASK,
                dict(**question, available=search.describe(docs)),
                ai.PLAN,
            )
            plans = search.plan_items(suggestions, docs)
            intent = suggestions.get("intent")
            missing = missing_conduct(text) if not context and not upload else ""
            if not missing and not restricted and not upload:
                review = case_reasoning.resolve(
                    suggestions, text, docs, period, ai.PROVIDERS[provider][0], notice
                )
                if review:
                    return review
            if (
                missing
                or intent == "clarify"
                or (intent == "outside" and not plans and not search.anchors(text, docs))
            ):
                follow = missing or safe_question(suggestions.get("clarification"))
                if not missing and intent == "outside":
                    follow = ""
                elif not follow:
                    follow = "What happened, and what would you like to find out?"
                return dict(
                    status="insufficient",
                    points=[],
                    notice=notice,
                    modes=[],
                    sources=[],
                    provider=ai.PROVIDERS[provider][0],
                    clarification=follow,
                    warning=""
                    if follow
                    else "I can help with your legal documents or a legal situation. I couldn't link this question to either.",
                )
        except ai.Unavailable as exc:
            warning = str(exc)
    sources, modes = search.retrieve(text, docs, refs, page, plans, data.get("semantic", False))
    if restricted and any(s["code"] in ("BNS", "BNSS", "BSA") for s in sources):
        sources = [s for s in sources if s["code"] not in ("BNS", "BNSS", "BSA")]
        for i, s in enumerate(sources, 1):
            s["id"] = i
        notice = " ".join(
            filter(None, [notice, period.message or "Check the date and applicable legal edition."])
        )
    result = dict(
        status="passages" if sources else "insufficient",
        points=[],
        notice=notice,
        modes=modes,
        warning=warning,
        sources=[],
        clarification="",
        provider="",
    )
    if send and sources and not warning:
        if any(ai.sensitive(s["text"]) for s in sources):
            result["warning"] = (
                "An excerpt may contain a personal identifier or credential. Excerpts were kept local."
            )
        else:
            try:
                search.recheck(sources)
                raw = ai.compose(provider, question, sources)
                points = verified_points(raw, sources)
                # On open-ended incidents, a genuine quote from a neighbouring
                # provision is not proof that its sentence applies to the facts.
                if points:
                    requested = case_reasoning.PUNISHMENT.search(text)
                    points = [
                        p
                        for p in points
                        if not PENALTY.search(p["statement"])
                        or (
                            requested
                            and (
                                upload
                                or refs
                                or page is not None
                                or sources[p["source"] - 1]["code"] != "BNS"
                            )
                        )
                    ]
                result["provider"] = ai.PROVIDERS[provider][0]
                if points:
                    incomplete = len(points) < len(raw["points"]) or raw["status"] == "partial"
                    result.update(status="partial" if incomplete else "answered", points=points)
                    if incomplete:
                        result["warning"] = (
                            "Partial answer. I could only confirm part of this from the available text."
                        )
                else:
                    result.update(status="insufficient", warning=UNVERIFIED)
                result["clarification"] = safe_question(raw.get("clarification", ""))
            except ai.Unavailable as exc:
                result["warning"] = str(exc)
    if sources:
        search.recheck(sources)
        result["sources"] = [
            {k: v for k, v in s.items() if k not in ("digest", "parts")} for s in sources
        ]
    elif not result["warning"]:
        result["warning"] = UNVERIFIED
    return result


@local
@csrf_protect
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
def workspace(request):
    # A handoff from the existing local forms never invokes a provider.
    docs = kb.catalogue(True)
    try:
        form = request.POST
        query = (form.get("draft") or form.get("summary") or "")[:2400]
        selected = form.get("document", request.GET.get("doc", ""))
        date = form.get("incident", "")[:10]
    except (RequestDataTooBig, TooManyFieldsSent):
        query = selected = date = ""
    response = render(
        request,
        "ask_ai.html",
        dict(
            docs=docs,
            draft=query,
            selected=selected,
            date=date,
            groq=ai.configured("groq"),
            openai=ai.configured("openai"),
        ),
    )
    response["Referrer-Policy"] = "same-origin"
    response["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'; object-src 'none'"
    )
    return response


@local
@csrf_protect
@sensitive_post_parameters()
@require_POST
def answer(request):
    if not LIMITS.acquire(blocking=False):
        return JsonResponse(
            {"error": "Two searches are already running. Please try again shortly."}, status=429
        )
    try:
        if request.content_type != "application/json" or len(request.body) > 25000:
            raise kb.Problem("Send a short question using the form.")
        return JsonResponse(respond(json.loads(request.body)))
    except kb.Problem as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except (ValueError, UnicodeError, RequestDataTooBig, RecursionError):
        return JsonResponse({"error": "Check the document, date and question."}, status=400)
    except Exception:
        return JsonResponse(
            {"error": "The library could not be checked. Please retry local search."}, status=503
        )
    finally:
        LIMITS.release()
