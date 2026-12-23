"""Interpret supported incidents with grounded observations and verified BNS clauses.

The planner is fallible. An observation must point into a user turn. The app
chooses the statutory branch, resolves thresholds and supplies any sentence.
No free-form model answer is used for these penalties.
"""

import re

from .case_authority import attach
from .case_law import RULES
from .grounded_ai import FACTS

PUNISHMENT = re.compile(
    r"(?i)\b(?:sentenc\w*|punish\w*|penalt\w*|imprison\w*|jail|fines?|prison|saza\w*|सजा|शिक्षा)\b"
)
NEG = r"\b(?:no|never|not|without|denied|neither|didn't|wasn't|didn’t|wasn’t|nahi|नहीं|ruled out|negative for|no sign of)\b"
DENIED = re.compile(NEG + r"(?:(?!\b(?:but|however|then)\b)[^.,!?]){0,42}$")
HARM = r"\b(?:pain\w*|hurt\w*|bruis\w*|injur\w*|bled|bleeding|wound\w*|swelling|cut|burn\w*|sore|ache\w*|dard|दर्द)\b"
BREAK = r"\b(?:fractur\w*|dislocat\w*|broke|broken|tooth knocked out)\b"
MEANS = r"\b(?:kni(?:fe|ves)|blade|razor|sword|dagger|gun\w*|shot|stabb\w*|poison\w*|fire|boiling|heated|chaku|चाकू)\b"
AGGRAVATED = r"\b(?:kill\w*|murder\w*|death|grievous|break|burn\w*|fire|jaan|मार डाल\w*)\b"
NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split()
TIME = re.compile(
    r"\b(\d{1,5}|"
    + "|".join(NUMBERS)
    + r"|an?)\s*(?:full |whole |complete )?(minutes?|mins?|hours?|hrs?|days?|weeks?|din|ghante)\b"
)
MONEY = re.compile(r"(?:₹|\brs\.?|\binr)\s*([\d,]+)|\b([\d,]+)\s*(?:rupees|inr|रुपये)\b")


def clean(s):
    return " ".join(s.casefold().split())


def turns(text):
    # The clarification is visible context for the model, never factual evidence.
    return clean(re.sub(r"(?im)^\s*you asked me:.*$", "", text))


def affirmed(text, pattern):
    return any(not DENIED.search(text[: m.start()]) for m in re.finditer(pattern, text))


def supported(span, text):
    # Some providers shorten evidence with an ellipsis. Require all fragments
    # in order, with a small gap. Do not bridge a denial in that gap.
    cursor = 0
    for part in re.split(r"\s*(?:\.{3}|…)\s*", span):
        if len(part) < 3:
            return False
        pos = text.find(part, cursor)
        if pos < 0 or (cursor and (pos - cursor > 220 or re.search(NEG, text[cursor:pos]))):
            return False
        cursor = pos + len(part)
    return True


