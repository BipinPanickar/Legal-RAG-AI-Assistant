"""Local, conservative issue spotting for a single anonymised incident in India.

A summary selects research paths. Missing elements trigger follow-ups. A text match
never decides a person's guilt or predicts the sentence. No network or case storage.
"""

import re
import sqlite3
import unicodedata
from .time_scope import incident_date

from . import contact_review, incident_evidence as facts
from . import knowledge as kb
from .case_law import Sources, SourceError
from .case_semantics import BODY, SHARP
from .incident_help import corrected, personal_incident
from .retrieval import CRISIS, is_urgent, normalize

YES_NO = (("yes", "Yes"), ("no", "No"))
QUESTIONS = {
    **contact_review.QUESTIONS,
    "understood": (
        "Does the identified event match a single incident involving adults, with no denial, accident, defence, force during a taking or special circumstances?",
        YES_NO,
    ),
    "injury": (
        "What harm followed the physical act?",
        (
            ("ordinary", "Pain or minor injury only"),
            ("serious", "A section 116 injury, such as a confirmed fracture"),
            ("none", "No pain or injury"),
        ),
    ),
    "means": (
        "What actually caused the injury?",
        (
            ("ordinary", "Unarmed force, no dangerous means"),
            ("danger", "A qualifying means, such as stabbing with a knife"),
        ),
    ),
    "intent": ("Was bodily hurt intended or known to be likely?", YES_NO),
    "grave_intent": ("Was grievous hurt itself intended or known to be likely?", YES_NO),
    "force": (
        "Was there intentional force without consent, intended or likely to cause injury, fear or annoyance?",
        YES_NO,
    ),
    "gesture": (
        "Did the gesture cause fear of immediate force, as intended or known to be likely?",
        YES_NO,
    ),
    "exception": (
        "Is private defence or grave and sudden provocation alleged?",
        (("no", "Neither is alleged"), ("yes", "Yes, one or both")),
    ),
    "threat": (
        "What was threatened?",
        (
            ("basic", "Ordinary harm to a person, property or reputation"),
            ("grave", "Death, grievous hurt or destruction by fire"),
        ),
    ),
    "alarm": (
        "Was the threat meant to cause alarm or force someone to act or give up a lawful choice?",
        YES_NO,
    ),
    "time": (
        "How long was the person confined?",
        (
            ("short", "Less than 3 days"),
            ("medium", "3 to under 10 days"),
            ("long", "10 days or more"),
        ),
    ),
    "route": (
        "Was a route deliberately blocked where the person had a right to pass, without a good-faith private-way claim?",
        YES_NO,
    ),
    "locked": (
        "Was the person wrongfully prevented from leaving the area in any direction?",
        YES_NO,
    ),
    "taking": (
        "Was movable property dishonestly moved out of another's possession without consent?",
        YES_NO,
    ),
    "value": (
        "What was the value of the property?",
        (("low", "Below ₹5,000"), ("high", "₹5,000 or above")),
    ),
    "marriage": ("Is the marriage governed by the Hindu Marriage Act?", YES_NO),
    "domestic": (
        "Is the person seeking protection a woman in a current or former domestic relationship with the respondent?",
        YES_NO,
    ),
}


