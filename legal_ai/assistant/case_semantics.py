"""Local sentence matching for incident types only. Never embed a law or infer a penalty."""

import re
from dataclasses import dataclass
from functools import lru_cache
from threading import Lock

from .vectors import semantic

# Fixed, fictional reference sentences. Only their embeddings are cached.
EXAMPLES = {
    "blade": [
        "A person cut another person's arm using a sharp knife.",
        "The attacker slashed her with a blade, leaving a wound.",
        "A blade was used to inflict a shallow cut on his skin.",
        "He used a knife to injure me.",
        "A person was wounded by someone else using a knife.",
        "The attacker inflicted a laceration on the victim with a sharp blade.",
    ],
    "blow": [
        "Someone hit me with a fist, causing pain.",
        "An adult slapped the other person across the face.",
        "A man gave me a beating with his bare hands.",
        "The attacker struck the victim with an open palm.",
    ],
    "confine": [
        "They locked me in a room against my will.",
        "I was kept inside a room and could not get out.",
        "Someone prevented me from leaving by securing all exits.",
    ],
    "block": [
        "A person stopped me from passing along a public road.",
        "He deliberately obstructed my path and blocked my way.",
    ],
    "snatch": [
        "A stranger suddenly snatched a bag out of my hands.",
        "A person swiftly grabbed my phone and ran off with it.",
        "He yanked the necklace off her neck and fled.",
    ],
    "theft": [
        "Someone took another person's belongings without permission intending to keep them.",
        "A thief stole my wallet.",
        "A stranger walked away taking someone else's possessions without consent.",
        "My purse was carried away without my permission.",
    ],
    "threat": [
        "He threatened to spoil my reputation to make me withdraw a complaint.",
        "She said she would kill me to frighten me.",
        "Someone threatened to damage my property unless I obeyed.",
    ],
    "neutral": [
        "I cut my own hand while cooking dinner.",
        "He sliced fruit with a knife.",
        "A doctor made an incision during surgery.",
        "He was holding a knife but did not use it.",
        "The man did not attack anyone.",
        "The door was open and I was free to leave.",
        "They returned my bag with my permission.",
        "We have a legal dispute about our property.",
    ],
}

LABELS = {
    "blade": "Physical injury involving a sharp object",
    "blow": "Physical contact or a blow",
    "confine": "Being prevented from leaving an area",
    "block": "Obstruction of a route",
    "snatch": "A sudden taking from a person",
    "theft": "Taking someone’s property",
    "threat": "Threats or coercion",
}

