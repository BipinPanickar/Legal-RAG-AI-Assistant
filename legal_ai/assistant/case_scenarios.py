"""Fictional English software regression examples, separate from model references."""

DAY = "2025-08-10"
NO_DEFENCE = " There was no provocation and no self-defence claim."
CASE_13 = "An adult deliberately cut my forearm with a knife, causing a small cut and pain. There was no provocation and no self-defence claim."
CASE_5 = "An adult deliberately cut me on the forearm with a knife, causing a small cut and pain. There was no provocation and no self-defence claim."

# Expected after any explicit answers. Text fragments check statutory penalties
# independently of the mapping that generates each research card.
EXPECTED = {
    "118(1)": ("Up to 3 years", "₹20,000", "or both"),
    "115(2)": ("Up to 1 year", "₹10,000", "or both"),
    "127(2)": ("Up to 1 year", "₹5,000", "or both"),
    "127(3)": ("Up to 3 years", "₹10,000", "or both"),
    "127(4)": ("Up to 5 years", "at least ₹10,000"),
    "126(2)": ("1 month of simple imprisonment", "₹5,000", "or both"),
    "304(2)": ("Up to 3 years", "and liability to a fine"),
    "303(2)": ("up to 3 years", "1 to 5 years", "community service"),
    "351(2)": ("Up to 2 years", "a fine, or both"),
    "351(3)": ("Up to 7 years", "a fine, or both"),
}

# Summary, extra facts supplied via the form, provision to investigate.
PARAPHRASES = (
    (CASE_5, {}, "118(1)"),
    (CASE_13, {}, "118(1)"),
    (
        "He sliced my wrist on purpose using a kitchen knife. It left a shallow wound."
        + NO_DEFENCE,
        {},
        "118(1)",
    ),
    (
        "My neighbour purposefully nicked my arm with a blade. There was a small cut." + NO_DEFENCE,
        {},
        "118(1)",
    ),
    (
        "My left forearm was intentionally lacerated by another adult with a knife. The injury was a superficial cut."
        + NO_DEFENCE,
        {},
        "118(1)",
    ),
    (
        "She deliberately used a knife to make a shallow incision on my arm." + NO_DEFENCE,
        {},
        "118(1)",
    ),
    (
        "An adult intentionally slashed my arm with a blade, causing minor injuries." + NO_DEFENCE,
        {},
        "118(1)",
    ),
    (
        "He intentionally gave me a blow to the face with his bare fist. I suffered pain. No weapon was used."
        + NO_DEFENCE,
        {},
        "115(2)",
    ),
    (
        "He deliberately smacked my cheek with his open palm, leaving a bruise. No weapon was used."
        + NO_DEFENCE,
        {},
        "115(2)",
    ),
    (
        "Someone deliberately punched me in the face. No weapon was used and I had a bruise."
        + NO_DEFENCE,
        {},
        "115(2)",
    ),
    ("They kept me inside against my will for 48 hours.", {}, "127(2)"),
    (
        "They bolted the door from outside and kept me inside for four days against my will.",
        {},
        "127(3)",
    ),
    ("I was shut in a store room for 3 days and had no way out.", {}, "127(3)"),
    ("They locked me in a room against my will for ten days.", {}, "127(4)"),
    ("The caretaker kept me inside against my will for 11 days.", {}, "127(4)"),
    (
        "A neighbour deliberately stood across the road and stopped me from passing.",
        {"route": "yes"},
        "126(2)",
    ),
    ("A neighbour blocked my path on a public road.", {"route": "yes"}, "126(2)"),
    ("A stranger snatched my handbag from my hand and fled.", {"taking": "yes"}, "304(2)"),
    ("The stranger yanked my phone out of my hand and ran off.", {"taking": "yes"}, "304(2)"),
    ("A passer-by swiftly grabbed my purse from my hands and fled.", {"taking": "yes"}, "304(2)"),
    ("Someone stole my wallet in the park.", {"taking": "yes", "value": "high"}, "303(2)"),
    (
        "A stranger walked off with my wallet without my permission.",
        {"taking": "yes", "value": "high"},
        "303(2)",
    ),
    ("My neighbour said he would destroy my reputation to scare me.", {}, "351(2)"),
    (
        "My neighbour threatened to ruin my reputation to force me to withdraw my complaint.",
        {},
        "351(2)",
    ),
    ("He vowed to kill me unless I withdrew my complaint.", {}, "351(3)"),
    ("He threatened to kill me to force me to withdraw my complaint.", {}, "351(3)"),
)