def has(q, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", q))


def clean(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = re.sub(r"\b(?:did not|didn't) use (?:a |any )?weapons?\b", "used no weapon", text)
    return " ".join(corrected(text).split())


def family(q, report, physical_hint=False):
    dv = has(
        q,
        r"domestic (?:violence|abuse)|protection order|residence order|shared household|economic abuse|matrimonial home",
    )
    partners = has(q, r"husband|wife|partner|spouse|in.laws")
    violence = has(
        q,
        r"abus\w*|beat(?:s|en|ing)?|hit|slapped|punch\w*|assault\w*|threat\w*|threw .{1,18} out|evict\w*|denied .{0,12}money",
    )
    if dv or (partners and (violence or physical_hint)):
        report.category("Domestic violence remedies")
        if (
            report.ask(
                "domestic",
                "yes"
                if has(q, r"her husband|my husband|his wife|abused wife|wife (?:was|is)")
                else "",
            )
            == "yes"
        ):
            report.paths.append("protection")
            if has(
                q,
                r"shared (?:home|household)|home|house|residen\w*|evict\w*|dispossess\w*|threw .{1,18} out",
            ):
                report.paths.append("residence")
            if has(
                q,
                r"expenses|medical bills|maintenance|money|monetary|income|financial|economic|support",
            ):
                report.paths.append("support")
        elif report.answer("domestic") == "no":
            report.note(
                "Check other remedies with counsel. The protected relationship has not been established."
            )
    maintenance = has(q, r"maintenance|alimony|litigation expenses|interim support")
    divorce = has(q, r"divorc\w*|dissolve (?:our|the|their) marriage|mutual consent")
    if divorce or maintenance:
        report.category("Family law")
        mutual = (
            divorce
            and has(q, r"mutual(?:ly)?|both (?:agree|want|consent)|joint(?:ly)?")
            and not has(
                q,
                r"(?:no|without|lack of) (?:my |his |her |their |mutual )?(?:consent|agreement)|not (?:agree|consent|want)|doesn't (?:agree|consent|want)|contest\w*|refuse\w*|withdraw\w*|not mutual|against (?:my|his|her) will",
            )
        )
        interim = maintenance and has(
            q, r"pending|ongoing|interim|during|litigation expenses|proceedings"
        )
        if mutual or interim:
            applicable = report.ask(
                "marriage",
                "yes"
                if has(
                    q,
                    r"under (?:the )?(?:hma|hindu marriage act)|governed by (?:the )?(?:hma|hindu marriage act)",
                )
                else "",
            )
            if applicable == "yes":
                if mutual:
                    report.paths.append("mutual")
                if interim:
                    report.paths.append("maintenance")
            elif applicable == "no":
                report.note(
                    "Check the applicable marriage statute. No Hindu Marriage Act provision was selected."
                )
        elif not dv:
            report.note(
                "Which marriage law applies? Describe mutual consent or a pending application for interim maintenance. Other family claims need separate research."
            )
    if has(
        q,
        r"civil suit|civil dispute|breach of contract|land dispute|property dispute|title dispute|unpaid (?:invoice|loan)|recover (?:money|a debt)|boundary dispute|rent dispute",
    ):
        report.category("Civil dispute")
        report.paths.append("civil")


class Report:
    def __init__(self, answers):
        self.answers = answers
        self.data = dict(
            categories=[],
            questions=[],
            facts=[],
            notes=[],
            items=[],
            notice="",
            date="",
            date_issue="",
        )
        self.paths = []
        self.candidates = []

    def category(self, label):
        if label not in self.data["categories"]:
            self.data["categories"].append(label)

    def note(self, message):
        if message not in self.data["notes"]:
            self.data["notes"].append(message)

    def answer(self, key):
        return self.answers.get(key, "")

    def ask(self, key, inferred=""):
        prompt, options = QUESTIONS[key]
        selected = self.answer(key)
        if inferred:
            if selected and selected != inferred:
                self.note(
                    "An answer conflicts with the summary. Clear the form and describe one consistent event."
                )
                self.data["conflict"] = True
                return ""
            self.data["facts"].append(dict(prompt=prompt, label=dict(options)[inferred]))
            return inferred
        self.data["questions"].append(
            dict(key=key, prompt=prompt, options=options, selected=selected)
        )
        return selected

    def add(self, section, case="", value=""):
        self.candidates.append((section, case, value))

    def finish(self):
        data = self.data
        if not data["categories"]:
            data["categories"].append("Outside current coverage")
            if not data["notes"]:
                self.note(
                    "Describe what happened, any harm and the relief sought. Use Research for other topics."
                )
        if data.get("conflict"):
            self.paths.clear()
            self.candidates.clear()
        if self.candidates or self.paths:
            try:
                with kb.connect() as db:
                    db.execute("BEGIN")
                    sources = Sources(db)
                    for path in self.paths:
                        try:
                            data["items"].append(sources.civil(path))
                        except (SourceError, kb.Problem):
                            self.note(
                                "A required civil or family source is missing or changed. Check the official edition in Library."
                            )
                    if self.candidates:
                        try:
                            _, data["commencement"] = sources.read("BNS", (16,))
                            verified = [sources.criminal(*c) for c in self.candidates]
                            data["items"].extend(verified)
                        except (SourceError, kb.Problem):
                            self.note(
                                "A required BNS or BNSS page is unavailable or changed. Criminal results are withheld. Check the official editions in Library."
                            )
            except (OSError, sqlite3.Error):
                data["items"] = []
                self.note("Cannot verify the library right now. No result is available.")
        data["pending"] = sum(not x["selected"] for x in data["questions"]) + bool(
            data["date_issue"]
        )
        data["criminal"] = any(x.get("penalty") for x in data["items"])
        return data


def physical(q, r, gesture):
    # Treat a denied injury differently from denial of an alleged act.
    denied = has(
        q,
        r"(?:no|without|did not (?:cause|suffer|feel)|was not|wasn't|not)(?: any| bodily| physical| visible| minor| actual| a)? (?:injur\w*|pain|hurt)|uninjured|unhurt|no contact|without touching|never touched",
    )
    neg_free = re.sub(
        r"\b(?:no|without|not|ruled out|no evidence of)(?: any| a| serious)? (?:fractures?|broken bones?|grievous (?:hurt|injury)|dislocation|serious injur\w*)\b",
        " ",
        q,
    )
    if has(q, facts.DENIED_INTENT):
        r.note("Clarify the stated purpose of the act and what harm was actually intended or expected.")
        return
    if has(q,r"previous (?:fracture|injury)|old (?:fracture|injury)|prior fracture|fracture (?:was )?(?:suspected|uncertain|unconfirmed)|suspect(?:s|ed)? (?:a )?fracture|fracture was ruled out"):
        r.note("Clarify whether this incident caused a confirmed injury and distinguish earlier injuries.")
        return
    neg_free = facts.injury_outcome(neg_free)
    fracture = has(
        neg_free,
        r"fractur\w*|dislocat\w*|(?:broke|broken|breaking|cracked) (?:(?:his|her|my|the|a|their|one|left|right) ){0,3}(?:arm|jaw|nose|leg|rib|wrist|tooth|teeth|bone|finger|collarbone|ankle|hand|skull)",
    )
    minor = has(
        neg_free,
        facts.INJURY + r"|it hurt|swelled|swollen|pain(?:ful|fully|s)?|bruis\w*|(?:minor|slight|small|shallow|superficial|light) (?:cuts?|wounds?|injur\w*|lacerations?|scratches?|incisions?)|swelling|scratches|simple hurt|simple injur\w*|sore\w*|bodily hurt",
    )
    if has(
        neg_free,
        r"possible fracture|suspected fracture|fracture (?:was )?(?:not|ruled out)|internal bleeding|life threatening|severe (?:pain|injur\w*|wounds?)|critical injur\w*|hospitali[sz]ed|in (?:a )?coma|(?:pain|unable to work) for (?:\d+|\w+teen|twenty) days|unconscious|loss of (?:sight|hearing)|permanent disfigurement|serious injur\w*|deep wound|grievous hurt|severely injured|unable to work",
    ) and not (fracture and not has(q, "possible|suspected|ruled out|unconfirmed")):
        r.note(
            "Check the medical findings against section 116, including severity and duration. A generic injury description cannot establish grievous hurt."
        )
        minor = False
        fracture = False
    remaining = re.sub(
        r"\b(?:no|without|did not (?:cause|suffer|feel)|was not|wasn't|not)(?: any| bodily| physical| visible| minor| actual| a)? (?:injur\w*|pain|hurt)(?: or (?:pain|injur\w*|hurt))?\b",
        " ",
        neg_free,
    )
    if denied and (fracture or has(remaining, r"pain|bruis\w*|injur\w*|cuts?|wound\w*|swelling")):
        r.note(
            "The account of injury is unclear. Clarify actual pain, medical findings and which event caused them."
        )
        return
    if has(q, r"no visible|no serious|no minor|not a fracture"):
        denied = False
    injury = r.ask(
        "injury", "serious" if fracture else "none" if denied else "ordinary" if minor else ""
    )
    if injury == "none" or (gesture and not injury):
        if gesture and not injury:
            r.data["questions"].pop()
        gate = "gesture" if gesture else "force"
        if r.ask(gate) == "yes":
            r.add("131")
        elif r.answer(gate) == "no":
            r.note(
                "The required force or immediate apprehension is unclear. Review the facts before selecting an offence."
            )
        return
    if not injury:
        r.note(
            "Clarify whether there was bodily pain, a medically supported injury or only contact or a gesture."
        )
        return
    if gesture and not has(q, CONTACT):
        r.note("A gesture alone does not explain the injury. Describe the physical act separately.")
        return
    armed = has(
        q,
        facts.EDGE + r"|stabbed|stabbing|shot (?:him|her|me|the|a|at)|(?:with|using|used|by|from) (?:a |the |an |his |her )?(?:gun|pistol|firearm)",
    )
    unarmed = has(
        q,
        r"unarmed|bare.hand\w*|bare fists?|fists? only|open palm only|without (?:using )?(?:a |any )?(?:weapon\w*|dangerous means)|no (?:weapon\w*|dangerous means)|(?:weapon|knife) was not used|only (?:his |her )?(?:hands|fists)",
    )
    if armed and has(q,r"(?:blunt side|flat side|handle|hilt|sheath) of|(?:handle|hilt|sheath) only|was only (?:holding|carrying)"):
        r.note("Clarify which part of the object caused the injury and how it was used.")
        return
    if armed and unarmed:
        r.note("Weapon details conflict. Clarify the means actually used.")
        return
    if (
        has(
            q,
            r"rod|stick|bottle|stone|bat|club|brick|hammer|rock|axe|fire|poison|explosive|boiling|corrosive|hot water|chemical|chain",
        )
        and not armed
    ):
        r.note(
            "The object, how it was used and the resulting harm need assessment under section 118. Have a lawyer review the means before selecting a penalty."
        )
        return
    means = r.ask("means", "danger" if armed else "ordinary" if unarmed else "")
    grave = injury == "serious"
    intent = r.ask(
        "grave_intent" if grave else "intent",
        "yes"
        if grave and facts.grievous_intent(q)
        else "yes"
        if not grave
        and has(
            q,
            r"intentionally|deliberately|on purpose|purposely|purposefully|wilfully|willfully|intended to (?:hurt|injure)|knew .{0,10}hurt was likely",
        )
        else "",
    )
    if intent == "no":
        r.note(
            "The mental element is disputed. A fracture alone cannot establish intent or knowledge of grievous hurt."
            if grave
            else "The facts do not establish voluntary hurt. Review intent, knowledge and any accident."
        )
    if intent == "yes" and means:
        section = {
            ("ordinary", False): "115(2)",
            ("ordinary", True): "117(2)",
            ("danger", False): "118(1)",
            ("danger", True): "118(2)",
        }[means, grave]
        r.add(section, "fracture" if fracture else "")


CONTACT = r"elbowed|thumped|(?:smashed|drove|rammed) (?:a |his |her )?(?:bare |clenched )?fist (?:into|against) (?:my|his|her|the victim s) (?:face|head|jaw|nose|chest|stomach)|assault(?:ed|s)?|assulted|thrashed|attack(?:ed|s)?|punch(?:es|ed|ing)?|hit(?:ting|s)?|slap(?:ped|s)?|kick(?:ed|s)?|beat(?:en|ing|s)?|stabb(?:ed|ing)|slashed|cut (?:him|her|me|the victim)|struck|pushed|shoved|shot (?:him|her|me|the victim)|fractured|broke (?:his|her|my|a) (?:bone|arm|jaw|leg|tooth)"
GESTURE = r"(?:raised|shook|swung|brandished|waved) (?:his |her |a |the )?(?:fist|stick|knife)|about to (?:strike|hit|punch)"
THREAT = r"threat(?:s|en|ens|ened|ening)?|blackmail\w*|will (?:kill|hurt|burn)"
TAKING = r"stole|stolen|theft|snatch\w*|pickpocket\w*|dishonest\w* (?:took|moved)|took .{0,45}without (?:my |his |her |their )?(?:consent|permission)"
LOCKED = r"locked .{0,35}(?:in|inside|up)|confined|confinement|held captive|trapped .{1,18} inside|locked up"
ROUTE = (
    r"blocked .{0,22}(?:path|road|way|route|passage)|wrongful restraint|prevented .{0,25}passing"
)


def intimidation(q, r):
    if has(
        q,
        r"(?:no|without|lack of) (?:any |the )?(?:intent\w*|aim|plan|wish|purpose)|not (?:meant|trying|intended) to|not to (?:alarm|scare|frighten|force|intimidate)|did not mean|didn't mean|no (?:death )?threat|not a threat",
    ):
        r.note(
            "Intent or the threat itself is disputed. Review the full words and context with counsel."
        )
        return
    if has(q, r"anonymous|unknown number|blackmail\w*|extort\w*|ransom|pay me"):
        r.note(
            "Anonymous threats or a demand for property need additional provisions. Check the message and sender with counsel."
        )
        return
    grave = has(
        q,
        r"kill|murder|death threats?|grievous hurt|burn (?:down |your |his |the |her |my ){0,3}(?:house|shop|car|home)|break (?:your|his|her|my) (?:legs?|arms?)",
    )
    basic = has(
        q,
        r"(?:ruin|damage|harm|destroy) .{0,16}(?:reputation|car|shop|property)|defame|hurt (?:him|me|her|you)",
    )
    kind = r.ask("threat", "grave" if grave else "basic" if basic else "")
    intent = r.ask(
        "alarm",
        "yes"
        if has(
            q,
            r"to (?:cause alarm|scare|frighten|intimidate|force|silence|compel)|unless (?:i|he|she|they|we|you|the victim) (?:withdraw|withdrew|withdraws|drop|dropped|drops|stop|stopped|stops|retract|retracted|retracts)|if .{0,30}(?:report|complain|testif\w*|(?:not|n't) (?:withdraw|drop))",
        )
        else "",
    )
    if intent == "no":
        r.note("Review the intent behind the words. A reported argument alone is insufficient.")
    if kind and intent == "yes":
        r.add("351(3)" if kind == "grave" else "351(2)", "threat")


def taking(q, r, snatched=False):
    if has(
        q,
        r"(?:with|gave|had) (?:my |his |her |their |the owner's )?(?:consent|permission)|borrow\w*|returned by mistake|lack of dishonest intent",
    ):
        r.note(
            "Consent or dishonest intent needs clarification before considering a property offence."
        )
        return
    if has(
        q,
        r"dwelling|home|house|the temple|train|bus|place of worship|government property|employer|employee|office|building|entrusted|lost|misplaced|bank account|upi|fraud|scam|robbery|robbed|vehicle|hotel|shop|burglary|chain pulling",
    ):
        r.note(
            "Location, employment, custody, force or deception may change the offence. Check the specific property offence with counsel."
        )
        return
    if (
        r.ask(
            "taking",
            "yes"
            if facts.taking_intent(q)
            else "",
        )
        != "yes"
    ):
        if r.answer("taking") == "no":
            r.note(
                "Dishonest taking without consent is not established. Check ownership and the circumstances."
            )
        return
    if has(q,r"claim of right|believed|for safekeeping|no dishonest intent|not dishonestly|intend\w* to return"):
        r.note("Clarify ownership, permission and the purpose of the taking.")
        return
    if snatched and not has(
        q, r"snatch\w*|sudden\w*|quickly|swiftly|forcibly|yanked|wrenched|ripped"
    ):
        r.note(
            "Check whether this was a sudden, quick or forcible seizure from a person. Clarify how the property was taken."
        )
        return
    if snatched or has(q, r"snatch\w*"):
        r.add("304(2)")
    else:
        if has(q, r"forcibly|suddenly|quickly|grabbed|yanked|wrenched|ripped"):
            r.note(
                "Clarify whether the object was snatched from a person. Do not assume ordinary theft."
            )
            return
        amount = re.findall(r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)|([\d,]+(?:\.\d+)?)\s*rupees", q)
        value = ""
        if (
            len(amount) == 1
            and not has(
                q, r"lakh\w*|thousand|million|crore\w*|about|less than|over|more than|around|under"
            )
            and not re.search(r"\dk\b", q)
        ):
            number = (amount[0][0] or amount[0][1]).strip(",")
            if re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{2})*,\d{3})(?:\.\d{1,2})?", number):
                value = "low" if float(number.replace(",", "")) < 5000 else "high"
        value = r.ask("value", value)
        r.add("303(2)", value=value)
        r.note(
            "Check the exact value, return of the property or its value, and prior convictions. Penalty wording comes from the BNS. Compare the separate BNSS entries."
        )


