"""Research starting points. External sources are clearly separate from verified local pages."""

from . import knowledge as kb
from .case_law import Sources, SourceError
from .event_review import match

COMPARISON = (
    "https://bprd.mha.gov.in/uploads/pdf/COMPARISON%20SUMMARY%20BNS%20to%20IPC%20.pdf#page=30"
)
CHEQUE = "https://api.sci.gov.in/supremecourt/2023/18551/18551_2023_13_1502_60594_Judgement_01-Apr-2025.pdf#page=25"
RENT = "https://maharashtra.gov.in/Upload/PDF/THE_MAHARASHTRA_RENT_CONTROL_ACT.pdf"
COURT = "https://www.bombayhighcourt.nic.in/ord_qrywebcase.php"
JUDGMENTS = "https://judgments.ecourts.gov.in/pdfsearch/index.php"
INDIA_CODE = "https://indiacode.gov.in/"
STATE = r"pune|maharashtra|mumbai|nagpur|nashik|thane|pimpri|पुणे|मुंबई|महाराष्ट्र"
REVIEW = {
    "following": (
        "78",
        "Stalking",
        "Check whether a man followed a woman and repeatedly sought personal interaction despite clear disinterest, or monitored her use of electronic communications. Review the statutory exceptions, including lawful or reasonable and justified conduct.",
        (41,),
    ),
    "assault_woman": (
        "74",
        "Assault or criminal force against a woman",
        "Check whether the act amounts to assault or criminal force and whether there was intent to outrage her modesty or knowledge that this was likely. Touching alone does not establish these elements.",
        (40,),
    ),
    "favour_request": (
        "75",
        "Sexual harassment · demand or request",
        "Check the reported words and who made the demand or request. Section 75(1)(ii) addresses a man's demand or request for sexual favours. Check other potentially applicable protections separately.",
        (40,),
    ),
    "advance": (
        "75",
        "Sexual harassment · physical contact and advances",
        "For section 75(1)(i), check whether a man's physical contact and advances involved explicitly sexual overtures that were unwelcome. Do not assume this from a touch alone.",
        (40,),
    ),
    "entry": (
        "329",
        "Criminal trespass and house-trespass",
        "Check the purpose of entry or remaining on the premises. Lack of permission alone does not settle the issue.",
        (99,),
    ),
    "damage": (
        "324",
        "Mischief",
        "Check the actual loss, effect on the property and whether wrongful loss or damage was intended or known to be likely.",
        (97, 98),
    ),
    "threat": (
        "351",
        "Criminal intimidation",
        "Check the exact threat, its target and any intention to alarm or compel.",
        (106, 107),
    ),
    "property": (
        "303",
        "Theft",
        "Check dishonest movement of movable property out of another’s possession without consent.",
        (88, 89),
    ),
    "dwelling": (
        "305",
        "Theft in a dwelling or other specified place",
        "Check theft first, then the exact place and its use. Do not assume every loss from a building satisfies these conditions.",
        (89,),
    ),
    "snatch": (
        "304",
        "Snatching",
        "Check whether there was theft involving a sudden, quick or forcible taking from a person or their possession.",
        (89,),
    ),
    "confine": (
        "127",
        "Wrongful confinement",
        "Check whether there was wrongful restraint within boundaries and how long it lasted.",
        (54, 55),
    ),
    "block": (
        "126",
        "Wrongful restraint",
        "Check deliberate obstruction, right of passage and any relevant exception.",
        (54,),
    ),
    "harm": (
        "114–118",
        "Hurt",
        "Check who caused the injury, the degree of harm, the means used, intention and any defence.",
        (51, 52),
    ),
}


def link(title, url):
    return {"title": title, "url": url}


def guide(title, text, *links):
    return {"title": title, "text": text, "links": list(links)}


