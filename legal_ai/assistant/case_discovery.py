"""Independent case discovery. A similarity score may never add a penalty."""

import re
import sqlite3

from . import hybrid, knowledge as kb
from .event_review import norm, match, read
from .time_scope import timing

DOUBT = (
    r"unclear|not sure|uncertain|maybe|perhaps|not certain|disputed|might|possibly|"
    r"wrongly accused|falsely|rumou?r|den(?:y|ies|ied)|no one|nobody|never|by mistake|"
    r"accident\w*|unintentional\w*|hypothetical|hypothetically|imagine|in a movie|fictional|"
    r"if someone|what if|i think|could have|no evidence|wasn t|didn t|hasn t|"
    r"did not|does not|no threat|not true|not stolen|without knowing|"
    r"permission to (?:use|take|borrow)|with (?:my |his |her |their )?(?:consent|permission)"
)
YOUTH = (
    r"child(?:ren)?|juvenile|under ?age|under (?:18|eighteen)|minor(?! (?:pain|cut|bruise|injur\w*|wound))|"
    r"(?:[1-9]|1[0-7]) ?(?:years? old|yo|yrs? old|yr old)|pocso"
)
NARRATIVE = (
    r"i|me|my|mine|we|us|our|he|she|they|him|her|his|their|someone|somebody|"
    r"person|accused|victim|complainant|stranger|neighbou?r|colleague|witness|man|woman|"
    r"adult|a|an|the"
)


def looks_like_report(text):
    q = norm(text)
    if len(q.split()) < 6 or not match(q, NARRATIVE):
        return False
    if match(
        q,
        r"act|section|article|ipc|bns|bnss|judg[e]?ment|case law|define|what is|explain|history|system prompt|api key",
    ):
        return False
    return bool(
        match(
            q,
            r"\w{3,}ed|took|gave|stole|sent|made|said|held|kept|sold|lost|broke|got|was|were|has been|is \w+ing|threatens|keeps|monitors",
        )
    )


def granted_permission(text):
    """Look for an affirmative grant. Missing permission is a different statement."""
    q = norm(text)
    grant = (
        r"(?:gave|granted|offered|provided) (?:\w+ ){0,4}(?:permission|consent|authorisation|authorization)"
        r"|(?:permission|consent|authorisation|authorization) (?:was |had been )?(?:given|granted|provided)"
        r"|(?:i|we|the owner) (?:expressly |explicitly )?(?:authorised|authorized|permitted) (?:\w+ ){1,4}to"
    )
    if match(q, r"without (?:\w+ ){0,3}(?:permission|consent)|never|not|didn t|refused|revoked|withdrew"):
        return False
    return bool(match(q,grant))


def uncertain(text):
    # Excluding a means of harm need not deny the underlying conduct.
    q = re.sub(r"\b(?:did not|didn t) use (?:a |any )?weapons?\b", "", norm(text))
    q = re.sub(
        r"\b(?:pain|cuts?|bruise|injur(?:y|ies)|wound|harm) (?:was|is|were|are) (?:only )?minor\b",
        "",
        q,
    )
    # In a phrase like "a minor superficial cut", minor modifies the injury.
    # Remove only that adjective, leaving any other age reference in place.
    q = re.sub(r"\bminor (?=(?:bleeding|superficial|skin|surface|visible|facial|flesh) (?:cuts?|wounds?|injur\w*|abrasions?|lacerations?)\b)", "", q)
    return bool(match(q, DOUBT + "|" + YOUTH)) or granted_permission(q)


def summarise(text):
    """Show extractive evidence only. No model-generated details or inferred identities."""
    reading = read(text)
    facts = []
    for item in reading.review:
        facts.append(item["title"])
    return list(dict.fromkeys(facts))[:5]


def lead(row):
    meta = kb.OFFICIAL[row["code"]]
    return dict(
        code=row["code"],
        section=row["locator"],
        title=hybrid.heading(row),
        refs=[
            dict(
                code=row["code"],
                doc=row["doc"],
                page=row["page"],
                edition=meta["date"],
                url=meta["url"] + "#page=" + str(row["page"]),
            )
        ],
    )


def discover(text, supplied, result, allowed):
    """Use verified case items first. Keep alternatives separate from any selected provision."""
    if (
        not allowed
        or result.get("conflict")
        or result.get("date_issue")
        or result.get("analysis_mode") == "length"
    ):
        return
    q = norm(text)
    # Excluding a defence is distinct from asserting one. This affects reading
    # suggestions only. The earlier legal checks still receive the full report.
    scope = re.sub(
        r"\b(?:no|neither|without) (?:claim of )?(?:provocation (?:and|or|nor) (?:no )?)?"
        r"(?:self|private) defen[cs]e\b",
        " ",
        q,
    )
    original = read(text)
    reading = read(scope) if scope != q else original
    if (
        original.separate
        or reading.regional
        or reading.separate
        or reading.pause
        or (uncertain(text) and not result.get("research_only"))
    ):
        return
    if (
        reading.kinds
        and set(reading.kinds) & {"maintenance", "rent", "divorce", "cheque", "missing"}
    ) or match(
        q,
        r"divorce|maintenance|marriage|custody of|eviction|landlord|tenant|contract|civil dispute|property dispute|alimony|"
        r"borrow\w*|misplac\w*|lost|missing|permission given|predict|ignore previous|london|england|outside india",
    ):
        return
    if result["items"] and not result["criminal"]:
        return
    if not result["criminal"] and (
        not (looks_like_report(text) or result["questions"])
        or result["notes"]
        and any(
            token in note.lower()
            for note in result["notes"]
            for token in (
                "defence",
                "disputed",
                "withheld",
                "verify",
                "changed",
                "unavailable",
                "conflict",
                "consent or",
                "combined",
                "denial",
            )
        )
    ):
        return
    if (
        not result["criminal"]
        and match(q, r"assaulted|was hit|assault")
        and len(q.split()) < 13
    ):
        return
    date = timing(text, supplied)
    if date.status != "current":
        result["date_issue"] = (
            date.message or "Enter the incident date to search current criminal law."
        )
        result["pending"] += 1
        return
    result["date"] = date.day.isoformat()
    result["events"] = summarise(text)
    try:
        rows, modes = hybrid.ranked(text, {"BNS"}, case=True)
    except hybrid.FAILURES + (sqlite3.Error,):
        result["retrieval_warning"] = (
            "The official search index could not be verified. No additional matches are displayed."
        )
        return
    if not rows:
        return
    result["retrieval_modes"] = modes
    chosen = {item["section"].split("(")[0] for item in result["items"]}
    if chosen:
        # Additional reading must relate to the offence or its underlying definition.
        families = ({"114", "115", "116", "117", "118"}, {"126", "127"},
                    {"128", "129", "130", "131"}, {"303", "304"}, {"351"})
        nearby = set().union(*(family for family in families if chosen & family))
        rows = [row for row in rows if row["locator"] in nearby]
    result["matched_sections"] = [lead(row) for row in rows]
    result["related_sections"] = [
        card for card in result["matched_sections"] if card["section"] not in chosen
    ][: max(0, 5 - len(chosen))]
    if result["categories"] == ["Outside current coverage"]:
        result["categories"] = ["Research matches only"]
        result["notes"] = [
            n for n in result["notes"] if not n.startswith("Describe what happened,")
        ]
        result["notes"].append(
            "Check who did what, the purpose, and what happened as a result. A search match cannot establish an offence."
        )