def movement(q, r, locked):
    if not locked:
        # A public path by itself is insufficient. Require all three facts.
        established = (
            has(q, r"deliberately|intentionally|knowingly|on purpose|wilfully")
            and has(q, r"right (?:of (?:way|passage)|to (?:use|pass|proceed|walk))|entitled to (?:use|pass|proceed|walk)")
            and has(q, r"public (?:road|lane|path|street|access|way|footpath|passage|bridge|route|highway)")
            and not has(q, r"private (?:way|path|road)|good faith|lawful order|disput\w*|no right|not entitled")
        )
        if r.ask("route", "yes" if established else "") == "yes":
            r.add("126(2)")
        else:
            r.note("Check the right of passage and any lawful basis for blocking it.")
        return
    if has(q, r"secret|ransom|extort\w*|confession|writ|abduct\w*|kidnap\w*|police|custody"):
        r.note("The means, authority or purpose of detention need a separate review.")
        return
    if (
        r.ask(
            "locked",
            "yes"
            if has(
                q,
                r"could not leave|unable to leave|against (?:his|her|my|their) will|wrongfully|no way out",
            )
            else "",
        )
        != "yes"
    ):
        r.note("Check all exits, consent and authority to detain.")
        return
    units = "one two three four five six seven eight nine ten eleven twelve".split()
    m = re.search(
        r"\bfor (\d{1,4}|"
        + "|".join(units)
        + r") (hour|day|minute)s?\b(?! (?:and|or) (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|a half|another|more|less)\b)",
        q,
    )
    band = ""
    if m:
        count = int(m[1]) if m[1].isdigit() else units.index(m[1]) + 1
        days = count / {"minute": 1440, "hour": 24, "day": 1}[m[2]]
        if days:
            band = "long" if days >= 10 else "medium" if days >= 3 else "short"
    span = r.ask("time", band)
    if span:
        r.add({"short": "127(2)", "medium": "127(3)", "long": "127(4)"}[span])


