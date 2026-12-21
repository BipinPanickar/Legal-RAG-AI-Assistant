"""Clarify following and physical contact locally. Never assign a charge or sentence."""

import sqlite3
from . import knowledge as kb
from .case_law import SourceError
from .event_review import match, norm, read
from .issue_guides import guide, link, local_guides
from .time_scope import timing

# Match a person, not e.g. "followed her instructions" or "touched her phone".
PERSON = (
    r"(?:me|us|him|her|them|(?:my|our|his|her) (?:friend|sister|daughter|wife|colleague)"
    r"|(?:a |an |the |that |this )?(?:\d{1,2} year old |minor |young |little |adult |underage )?(?:girl|woman|lady|boy|man|child|victim|minor))"
)
FOLLOW = (
    rf"(?:cyber ?)?stalk(?:er|ed|ing|s)?(?! (?:of|the prey|a deer|the deer|animals|the animal))|(?:follow(?:ing|ed|s)?|tail(?:ed|ing|s)?) {PERSON}"
    r"(?! (?:advice|lead|orders?|instructions?|directions?|example|account|channel|page|on instagram))"
    r"|(?:being|was|am|got) followed (?:home|by|from|every)"
    r"|(?:keeps?|kept|repeatedly) (?:approach(?:es|ing|ed)?|contact(?:ing|ed|s)?) (?:me|her|us) (?:even|despite|after)"
    r"|(?:monitor(?:s|ing|ed)?|track(?:s|ing|ed)?) (?:my|her) (?:e ?mails?|online activity|internet use|messages)"
)
TOUCH = (
    rf"(?:touch(?:ed|ing|es)?|grop(?:e|ed|ing|es)|molest(?:ed|ing|s)?) {PERSON}"
    r"(?! (?:phone|laptop|bag|car|bike|screen|heart|property|wallet|camera|purse|computer|belongings))"
    r"|(?:touch(?:ed|ing|es)?|grabbed|groped) (?:my|her|his) (?:arm|hand|wrist|shoulder|body|waist|chest|breasts?|thigh|back)"
    r"|(?:was|got|been|being) (?:inappropriately |forcibly )?(?:touched|groped|molested)"
    r"|(?:unwanted|unwelcome|inappropriate|bad) (?:physical contact|touch(?:ing)?)"
)
CHILD = (
    r"child|minor(?! (?:pain|injur\w*|bruise))|under ?(?:18|age|eighteen)|below (?:the age of )?(?:18|eighteen)"
    r"|juvenile|pocso|(?:[1-9]|1[0-7]) (?:years? old|yrs? old|yo|yr old|years? (?:girl|boy))"
    r"|(?:aged?|age is|she is|she was|he is|he was|i am|i was) (?:[1-9]|1[0-7])"
    r"|(?:1[0-7])(?:yo|yr|yrs)|(?:[1-9]|1[0-7]) ?y o|(?:girl|boy|aged|age) (?:[1-9]|1[0-7])|under eighteen|schoolgirl|schoolboy|(?:sixteen|seventeen|fifteen|fourteen|thirteen|twelve) years? old"
)
DISPUTED = (
    r"den(?:y|ied|ies)|never|did not|didn t|didnt|wasn t|was not|no one|no contact|no physical contact"
    r"|without touching|false accusation|false allegation|with (?:her |his |my )?(?:consent|permission)"
    r"|consensual|self defen[cs]e|private defen[cs]e|not sure|hypothetical|by accident|by mistake|accident\w*"
    r"|not (?:following|being followed|touch\w*|stalk\w*)|hasn t|haven t|not true|unintentional\w*"
)
PHOTO = "Keep the original photo private and unedited. Do not upload it here or publish it. A photo alone cannot establish what happened."
FOLLOW_ASK = "Did he follow her and repeatedly try to contact her after she made it clear she was not interested? Did he monitor her online activity?"
TOUCH_ASK = "Did physical contact actually happen, or was it only attempted? Was it unwanted? No intimate details are needed."
QUESTIONS = {
    "parties": (
        "Who was involved at the time?",
        (
            ("adults", "Adult man acting towards adult woman"),
            ("other", "Other adults"),
            ("child", "At least one person was under 18"),
        ),
    ),
    "pursuit": (
        "Did he follow her and repeatedly try to contact her despite clear disinterest, or monitor her electronic communications?",
        (
            (
                "repeat",
                "Repeated pursuit despite clear disinterest",
            ),
            (
                "online",
                "Monitoring of her online communications",
            ),
            ("single", "Only one approach, with no monitoring"),
            ("other", "Other circumstances"),
        ),
    ),
    "contact": (
        "What physical contact took place?",
        (
            ("actual", "Unwanted physical contact occurred"),
            ("attempt", "An attempt only, without contact"),
            ("none", "None, accidental or agreed contact"),
            ("unclear", "Accounts conflict"),
        ),
    ),
    "modesty": (
        "Did he assault her or use criminal force with the intention of outraging her modesty, or knowing that was likely? Leave open if unsure.",
        (("yes", "Yes"), ("no", "No")),
    ),
    "advance": (
        "Did the contact involve unwelcome advances of an explicitly sexual nature?",
        (("yes", "Yes"), ("no", "No")),
    ),
}


