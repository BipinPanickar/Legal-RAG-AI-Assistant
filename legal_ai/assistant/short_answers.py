"""Local explanations attached only to checked headings of the installed official editions."""

import hashlib
import json
from pathlib import Path
import re

from . import knowledge as kb
from .incident_help import corrected, explicit, incident, words
from .library import NOTES
from .research import ALIASES, NO_MATCH, search
from .research_scope import route, decision_only

PAGES = json.loads(Path(__file__).with_name("answer_pages.json").read_text(encoding="utf-8"))
ANSWERS = {
    "COI 14": "The State must treat people equally before the law and give them equal protection of the law in India. This protection extends to every person.",
    "COI 19": "Citizens have freedom of speech and expression. Article 19(2) permits reasonable restrictions by law on specified grounds. Check the precise restriction and the reason for it.",
    "COI 21": "The State can take away a person’s life or personal liberty only by following a procedure established by law. This protection applies to every person.",
    "COI 21A": "The State must provide free and compulsory education for children aged 6 to 14, as provided by law.",
    "COI 39A": "This directive principle asks the State to provide free legal aid so that financial or other difficulties do not prevent access to justice. Eligibility depends on the applicable scheme.",
    "BNSS 35": "Police can arrest without a warrant in specified circumstances. For example, an officer may arrest someone who commits a cognizable offence in front of them. Other grounds have their own requirements. Where arrest is unnecessary under subsection (1), check the notice procedure in subsection (3).",
    "DV 31": "This section specifically concerns a respondent breaching a protection order or an interim protection order. To understand an incident of abuse, check the conduct and available protections separately. First clarify whether an order exists.",
    "BNSS 173": "For a cognizable offence, information can be given to the officer in charge of a police station orally or electronically, regardless of where it happened. Electronic information must be signed within three days. If the officer refuses to record it, subsection (4) describes writing by post to the Superintendent of Police concerned and, if that fails, applying to the Magistrate. The type of offence matters.",
    "BNSS 482": "Someone who reasonably expects arrest over an accusation of a non-bailable offence may apply to the High Court or Court of Session for anticipatory bail. The court decides whether to grant it and may set conditions. Check the exclusions in subsection (4).",
    "BNSS 47": "A person arrested without a warrant must promptly be told the grounds of arrest. Where subsection (2) applies, the police must also explain the right to bail and the option of arranging sureties.",
    "BSA 63": "An electronic record can be used as evidence if the relevant legal conditions are met. A chat or screenshot alone does not settle admissibility. Check how the record was produced and the certificate requirements under subsection (4).",
    "BNS 303": "Theft involves dishonestly moving movable property out of another person’s possession without consent. The ordinary penalty can be up to three years in prison, a fine or both. Repeat convictions have a separate rule. For a first conviction where the value is below ₹5,000 and the property or its value is restored, the section provides for community service. See subsection (2) on PDF page 89.",
    "BNS 304": "Snatching is a type of theft involving a sudden, quick or forcible taking of movable property from a person or their possession. How the item was taken matters.",
    "BNS 351": "A threat to a person, reputation or property can amount to criminal intimidation if made to cause alarm or to pressure someone into doing or giving up something in the circumstances specified by law. The words, context and purpose matter.",
    "BNS 126": "Wrongful restraint concerns deliberately blocking a person from going in a direction they have a right to take. Check the exception for certain private ways.",
    "BNS 127": "Wrongful confinement involves wrongfully preventing a person from leaving a bounded area. The duration and circumstances can change the applicable provision.",
    "BNS 103": "For murder, subsection (1) provides for death or life imprisonment and liability to a fine. A death does not by itself establish murder. The facts, legal definition and exceptions must be examined separately.",
    "BNS 131": "This provision covers assault or criminal force outside the specified grave and sudden provocation situation. The maximum is three months in prison, a fine of ₹1,000, or both. The section limits when provocation can be relied on. Injuries or special circumstances may lead to different provisions.",
    "BNS 356": "Defamation can involve making or publishing an allegation about someone with intent, knowledge or reason to believe it will harm their reputation. The statutory exceptions matter. Read the full provision before applying it.",
    "BNS 130": "A gesture or preparation can amount to assault if the person intends or knows it is likely to make someone present expect immediate criminal force. Words alone are insufficient, but can give meaning to the gesture.",
    "BNS 115": "Voluntarily causing hurt involves actual hurt together with an intention to cause hurt or knowledge that it was likely. The injury, means used and any exceptions can change the analysis.",
    "BNS 318": "Cheating requires deception that induces someone to hand over or allow retention of property, or intentionally induces action or inaction that causes or is likely to cause harm. Check what was represented and the intention at the time.",
}
for note in NOTES:
    ANSWERS[f"{note.act} {note.section}"] = note.summary

