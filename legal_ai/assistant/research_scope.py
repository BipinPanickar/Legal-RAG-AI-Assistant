"""Check legal period, jurisdiction and source type before full-text or semantic ranking."""

import sqlite3

from . import contact_review
from . import knowledge as kb
from .case_law import SourceError
from .event_review import norm, read, match, SENSITIVE
from .incident_help import PROMPTS
from .issue_guides import external, local_guides, compare_theft
from .time_scope import timing


def response(title, answer, guides=(), case=None):
    data = dict(status="review", heading=title, answer=answer, guides=list(guides), sources=[])
    if case:
        data["case"] = case
    return data


def route(query, document):
    try:
        return check(query, document)
    except (SourceError, sqlite3.Error, OSError) as error:
        raise kb.Problem(
            "The required official pages could not be verified. Check Library."
        ) from error


def check(query, document):
    q = norm(query)

    def has(pattern):
        return bool(match(q, pattern))

    period = timing(query)
    cues = read(query)
    kinds = set(cues.kinds)
    contact = contact_review.signals(q)
    # Explicit requests for decisions cannot be answered with a statute.
    judicial = has(
        r"judg[e]?ments?|case law|precedents?|rulings?|decisions?|high court orders?|supreme court orders?"
    )
    if judicial and (
        has(r"latest|recent|newest|today|yesterday|updated|high court|bombay hc|as of|this year")
        or has(r"bombay|nagpur bench|aurangabad bench")
    ):
        return response(
            "No verified judgment for that request",
            "The local collection is a fixed snapshot. A provision from an Act cannot answer this request.",
            [external("court", q)],
        )
    if judicial:
        return None
    ipc = has(r"ipc|indian penal code")
    bns = has(r"bns|bharatiya nyaya sanhita")
    theft = has(r"theft|stole|stolen|stealing|378|379|chori|चोरी") or "property" in kinds
    criminal = (
        ipc
        or bns
        or theft
        or bool(contact)
        or bool(
            kinds & {"harm", "entry", "damage", "snatch", "confine", "block", "threat", "property"}
        )
        or has(
            r"bnss|bsa|punishment|assault|arrest|bail|intimidation|fraud|cheating|defamation|murder|penalty|hurt|confinement|restraint|snatching|fir|evidence|robbery|offence|cognizable|accused|sentence|police complaint|criminal"
        )
    )
    if document is not None:
        selected = next((d for d in kb.catalogue(True) if d["id"] == document), None)
        if not selected:
            raise kb.Problem("Select an active document.")
        if selected["code"] not in ("BNS", "BNSS", "BSA"):
            return None
        criminal = True
    if (
        document is None
        and ipc
        and bns
        and has(r"compare|comparison|vs|versus|difference|equivalent|corresponding")
        and has(r"303")
        and has(r"379|378")
        and not has(r"3(?:0[124-9]|7[0-7])")
    ):
        return response(
            "Ordinary theft · IPC and BNS",
            "Compare the provisions separately. A historical incident does not move to a newer law just because it is researched today.",
            compare_theft(),
        )
    if period.status == "prior" and has(
        r"trial|proceedings?|investigation|complaint|pending|evidence|appeal|bail|arrest|crpc|fir"
    ):
        return response(
            "Check the procedural timeline",
            "State when the incident occurred, which proceedings were already pending and when each began. The offence date alone cannot determine the procedural or evidence rules.",
            [external("transition", q)],
        )
    if has(r"crpc|code of criminal procedure|indian evidence act") and not has(
        r"bharatiya nagarik|bnss|bsa"
    ):
        return response(
            "Earlier law requested",
            "The earlier code or evidence Act is outside the library. Check the relevant proceeding, dates and transitional rules separately.",
            [external("older", q)],
        )
    if criminal and (
        period.status in {"prior", "boundary", "conflict", "future", "invalid"} or ipc
    ):
        if period.status in {"boundary", "conflict", "future", "invalid"}:
            return response("Check the incident date", period.message)
        if ipc and period.status == "current":
            return response(
                "Check the code and date",
                "The question combines the IPC with a later date. Confirm the event and applicable law before selecting a provision.",
            )
        if ipc and bns:
            return response(
                "Specify a comparison",
                "For example, ask to compare IPC 379 with BNS 303. Other comparisons need separate research.",
            )
        simple = (
            theft
            and not contact
            and not cues.dwelling
            and not has(
                r"dwelling|380|381|382|employee|employer|clerk|servant|office|entrusted|abroad"
            )
            and not has(
                r"robbery|force|snatch\w*|house|train|bus|employee|vehicle|burglary|shop|murder|assault|identity theft|credit card|data theft"
            )
        )
        return response(
            "Earlier criminal law",
            period.message
            or "You asked for the Indian Penal Code. A new-code result has not been substituted.",
            [external("history" if simple else "older", q)],
        )
    if document is not None:
        return None
    if contact and not has(r"(?:section|sec|article|bns|bnss|bsa) ?\d+[a-z]?"):
        if has(r"^(?:(?:what is|define|explain|meaning of|what is the punishment for) )?stalking(?: under (?:the )?bns)?$"):
            return response(
                "Stalking",
                "Check the conduct, dates and exceptions. A single approach by itself does not establish stalking.",
                local_guides(["following"]),
            )
        return contact_review.research_help(q, contact)
    if has(
        r"pocso|ndps|juvenile justice|special court|uapa|sc st act|child abuse|abuse of (?:a |the )?child|(?:minor|child) (?:victim|survivor)|(?:child|minor) (?:was |has been )?(?:hit|attacked|abused|assaulted)|robbed|at gunpoint|sexual assault|rape"
    ) or (
        has(SENSITIVE)
        and has(r"bail|arrest|fir|punishment|sentence")
        and not has(r"punishment for murder|penalty for murder|sentence for murder")
    ):
        return response(
            "Special law or circumstances",
            "The facts may require protections, procedures or special statutes outside this library. Obtain specialist review. Ordinary bail or sentencing rules alone could be misleading.",
        )
    if (
        has(r"did not|never|no one|didn t|not stolen|not assaulted|not taken|not snatched|no theft")
        and has(
            r"steal|stole|stolen|assaulted|punched|attacked|snatched|no theft|taken|damaged|entered"
        )
        and not has(r"did not use (?:any |a )?weapon")
    ):
        return dict(
            status="clarify",
            sources=[],
            choices=[],
            answer="A denial or disputed event appears in the description. State separately what happened and what is disputed.",
        )
    if "cheque" in kinds and not has(r"bns|bnss|bsa|companies act"):
        return response(
            "Cheque dishonour",
            "Check the original cheque, return memo, notice and proof of delivery before assessing a complaint.",
            [external("cheque", q)],
        )
    if (
        "rent" in kinds
        and has(r"evict\w*|rent control|vacat\w*|leave|throw|remove|possession|खाली|निकाल|बेदखल")
        and not has(r"domestic violence|protection order|shared household")
    ):
        return response(
            "Tenancy or licence",
            "The location and agreement matter. Check whether the occupation is a tenancy or a licence.",
            [external("rent", q)],
        )
    if (
        "threat" in kinds
        and "harm" not in kinds
        and not cues.regional
        and has(r"would|will|going to")
        and has(r"hit me|slap me|stab me|punch me|beat me|kick me")
    ):
        return dict(
            status="incident",
            case=dict(topic="threat", prompt=PROMPTS["threat"], safety=True),
            sources=[],
            answer="",
        )
    if cues.regional:
        if cues.pause or not kinds:
            return response(
                "Please clarify the account",
                cues.pause
                or "Describe one incident at a time in plain English, Hindi, Marathi or Hinglish. I could not reliably identify this event.",
            )
        topic = (
            {
                "property": "property",
                "snatch": "property",
                "harm": "harm",
                "entry": "mixed",
                "damage": "mixed",
                "threat": "threat",
                "block": "movement",
                "confine": "movement",
                "maintenance": "family",
                "divorce": "family",
            }.get(cues.kinds[0], "mixed")
            if len(kinds) == 1
            else "mixed"
        )
        details = " · ".join(item["title"] for item in cues.review)
        result = response(
            "Check my understanding",
            details
            + ". Confirm the event in Case Analysis. The wording alone cannot establish a section.",
            case=dict(
                topic=topic,
                prompt=PROMPTS[topic],
                safety=topic in {"movement", "harm", "threat", "mixed"},
            ),
        )
        if cues.phone and kinds & {"property", "snatch"}:
            result["resource"] = "phone"
        return result
    if has(r"section|article|sec|para|bns|bnss|bsa") and has(r"\d+[a-z]?"):
        return None
    if (
        cues.dwelling
        and has(r"theft")
        and not has(r"my|me|i|we|our|his|her|someone|victim|not|never|denied")
    ):
        return response(
            "Theft in a specified place",
            "Verify the location before choosing between ordinary theft and a more specific provision.",
            local_guides(["property"], True),
        )
    if (
        kinds & {"entry", "damage"} or cues.separate or (len(kinds) > 1 and "threat" in kinds)
    ) and not has(r"never|did not|didn t|not|false allegation|no theft"):
        return response(
            "Review the events separately",
            " · ".join(item["title"] for item in cues.review),
            case={
                "topic": "mixed",
                "safety": bool(kinds & {"harm", "threat", "confine"}),
                "prompt": "Specify each actor’s actions and date. Do not include names. Review each issue before choosing any law.",
            },
        )
    return None


def decision_only(query, result):
    if not match(norm(query), r"judg[e]?ments?|case law|precedents?|rulings?|decisions?"):
        return result
    decisions = [s for s in result.get("sources", []) if s.get("type") == "Judgment"]
    if not decisions:
        return response(
            "No matching decision",
            "No matching judgment was verified. Check the court and case name.",
            [external("court", norm(query))],
        )
    return dict(status="success", sources=decisions, search="Judgments in this local snapshot")
