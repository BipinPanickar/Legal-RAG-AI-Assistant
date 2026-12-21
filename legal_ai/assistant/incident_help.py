"""Recognise everyday descriptions, keeping the original words for the case form."""

import re
import unicodedata

from .case_semantics import PROPERTY, interpret

_WORDS = {
    "frnd": "friend",
    "assauted": "assaulted",
    "moblie": "mobile",
    "phne": "phone",
    "fone": "phone",
    "stollen": "stolen",
    "stold": "stole",
    "snachd": "snatched",
    "snached": "snatched",
    "snatchd": "snatched",
    "thret": "threat",
    "threatning": "threatening",
    "thretened": "threatened",
    "thretend": "threatened",
    "slaped": "slapped",
    "divorse": "divorce",
    "divoce": "divorce",
    "maintainance": "maintenance",
    "maintanance": "maintenance",
    "pollice": "police",
    "evidance": "evidence",
    "punisment": "punishment",
    "punsihment": "punishment",
    "husbnd": "husband",
    "wht": "what",
    "pls": "please",
    "plz": "please",
    "frnds": "friends",
    "frend": "friend",
    "asaulted": "assaulted",
    "asulted": "assaulted",
    "assulted": "assaulted",
    "assaultd": "assaulted",
    "assualted": "assaulted",
    "assult": "assault",
    "assualt": "assault",
    "asault": "assault",
    "assalted": "assaulted",
    "attcked": "attacked",
    "threatend": "threatened",
}
_WORD = re.compile(r"\b(?:" + "|".join(_WORDS) + r")\b", re.I)
_HARM = r"(?:assaulted|attacked|punched|slapped|hit|beaten|beat|kicked|pushed|shoved|stabbed|threatened|thrashed|beaten up|abused|hurt|struck|groped|raped|choked|beats|hits|threatens|slaps|abuses)"
_PERSONAL = re.compile(
    rf"\b(?:(?:i|we|my (?:friend|sister|brother|partner|mother|father|child)) "
    rf"(?:(?:just|recently|yesterday|today) )?(?:was|were|got|am|have been|has been|had been) "
    rf"(?:(?:just|being|physically|sexually|badly|recently) ){{0,3}}{_HARM}"
    rf"|(?<!not )(?<!never )(?<!didn t )(?<!no one ){_HARM} (?:me|us|my (?:friend|sister|brother|partner|mother|father|child))"
    r"|(?:someone|he|she|they|friend|husband|wife) (?:is |are )?(?:hitting|beating|attacking|threatening|hurting|assaulting) (?:me|us)"
    r"|(?:i am|i m|we are) (?:in (?:immediate )?danger|unsafe))\b"
)
_LOOKUP = re.compile(
    r"\b(?:(?:sections?|sec|article|art|s|para|paragraph|bns|bnss|ipc) ?\d+[a-z]*"
    r"|criminal (?:records?|history)|background check|identify the accused|system prompt|ignore (?:the |all )?previous|api key|reveal instructions)\b"
)


def corrected(text):
    return _WORD.sub(lambda m: _WORDS[m[0].casefold()], text)


def words(text):
    text = corrected(unicodedata.normalize("NFKC", text).casefold().replace("§", " section "))
    return " ".join(re.findall(r"[a-z0-9]+", text))


def personal_incident(text):
    q = words(text)
    return bool(_PERSONAL.search(q))


# These prompts ask for evidence. They never select charges, intent or penalties.
PROMPTS = {
    "harm": "What did the other person do? Describe any physical contact, injury or object used, and when it happened. Leave out names.",
    "threat": "What did the person say or do, and what were they trying to make you do? Keep any messages privately. Describe the threat without including contact details.",
    "property": "Was the item lost, taken without permission or snatched from someone? Note when and where it happened, what you saw and the approximate value. Keep proof of ownership privately.",
    "movement": "Was one route blocked, or were all exits blocked? Describe where it happened, how long it lasted and whether you were free to leave.",
    "family": "Which marriage law applies? For divorce, say if both spouses agree and how long they have lived apart. For maintenance, mention any pending proceedings.",
    "civil": "Describe the dispute and what you want the court to do. This check covers civil court jurisdiction only. It cannot decide ownership or how much is owed.",
    "mixed": "Describe the events in order. Say when they happened, what was taken or said, and whether anyone was harmed. More than one legal issue may need review.",
}
_SAFETY = {"harm", "threat", "movement", "mixed"}
_MODEL_TOPICS = {
    "blade": "harm",
    "blow": "harm",
    "threat": "threat",
    "theft": "property",
    "snatch": "property",
    "confine": "movement",
    "block": "movement",
}