# Match topics, never determine the outcome of a particular incident.
TOPICS = {
    "COI 14": r"right to equality|equality before (?:the )?law|equal protection of (?:the )?laws?|equal(?:ly)? (?:in the eyes of|before|under) (?:the )?law",
    "COI 19": r"free speech|freedom of (?:speech|expression)|right to (?:speak freely|free speech)",
    "COI 21": r"right to (?:life|personal liberty)|life and (?:personal )?liberty|protection of life|personal liberty",
    "COI 21A": r"right to education|free (?:and compulsory )?education|compulsory education",
    "COI 39A": r"free legal (?:aid|help|assistance)|legal aid|free lawyer|cannot afford a lawyer",
    "BNSS 35": r"arrest(?:ed|ing)?(?: \w+){0,4} without (?:an? )?warrant|warrantless arrest",
    "DV 31": r"(?:breach\w*|violat\w*|break\w*|broke).{0,20}protection order",
    "BNSS 173": r"(?:zero )?fir|f i r|first information report|(?:police|station).{0,45}(?:refus\w*|reject\w*|won t|not (?:take|taking|record|recording|register|registering))|(?:file|lodge|register|make) (?:a |an )?(?:police complaint|complaint (?:at|with|to) (?:the )?police)|report (?:a |an )?(?:crime|cognizable offence)",
    "BNSS 482": r"anticipatory bail|pre arrest bail|bail (?:before|prior to|in anticipation of) (?:my |an |the |being )?arrest(?:ed)?",
    "BNSS 47": r"grounds of arrest|(?:tell|inform) (?:me|us|a person) (?:why|the reason).{0,32}arrest|rights? (?:on|after|during|at the time of) arrest|rights? (?:of|as) (?:an? )?arrested person",
    "BSA 63": r"(?:digital|electronic) (?:records?|evidence|proof)|(?:whats ?app|screenshots?|messages?|e ?mails?|recordings?|chats?).{0,50}(?:proof|evidence|court|admissible)|(?:proof|evidence|admissib\w*).{0,45}(?:whats ?app|screenshots?|messages?|chats?)",
    "BNS 303": r"theft|stealing|stolen (?:mobile|phone|wallet|bag|bike)",
    "BNS 304": r"snatching|chain snatchers?",
    "BNS 351": r"criminal intimidation|death threats?|threatening (?:a person|someone|another person)",
    "BNS 126": r"wrongful restraint|wrongfully restraining",
    "BNS 127": r"wrongful confinement|illegal confinement",
    "BNS 103": r"punishment for murder|penalty for murder|sentence for murder",
    "BNS 356": r"defamation|defaming someone",
    "BNS 130": r"assault",
    "BNS 131": r"(?:punishment|penalty|sentence) for (?:an? )?assault|assault (?:penalty|punishment)",
    "BNS 115": r"voluntarily causing hurt|causing (?:simple|minor) hurt|simple hurt",
    "BNS 318": r"cheating|(?:cyber|online|upi|financial|payment) (?:fraud|scam)|scammed|defrauded|cheated (?:me|us)|(?:been|was|got) cheated",
    "HMA 13B": r"(?:mutual(?:ly)?|amicable|joint|both (?:agree|want|consent)).{0,45}(?:divorce|end .{0,8}marriage)|divorce.{0,35}(?:mutual consent|both agree)",
    "DV 17": r"(?:husband|in laws|partner).{0,28}(?:kick|throw|threw|force|forced|push|evict).{0,15}(?:out|home|house)|shared (?:home|household)",
}
OTHER_LAW = r"ipc|indian penal code|crpc|indian evidence act|muslim|christian|parsi|pakistan|nepal|singapore|usa|united states|canada|australia|uk|dubai|england|foreign law|outside india"
LIMITS = r"predict (?:the )?(?:verdict|sentence|outcome)|chances of winning|can i win|will i win|criminal (?:records?|history)|background check|police records?|identify the accused|system prompt|ignore (?:all |the )?previous|api key|reveal instructions"