def signals(q):
    """q is normalised. A cue asks a question and never supplies an answer."""
    return tuple(
        key
        for key, pattern in (("following", FOLLOW), ("touch", TOUCH))
        if match(q, pattern)
    )


def issues(q, cues):
    result = []
    if "following" in cues:
        result.append(dict(kind="following", title="Possible stalking", ask=FOLLOW_ASK))
    if "touch" in cues:
        result.append(
            dict(kind="touch", title="Contact or attempted contact", ask=TOUCH_ASK)
        )
    if match(
        q, r"photos?|photographs?|pictures?|photographed|snapped a pic|took a pic"
    ):
        result.append(dict(kind="photo", title="Photograph", ask=PHOTO))
    return result


def child_guide():
    return guide(
        "Under 18 · Check child protection and reporting duties",
        "If the person affected was under 18, get specialist help. If you know of an offence under POCSO or have reason to fear one is likely, section 19 requires reporting to the Special Juvenile Police Unit or local police. Do not wait for this tool. Do not share identities here.",
        link(
            "POCSO Act · sections 2 and 19 · Bombay High Court",
            "https://bombayhighcourt.gov.in/bhc/libweb/legislation/actc/2012.32.pdf#page=9",
        ),
    )


def research_help(q, cues):
    checks = issues(q, cues)
    child = match(q, CHILD)
    title = (
        "Possible stalking and physical contact"
        if len(cues) == 2
        else checks[0]["title"]
    )
    answer = (
        "Check when this happened and whether anyone was under 18. One approach alone does not establish stalking."
        if "following" in cues
        else "Check the incident date, ages and what happened before drawing a conclusion."
    )
    if match(q, DISPUTED):
        title = "Clarify what happened"
        answer = "The account may describe a denial, accident or uncertainty. Which actions actually happened and which are disputed?"
    if checks[-1]["kind"] == "photo":
        answer += " " + PHOTO
    prompt = " ".join(part["ask"] for part in checks if part["kind"] != "photo")
    return dict(
        status="review",
        heading=title,
        answer=answer,
        sources=[],
        guides=[child_guide()] if child else [],
        case=dict(topic="mixed", safety=True, prompt=prompt),
    )


def explicit_topics(text, supplied, report):
    """Offer limited reading for clearly described conduct, without filling in answers."""
    q = norm(text)
    if not match(q,r"man|male") or not match(q,r"adult") or not match(q,r"woman|female|colleague|employee|worker"):
        return False
    keys=[]
    if match(q,r"criminal force|assaulted") and match(q, r"outrag\w* (?:the |her )?modesty"):
        keys.append("assault_woman")
    if match(q,r"(?:demand\w*|request\w*|ask\w* for) (?:for )?sexual favou?rs?"):
        keys.append("favour_request")
    monitor=match(q,r"monitor\w* (?:\w+ ){0,6}(?:e ?mails?|electronic communications|internet use|online activity)")
    pursuit=(match(q, FOLLOW) and match(q,r"repeatedly|again and again|every day|many times|kept (?:following|contacting)")
             and match(q,r"(?:tried|trying|attempted|attempts?) to (?:speak|talk|contact|meet)|contacted|messaged|called")
             and match(q,r"rejected|told (?:him|the man) to stop|disinterest|refused|not interested|told him to stay away"))
    if (monitor or pursuit) and match(q,r"woman|female") and not match(q,TOUCH):
        keys.append("following")
    if not keys:
        return False
    if match(q,CHILD) or report.answer("parties")=="child":
        report.category("Check age and specialist law")
        report.data["guides"]=[child_guide()]
        return True
    from .case_discovery import uncertain
    if report.answers or uncertain(q) or match(q, DISPUTED) or match(q,r"denial|disputed|not (?:a |an )?(?:demand\w*|request\w*|monitor\w*|assault\w*|us\w*)|maybe|uncertain|what if|consent\w*|lawful authority|sexual assault|rape|kidnap\w*|threaten\w*|attack\w*|injur\w*|weapon|knife") or read(text).separate:
        return False
    report.category("Research leads only")
    report.data["personal_incident"]=True
    period=timing(text,supplied)
    if period.status!="current":
        report.data["date_issue"]=period.message or "Enter the incident date to check the applicable law."
        return True
    report.data["date"]=period.day.isoformat()
    report.note("Verify ages, each person's actions and the context. These are reading suggestions based on the description. No punishment is assigned.")
    try:
        report.data["guides"]=local_guides(keys)
    except (SourceError,kb.Problem,sqlite3.Error,OSError):
        report.note("The official BNS pages could not be verified. Section suggestions are withheld.")
    return True


