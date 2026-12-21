"""Reviewed central-law research cards tied to exact local PDF editions and pages."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import knowledge as kb

PINS = json.loads(Path(__file__).with_name("case_pages.json").read_text(encoding="utf8"))


class SourceError(Exception):
    """Withhold an issue when any of its supporting pages cannot be checked."""


@dataclass(frozen=True)
class Rule:
    title: str
    condition: str
    penalty: str
    pages: tuple
    schedule: int
    # Delimit the penalty clause in the PDF, including across page breaks.
    start: str
    end: str


RULES = {
    "115(2)": Rule(
        "Voluntarily causing hurt",
        "Bodily pain or injury is reported. Check intention to hurt or knowledge of likely hurt under sections 114 and 115(1).",
        "Up to 1 year in prison, a fine up to ₹10,000, or both.",
        (51,),
        185,
        "(2) Whoever, except in the case provided for by sub-section (1) of section 122 voluntarily",
        "116. Grievous",
    ),
    "117(2)": Rule(
        "Voluntarily causing grievous hurt",
        "Check the medical evidence against section 116 and whether grievous hurt was intended or known to be likely under section 117(1).",
        "Up to 7 years in prison and liability to a fine.",
        (51,),
        185,
        "(2) Whoever, except in the case provided for by sub-section (2) of section 122,",
        "(3) Whoever commits an offence under sub-section (1)",
    ),
    "118(1)": Rule(
        "Hurt by a dangerous weapon or means",
        "Check that the specified dangerous means actually caused the hurt. Merely carrying a weapon is insufficient.",
        "Up to 3 years in prison, a fine up to ₹20,000, or both.",
        (51, 52),
        185,
        "118. Voluntarily",
        "(2) Whoever, except in the case provided",
    ),
    "118(2)": Rule(
        "Grievous hurt by a dangerous weapon or means",
        "Check the section 116 injury, the intention or knowledge of likely grievous hurt and the actual use of a qualifying means.",
        "Life imprisonment or 1 to 10 years in prison, with liability to a fine.",
        (51, 52),
        186,
        "(2) Whoever, except in the case provided for by sub-section (2) of section 122, voluntarily causes grievous hurt by",
        "119. Voluntarily",
    ),
    "131": Rule(
        "Assault or use of criminal force",
        "Check sections 129 and 130 for intentional, non-consensual criminal force or a gesture creating apprehension of immediate force. Words alone are insufficient for assault.",
        "Up to 3 months in prison, a fine up to ₹1,000, or both.",
        (55, 56),
        188,
        "131. Punishment for assault",
        "Explanation 1.",
    ),
    "126(2)": Rule(
        "Wrongful restraint",
        "Check voluntary obstruction of a route the person had a right to use. Review the private-way exception in section 126(1).",
        "Up to 1 month of simple imprisonment, a fine up to ₹5,000, or both.",
        (54,),
        187,
        "(2) Whoever wrongfully restrains",
        "127. Wrongful",
    ),
    "127(2)": Rule(
        "Wrongful confinement",
        "Check whether the person was wrongfully prevented from leaving a defined area for less than three days.",
        "Up to 1 year in prison, a fine up to ₹5,000, or both.",
        (54,),
        187,
        "(2) Whoever wrongfully confines",
        "(3) Whoever wrongfully confines",
    ),
    "127(3)": Rule(
        "Confinement for at least three days",
        "Check that the victim was wrongfully confined for at least three but fewer than ten days.",
        "Up to 3 years in prison, a fine up to ₹10,000, or both.",
        (54,),
        187,
        "(3) Whoever wrongfully confines",
        "(4) Whoever wrongfully confines",
    ),
    "127(4)": Rule(
        "Confinement for at least ten days",
        "Check the limits on movement and evidence that wrongful confinement lasted at least ten days.",
        "Up to 5 years in prison and liability to a fine of at least ₹10,000.",
        (54,),
        187,
        "(4) Whoever wrongfully confines",
        "(5) Whoever keeps",
    ),
    "303(2)": Rule(
        "Theft",
        "Check dishonest movement of movable property out of someone's possession without consent. Review value, restitution and any previous conviction under this section.",
        "Ordinary first conviction — up to 3 years in prison, a fine, or both. A subsequent conviction carries 1 to 5 years of rigorous imprisonment and a fine. For a first conviction below ₹5,000 with restoration or return of value, the proviso specifies community service.",
        (88, 89),
        209,
        "(2) Whoever commits theft",
        "304. Snatching",
    ),
    "304(2)": Rule(
        "Snatching",
        "Check that movable property was suddenly, quickly or forcibly seized from someone or their possession in the course of theft. Examine any violence separately.",
        "Up to 3 years in prison and liability to a fine.",
        (88, 89),
        209,
        "304. Snatching",
        "305. Theft",
    ),
    "351(2)": Rule(
        "Criminal intimidation",
        "Check for a threat to person, reputation or property with intent to alarm or compel an act or omission under section 351(1).",
        "Up to 2 years in prison, a fine, or both.",
        (106,),
        218,
        "(2) Whoever commits the offence of criminal intimidation",
        "(3) Whoever commits the offence",
    ),
    "351(3)": Rule(
        "Aggravated criminal intimidation",
        "Check the intent to alarm or compel, and whether the stated threat falls within section 351(3), such as a threat to kill.",
        "Up to 7 years in prison, a fine, or both.",
        (106, 107),
        218,
        "(3) Whoever commits the offence of criminal intimidation",
        "(4) Whoever commits the offence",
    ),
}

# Each issue links to applicable parts of the central enactment and, separately,
# an optional judgment. None of these civil research paths imply a sentence.
RELIEF = {
    "mutual": (
        "HMA",
        "13B",
        "Divorce by mutual consent",
        "Check that the Hindu Marriage Act applies, both spouses still agree, they have lived separately for at least one year and cannot live together. Review both motions and any request to waive the waiting period.",
        (11,),
        "AS",
        (13, 14),
        "Discretion to waive the second-motion waiting period",
    ),
    "maintenance": (
        "HMA",
        "24",
        "Interim maintenance and litigation expenses",
        "Check pending Hindu Marriage Act proceedings and whether the spouse has sufficient independent income for support and expenses. Review existing orders and financial disclosures.",
        (14,),
        "RN",
        (55,),
        "Maintenance disclosures and overlapping claims",
    ),
    "protection": (
        "DV",
        "3, 12 and 18",
        "Protection from domestic violence",
        "Check who qualifies as an aggrieved woman, the domestic relationship and the alleged abuse. Review the application to a Magistrate and available protection orders.",
        (5, 6, 9, 10),
        None,
        (),
        "",
    ),
    "residence": (
        "DV",
        "17 and 19",
        "Shared household and residence orders",
        "Check the shared household, any dispossession and existing civil orders. Review the available residence orders and their limits.",
        (10, 11),
        "SA",
        (149, 150),
        "Residence orders and parallel civil proceedings",
    ),
    "support": (
        "DV",
        "20",
        "Monetary relief for domestic violence",
        "Check financial loss, medical expenses, maintenance and existing orders. The court assesses relief on the evidence.",
        (11,),
        "RN",
        (55,),
        "Financial disclosure and earlier maintenance orders",
    ),
    "civil": (
        "CPC",
        "9",
        "Civil court jurisdiction",
        "This is only a procedural starting point. Check whether the dispute is civil and jurisdiction is expressly or implicitly barred. The claim, remedy, limitation period and appropriate forum require separate research.",
        (38,),
        None,
        (),
        "",
    ),
}

HISTORICAL = {
    "fracture": (
        "Sakharam v. State of Madhya Pradesh & Anr. (2015), paragraph 11",
        "Fracture evidence under the earlier IPC",
        "https://api.sci.gov.in/supremecourt/2014/24070/24070_2014____Judgement_19-Aug-2015.pdf#page=7",
    ),
    "threat": (
        "Naresh Aneja v. State of Uttar Pradesh & Anr. (2025), paragraph 13",
        "Evidence of intent in criminal intimidation under the earlier IPC",
        "https://api.sci.gov.in/supremecourt/2021/3050/3050_2021_17_1504_58238_Judgement_02-Jan-2025.pdf#page=13",
    ),
}


class Sources:
    """Read one SQLite snapshot. Neither uploads nor a similar heading can supply a rule."""

    def __init__(self, db):
        self.db = db
        self.docs = {}
        self.cache = {}

    def page(self, code, n):
        if (code, n) in self.cache:
            return self.cache[code, n]
        meta = kb.OFFICIAL[code]
        pin = PINS[code]
        if code not in self.docs:
            rows = self.db.execute(
                "SELECT id, digest, edition FROM documents WHERE code=? AND status='active'",
                (code,),
            ).fetchall()
            if (
                len(rows) != 1
                or rows[0]["digest"] != pin["digest"]
                or meta["digest"] != pin["digest"]
                or rows[0]["edition"] != pin["edition"]
                or meta["date"] != pin["edition"]
            ):
                raise SourceError(code)
            self.docs[code] = rows[0]["id"]
            kb.original(self.db, self.docs[code])
        doc = self.docs[code]
        row = self.db.execute(
            "SELECT content FROM pages WHERE doc=? AND page=?", (doc, n)
        ).fetchone()
        body = " ".join(row[0].split()) if row else ""
        if not body or hashlib.sha256(body.encode()).hexdigest() != pin["pages"].get(str(n)):
            raise SourceError(code)
        ref = dict(
            code=code,
            title=meta["title"],
            edition=meta["date"],
            doc=doc,
            page=n,
            url=f"{meta['url']}#page={n}",
        )
        self.cache[code, n] = body, ref
        return body, ref

    def read(self, code, nums):
        texts, refs = zip(*(self.page(code, n) for n in nums))
        return " ".join(re.sub(r"^\d+ ", "", t).removesuffix(" IndiaCode") for t in texts), list(
            refs
        )

    def criminal(self, key, precedent="", value=""):
        rule = RULES[key]
        law, refs = self.read("BNS", rule.pages)
        table, links = self.read("BNSS", (rule.schedule,))
        start = law.find(rule.start)
        end = law.find(rule.end, start + len(rule.start))
        if start < 0 or end < 0:
            raise SourceError("Penalty")
        # PDFium sometimes extracts a soft hyphen as U+0002 and joins columns.
        row = table.partition(key + " ")[2].replace("\x02", "-")
        if not row:
            raise SourceError("Schedule")
        if key == "303(2)" and value == "low":
            row = row.partition("Where value of property is less than 5,000 rupees.")[2]
        match = re.search(r"(Non-cognizable|Cognizable)\.?\s*(Non-bailable|Bailable)", row)
        if not match or match.start() > 285:
            raise SourceError("Schedule")
        classification = " · ".join(match.groups())
        if key == "303(2)" and not value:
            classification = "Check property value against both First Schedule entries."
        if key == "303(2)" and value == "low":
            classification += " · Below ₹5,000 entry. Verify the proviso and previous convictions."
        return dict(
            code="BNS",
            section=key,
            title=rule.title,
            condition=rule.condition,
            penalty=rule.penalty,
            classification=classification,
            quote=law[start:end].strip(),
            refs=refs + links,
            historical=HISTORICAL.get(precedent),
        )

    def civil(self, key):
        code, sec, title, condition, pages, case, case_pages, topic = RELIEF[key]
        _, refs = self.read(code, pages)
        related = []
        if case:
            try:
                _, related = self.read(case, case_pages)
            except (SourceError, kb.Problem):
                pass
        return dict(
            code=code,
            section=sec,
            title=title,
            condition=condition,
            refs=refs,
            related=related,
            topic=topic,
        )