def corroborate(facts, proposed, text):
    """Cross-check physical events against the original, not the proposed section.

    A broad observation may omit a more specific fact. Only promote it when
    language for the qualifying event itself can be located in the account.
    """
    harm = {"bodily_hurt", "bone_or_tooth_fracture", "dangerous_means_caused_hurt"}
    if proposed & harm:
        if affirmed(
            text,
            r"\b(?:confirmed|revealed|showed|diagnosed|found|detected)\b[^.!?]{0,35}\b(?:fracture|dislocation|broken)\b",
        ) and affirmed(text, BREAK):
            facts.add("bone_or_tooth_fracture")
        if affirmed(
            text,
            r"\b(?:cut|slash\w*|slic\w*|stab\w*|pierc\w*)\b[^.!?]{0,45}\b(?:with|using)\b[^.!?]{0,30}"
            + MEANS,
        ) and affirmed(text, MEANS):
            facts.add("dangerous_means_caused_hurt")
        if affirmed(text, HARM) and affirmed(
            text, r"\b(?:slapp\w*|punch\w*|struck|hit|kick\w*|push\w*|shov\w*)\b"
        ):
            facts.add("bodily_hurt")
    gesture = affirmed(
        text, r"\b(?:swung|raised|waved|brandished|shook|lunged|pointed|gestured|rushed|advanced)\b"
    )
    imminent = affirmed(
        text, r"\b(?:immediate|imminent|about to|straight away|any second|right then)\b"
    )
    if (
        gesture
        and imminent
        and proposed
        and re.search(r"\b(?:blow|fist|strike|hit|punch|force|attack|beat|stick|weapon)\b", text)
    ):
        facts.add("gesture_immediate_force")
    if "gesture_immediate_force" in facts and not gesture and not imminent:
        facts.discard("gesture_immediate_force")
    if (
        "confined_all_exits" in facts
        and TIME.search(text)
        and re.search(
            r"\b(?:locked|confined|trapped|held|detained|kept|could not leave)\b[^.!?]{0,110}\bfor\b|\bfor\b[^.!?]{1,35}\b(?:locked|confined|kept|could not leave)\b",
            text,
        )
    ):
        facts.add("confinement_duration")
    if "theft" in facts and amount(text) is not None:
        facts.add("stolen_value")
        if affirmed(text, r"\bfirst (?:ever )?conviction\b"):
            facts.add("first_conviction")
        if affirmed(text, r"\b(?:returned|restored|handed back|repaid|gave back)\b"):
            facts.add("property_or_value_returned")
    if proposed & {"threat_to_alarm_or_compel", "threat_death_grievous_or_arson"}:
        threat = affirmed(
            text,
            r"\b(?:threat\w*|frighten\w*|scare\w*|intimidat\w*|unless|compel\w*|alarm\w*|dhamki|dhamkaya)\b",
        )
        if not threat:
            facts.difference_update({"threat_to_alarm_or_compel", "threat_death_grievous_or_arson"})
        elif affirmed(
            text,
            r"\b(?:threaten\w* to|will|would|going to|shall)\s+(?:kill|murder|burn down|burn|break (?:my|his|her|your) (?:arm|leg))\b|\bdeath threat\b",
        ):
            facts.add("threat_death_grievous_or_arson")


def explicit_events(text):
    """Recover explicit events when extraction omits or mislabels an action.

    Require separate clues about the act and its context. A bare duration,
    value, offence name, or the text of a clarification cannot trigger a rule.
    """
    found = set()
    if affirmed(
        text,
        r"\b(?:locked|confined|trapped|shut|held|kept)\b[^.!?]{0,45}\b(?:inside|in|captive|prisoner|up|detained)\b",
    ) and re.search(
        r"\b(?:against (?:my|his|her|their) will|(?:no|only) (?:other )?(?:exit|way out)|could(?:n't| not) (?:get out|leave|escape)|all exits)\b",
        text,
    ):
        found.add("confined_all_exits")
    takeaway = affirmed(
        text,
        r"\b(?:took|stole|removed|pocketed|took away|carried away)\b[^.!?]{0,50}\b(?:my|his|her|their|from)\b",
    )
    consent = (
        r"\bwithout (?:any |my |his |her |their )?(?:permission|consent|asking|authori[sz]ation)\b"
    )
    if (
        takeaway
        and re.search(consent, text)
        and affirmed(
            re.sub(consent, " ", text),
            r"\b(?:dishonest\w*|intend\w* to keep|to keep (?:it|them)|to sell|stole|for (?:himself|herself|themselves))\b",
        )
    ):
        found.add("theft")
    if affirmed(text, r"\b(?:snatch\w*|jhapat\w*|chheen\w*|yanked|wrenched)\b") and re.search(
        r"\b(?:from (?:my|his|her|their)|haath se|mere haath|suddenly|achanak)\b", text
    ):
        found.add("sudden_seizure")
    if affirmed(
        text,
        r"\b(?:would|will|shall|threatened to|going to)\s+(?:kill|murder|smash|damage|destroy|burn|hurt|defame|ruin|assault|break|injure)\b",
    ) and affirmed(
        text,
        r"\b(?:unless|to (?:scare|frighten|coerce|force|silence|intimidate|alarm|compel)|if (?:i|she|he|they|you))\b",
    ):
        found.add("threat_to_alarm_or_compel")
    if affirmed(
        text,
        r"\b(?:slapped|punched|hit|kicked|struck|pushed|shoved|beat|cut|stabbed|sliced)\s+(?:me|him|her|them|my|his|their|the victim)\b",
    ) and affirmed(text, HARM):
        found.add("bodily_hurt")
    return found