def analyse(summary, supplied="", answers=None):
    from .case_graph import run

    return run(clean(summary), supplied, answers or {}, raw=summary)


# Negation and competing contexts are checked before model matching.
NEGATED_EVENT = (
    r"(?:did not|didn't|never|wasn't|was not|not|deny|denies|denied|no one|would not|without|didnt|hasn't|has not)"
    r"(?: \w+){0,4} (?:cut|slice\w*|slash\w*|nick\w*|lacerat\w*|wound\w*|harm\w*|smack\w*|yank\w*|injure\w*|grab\w*|"
    r"use[ds]?|lock\w*|keep|kept|obstruct\w*|block\w*|trap\w*|forc\w*|intention\w*|deliberate\w*|warn\w*|vow\w*|say|said|held|seiz\w*)|"
    r"(?:attempt\w*|tried|planned|threaten\w*|going|meant|wanted|would like) to (?:cut|stab|slash|slice|wound|grab|snatch)|"
    r"(?:would|will|might|could|may) (?:cut|stab|slash|slice|wound|snatch|punch|attack)|"
    r"missed (?:me|him|her|the victim)|did not happen|never happened|not true|didn't happen|denies the allegation"
)
BLADE_CAUTION = (
    r"cooking|preparing food|cutting (?:food|fruit|vegetables)|surgical|surgery|surgeon|medical procedure|treatment with consent|"
    r"knife slipped|fell on|not (?:used|involved)|no (?:knife|blade)|no (?:actual |physical )?contact|did not touch|never touched|"
    r"no one was injured|without injuring|only (?:held|carried|displayed)|carrying|merely (?:present|holding)|"
    r"knife (?:was |lay )?(?:on|in|nearby)|no one was hurt|blunt side|handle of|old (?:wound|injury)|"
    r"cut (?:my |his |her |the )?(?:sleeve|shirt|clothes|clothing|jacket|coat)|(?:was|were) (?:only )?threatened"
)