# Positive language evidence must occur in the same sentence as a model match.
# This intentionally excludes general similarity, e.g. a knife in a kitchen.
PERSON = r"(?:i|me|him|her|victim|someone|person|another adult|my|his|their|woman|man|neighbour|adult|attacker|assailant)"
BODY = r"(?:forearm|wrist|arm|finger|thumb|palm|skin|hand|leg|shoulder|calf|thigh|cheek|face|back|elbow|ankle|foot|chin|jaw|ear|knee)s?"
SHARP = r"(?:knife|blade|razor|sword|dagger|cutter)"
PROPERTY = r"(?:wallet|bag|handbag|backpack|purse|phone|mobile|necklace|chain|watch|cash|money|laptop|belongings|property|bicycle|ring|jewellery)"
SUPPORT = {
    "blade": (
        PERSON,
        BODY + r"|me|him|her|victim",
        SHARP,
        r"cut|sliced|slit|slashed|nick(?:ed)?|stabbed|lacerat\w+|wound\w*|incision|gash|injur\w+|pierced|grazed|drew|carved|gashed|scraped|bled",
    ),
    "blow": (
        PERSON,
        r"blows?|smack\w*|whack\w*|pummel\w*|thrashed|struck|striking|hit|punch\w*|slap\w*|socked|cuffed|bashed|kicked|beat\w*|boxed|battered",
        r"bruise\w*|pain\w*|injur\w*|blows?|hurt|swelling|" + BODY,
    ),
    "confine": (
        PERSON,
        r"room|storeroom|inside|enclos\w*|shut in|exit\w*|locked|trapped|door|held|premises|confined|captive|cellar|basement",
        r"against \w+ will|no way out|could(?: not|n't) (?:leave|escape|get out)|unable to (?:leave|exit|escape)|kept|locked|prevent\w*|shut|confined|detained|bolted|barred",
    ),
    "block": (
        PERSON,
        r"road|path|passage|route|lane|way|footpath|street",
        r"stopped|barr\w*|obstruct\w*|blocked|denied|prevent\w*",
    ),
    "snatch": (
        PROPERTY,
        r"grabbed|yanked|ripped|snatch\w*|wrenched|whisked|plucked|seized|pulled|tore",
        r"hands?|grip|neck|shoulder|from (?:me|her|him)|wrist|grasp",
    ),
    "theft": (
        PROPERTY,
        r"stole|took|taken|pocketed|walked off|removed|made off|stealing|lifted|carried off|vanished|disappeared",
    ),
    "threat": (
        PERSON,
        r"threat\w*|vowed|warned|said|told|promised|wrote|message\w*|would|will|unless",
        r"kill|dead|death|murder|ruin|destroy|reputation|defame|burn|hurt|harm|damage|break|injure",
    ),
}


def matches(sentence, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", sentence))


@dataclass(frozen=True)
class Evidence:
    topics: tuple = ()
    mode: str = "rules"
    uncertain: bool = False


@lru_cache(maxsize=1)
def reference_matrix():
    examples = [item for group in EXAMPLES.values() for item in group]
    return checked(semantic.embed(examples), len(examples))


def checked(matrix, size):
    import numpy as np

    if (
        matrix.shape != (size, 384)
        or not np.isfinite(matrix).all()
        or not np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=0.001)
    ):
        raise ValueError("Unexpected embedding")
    return matrix


def supported(sentences, scores):
    """Relative margin rejects ties. Similarity is not a probability of guilt."""
    import numpy as np

    accepted = []
    uncertain = False
    for sentence, row in zip(sentences, scores):
        start = 0
        ranked = []
        for label, examples in EXAMPLES.items():
            end = start + len(examples)
            ranked.append((float(np.max(row[start:end])), label))
            start = end
        # Theft and snatching share the same family. Compare the family with
        # other events, then use actual taking/seizure words to distinguish them.
        property_score = max(v for v, k in ranked if k in {"theft", "snatch"})
        ranked = [(v, k) for v, k in ranked if k not in {"theft", "snatch"}]
        ranked.append((property_score, "property"))
        ranked.sort(reverse=True)
        best, label = ranked[0]
        if label == "neutral":
            continue
        if best < 0.43 or best - ranked[1][0] < 0.04:
            uncertain |= best >= 0.36
            continue
        if label == "property":
            label = "snatch" if all(matches(sentence, p) for p in SUPPORT["snatch"]) else "theft"
        if all(matches(sentence, pattern) for pattern in SUPPORT[label]):
            if label not in accepted:
                accepted.append(label)
    return Evidence(tuple(accepted), "model", uncertain)


_init_lock = Lock()


def interpret(q):
    # Bound work, including on inputs made up of many very short sentences.
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|[\n;]+", q) if s.strip()]
    if not sentences or len(sentences) > 12 or any(len(s) > 720 for s in sentences):
        return Evidence(mode="length")
    try:
        with _init_lock:
            refs = reference_matrix()
        # These vectors live only in this request. No checkpoint or query cache.
        inputs = checked(semantic.embed(sentences), len(sentences))
        return supported(sentences, inputs @ refs.T)
    except (ImportError, OSError, RuntimeError, TypeError, ValueError, AttributeError, KeyError):
        return Evidence(mode="unavailable")
