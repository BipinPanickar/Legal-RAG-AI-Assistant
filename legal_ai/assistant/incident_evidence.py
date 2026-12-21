"""Phrase-level evidence for one event. Search clues never grant a penalty."""

import re
from .event_review import match, norm

BODY_PART = (
    r"(?:arm|jaw|nose|leg|rib|wrist|tooth|teeth|bone|finger|collarbone|ankle|"
    r"hand|skull|shoulder|elbow|shin|knee|foot|hip|forearm|thumb|spine|pelvis)s?"
)
OWNER = r"(?:(?:his|her|my|the|their|a|one|left|right|upper|lower|both|victim s) ){0,4}"
GOAL = (
    r"(?:break|fracture|dislocate) "
    + OWNER
    + BODY_PART
    + r"|knock out "
    + OWNER
    + r"(?:tooth|teeth)|(?:cause|inflict) (?:a )?(?:fracture|grievous (?:hurt|injury))"
)
ATTACK = (
    r"punched|hit|struck|kicked|attacked|slapped|elbowed|smashed|thumped|"
    r"stabbed|slashed|cut|wounded|sliced|beat|broke"
)
ACTION_PURPOSE = rf"(?:{ATTACK})(?: \w+){{1,9}} to (?:{GOAL}|(?:break|fracture|dislocate) it)"
DENIED_INTENT = (
    r"(?:no|without|lack of) (?:any )?(?:intent|intention|aim|plan|purpose|knowledge)"
    r"|(?:not|never) (?:his |her |my |their )?(?:intentional|intended|deliberate|deliberately|intending|on purpose)"
    r"|(?:not|never) (?:trying |aiming |intending )?to (?:break|fracture|dislocate|hurt|injure)"
    r"|no (?:desire|wish) to|didn t mean|did not mean|not on purpose"
)
EDGE = (
    r"(?:with|using|used|by|from) (?:a |an |the |his |her )?"
    r"(?:(?:sharp|kitchen|pocket|large|heavy|small|long|metal|folding|hunting|pointed) ){0,2}"
    r"(?:knife|blade|razor|sword|dagger|cleaver)"
)
INJURY = (
    r"(?:minor|slight|small|shallow|superficial|light) "
    r"(?:(?:bleeding|superficial|skin|surface|visible|facial|flesh) ){0,2}"
    r"(?:cuts?|wounds?|injur\w*|lacerations?|abrasions?|scratches?|incisions?|bruis\w*)"
)
MOTION = (
    r"(?:(?:grabbed|pulled|yanked|ripped|wrenched|tugged|seized|snatched) "
    r"(?:\w+ ){1,6}(?:out of|from|off) (?:my|his|her|their|our|the victim s) "
    r"(?:hands?|grip|grasp|wrists?|neck|shoulders?|arm|fingers?|possession))"
)
MOVE = r"carried (?:off|away)|made off with|walked away with|ran off with|removed|took away|took|moved"
NOCONSENT = (
    r"without (?:my |his |her |our |their |the owner s |the victim s )?(?:permission|consent)"
)


def injury_outcome(text):
    """Remove intended outcomes before looking for reported harm."""
    text = re.sub(
        r"\b(?:to|would|might|could|will|may) (?:break|fracture|dislocate|hurt|injure|"
        r"cause (?:a )?(?:fracture|grievous hurt|pain|injury|bodily harm))\b",
        " ",
        text,
    )
    return re.sub(
        r"\b(?:intending|intended|wanted|aimed for) (?:a )?(?:fracture|grievous hurt)\b",
        " ",
        text,
    )