def external(kind, q):
    if kind == "cheque":
        return guide(
            "Negotiable Instruments Act, 1881 · Section 138",
            "For a returned cheque, check the legally enforceable debt or liability, bank return reason, presentation date, written demand, receipt and opportunity to pay. Review section 142 separately for the complaint and limitation. A bounced cheque alone does not establish liability. These provisions are outside the installed library.",
            link("Supreme Court discussion of section 138 · PDF p. 25", CHEQUE),
            link("Check the current Act on India Code", INDIA_CODE),
        )
    if kind == "rent":
        if not match(q, STATE) or match(
            q,
            r"delhi|chennai|gujarat|bengaluru|bangalore|kerala|karnataka|hyderabad|rajasthan|kolkata|goa",
        ):
            return guide(
                "Which state is the property in?",
                "Specify the location of the premises, agreement type and reason for eviction. A city mentioned as someone’s residence may differ from the location of the property.",
            )
        return guide(
            "Maharashtra Rent Control Act, 1999 · Sections 16 and 24",
            "If the premises are in Maharashtra, first check coverage and exemptions. For a tenancy, review the grounds for possession in section 16. For a residential licence that has expired, check section 24 separately. Confirm the agreement, notice and current amendments before drawing a conclusion. This Act is outside the installed library.",
            link("Maharashtra government · section 16", RENT + "#page=14"),
            link("Maharashtra government · section 24", RENT + "#page=26"),
        )
    if kind == "court":
        refs = [link("Search judgments on eCourts", JUDGMENTS)]
        if match(q, r"bombay|mumbai|मुंबई"):
            refs.insert(0, link("Bombay High Court case search", COURT))
        return guide(
            "Court decisions need a separate search",
            "The installed judgments cannot establish the latest decision or later treatment. Search the official court records by court, date and issue. Verify the parties and paragraph before citing a result.",
            *refs,
        )
    if kind == "transition":
        return guide(
            "Transition provisions · Check the proceeding separately",
            "Review the pending-proceeding rules in BNSS section 531 and Bharatiya Sakshya Adhiniyam section 170. Verify the history of the particular case before choosing a code.",
            link("BNSS · PDF p. 174", kb.OFFICIAL["BNSS"]["url"] + "#page=174"),
            link("Bharatiya Sakshya Adhiniyam · PDF p. 51", kb.OFFICIAL["BSA"]["url"] + "#page=51"),
        )
    if kind == "history":
        return guide(
            "Earlier law · IPC sections 378 and 379",
            "For ordinary theft, the Indian Penal Code defined theft in section 378 and addressed punishment in section 379. Check whether a special provision, amendment or exception applied on the date. The complete historical code is outside the installed library, so no historical sentence is calculated.",
            link("Government comparison · PDF p. 30", COMPARISON),
            link("BNS section 358 · repeal and savings", kb.OFFICIAL["BNS"]["url"] + "#page=110"),
        )
    return guide(
        "Earlier criminal law",
        "Check the applicable IPC, procedure and evidence provisions on the relevant dates, including transitional rules. Earlier editions are outside this library.",
        link("India Code", INDIA_CODE),
    )


def local_guides(kinds, dwelling=False):
    cards = []
    keys = list(
        dict.fromkeys(
            "dwelling" if dwelling and k == "property" else k for k in kinds if k in REVIEW
        )
    )
    if not keys:
        return []
    with kb.connect() as db:
        db.execute("BEGIN")
        sources = Sources(db)
        sources.page("BNS", 16)
        for key in keys:
            section, title, meaning, pages = REVIEW[key]
            text, refs = sources.read("BNS", pages)
            if section.split("–")[0] + "." not in text:
                raise SourceError(section)
            card = guide("BNS section " + section + " · " + title, meaning)
            card["refs"] = refs
            cards.append(card)
    return cards


def compare_theft():
    with kb.connect() as db:
        db.execute("BEGIN")
        sources = Sources(db)
        _, refs = sources.read("BNS", (16, 88, 89, 110))
    old = external("history", "")
    old["text"] = (
        "IPC 378 defined theft. IPC 379 provided up to three years in prison, a fine or both for ordinary theft. Confirm the applicable historical text and any special provision separately."
    )
    new = guide(
        "BNS section 303 · ordinary theft",
        "Section 303(1) defines theft. Subsection (2) retains the ordinary maximum of three years, a fine or both. It adds specific rules on repeat convictions and community service for a first conviction below ₹5,000 when the property or its value is restored. Check the incident date and section 358 before applying either code.",
    )
    new["refs"] = refs
    return [old, new]