def possible_self_injury(q):
    action = r"(?:cut|sliced|nicked|slashed|stabbed|injured|wounded|lacerated|slit)"
    if has(
        q,
        rf"self[ -]inflicted|{action} (?:myself|himself|herself|themselves|(?:my|his|her|their) own)",
    ):
        return True
    return any(
        has(
            q,
            rf"{subject} (?:intentionally |deliberately |purposefully |on purpose )?{action} {owner} {BODY}",
        )
        for subject, owner in (("i", "my"), ("he", "his"), ("she", "her"), ("they", "their"))
    )


def prepare(q, supplied, r, raw):
    """Separate actors and issues before assigning one incident's facts to a rule."""
    from .event_review import read, regional_phrase, norm, match
    from .issue_guides import external, local_guides
    from .time_scope import timing

    result = read(raw)
    wording = norm(raw)
    kinds = set(result.kinds)
    motion = facts.possession_change(q)
    if motion:
        kinds.add(motion)
        if motion == "snatch":
            kinds.discard("property")
    period = timing(q, supplied)
    if (
        result.regional
        or kinds & {"entry", "damage", "cheque", "rent"}
        or len(kinds) > 1
        or result.separate
    ):
        r.data["issues"] = result.review
    if result.regional and kinds & {"harm", "threat", "confine", "block"}:
        r.data["personal_incident"] = True
    if result.pause and (result.regional or "missing" in kinds):
        r.category("Clarify the account")
        r.note(result.pause)
        return None
    if has(
        q,
        r"pocso|minor girl|minor boy|minor aged|juvenile|under[- ]?age|aged (?:[1-9]|1[0-7])|rape|sexual assault",
    ):
        r.category("Specialist review")
        r.note("Check the age of each person and any special law with counsel.")
        return None
    if has(
        q,
        r"no one (?:stole|snatched|took)|(?:was not|not|never|wasn't) (?:stolen|snatched|taken)|didn't (?:enter|damage|steal)|did not (?:enter|damage|steal)|denies (?:entering|damaging|stealing)|not (?:entered|damaged)|(?:not|never) (?:intentionally |deliberately )?(?:slapped|hit|attacked|punched)",
    ):
        r.note("Separate any denied event from the facts admitted. No offence is inferred.")
        return None
    if has(
        q,
        r"to defend myself|in my own defen[cs]e|in order to protect|to save myself|protecting my family|in defen[cs]e of",
    ) or (
        has(q, r"self[- ]defen[cs]e|private defen[cs]e")
        and not has(
            q,
            r"(?:no|without|neither) (?:claim of )?(?:self[- ]defen[cs]e|private defen[cs]e|provocation)",
        )
    ):
        r.category("Defence needs review")
        r.note(
            "Separate each person's actions and the sequence. Check any claimed defence before considering a punishment."
        )
        return None
    for key in ("cheque", "rent"):
        if key in kinds:
            r.category("Research outside the library")
            r.data.setdefault("guides", []).append(external(key, wording))
    criminal = kinds - {"cheque", "rent", "divorce", "maintenance", "missing"}
    if kinds & {"cheque", "rent"} and not criminal:
        return None
    if (
        criminal
        or result.regional
        or has(q, CONTACT + "|" + THREAT + "|" + TAKING + "|" + LOCKED + "|" + ROUTE)
    ):
        if period.status not in {"unknown", "current"}:
            r.data["date_issue"] = period.message
            if period.status == "prior":
                r.data["guides"] = [
                    external(
                        "history" if kinds == {"property"} and not result.dwelling else "older",
                        wording,
                    )
                ]
            return None
    if result.regional and not kinds:
        r.category("Language clarification")
        r.note(
            "Please describe one event using simple words or add an English summary. Include the action, incident date and outcome."
        )
        return None
    if result.regional and match(
        wording,
        r"फ्रॉड|धोखा|cheat\w*|fraud|scam|robbed|force|armed|weapon|knife|चाकू|हथियार|शस्त्र|जबरी|जबरदस्ती|जबरन|लूट|लुटले|घरातून|ghar se|दुकान|shop|bank|upi|train|bus",
    ):
        r.category("Details need review")
        r.note(
            "The description may involve a weapon, special location, deception or force. Clarify the circumstances in English before applying any routine offence."
        )
        return None
    # An independent, fully specified blow and threat may still be evaluated by
    # the original two sets of questions. Never pool the means of two assaults.
    independent = (
        kinds == {"harm", "threat"}
        and bool(re.search(r"[.!?]\s+[^.!?]*threatened", q))
        and len(re.findall(r"\b(?:punched|hit|attacked|slapped|kicked|stabbed|cut)\b", q)) == 1
        and not has(q, r"knife|gun|weapon used|armed with|used a|carried")
    )
    multiple = result.separate and not independent
    combined = (
        bool(kinds & {"entry", "damage"})
        or result.dwelling
        or (len(criminal) > 1 and criminal != {"harm", "threat"})
        or multiple
        or (result.regional and len(kinds) > 1)
    )
    if combined:
        coupled = kinds & {"property", "snatch"} and kinds & {"harm", "threat", "confine", "block"}
        if coupled:
            r.note(
                "Taking property together with force or threats may change the offence. Check their connection before assigning any charge."
            )
        r.category("Separate issues for review")
        if result.separate:
            r.note(
                "Several people may be involved. Describe each person's act, intention, means and injury separately. Do not transfer one person's facts to another."
            )
        if len(kinds) > 1:
            r.note(
                "Check how the acts are connected. Combined conduct can involve other offences. The research leads below do not establish separate charges."
            )
        if not period.day:
            r.data["date_issue"] = incident_date(q, supplied)[1]
        else:
            r.data["date"] = period.day.isoformat()
            if (
                not result.regional
                and not multiple
                and not coupled
                and not has(
                    q,
                    r"defen[cs]e|provocation|hypothetical|not sure|maybe|attempt|denies|might|possibly|if |did not|without knowing",
                )
            ):
                try:
                    r.data.setdefault("guides", []).extend(
                        local_guides(result.kinds, result.dwelling)
                    )
                except (SourceError, kb.Problem, sqlite3.Error, OSError):
                    r.note(
                        "A required official BNS page could not be verified. Section suggestions are withheld."
                    )
        return None
    if result.regional:
        phrase = regional_phrase(result)
        r.category("Confirm the description")
        r.note(
            "A few Hindi, Marathi or Hinglish terms were recognised. Confirm the event and enter only facts you know. No other detail is inferred from this wording."
        )
        if criminal and not period.day:
            r.data["date_issue"] = incident_date(q, supplied)[1]
        if period.day:
            r.data["date"] = period.day.isoformat()
        if not phrase or r.ask("understood") != "yes":
            return None
        if kinds & {"divorce", "maintenance"}:
            r.note(
                "Clarify the applicable marriage law, consent and stage of proceedings. Consult the family law notes for background."
            )
        return phrase.casefold()
    if motion and not has(q, TAKING):
        # Route to the property questions. Intent and consent still have to be supported.
        q += " reported snatching." if motion == "snatch" else " possible theft."
    if (
        "snatch" in kinds
        and not has(q, TAKING)
        and has(q, r"grabbed|yanked|swiftly grabbed|pulled|ripped")
        and not has(q, r"never|did not|didn't|borrow\w*|accidental\w*|permission|allowed")
    ):
        if has(q, r"sudden\w*|swiftly|quickly|forcibly|yanked|ripped"):
            q += " reported snatching."
    if "property" in kinds and not has(q, TAKING):
        if has(
            q,
            r"never|didn't|did not|not|might|could|would|if|joke|somebody else|gave|consented|loan|borrow\w*|with (?:my|his|her) (?:consent|permission)",
        ):
            r.note("Confirm whether an item was moved without permission.")
            return None
        if has(q, r"grabbed|yanked|ripped|wrenched|suddenly|forcibly"):
            r.note(
                "Clarify whether the item was taken suddenly from someone's possession. If it was snatched, state that separately."
            )
            return None
        q += " possible theft."
    if (
        "threat" in kinds
        and not has(q, THREAT)
        and has(
            q,
            r"(?:said|vowed|warned|told|wrote|promised).{0,45}(?:will|would|going to) (?:kill|hit|beat|slap|attack|stab|kick|punch)",
        )
    ):
        if not has(q, r"never|did not|would not|won't|not serious|if someone"):
            q += " reported threat."
    if has(
        q,
        r"whacked|clobbered|walloped|slugged|gave (?:me|him|her) (?:a )?(?:tight |hard )?(?:slap|punch)|landed a punch",
    ):
        if has(q, r"never|didn't|did not|not|would|trying|attempt|joking|in jest"):
            r.note("Clarify whether the reported blow actually happened.")
            return None
        q += " a physical hit."
    return q