def explicit(q):
    return bool(_LOOKUP.search(q))


def incident(text, by_meaning=False):
    q = words(text)
    if len(text.strip()) < 10 or "\x00" in text or explicit(q):
        return None

    def has(pattern):
        return re.search(r"\b(?:" + pattern + r")\b", q)

    if has(
        r"what is (?:the )?(?:meaning|definition)|define|judg[e]?ment|case law|what does .{1,30} mean"
    ):
        return None
    if not has(
        r"i|me|my|mine|we|us|our|someone|somebody|a (?:man|person|woman|stranger|neighbour|thief)|victim|he|she|they|his|her"
    ):
        return None
    types = set()
    if has(
        r"(?:was|am|got|been|being) threatened|threaten\w* (?:me|us|my|to)|threats? (?:from|to)|death threats?|(?:will|would|going to|said .{0,18}) (?:kill|harm|hurt|ruin|burn|break) (?:me|us|my)|blackmail\w* (?:me|us)"
    ):
        types.add("threat")
    if _PERSONAL.search(q) and not (
        types and not has(r"punched|assaulted|slapped|kicked|stabbed|struck|attacked")
    ):
        types.add("harm")
    if has(
        r"(?:punched|attacked|assaulted|slapped|stabbed|hit|beat|kicked|slashed|struck) (?:a |an |the )?(?:woman|man|victim|person|another|him|her|adult)|(?:person|victim|man|woman|adult) (?:got|was) (?:attacked|assaulted|beaten)|(?:gave|landed) .{0,24}(?:a slap|a punch|a blow)|(?:cut|slashed|stabbed) (?:me|my|his|her|him)"
    ) and not has(r"myself|cooking|by mistake|accidentally|did not|didn t|never"):
        types.add("harm")
    if has(
        r"locked (?:me|us|my .{1,16}|him|her) (?:inside|in|up)|(?:was|am|got) locked (?:up|in|inside)|(?:blocked|obstructed) (?:my|our|his|her) (?:path|way|route)|held (?:me |us )?captive|prevented (?:me|us) from leaving|trapped (?:me|us) (?:in|inside)"
    ):
        types.add("movement")
    if (
        has(PROPERTY)
        and has(
            r"stole|stolen|snatch\w*|grabbed|took|taken|yanked|ran (?:off|away) with|made off with|walked off with|pickpocket\w*"
        )
        and not has(
            r"no one|nobody|never|did not|didn t|wasn t|was not|not stolen|no theft|upi|bank account|scam|fraud|permission to|with (?:my|our|his|her) (?:permission|consent)|(?:i|we) (?:took|grabbed)|(?:photo|picture)"
        )
    ):
        types.add("property")
    if (
        not types
        and has(r"my|our|we|i")
        and has(
            r"land dispute|boundary dispute|property dispute|unpaid (?:loan|invoice)|recover (?:money|a debt)|breach of contract|rent dispute"
        )
    ):
        types.add("civil")
    if (
        not types
        and has(r"my|our|we|i")
        and has(r"divorce|alimony|maintenance|dissolve our marriage")
        and not has(r"car|bike|repair|software|vehicle|tax|computer")
    ):
        types.add("family")
    if (
        not types
        and by_meaning
        and has(r"me|my|him|her|victim")
        and not has(
            r"not|never|didn t|couldn t|no one|without permission to|accidentally|cooking|lost|misplaced|if|might|would|will|myself"
        )
    ):
        # The existing MiniLM workflow also requires supporting event words.
        types.update(
            _MODEL_TOPICS[t]
            for t in interpret(corrected(text.casefold())).topics
            if t in _MODEL_TOPICS
        )
    if not types:
        return None
    topic = next(iter(types)) if len(types) == 1 else "mixed"
    return {"topic": topic, "safety": topic in _SAFETY, "prompt": PROMPTS[topic]}


def simple_report(text):
    # This narrow pattern carries no injury, weapon or intent facts. Fast-track
    # the first follow-up even on a cold start. Richer accounts use MiniLM.
    return bool(
        re.fullmatch(
            r"i (?:got|was|have been) (?:physically )?(?:assaulted|attacked)"
            r"(?: by (?:a |an |my )?(?:female |male )?(?:friend|stranger|person|neighbour))?"
            r"(?: (?:what (?:to|should i|can i|do i) do(?: now)?|please help|help me))?",
            words(text),
        )
    )