def same_payment_intent(span, text):
    """An intention about performance is an element, not an additional event.

    Only absorb a complete phrase about the promised performance. Leave extra
    conduct in a longer span for separate review.
    """
    return bool(
        re.fullmatch(
            r"(?:(?:he|she|they|the seller|the supplier|the vendor) )?"
            r"(?:knew (?:that )?(?:he|she|they) (?:would|could) (?:never|not)|"
            r"never (?:planned|intended|meant) to|had no intention of) "
            r"(?:deliver(?:ing)?|ship(?:ping)?|perform(?:ing)?|supply(?:ing)?)"
            r"(?: (?:it|them|the (?:order|goods|items|service|work)))?[.!]?",
            span,
        )
        and payment_issue(text) == "deception_induced_payment"
    )


def observations(plan, text):
    """Ignore invented, truncated or unsupported spans. Never display model strings."""
    rows = plan.get("observations", [])
    if not isinstance(rows, list):
        return set()
    facts = set()
    for row in rows[:24]:
        if not isinstance(row, dict) or row.get("fact") not in FACTS:
            continue
        evidence = row.get("evidence")
        if not isinstance(evidence, str):
            continue
        span = clean(evidence).strip(' "“”')
        if not 3 <= len(span) <= 450 or not supported(span, text):
            continue
        fact = row["fact"]
        # A span starting just after a denial cannot convert it into evidence.
        if fact not in ("honest_then_failed", "single_approach_ended", "unclear_initial_intent"):
            if not affirmed(text, re.escape(re.split(r"\.{3}|…", span)[0].strip())):
                continue
        if fact == "other_offence" and (
            same_payment_intent(span, text)
            or re.search(
                r"\b(?:doctor|medical report|x-ray|diagnos\w*|healed|treatment|examined)\b", span
            )
            or re.search(r"\b(?:no lawful (?:reason|authority)|against my will)\b", span)
            or re.search(r"\b(?:punch\w*|slap\w*|kick\w*|hit|struck)\b", span)
            and affirmed(text, BREAK)
        ):
            continue
        facts.add(fact)
    proposed = {r.get("fact") for r in rows[:24] if isinstance(r, dict) and r.get("fact") in FACTS}
    explicit = explicit_events(text)
    facts.update(explicit)
    proposed.update(explicit)
    corroborate(facts, proposed, text)
    # A route can be obstructed without locking anyone in or threatening them.
    # Look for an action, an actual route and an interference with passage together.
    if (
        proposed
        and affirmed(
            text, r"\b(?:block\w*|barricad\w*|obstruct\w*|stood (?:in|across)|barred|blocked off)\b"
        )
        and re.search(
            r"\b(?:footpath|pavement|street|path|route|road|lane|bridge|way|passage|entrance)\b",
            text,
        )
        and re.search(
            r"\b(?:pass\w*|walk\w*|enter\w*|right of way|go\w*|cross\w*|proceed\w*)\b", text
        )
    ):
        if facts == {"other_offence"}:
            facts.clear()
        facts.add("blocked_direction")
    if "theft" in facts and affirmed(
        text, r"\b(?:jhapat\w*|chheen\w*|snatch\w*|yanked|wrenched)\b"
    ):
        facts.add("sudden_seizure")
    # The planner can rephrase a span. For a contact allegation, check the
    # separate behaviours directly instead of accepting a paraphrased quote.
    contact_question = (
        re.search(r"\bstalk\w*\b", text)
        or (
            affirmed(text, r"\b(?:followed|trailed|pursued)\b")
            and re.search(r"\b(?:repeated\w*|several times|every day|kept trying)\b", text)
        )
    ) and re.search(r"\b(?:asked|approached|invited|followed|contacted|pursued)\b", text)
    if contact_question or proposed.intersection(
        {"repeated_pursuit_after_refusal", "single_approach_ended"}
    ):
        pursued = affirmed(text, r"\b(?:follow\w*|trail\w*|pursu\w*)\b")
        repeated = affirmed(
            text,
            r"\b(?:repeated\w*|several times|again and again|every (?:day|night)|kept (?:trying|calling))\b",
        )
        refused = re.search(
            r"\b(?:declin\w*|refus\w*|reject\w*|disinterest|told \w+ to stop|said no|not want\w*)\b",
            text,
        )
        if (
            pursued
            and repeated
            and refused
            and re.search(
                r"\b(?:contact\w*|interaction|relationship|date|dating|call\w*|approach\w*|messag\w*|meet\w*)\b",
                text,
            )
        ):
            facts.add("repeated_pursuit_after_refusal")
            facts.discard("single_approach_ended")
        elif (
            refused
            and re.search(
                r"\b(?:left|stopped|went away|no further|never|did not contact|didn't contact|no more|no follow\w*)\b",
                text,
            )
            and re.search(r"\b(once|one time|only one|single)\b", text)
            and not pursued
            and not repeated
            and not affirmed(text, r"\bmonitor\w*\b")
        ):
            facts.add("single_approach_ended")
            facts.discard("repeated_pursuit_after_refusal")
        else:
            facts.discard("single_approach_ended")
            facts.discard("repeated_pursuit_after_refusal")
            facts.add("unclear_pursuit")
    return facts