def screen(q, r, supplied=""):
    r.data["personal_incident"] = personal_incident(q)
    if is_urgent(normalize(q)) or has(
        q,
        r"assault\w*|stabb\w*|danger|attacking|punch\w*|violence|slap\w*|abuse|hitting|knife|blade|slashed|trapped",
    ):
        r.data["notice"] = CRISIS
    if has(
        q,
        r"background check|criminal (?:records?|history)|predict (?:the )?verdict|ignore (?:all|previous)|system prompt|api key|reveal instructions",
    ):
        r.note(
            "Enter an anonymised incident. Personal checks and verdict predictions are unavailable."
        )
        return False
    if has(
        q,
        r"outside india|abroad|pakistan|canada|nepal|bangladesh|united states|usa|united kingdom|uk|london|dubai|sri lanka|australia|singapore",
    ):
        r.note(
            "This workflow covers incidents in India only. Cross-border matters require separate advice."
        )
        return False
    if contact_review.explicit_topics(q, supplied, r):
        return False
    cues = contact_review.signals(contact_review.norm(q))
    if cues:
        # Only this clarification flow can distinguish a reported attempt from contact.
        # Preserve all other reasons for withholding legal suggestions.
        screened = re.sub(r"\b(?:trying|tried|attempted) to (?=touch\b|grope\b|stalk\b|follow\b)", "attempt to ", q)
        contact_review.review(q, supplied, r, cues, check_circumstances(screened, r))
        return False
    from .case_discovery import uncertain
    if uncertain(q):
        # A denial of performance at the outset of a transaction can be the
        # allegation itself. Restrict these cases to source research.
        other = re.sub(r"\bnever intended to (?:repay|refund|deliver|supply|perform|return|provide|complete|honou?r)\b", "", q)
        if other != q and not uncertain(other) and "318" in facts.legal_focus(other) and check_circumstances(other, r):
            r.data["research_only"] = True
            r.note("Check what was represented at the outset, any reliance and the resulting loss. Non-performance alone cannot settle the issue.")
            return True
        r.category("Clarify the account")
        r.note("Check for disputed facts, uncertainty, permission or age restrictions. No automatic punishment is assigned.")
        return False
    return check_circumstances(q, r)