def grievous_intent(text):
    """Fracture evidence and intention are checked separately."""
    q = norm(text)
    if match(q, DENIED_INTENT):
        return False
    if match(
        q,
        rf"(?:intent(?:ion)?|intend(?:ed|ing)) to (?:{GOAL})"
        rf"|knew grievous hurt was likely|deliberately broke {OWNER}{BODY_PART}|"
        r"(?:intended|intending|intention of causing) grievous (?:hurt|injury)",
    ):
        return True
    # Require a reported act and purpose in the same clause.
    for clause in re.split(r"[.!?;\n]|\b(?:but|whereas|earlier|later|someone else)\b", text):
        part = norm(clause)
        if match(part, ACTION_PURPOSE) and not match(
            part, r"another|someone else|trying to stop|prevent|fall|record|habit|promise"
        ):
            if match(part, r"(?:break|fracture|dislocate) it") and not match(part, BODY_PART):
                continue
            return True
        if match(part, rf"(?:intend(?:ing|ed)|aim(?:ing|ed)) to (?:{GOAL})") and match(
            part, ATTACK
        ):
            return True
    return False


def possession_change(text):
    """Distinguish seizure from a person, movement of property, and mere possession."""
    q = norm(text)
    if match(
        q,
        r"borrow\w*|lost|misplac\w*|lent|permission to|with (?:my |his |her |their )?(?:permission|consent)"
        r"|accident\w*|never|not|didn t|no one|attempted|threat\w*|would|might|plan\w*|claim of right|believed",
    ):
        return ""
    if not match(q, NOCONSENT):
        return ""
    if match(q, MOTION) and match(
        q, r"sudden\w*|quick\w*|swift\w*|forcibl\w*|yanked|wrenched|ripped|snatched"
    ):
        return "snatch"
    if match(q, rf"(?:{MOVE}) (?:my|his|her|their|our|the victim s) \w+") and match(
        q, r"dishonestly"
    ):
        return "property"
    return ""


def taking_intent(text):
    q = norm(text)
    if not match(q, NOCONSENT) or match(
        q,
        r"not dishonestly|no dishonest intent|by mistake|borrow\w*|returning|gave permission|claim of right|believed|for safekeeping|intend\w* to return",
    ):
        return False
    if match(q, r"dishonestly") and not match(q, r"no intention|not intend\w*|honest mistake"):
        return True
    return bool(
        match(q, r"(?:snatched|stole|grabbed|seized|took) (?:my|his|her|their|our) \w+")
        and match(
            q,
            r"(?:intending|intended|in order) to keep (?:it|them)|to keep (?:it|them) for (?:himself|herself|themselves)",
        )
    )


def legal_focus(text):
    """Prioritise relevant reading, with no authority to answer any factual question."""
    q = norm(text)
    selected = []
    if match(
        q,
        r"fractur\w*|dislocat\w*|broken (?:bone|tooth|arm|wrist|leg|jaw)|grievous (?:injury|hurt)",
    ):
        selected.extend(
            ["118", "117", "116"]
            if match(q, EDGE + r"|axe|firearm|stabbed")
            else ["117", "116"]
        )
    elif match(q, ATTACK + r"|bruise\w*|bodily pain|swelling|swelled|assaulted"):
        if match(q, EDGE + r"|stabbed|slashed"):
            selected.append("118")
        elif match(q, r"pain\w*|bruis\w*|sore|swelling|swelled|it hurt|injur\w*"):
            selected.extend(["115", "114"])
    if match(
        q,
        r"(?:forg\w*|falsif\w*|fabricat\w*|counterfeit|false|fake) (?:\w+ ){0,3}(?:certificate|record|document|signature|deed|invoice|will|cheque|contract)",
    ):
        selected.append("336")
    if match(q, r"deceiv\w*|cheat\w*|trick\w*|defraud\w*|decept\w*|false promise") and match(
        q, r"induc\w*|pay\w*|gave|delivered|transfer\w*|sent|money|funds|advance|deposit"
    ):
        selected.append("318")
    if match(q, r"entrust\w*") and match(q, r"own use|convert\w*|sold|dishonest\w*|misus\w*"):
        selected.append("316")
    if (
        match(q, r"fear|threat\w*")
        and match(q, r"hand over|pay\w*|deliver\w*|gave|give")
        and match(q, r"cash|money|valuables|savings|property|rupees")
    ):
        selected.append("308")
    return selected