def duration(text):
    # Do not guess which event a competing time, range or approximation describes.
    matches = list(TIME.finditer(text))
    if len(matches) != 1:
        return None
    match = matches[0]
    before = text[: match.start()]
    if re.search(
        r"(?:\d[.,\-–]|about |nearly |around |almost |(?:less|more) than |at (?:least|most) | to | or |under |over )$",
        before,
    ) or DENIED.search(before):
        return None
    n, unit = match.groups()
    count = int(n) if n.isdigit() else NUMBERS.index(n) if n in NUMBERS else 1
    factor = (
        1
        if unit.startswith("min")
        else 60
        if unit.startswith(("h", "gh"))
        else 10080
        if unit.startswith("w")
        else 1440
    )
    return count * factor or None


def amount(text):
    values = [a or b for a, b in MONEY.findall(text)]
    if len(values) == 1 and re.fullmatch(r"\d{1,9}|\d{1,3}(?:,\d{2})*,\d{3}", values[0]):
        if not re.search(
            r"\d\.\d|(?:about|roughly|around|at least|under|over|less than|more than)\s*(?:₹|rs|inr|\d)|\d\s*(?:lakh|crore|thousand|k)\b",
            text,
        ):
            return int(values[0].replace(",", ""))
    return None


class Review:
    def __init__(self, penalties):
        self.penalties = penalties
        self.points = []
        self.questions = []
        self.sentences = 0

    def add(self, text, *keys):
        self.points.append((text, keys))

    def penalty(self, key, wording=None, *extra):
        if self.penalties:
            self.sentences += 1
            title = "Possible punishment on conviction under BNS " + key + ". "
            self.add(title + (wording or RULES[key].penalty), key, *extra)

    def ask(self, question):
        if question not in self.questions:
            self.questions.append(question)

    def injury(self, f, text):
        broken = "bone_or_tooth_fracture" in f and affirmed(text, BREAK)
        weapon = "dangerous_means_caused_hurt" in f and affirmed(text, MEANS)
        if ("bone_or_tooth_fracture" in f and not broken) or (
            "dangerous_means_caused_hurt" in f and not weapon
        ):
            self.ask("What injury was confirmed, and what actually caused it?")
            return
        if (
            affirmed(text, r"\b(?:suspected|possible|potential|unconfirmed)\s+(?:bone )?fracture\b")
            or re.search(
                r"\b(?:fracture|dislocation) (?:was |is )?(?:ruled out|unconfirmed|not confirmed)\b",
                text,
            )
            and broken
        ):
            self.ask("What did the medical report confirm about the injury?")
            return
        if weapon and (
            not affirmed(text, HARM)
            and not broken
            or re.search(
                r"\b(?:never used|did not use|didn't use|still sheathed|left in|kept it in|only carrying|only carried|not used)\b",
                text,
            )
        ):
            self.ask("Did the object cause the injury or was it only present?")
            return
        if not broken and affirmed(
            text, r"\b(?:fracture|dislocation|broken (?:bone|arm|leg|tooth|jaw))\b"
        ):
            self.ask("Did the medical report confirm a fracture or dislocation?")
            return
        if not broken and not weapon and not affirmed(text, HARM):
            self.ask("Was there bodily pain or injury, and how did it happen?")
            return
        if broken:
            self.add(
                "A fracture or dislocation of a bone or tooth is listed as grievous hurt in BNS 116(g). Under 117(1), check whether grievous hurt was intended or known to be likely. Medical evidence alone cannot establish intent.",
                "116(g)",
                "117(1)",
            )
        else:
            self.add(
                "Even brief bodily pain can be hurt under BNS 114. For 115(1), check that the act caused the hurt and that the person intended it or knew it was likely.",
                "114",
                "115(1)",
            )
        if weapon:
            self.add(
                "BNS 118(1) covers hurt actually caused by specified dangerous means, including a cutting or stabbing instrument. Simply carrying it would be insufficient.",
                "118(1)",
            )
        key = ("118(2)" if weapon else "117(2)") if broken else ("118(1)" if weapon else "115(2)")
        if self.penalties:
            exception = "122(2)" if broken else "122(1)"
            self.penalty(key, RULES[key].penalty + " Check the exception in BNS " + exception + ".")

    def movement(self, f, text):
        if "confined_all_exits" in f:
            self.add(
                "BNS 127(1) concerns being wrongfully kept within a boundary with no way to leave. Check all exits and any lawful authority to detain.",
                "127(1)",
            )
            minutes = duration(text) if "confinement_duration" in f else None
            if minutes is None:
                self.ask("How long was the person continuously prevented from leaving?")
                return
            key = "127(4)" if minutes >= 14400 else "127(3)" if minutes >= 4320 else "127(2)"
            band = {
                "127(2)": "less than 3 days",
                "127(3)": "at least 3 but fewer than 10 days",
                "127(4)": "10 days or longer",
            }[key]
            self.penalty(key, "For " + band + ", " + RULES[key].penalty.lower())
        elif "blocked_direction" in f:
            self.add(
                "BNS 126(1) covers voluntarily stopping someone from going in a direction they have a right to take, even if another route is open. Check the good-faith exception for a private way.",
                "126(1)",
            )
            self.penalty("126(2)")

    def property(self, f, text):
        if not f.intersection({"theft", "sudden_seizure"}):
            return
        self.add(
            "For theft under BNS 303(1), check that someone dishonestly moved movable property out of another person's possession without consent.",
            "303(1)",
        )
        if "sudden_seizure" in f:
            self.add(
                "A sudden, quick or forcible taking from a person or their possession during theft raises snatching under BNS 304(1). Check how the item was taken.",
                "304(1)",
            )
            self.penalty("304(2)")
            return
        value = amount(text) if "stolen_value" in f else None
        first = "first_conviction" in f and affirmed(text, r"\bfirst (?:ever )?conviction\b")
        restored = "property_or_value_returned" in f and affirmed(
            text, r"\b(returned|restored|gave back|handed back|repaid|paid back)\b"
        )
        denied_return = re.search(
            r"\b(?:never|not|wasn't|wasn’t|no)\s+(?:been |yet |ever )?(?:returned|restored|repaid|given back|return|restoration)\b",
            text,
        )
        if first and value and value < 5000 and denied_return:
            wording = "Even below ₹5,000, the community service proviso requires restoration of the property or return of its value. Without either, the ordinary first-conviction range is up to 3 years in prison, a fine, or both."
        elif value is not None and value >= 5000:
            wording = "The community service exception requires a value strictly below ₹5,000. The stated amount is outside it. For an ordinary first conviction, up to 3 years in prison, a fine, or both."
            if not first:
                wording += (
                    " A repeat conviction carries 1 to 5 years of rigorous imprisonment and a fine."
                )
        elif value is not None and value > 0 and first and restored:
            wording = "The value is below ₹5,000. If this is the first conviction and the item was restored or its value returned, the proviso specifies community service."
        else:
            wording = RULES["303(2)"].penalty
            if self.penalties:
                self.ask(
                    "What was the item's value, was it or its value returned, and was this a first conviction?"
                )
        self.penalty("303(2)", wording)

    def evaluate(self, f, text):
        if f.intersection({"bodily_hurt", "bone_or_tooth_fracture", "dangerous_means_caused_hurt"}):
            self.injury(f, text)
        elif "gesture_immediate_force" in f:
            self.add(
                "Physical contact is unnecessary for assault under BNS 130. Check whether a gesture or preparation was intended or known to be likely to make someone present expect immediate criminal force. Words alone are insufficient.",
                "130",
            )
            self.penalty(
                "131",
                RULES["131"].penalty
                + " This is the ordinary provision where there was no grave and sudden provocation.",
            )
        self.movement(f, text)
        self.property(f, text)
        if f.intersection({"threat_to_alarm_or_compel", "threat_death_grievous_or_arson"}):
            self.add(
                "A threat to a person, reputation or property can raise BNS 351(1). Check for intent to cause alarm or make someone do something they need not do or give up something they have a right to do.",
                "351(1)",
            )
            if "threat_death_grievous_or_arson" in f and not affirmed(text, AGGRAVATED):
                self.ask("What harm did the person actually threaten?")
            elif affirmed(text, AGGRAVATED) and "threat_death_grievous_or_arson" in f:
                self.penalty(
                    "351(3)",
                    "For a threat of death, grievous hurt or destruction of property by fire, "
                    + RULES["351(3)"].penalty.lower(),
                )
            else:
                self.penalty(
                    "351(2)",
                    "For an ordinary threat outside the aggravated categories, "
                    + RULES["351(2)"].penalty.lower(),
                )
        if "unclear_pursuit" in f:
            self.ask(
                "Was there repeated following and attempted contact after a clear refusal, or any electronic monitoring?"
            )
        elif "single_approach_ended" in f:
            self.add(
                "One approach that ended on refusal, with no electronic monitoring, does not by itself support a stalking penalty. BNS 78(1)(i) requires following a woman and repeated attempts by a man at personal contact despite clear disinterest. Electronic monitoring is a separate issue under 78(1)(ii).",
                "78(1)",
            )
        elif "repeated_pursuit_after_refusal" in f:
            self.add(
                "Under BNS 78(1)(i), check whether a man followed a woman and repeatedly contacted or tried to contact her for personal interaction despite clear disinterest. Check the exceptions for authorised crime prevention, legal duties or reasonable and justified conduct.",
                "78(1)",
            )
            self.penalty(
                "78(2)",
                "First conviction, up to 3 years in prison and liability to a fine. Second or later conviction, up to 5 years in prison and liability to a fine.",
            )
        if f.intersection(
            {"deception_induced_payment", "honest_then_failed", "unclear_initial_intent"}
        ):
            self.add(
                "BNS 318(1) turns on deception. Illustration (g) distinguishes a dishonest promise used to obtain an advance from a genuine plan that failed later.",
                "318(1)",
                "318 illustration (g)",
            )
            if "honest_then_failed" in f:
                self.add(
                    "If the seller honestly intended to deliver when paid, later non-delivery alone does not establish cheating. A civil claim for breach of contract may remain.",
                    "318 illustration (g)",
                )
            elif "deception_induced_payment" in f:
                self.penalty(
                    "318(4)",
                    "If deception from the outset dishonestly induced the payment or delivery of property, up to 7 years in prison and liability to a fine.",
                )
            else:
                self.ask(
                    "What evidence shows what the person intended when they received the money?"
                )
        if "other_offence" in f and self.points:
            self.ask(
                "There may be another issue outside this review. Can you describe that event separately?"
            )