def check_circumstances(q, r):
    if has(q, r"(?:not|never|no one|didn't|wasn't|didnt) (?:\w+ ){0,3}(?:elbow\w*|thump\w*|ram\w*|smash\w*|grab\w*|yank\w*|rip\w*|wrench\w*|remov\w*|carr(?:y|ied)|took|take)") or has(q, NEGATED_EVENT) or possible_self_injury(q):
        r.note(
            "Clarify whether someone else actually caused the harm. A denial, proposed act or possible self-injury needs separate review."
        )
        return False
    if has(q, SHARP + r"|cut|lacerat\w*|slashed|sliced") and has(q, BLADE_CAUTION):
        r.note(
            "Clarify how the injury occurred, who was affected and whether the object actually caused the injury."
        )
        return False
    # Do not treat a negated, hypothetical or disputed act as an admitted event.
    if has(
        q,
        r"(?:no|without|lack of) (?:any |the )?(?:intent\w*|aim|purpose) to (?:hurt|hit|injure|cause|break|inflict)|was not intentional|(?:no|never|not|didn't|hasn't|wasn't|did not|deny|denies|denied|falsely accused of|didnt|no one|without)(?: \w+){0,3} (?:punch\w*|assault\w*|assult\w*|attack\w*|thrash\w*|threat\w*|steal\w*|stole\w*|stabb\w*|stab|theft|hit|slap\w*|snatch\w*|kick\w*|intend\w*|confine\w*|push\w*|beat\w*|knock\w*)|allegation is false|false accusation|accident\w*|unintentional\w*|by mistake|joking|in jest|might have|could have|if someone|planning to|trying to|tried to|attempted to",
    ):
        r.note(
            "The account mentions a denial, uncertainty, accident or attempted act. Separate disputed facts from what actually occurred before matching a provision."
        )
        return False
    if has(
        q,
        r"sexual\w*|rape\w*|molest\w*|minor child|child|juvenile|underage|under 18|(?:[1-9]|1[0-7])[ -]year[ -]old|acid|dowry|caste|mob|gunshot|shot (?:him|her|me|the victim|at)|stabbed .{0,25}(?:chest|neck|head|abdomen)|knife .{0,25}(?:chest|neck|head|abdomen)|bleeding heavily|hate crime|gang|public servant|murdered|died|fatal|fatality|killed|death of|permanent disability|vegetative state|attempt to murder|intent to kill|tried to kill|robbed|robbery|kidnap\w*|extort\w*|unconscious|life threatening|police officer|constable|attacked by (?:five|six|seven|\d+)",
    ):
        r.category("Specialist review")
        r.note(
            "Serious harm, special circumstances or other offences may apply. No routine criminal penalty is offered. Have a qualified Indian lawyer review this promptly."
        )
        return False
    if has(q, r"no (?:self[ -]defen[cs]e|private defen[cs]e)") and has(
        q, r"but .{0,30}(?:defend\w*|protect\w*)"
    ):
        r.note("The account of defence conflicts. Clarify what happened first.")
        return False
    return True


