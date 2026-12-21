"""Local event cues for clarification. No inference of guilt, actors' intent or injury severity."""

from dataclasses import dataclass
import re
import unicodedata

from .incident_help import corrected

# Each entry carries a neutral description, a question and a minimal phrase the
# existing rules can use after explicit confirmation of a regional-language cue.
DETAILS = {
    "entry": (
        "Entry into premises",
        "Who possessed the premises? Did the person enter or stay without authority, and for what purpose?",
        "",
    ),
    "damage": (
        "Damage to property",
        "What was damaged, who caused it and what loss was intended or known to be likely?",
        "",
    ),
    "harm": (
        "Physical contact or injury",
        "Who did what to whom? Check the injury, any weapon, intention, defence and medical record.",
        "A person was assaulted.",
    ),
    "threat": (
        "Threat or pressure",
        "What exactly was said, to whom, and was it meant to cause alarm or compel an act?",
        "A person was threatened.",
    ),
    "property": (
        "Possible taking of property",
        "Was the object actually moved without consent? Check purpose, possession, value and location.",
        "A possible theft was reported.",
    ),
    "snatch": (
        "Possible snatching",
        "Was property taken suddenly, quickly or forcibly from a person or their possession?",
        "An item was snatched.",
    ),
    "confine": (
        "Possible confinement",
        "Were all exits blocked? For how long and under what authority?",
        "A person was confined.",
    ),
    "block": (
        "Obstructed passage",
        "Which route was blocked, and did the person have a right to pass?",
        "A person blocked the path.",
    ),
    "missing": (
        "Missing property",
        "Was it misplaced, or did someone take it? Do not assume theft from a missing item.",
        "",
    ),
    "cheque": (
        "Returned cheque",
        "Check the debt, dates of presentation, bank return reason, written demand, receipt and payment.",
        "",
    ),
    "rent": (
        "Possession or eviction",
        "Which state is the property in? Check the agreement, tenancy or licence, expiry, exemption and notice.",
        "",
    ),
    "divorce": (
        "Marriage and separation",
        "Which marriage law applies? Are both parties still consenting?",
        "A divorce is being considered.",
    ),
    "maintenance": (
        "Financial support",
        "Which law and stage of proceedings apply? Is an interim order requested?",
        "Maintenance is being requested.",
    ),
}
ENGLISH = {
    "entry": r"(?:entered|broke into|barged into|forced (?:his|their|her) way into|walked into|came into|trespassed (?:on|into)) (?:\w+ ){0,4}(?:flat|home|house|premises|shop|room|apartment|office)|house trespass|(?:entered|trespassed on|went onto|went into|walked onto) (?:\w+ ){0,4}(?:land|plot|field|farm|garden|courtyard|compound|yard|orchard|warehouse|grounds|factory|workshop) (?:\w+ ){0,5}(?:intending|to intimidate|to insult|to annoy|to commit|with intent)",
    "damage": r"(?:smash\w*|damag\w*|vandalised|vandalized|destroyed|broke|shattered|wrecked) (?:\w+ ){0,4}(?:tv|television|door|window|laptop|car|bike|property|furniture|phone|mobile|shop|glass|windshield|camera)",
    "harm": r"(?:elbowed|thumped|assaulted|attacked|slapped|punched|kicked|stabbed|struck|thrashed|beaten|hit|beating|smacked|pushed|slashed|whacked|walloped|socked|slugged|clobbered)|(?:cut|sliced|nicked) (?:me|my|him|her|his)|(?:gave|landed|dealt) (?:\w+ ){0,3}(?:slap|blow|punch)",
    "threat": r"threat(?:s|en|ens|ened|ening)?|blackmail\w*|(?:would|will|going to|vowed to) (?:kill|harm|hurt|burn|beat|break|ruin|shoot|stab|hit|punch|slap|kick|attack)|death threats?",
    "property": r"stole|stolen|theft|pickpocketed|(?:walked|ran|made) (?:off|away) with (?:my|his|her|the) (?:wallet|phone|bag|purse)|(?:took|taken) (?:my|his|their|her|the) (?:wallet|phone|bag|purse|mobile|laptop)|(?:took|taken) .{1,45}without (?:my |his |her |their )?(?:consent|permission)",
    "snatch": r"snatch\w*|(?:grabbed|pulled) .{0,24}(?:out of|from) .{0,10}(?:hands?|neck)|(?:yanked|swiftly grabbed|ripped) .{0,30}(?:hand|neck)\w*",
    "confine": r"locked .{0,30}(?:in|inside|up)|confined|trapped (?:me|him|her|us)|held (?:me |us )?captive|prevented (?:me|him|her) from leaving",
    "block": r"(?:blocked|obstructed) .{0,20}(?:route|path|way|passage|road)",
    "missing": r"(?:misplaced|lost|missing) (?:my |our |his |her )?(?:phone|mobile|wallet|purse|bag)|(?:phone|mobile|wallet|purse|bag) (?:is |was |went |got )?(?:missing|misplaced|lost)",
    "cheque": r"cheques?|cheque bounce|negotiable instruments? act|n i act|ni act",
    "rent": r"landlord|landlady|tenant|tenants|tenancy|rent control|leave and licen[cs]e|rent agreement|rented flat",
}
# Keep scripts intact. Python's \b alone splits Indic vowel signs inside words.
LOCAL = {
    "snatch": r"chh?een\w*|chh?in (?:liya|li|gaya)|chh?een (?:liya|li|gaya)|jhapat\w*|his[kc]av\w*|छीन(?:ा|ी|कर)?|झपट(?:ा|ी)?|हिसकाव(?:ला|ली|ून|ले)?",
    "property": r"chor[iy]|chura(?:ya|yi| liya| li| ke)?|chorla|chorli|chorun|chori zali|chorila|चोरी|चोरीला|चोरून|चोरला|चोरली|चुराया|चुरा|चोरले",
    "missing": r"kho gaya|gum ho gaya|haravla|haravli|खो गया|गुम|हरवला|हरवली|हरवले",
    "harm": r"thapp?ad|maarpeet|marpit|marhan|maarhan|maarpit|maar(?:a|i)|mara|peeta|mukka|मारपीट|थप्पड़|थप्पड|मुक्का|मारहाण|मारले|मारला|मारली|मारा|पीटा|चाकूने वार",
    "threat": r"dhamk(?:i|aya|ata|iyan)|dhamak(?:i|ya)|जान से मारने|धमकी|धमक्या|धमकाया|जीवे मारण्याची|जिवे मारण्याची",
    "block": r"rasta rok\w*|रास्ता रोका|रस्ता अडवला|वाट अडवली",
    "confine": r"kamre me(?:in)? band|कमरे में बंद|खोलीत बंद|कोंडले|कोंडून",
    "entry": r"ghar (?:me|mein) ghus\w*|घर में घुसा|घरात घुसला|घरात शिरला",
    "damage": r"tod diya|तोड़ दिया|तोडला|फोडला|नुकसान केले",
    "cheque": r"चेक बाउंस|चेक बाऊन्स|धनादेश न वटणे",
    "rent": r"मकान मालिक|घरमालक|किरायेदार|भाडेकरू|makaan malik",
    "divorce": r"तलाक|घटस्फोट|talaq|talak|ghatasphot",
    "maintenance": r"गुजारा भत्ता|गुज़ारा भत्ता|पोटगी|guzara bhatta",
}
PHONE = r"phone|fone|mobile|cellphone|फोन|मोबाइल|मोबाईल|मोबायल"
DOUBT = r"nahi[n]?|nai|nhi|naahi|nako|nahiye|नाही|नहीं|नही|नको|गलती से|गलती|चूक|अपघाताने|चुकून|शायद|शक|खोटे|खोटी|अगर|जर|galti se|shayad|agar|चुकूनच|आत्मरक्षा|स्वसंरक्षण|बचाव|बचने|बचावासाठी|bachav|bachao|mazaak|by accident|by mistake|accidentally|self defence|self defense|in defence|in defense|false allegation|false complaint|in self defence|to save myself|in order to defend myself|in my own defence"
SENSITIVE = r"child|minor child|underage|juvenile|pocso|sexual\w*|rape\w*|minor girl|minor boy|kidnapp\w*|murder\w*|robbery|robbed|बच्चा|बच्चे|नाबालिग|अल्पवयीन|बलात्कार|balatkar|bachcha|baccha|minor aged|acid attack|gunshot|unconscious|died|extortion|fatal"
SPEAKER = r"(?:person [a-z]|accused (?:no )?\d+|[ab]|one (?:man|person|adult)|(?:the )?(?:first|second|other) (?:person|man|adult|woman)|another(?: person| man| adult| woman)?|(?:my |the |a |an )?(?:friend|neighbour|neighbor|stranger|brother|sister|man|woman|husband|wife|adult))"
VERBS = r"(?:elbowed|thumped|hit|attacked|beat|slapped|punched|injured|kicked|threatened|stole|grabbed|snatched|locked|stabbed|cut|entered|damaged|broke|pushed|blocked|did|carried|held|took|used|assaulted)"