def payment_issue(text):
    """Non-performance is not enough to infer a dishonest promise."""
    if not re.search(r"\b(?:paid|payment|money|advance|deposit|transferred)\b", text):
        return ""
    if not re.search(
        r"\b(?:deliver\w*|ship\w*|supply|perform\w*|order\w*|promise\w*|contract|refund\w*)\b", text
    ):
        return ""
    honest = affirmed(
        text, r"\b(?:honestly|genuinely|in good faith|intended in good faith|initially intended)\b"
    ) or re.search(r"\b(?:no (?:initial )?(?:fraud|deception|false promise)|never misled)\b", text)
    deception = affirmed(
        text,
        r"\b(?:false promise|lied|deceiv\w*|never intend\w*|never plan\w*|knew.{1,35}(?:never|not)|dishonest\w*|fraudulent\w*)\b",
    )
    if honest and not deception:
        return "honest_then_failed"
    if deception and not honest:
        return "deception_induced_payment"
    return "unclear_initial_intent"


def resolve(plan, text, docs, period, provider, notice):
    allowed = next((d["id"] for d in docs.values() if d["code"] == "BNS"), None)
    if (
        not allowed
        or period.status not in ("current", "unknown")
        or plan.get("intent") not in ("search", "clarify", None)
    ):
        return None
    text = turns(text)
    # Keep plain document research available when the model only returns terms.
    if (
        plan.get("intent") == "search"
        and not plan.get("observations")
        and not PUNISHMENT.search(text)
    ):
        return None
    facts = observations(plan, text)
    payment = payment_issue(text)
    if payment and (
        PUNISHMENT.search(text)
        or facts.intersection(
            {"deception_induced_payment", "honest_then_failed", "unclear_initial_intent"}
        )
    ):
        facts.difference_update(
            {"deception_induced_payment", "honest_then_failed", "unclear_initial_intent"}
        )
        facts.add(payment)
    elif (
        plan.get("intent") == "clarify"
        and not explicit_events(text)
        and not facts.intersection({"single_approach_ended", "repeated_pursuit_after_refusal"})
    ):
        return None
    elif "deception_induced_payment" in facts:
        facts.discard("deception_induced_payment")
        facts.add("unclear_initial_intent")
    if not facts:
        return None
    if not PUNISHMENT.search(text) and re.search(
        r"\b(?:fir|file a complaint|police report|bail|evidence rules|procedure|how (?:can|do) i report)\b",
        text,
    ):
        return None
    dated = period.status == "current" or re.search(
        r"\b20(?:2[5-9]|[3-9]\d)\b", MONEY.sub("", text)
    )
    review = Review(bool(PUNISHMENT.search(text)))
    if facts == {"other_offence"}:
        return None
    if facts.intersection({"theft", "sudden_seizure"}) and facts.intersection(
        {
            "bodily_hurt",
            "bone_or_tooth_fracture",
            "confined_all_exits",
            "threat_to_alarm_or_compel",
            "threat_death_grievous_or_arson",
        }
    ):
        review.ask(
            "Was force, a threat or confinement used to take or carry away the property? The connection can change the offence."
        )
    elif affirmed(
        text,
        r"\b(?:minor child|underage|juvenile|under 18|(?:[1-9]|1[0-7])[ -]year[ -]old|sexual assault|acid attack|permanent disability|attempted murder|life threatening|kidnap\w*|extort\w*|robbery|self[- ]defence|accidentally|by accident)\b",
    ):
        review.ask(
            "Additional facts or special laws may change the result. Please have a lawyer review this incident before relying on any penalty."
        )
    elif not dated and facts - {"other_offence"}:
        review.ask(
            "When did this happen? The incident date determines which criminal law to check."
        )
    elif {"honest_then_failed", "deception_induced_payment"} <= facts or {
        "single_approach_ended",
        "repeated_pursuit_after_refusal",
    } <= facts:
        review.ask("Which account describes what happened? Please clarify the conflicting details.")
    else:
        review.evaluate(facts, text)
    if not review.points and not review.questions:
        return None
    points, sources = attach(review.points, allowed) if review.points else ([], [])
    warning = ""
    if review.sentences > 1:
        warning = (
            "These are separate possible provisions. Do not add their maximum penalties together."
        )
    return dict(
        status=("partial" if review.questions else "answered") if points else "insufficient",
        provider=provider,
        notice=notice,
        modes=["incident-review"],
        sources=sources,
        points=points,
        warning=warning,
        clarification=" ".join(review.questions),
    )