# Separate wording check, added after the initial comparison.
EXTRA = [
    [
        "An adult deliberately sliced the skin of my left forearm with a sharp blade. It caused a shallow wound. No provocation or self-defence was alleged.",
        {},
        "118(1)",
    ],
    [
        "Using a knife, an adult intentionally wounded my right hand. It left only a minor cut. There was no provocation or private defence.",
        {},
        "118(1)",
    ],
    [
        "An adult on purpose cut my right forearm with a kitchen knife. The cut was minor and painful. There was no provocation and no self-defence claim.",
        {},
        "118(1)",
    ],
    [
        "An adult deliberately smacked me across the face with a bare hand. My cheek was painful. No weapon was used.",
        {"exception": "no"},
        "115(2)",
    ],
    ["They kept me in a locked storeroom against my will for 72 hours.", {}, "127(3)"],
    ["A stranger pulled my phone out of my hand suddenly and fled.", {"taking": "yes"}, "304(2)"],
    ["The neighbour warned he would damage my car to frighten me.", {}, "351(2)"],
    ["A man deliberately obstructed the footpath so I could not pass.", {"route": "yes"}, "126(2)"],
]

# No automatic punishment should be given for a denial, missing element,
# different context, unresolved defence, ambiguous injury or unsupported date.
WITHHOLD = (
    ("He did not cut my forearm with a knife. There was a small cut and pain." + NO_DEFENCE, DAY),
    (
        "She never deliberately sliced my wrist with a kitchen knife. There was pain." + NO_DEFENCE,
        DAY,
    ),
    ("A knife slipped while I was preparing food. I cut my forearm.", DAY),
    (
        "I deliberately cut my own forearm with a knife, causing a small cut and pain."
        + NO_DEFENCE,
        DAY,
    ),
    ("I deliberately cut my forearm with a knife, causing a small cut and pain." + NO_DEFENCE, DAY),
    (
        "With consent a surgeon deliberately cut my arm with a blade, causing pain." + NO_DEFENCE,
        DAY,
    ),
    ("An adult deliberately cut an apple with a knife. My arm was already sore." + NO_DEFENCE, DAY),
    ("A man was carrying a knife. My arm was in pain.", DAY),
    ("He was holding a knife but did not use it. I had a bruise.", DAY),
    ("He threatened to cut my forearm with a knife. He did not touch me.", DAY),
    ("Someone accidentally sliced my forearm with a blade causing pain." + NO_DEFENCE, DAY),
    (
        "An adult deliberately cut my forearm with a knife, causing minor pain in private defence.",
        DAY,
    ),
    (
        "An adult deliberately cut my forearm with a knife. I have a suspected fracture."
        + NO_DEFENCE,
        DAY,
    ),
    ("Someone nicked my arm with a blade and caused pain." + NO_DEFENCE, DAY),
    ("I was free to leave the room at any time.", DAY),
    ("He never kept me inside against my will for four days.", DAY),
    ("I gave her my handbag with my permission. She returned it.", DAY),
    ("I noticed my wallet had disappeared.", DAY),
    ("I was assaulted near a bus stop.", DAY),
    (CASE_13, ""),
    (CASE_13, "2024-06-30"),
    ("On 10 June 2023, " + CASE_13, DAY),
)