def norm(text):
    q = corrected(unicodedata.normalize("NFKC", text).casefold().replace("’", "'"))
    return " ".join(re.sub(r"[^\w\u0900-\u097f]+", " ", q).split())


def match(q, pattern):
    return re.search(r"(?<![\w\u0900-\u097f])(?:" + pattern + r")(?![\w\u0900-\u097f])", q)


@dataclass(frozen=True)
class Reading:
    kinds: tuple
    regional: bool
    pause: str
    separate: bool
    phone: bool
    dwelling: bool
    actor_count: int

    @property
    def review(self):
        return [dict(kind=k, title=DETAILS[k][0], ask=DETAILS[k][1]) for k in self.kinds]


def read(text):
    q = norm(text)
    local = {k for k, p in LOCAL.items() if match(q, p)}
    regional = bool(
        local
        or re.search(r"[\u0900-\u097f]", q)
        or match(q, r"mera|meri|majha|maza|mujhe|mala|mere|majhi|majhe|mereko|usne|tyane|mujhko")
    )
    # A threatened act is not an actual blow or actual damage.
    facts = re.sub(
        r"\b(?:threatened to|will|would|going to|vowed to|trying to|might|may|could|tried to|to) (?:hit|stab|pun[c]h|beat|break|damage|cut|slap|attack|shoot|kick|hurt|kill|take|burn|destroy|push)\b",
        " ",
        q,
    )
    kinds = local | {k for k, p in ENGLISH.items() if match(q if k == "threat" else facts, p)}
    # A completed act of damage can accompany a second allegation. A fixed list
    # of possessions misses unusual objects. Route mixed reports to human review
    # without inferring ownership or an offence from the noun alone.
    if kinds & {"threat", "harm", "property", "snatch", "block", "confine"} and match(
        facts,
        r"(?:damaged|destroyed|vandalised|vandalized|wrecked|shattered|smashed|ruined|defaced) "
        r"(?:my|our|her|his|their|the|a|an) "
        r"(?!(?:reputation|name|career|health|life|face|arm|leg|nose|jaw|hand|tooth|teeth|wrist|head|eye|finger|fist|bone|skull)\b)\w+"
        r"|(?:my|our|his|her|their|the) (?:\w+ ){1,3}(?:was|were) (?:deliberately |wilfully |intentionally )?"
        r"(?:damaged|destroyed|vandalised|vandalized|wrecked|shattered|smashed|defaced)",
    ):
        kinds.add("damage")
    if match(q, r"grabbed (?:my|his|her) (?:wallet|phone|purse|bag)") and "snatch" not in kinds:
        kinds.add("property")
    if "snatch" in kinds:
        kinds.discard("property")
    if (
        regional
        and "threat" in kinds
        and not match(
            facts,
            r"thapp?ad|थप्पड़|थप्पड|punched|hit|assaulted|attacked|kicked|slapped|stabbed|मारहाण|मारपीट|मारले|मारला|मारा|maara|mara|beaten|beat|struck|cut|slashed|pushed|whacked|walloped|socked|clobbered|smacked",
        )
    ):
        kinds.discard("harm")
    if "cheque" in kinds and not match(
        q, r"bounce\w*|bounc\w*|dishonou?red?|return\w*|unpaid|insufficient|138|बाउंस|बाऊन्स|न वटणे"
    ):
        kinds.remove("cheque")
    # Never let a weapon, intention or injury in one actor's clause complete another's offence.
    actors = list(
        dict.fromkeys(
            m[1]
            for m in re.finditer(
                rf"\b({SPEAKER}) (?:then |deliberately |intentionally |also )*{VERBS}\b", q
            )
        )
    )
    # Count names in action positions only, discard actual names immediately.
    names = set(
        re.findall(
            rf"(?:^|[.;!?]\s*|\band\s+|\bwhile\s+|\bthen\s+)([A-Z][a-z]{{2,}}) (?:then |deliberately |intentionally |also )*{VERBS}\b",
            text,
        )
    )
    names -= set("They She His Her Someone Another Somebody".split())
    repeated = len(
        re.findall(
            r"\b(?:hit|punch(?:ed)?|attacked|slapped|kicked|stabbed|cut|assaulted|thrashed|smashed|beat)\b",
            facts,
        )
    ) > 1 and bool(
        match(
            facts,
            r"another|someone else|someone different|different person|somebody else|others?|whereas|while|one of|they|he and she|we both|later|again|next day|then she|then he",
        )
    )
    separate = (
        repeated
        or len(actors) > 1
        or len(names) > 1
        or bool(
            match(
                q,
                r"two (?:people|men|persons|attackers)|one .{1,55} another|दो लोग|दोघांनी|एकाने .{0,45} दुसऱ्याने",
            )
        )
    )
    dwelling = "property" in kinds and bool(
        match(
            q,
            r"(?:in|inside|from|into|at) (?:my |his |the |her |our |a |an )?(?:house|apartment|dwelling|home|flat|train|bus|metro|passenger vehicle)|(?:on|aboard) (?:the |a )?(?:train|bus|metro)|house theft|घरातून|घर में|घरातूनच|घरात|ghar se",
        )
    )
    pause = ""
    if match(q, SENSITIVE) or re.search(r"\b(?:[1-9]|1[0-7]) (?:year|years) old\b", q):
        pause = "A specialist issue may be involved. Check ages, injuries and special laws with an Indian lawyer. No ordinary penalty is assigned."
    elif match(q, DOUBT) or (
        regional
        and match(
            q,
            r"not|never|didn t|didnt|wasn t|isn t|did not|if|maybe|no one|हो सकता|संशय|आरोप|नसताना|केले नाही|चुकुन",
        )
    ):
        pause = "Clarify any denial, accident, uncertainty or possible defence. Record what occurred and who did it before applying a provision."
    elif "missing" in kinds:
        pause = "A missing item alone does not establish theft. Describe what was seen, including any taking or permission."
    return Reading(
        tuple(k for k in DETAILS if k in kinds),
        regional,
        pause,
        separate,
        bool(match(q, PHONE)),
        dwelling,
        max(len(actors), len(names)),
    )


def regional_phrase(reading):
    if len(reading.kinds) != 1:
        return ""
    return DETAILS[reading.kinds[0]][2]