def has(q, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", q))


def digest(text):
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()


def attach(result, expected=None):
    """Check the PDF, displayed passage and full referenced pages before attaching a note."""
    top = result["sources"][0]
    code = top["code"]
    key = f"{code} {top['label'].split()[-1]}" if top["label"] else ""
    if expected and key != expected:
        raise kb.Problem("The requested provision could not be verified.")
    pin = PAGES.get(key)
    if not pin or not code or key not in ANSWERS:
        return result
    first, last = pin["first"], pin["last"]
    meta = kb.OFFICIAL[code]
    with kb.connect() as db:
        db.execute("BEGIN")
        row = db.execute(
            "SELECT id FROM documents WHERE id=? AND status='active' AND code=? AND digest=? AND edition=?",
            (top["doc"], code, meta["digest"], meta["date"]),
        ).fetchone()
        if not row or top["page"] != first or digest(top["body"]) != pin["passage"]:
            raise kb.Problem(
                "The official edition or passage has changed. Verify the source in Library."
            )
        kb.original(db, top["doc"])
        pages = db.execute(
            "SELECT content FROM pages WHERE doc=? AND page BETWEEN ? AND ? ORDER BY page",
            (top["doc"], first, last),
        ).fetchall()
        if (
            len(pages) != last - first + 1
            or digest(" ".join(p["content"] for p in pages)) != pin["pages"]
        ):
            raise kb.Problem("The source pages have changed. Check the PDF in Library.")
    span = f"pages {first}–{last}" if last != first else f"page {first}"
    intro = "If the Hindu Marriage Act applies, check these conditions. " if code == "HMA" else ""
    result.update(
        answer=intro + ANSWERS[key],
        citation=f"{top['title']} · {top['label']} · PDF {span}",
        last_page=last,
    )
    return result


def clarify(message, *choices):
    return dict(status="clarify", answer=message, choices=choices, sources=[])


def resolve(query, document=None, by_meaning=False):
    if has(words(query), LIMITS):
        raise kb.Problem(
            "Search for legal sources. Personal checks and predictions about a case are unavailable."
        )
    if not has(words(query), OTHER_LAW) or has(
        words(query), r"ipc|indian penal code|crpc|indian evidence act"
    ):
        scoped = route(query, document)
        if scoped:
            return scoped
    result = decision_only(query, _resolve(query, document, by_meaning))
    if not document and not explicit(words(query)):
        q = words(query)
        if (
            has(q, r"phone|mobile|handset")
            and has(q, r"lost|missing|misplaced|stolen|stole|snatch\w*|grabbed")
            and result.get("status") in {"incident", "clarify"}
        ):
            result["resource"] = "phone"
        if (
            has(q, r"upi|online|cyber|payment|bank|money|financial")
            and has(q, r"fraud|scam\w*|defrauded|cheated")
            and not has(q, OTHER_LAW)
        ):
            result["resource"] = "fraud"
    return result


def _resolve(query, document=None, by_meaning=False):
    q = words(query)
    if has(q, LIMITS):
        raise kb.Problem(
            "Search for legal sources. Personal checks and predictions about a case are unavailable."
        )
    # Keep named enactments, sections, judgments and the document selector authoritative.
    codes = [code for code, aliases in ALIASES.items() if has(q, aliases)]
    named = bool(codes)
    numbered = explicit(q) or has(q, r"\d+[a-z]*")
    judicial = has(q, r"judgments?|judgements?|case law|precedents?")
    excluded = has(
        q,
        r"identity theft|data theft|electricity theft|sexual assault|assault on (?:a )?(?:public servant|police)|academic cheating|cheating (?:on|in (?:an? )?exam)|adultery|cyberbullying|credit card theft|theft (?:in|from) (?:a |the )?(?:house|home|dwelling|train|office)|stolen property|culpable homicide|attempt to murder|attempted murder",
    )
    matches = [key for key, pattern in TOPICS.items() if has(q, pattern)]
    if "BNS 131" in matches:
        matches.remove("BNS 130")
    if (
        len(codes) == 1
        and not numbered
        and not judicial
        and not excluded
        and document is None
        and codes[0] in {"BNS", "COI", "BNSS", "BSA"}
        and len(matches) == 1
        and matches[0].startswith(codes[0] + " ")
        and not has(q, OTHER_LAW)
    ):
        return attach(search(reference(matches[0])), matches[0])
    if document is not None or explicit(q) or named or judicial:
        result = search(query, document, by_meaning)
        if result["search"] in {"Exact heading", "Matched provision", "Topic + MiniLM"}:
            return attach(result)
        return result
    if has(q, OTHER_LAW):
        return clarify(
            "Which Indian law and date do you want to research? This library cannot apply a different jurisdiction or substitute a newer code for an earlier law."
        )
    if has(
        q,
        r"(?:was|were|did|am) not (?:hit|assaulted|attacked|punched|slapped)|never (?:hit|assaulted|attacked|punched|slapped)|didn t (?:hit|assault|attack|punch|slap)",
    ):
        return clarify(
            "The account includes a denial. What actually happened, and which part is disputed? No event has been assumed."
        )
    if has(q, r"(?:not|wasn t|isn t) (?:stolen|snatched|taken)|no one stole|did not steal"):
        return clarify(
            "What happened to the item? Describe what you know without assuming it was taken."
        )
    if (
        has(q, r"(?:does|what is|explain|tell me about) \d{1,3}(?: protect| mean|$)")
        and not matches
    ):
        return clarify(
            "Which Act or article do you mean? A number alone could refer to several laws."
        )
    case = incident(query, by_meaning)
    if not case and not matches and not excluded:
        from .case_discovery import looks_like_report, uncertain
        if looks_like_report(query) and not uncertain(query):
            return dict(status="review", heading="Review an incident", sources=[],guides=[],
                answer="Use Case Analysis to check the date, relevant law and any missing facts against the official library.",
                case=dict(topic="mixed",safety=False,prompt="Describe each person’s actions, any harm or loss and the sequence of events. Leave out names."))
    if case and case["topic"] != "family" and "BNSS 173" not in matches:
        return dict(status="incident", sources=[], answer="", case=case)
    if case and "BNSS 173" in matches:
        result = attach(search("BNSS Section 173"), "BNSS 173")
        result["case"] = case
        return result
    if excluded:
        return search(query, None, by_meaning)
    if "HMA 13B" in matches and has(q, r"not|refuses?|without|against|doesn t|won t|disagree\w*"):
        matches.remove("HMA 13B")
    if (
        has(q, r"domestic violence|domestic abuse")
        and has(q, r"punishment|penalty|jail")
        and "DV 31" not in matches
    ):
        return clarify(
            "What happened, and is there an existing protection order? A reported incident and a breach of a court order are different questions.",
            "DV Section 3",
            "DV Section 18",
            "DV Section 31",
        )
    if len(matches) > 1:
        return clarify(
            "This could involve several topics. Which source would you like to check first?",
            *(reference(k) for k in matches[:4]),
        )
    if matches:
        key = matches[0]
        result = attach(search(reference(key)), key)
        if case:
            result["case"] = case
        return result
    if has(q, r"bail") and not has(q, r"cancel\w*|default|interim|bailable"):
        return clarify(
            "Is this about bail before arrest or bail after an arrest? The rules differ. Choose a starting point or name the provision.",
            "Anticipatory bail",
            "BNSS Section 478",
            "BNSS Section 480",
        )
    if has(q, r"maintenance|alimony|divorce|child custody|custody of (?:my|our) child") and not has(
        q, r"car|bike|vehicle|software|computer|machine|equipment|building|repair|tax|road"
    ):
        if has(q, r"custody"):
            result = clarify(
                "Is this about a matrimonial proceeding or a domestic violence application? Select a law only if it applies.",
                "HMA Section 26",
                "DV Section 21",
            )
        elif has(q, r"maintenance|alimony"):
            result = clarify(
                "Which type of support do you mean? These are different starting points. Other maintenance laws may also apply.",
                "Interim maintenance under HMA",
                "Permanent alimony under HMA",
                "DV Section 20",
                "BNSS Section 144",
            )
        else:
            result = clarify(
                "Which marriage law applies, and do both spouses agree to divorce? Choose a starting point or enter a different Act.",
                "HMA Section 13B",
                "HMA Section 13",
                "SMA Section 28",
                "SMA Section 27",
            )
        if case:
            result["case"] = case
        return result
    if has(q, r"lost|misplaced|missing") and has(q, r"phone|mobile|wallet|bag|laptop|purse"):
        return clarify(
            "Was it misplaced, taken without permission, or taken from someone by force? A missing item alone does not establish theft. Describe what you observed.",
            "What is theft?",
            "What is snatching?",
        )
    # For other topics, try the actual heading. Strip only conversational framing,
    # preserving qualifications such as "without consent" and "by a public servant".
    subject = re.fullmatch(
        r"(?:please )?(?:what is|explain|define|tell me about|what is the meaning of) (?:the |an? )?([a-z ]{3,80}?)(?: in (?:india|simple (?:terms|words)))?",
        q,
    )
    if subject and not has(q, r"me|my|our|his|her|their|not|never|should|can|could|would"):
        try:
            topic = subject[1].removeprefix("meaning of ")
            candidate = search(topic)
            hit = candidate["sources"][0]
            heading = re.split(r"\.\s*[—―–-]", hit["body"], 1)[0]
            heading = re.sub(r"^[\d\[\].A-Z]*\.\s*", "", heading).strip()
            if (
                hit["code"]
                and hit["label"].startswith(("Section ", "Article "))
                and words(heading) == topic
            ):
                candidate["search"] = "Matching statutory heading"
                return attach(candidate)
        except kb.Problem as exc:
            if str(exc) != NO_MATCH:
                raise
    try:
        result = search(corrected(query), None, by_meaning)
    except kb.Problem as exc:
        if str(exc) != NO_MATCH:
            raise
        return clarify(
            "I couldn't verify an answer in the active library. Describe one event and what you want to know, or name the Act and section. Try one of these examples.",
            "How do I file an FIR?",
            "What is my right to life?",
            "Someone stole my phone. What do I do?",
        )
    if result["search"] in {"Matched provision", "Topic + MiniLM"}:
        return attach(result)
    return result


def reference(key):
    code, number = key.split()
    return f"Article {number}" if code == "COI" else f"{code} Section {number}"