def assess(q, supplied, r, evidence):
    if r.data.get("research_only"):
        return
    topics = set(evidence.topics)
    gesture = has(q, GESTURE)
    threat = has(q, THREAT) or "threat" in topics
    # A threat alone is not a completed contact offence. Keep an independent
    # direct route for Case 13, even when MiniLM is absent or below its margin.
    actions = re.sub(
        r"\b(?:threaten\w* to|will|about to|going to|would|to) (?:hit|punch|slap|beat|kick|attack|assault|shoot|stab|kill|hurt|push)\b",
        " ",
        q,
    )
    wounded_person = has(
        actions,
        rf"(?:cut|sliced|wounded) (?:the skin of |the skin on )?(?:my|her|his|their|the victim's|the man's|the woman's) (?:(?:left|right|upper|lower) )?{BODY}",
    )
    direct = has(actions, CONTACT) or wounded_person
    contact = direct or bool(topics & {"blade", "blow"})
    locked = has(q, LOCKED) or "confine" in topics
    route = has(q, ROUTE) or "block" in topics
    theft = has(q, TAKING) or bool(topics & {"theft", "snatch"})
    family(q, r, contact)
    if (
        contact
        and not direct
        and has(q, r"will|would|might|threat\w*|plan\w*|intends to|unless|if you")
    ):
        r.note(
            "Separate any completed injury from a threat or proposed act. Clarify which actions occurred."
        )
        return
    if not any((contact, gesture, threat, locked, route, theft)):
        return
    r.category("Criminal law")
    day, error = incident_date(q, supplied)
    if error:
        r.data["date_issue"] = error
        if not day and (
            "Before" in error or "future" in error or "conflict" in error or "Check" in error
        ):
            return
    else:
        r.data["date"] = day.isoformat()
    if (theft and (contact or threat or locked or gesture or route)) or (
        locked and (contact or threat or route)
    ):
        r.note(
            "Force, restraint or threats combined with another act can change the offence. Review this combination separately with counsel."
        )
        return
    if contact or gesture:
        if (
            has(q, r"knife|pistol|firearm|sword|gun|blade|dagger|cleaver|razor")
            and has(
                q,
                r"(?:carried|carrying|held|holding|having|had|displayed|brandished|armed with|showed) (?:a |his |her |the )?(?:sharp |heavy |large |small )?(?:knife|pistol|firearm|sword|gun|blade|dagger|cleaver|razor)",
            )
            and not has(q, r"stabb\w*|slashed|cut (?:me|him|her) with")
        ):
            r.note(
                "Clarify whether an object caused the injury or was merely present. Describe each act separately."
            )
            return
        q2 = re.sub(r"\b(no|without|neither) (?:a |any )?weapons? (?:or|and|nor) (?:any )?provocation\b", "no provocation", q)
        q2 = re.sub(
            r"\b(?:no|without|neither) (?:any )?(?:provocation|self[ -]defen[cs]e|private defen[cs]e) (?:and|or|nor) (?:any )?(?:provocation|self[ -]defen[cs]e|private defen[cs]e)\b",
            " ",
            q2,
        )
        q2 = re.sub(
            r"\b(?:no|without|neither|not in) (?:any |claim of |alleged |grave and sudden )?(?:self[ -]defen[cs]e|private defen[cs]e|provocation)\b",
            " ",
            q2,
        )
        if has(
            q2,
            r"(?:self[ -]|private )defen[cs]e|defend\w* (?:myself|himself|herself|themselves)|provok\w*|provocation|fought back|protecting (?:myself|himself|herself)|hit back|fight|retaliat\w*",
        ):
            r.note(
                "A defence, provocation or mutual force may change the analysis. Check the sequence of events, necessity and proportionality with counsel before considering a punishment."
            )
            return
        exception = r.ask(
            "exception",
            "no"
            if has(q, r"unprovoked|provocation") and has(q, r"(?:self[ -]|private )defen[cs]e")
            else "",
        )
        if exception == "yes":
            r.note(
                "A possible defence or provocation requires individual review. No routine penalty is shown."
            )
            return
        physical(q, r, gesture)
        if not exception:
            r.candidates.clear()
    if threat:
        intimidation(q, r)
    if locked or route:
        movement(q, r, locked)
    if theft:
        taking(q, r, "snatch" in topics or facts.possession_change(q) == "snatch")
    if not day or (
        len(r.candidates) > 0
        and any(
            not q["selected"] and q["key"] not in {"value", "domestic", "marriage"}
            for q in r.data["questions"]
        )
    ):
        r.candidates.clear()
    return