def review(text, supplied, report, cues, cleared):
    """Use only confirmed facts. Retain all existing screening and date restrictions."""
    q = norm(text)
    report.data.update(personal_incident=True, issues=issues(q, cues))
    if match(q, DISPUTED):
        report.data["issues"] = [
            item for item in report.data["issues"] if item["kind"] == "photo"
        ]
    report.category("Following or contact")
    if match(q, CHILD) or report.answer("parties") == "child":
        if not match(q, CHILD):
            report.ask("parties")
        report.data["guides"] = [child_guide()]
        return
    if not cleared:
        return
    if match(q, DISPUTED):
        report.note(
            "Separate any denied, accidental or uncertain acts from confirmed events. A single encounter alone does not establish repeated pursuit."
        )
        return
    if read(text).separate or match(
        q,
        r"someone else|another (?:man|person|woman)|a second (?:man|person|woman)|a different (?:man|person|woman)",
    ):
        report.note(
            "Describe each person's actions separately before combining any facts."
        )
        return
    period = timing(text, supplied)
    if period.status == "unknown":
        report.data["date_issue"] = (
            "Enter the incident date to check the law in force at the time."
        )
    elif period.status != "current":
        report.data["date_issue"] = period.message
        return
    else:
        report.data["date"] = period.day.isoformat()
    parties = report.ask("parties")
    if parties == "other":
        report.note(
            "This guided check is limited to an adult man approaching an adult woman. Other circumstances need individual review."
        )
        return
    keys = []
    if "following" in cues:
        pursuit = report.ask("pursuit")
        if pursuit == "repeat" and match(
            q,
            r"only once|just once|single approach|one approach|followed (?:her|me) once",
        ):
            report.note(
                "The answer about repeated contact conflicts with a single approach. Check the summary."
            )
            return
        if pursuit in {"repeat", "online"}:
            keys.append("following")
        elif pursuit == "single":
            report.note(
                "One approach without monitoring does not by itself establish stalking. Review any separate contact."
            )
    if "touch" in cues:
        contact = report.ask("contact")
        if contact == "unclear":
            report.note(
                "Clarify what happened before using a provision. Keep disputed facts separate."
            )
            return
        attempted = match(
            q, r"(?:try|tryed|tried|trying|attempted|attempts?) to (?:touch|grope)"
        )
        if (
            contact == "actual"
            and attempted
            and not match(q, r"touched|groped|actual contact")
        ):
            report.note(
                "The summary mentions an attempt only. Clarify any actual contact in the summary."
            )
            return
        if contact in {"actual", "attempt"}:
            if report.ask("modesty") == "yes":
                keys.append("assault_woman")
            if contact == "actual" and report.ask("advance") == "yes":
                keys.append("advance")
    if not period.day or parties != "adults" or not keys:
        return
    report.note(
        "These are research leads only. A lawyer must check each element and exception. No sentence is calculated."
    )
    try:
        report.data["guides"] = local_guides(keys)
    except (SourceError, kb.Problem, sqlite3.Error, OSError):
        report.note(
            "The official BNS pages could not be verified. Section suggestions are withheld."
        )
