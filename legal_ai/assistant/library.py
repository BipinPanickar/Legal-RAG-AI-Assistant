"""Public research notes, not verbatim text. Pin citations and page numbers locally.
No case data, unreviewed text files or CSV rows enter this catalogue.
"""

from dataclasses import dataclass

ACTS = {
    "HMA": (
        "Hindu Marriage Act, 1955",
        "15 Apr 2026",
        "https://indiacode.gov.in/server/api/core/bitstreams/526166d6-239d-4b6c-8999-c776179dea69/content",
    ),
    "DV": (
        "Protection of Women from Domestic Violence Act, 2005",
        "27 Sep 2026",
        "https://indiacode.gov.in/server/api/core/bitstreams/6b88d866-050f-4779-a212-6676d85e1519/content",
    ),
}


@dataclass(frozen=True)
class Note:
    act: str
    section: str
    page: int
    title: str
    summary: str
    terms: str

    def public(self):
        name, edition, url = ACTS[self.act]
        return dict(
            act=name,
            edition=edition,
            section=self.section,
            page=self.page,
            title=self.title,
            summary=self.summary,
            url=f"{url}#page={self.page}",
        )

    def search_text(self):
        return f"{ACTS[self.act][0]} {self.title}. {self.summary} {self.terms.replace('|', ', ')}"


NOTES = (
    Note(
        "HMA",
        "5",
        6,
        "Conditions for a Hindu marriage",
        "The Act sets minimum ages of 21 for the bridegroom and 18 for the bride. It also covers existing spouses, capacity, prohibited relationships and sapinda restrictions. Some relationship rules allow customary exceptions.",
        "marriage age|age for marriage|age to marry|marry|married|valid marriage|conditions|eligibility|groom|bride|spouse living|sapinda|prohibited relationship",
    ),
    Note(
        "HMA",
        "7",
        7,
        "Marriage ceremonies",
        "The couple may follow the customary ceremonies of either party. Where those rites include saptapadi, the seventh step completes the marriage.",
        "ceremonies|ceremony|customary rites|seven steps|saptapadi|rituals",
    ),
    Note(
        "HMA",
        "8",
        7,
        "Registration of a marriage",
        "State rules govern registration and may require it. An entry can help prove the marriage. Under this section, leaving out the entry alone does not invalidate it.",
        "register|registration|registered|marriage certificate|proof of marriage",
    ),
    Note(
        "HMA",
        "9",
        7,
        "Restitution of conjugal rights",
        "If a spouse withdraws from the other's company without reasonable excuse, the other spouse may petition the district court. The court examines the facts and legal grounds before granting relief.",
        "conjugal|restitution|withdrawn from|withdraws from",
    ),
    Note(
        "HMA",
        "10",
        8,
        "Judicial separation",
        "Either spouse may seek judicial separation on specified grounds. A decree removes the petitioner’s obligation to live with the other spouse while the marriage continues.",
        "judicial separation|legal separation|separate legally|separated without divorce",
    ),
    Note(
        "HMA",
        "11",
        8,
        "Void marriages",
        "A marriage covered by this provision is void if it breaches the existing-spouse, prohibited-relationship or sapinda conditions in section 5. Either party may seek a declaration from the court.",
        "void marriage|void marriages|bigamy|already married|second marriage",
    ),
    Note(
        "HMA",
        "12",
        8,
        "Annulment of a voidable marriage",
        "A court may annul a voidable marriage on specified grounds. These include certain cases of forced or fraudulent consent. Deadlines and later conduct can affect eligibility.",
        "annulment|annul|voidable|forced marriage|fraudulent consent",
    ),
    Note(
        "HMA",
        "13",
        9,
        "Grounds for divorce",
        "Examples include cruelty, adultery and desertion. For desertion, the Act specifies a continuous period of at least two years immediately before filing. Other grounds and conditions also apply.",
        "grounds|cruelty|desertion|adultery|contested divorce|file for divorce|divorce grounds|mental cruelty|abandonment",
    ),
    Note(
        "HMA",
        "13B",
        11,
        "Divorce by mutual consent",
        "Both spouses may petition the district court together if they have lived separately for at least one year, cannot live together and agree to end the marriage. A further joint motion and court review follow.",
        "mutual|mutually|both agree|joint petition|mutual consent|joint divorce|mutual divorce|living separately|amicable|cooling off",
    ),
    Note(
        "HMA",
        "24",
        14,
        "Interim maintenance and legal expenses",
        "During proceedings, either spouse who lacks sufficient independent income may request living expenses and litigation costs. The court considers both incomes.",
        "interim maintenance|temporary maintenance|legal expenses|litigation expenses|during divorce|during proceedings|pendente lite|court expenses",
    ),
    Note(
        "HMA",
        "25",
        14,
        "Permanent alimony and maintenance",
        "Either spouse can apply when a decree is made or later. The court considers the parties' finances, conduct and circumstances when deciding on a lump sum or periodic support.",
        "alimony|permanent maintenance|after divorce|financial support|spousal support|permanent alimony",
    ),
    Note(
        "HMA",
        "26",
        15,
        "Children in matrimonial proceedings",
        "The court can make and revise orders about minor children's custody, support and education. It should take their wishes into account wherever possible.",
        "custody|child support|child maintenance|child education|children|minor child|child custody",
    ),
    Note(
        "DV",
        "3",
        6,
        "Forms of domestic violence",
        "Domestic violence can involve physical, sexual, verbal, emotional or economic abuse. Certain threats and harassment over unlawful demands can also fall within this definition.",
        "definition|types|forms|counts|economic abuse|emotional abuse|physical abuse|verbal abuse|financial abuse|sexual abuse|dowry|threats",
    ),
    Note(
        "DV",
        "9",
        8,
        "Duties of a Protection Officer",
        "A Protection Officer assists the Magistrate, prepares incident reports and can help the person affected access legal aid, medical care and shelter.",
        "protection officer|protection officers|legal aid|shelter|medical care|incident report",
    ),
    Note(
        "DV",
        "12",
        9,
        "Applying to a Magistrate",
        "The person affected, a Protection Officer or someone acting on her behalf may apply to a Magistrate for relief under this Act.",
        "file|apply|complaint|complaints|application|who can|magistrate|file a complaint|report|where|help|what can|what should",
    ),
    Note(
        "DV",
        "17",
        10,
        "Living in the shared home",
        "A woman in a domestic relationship has a right to live in the shared home even without ownership. Removal or exclusion must follow the legal procedure.",
        "residence|evicted|evict|shared home|shared household|stay in|leave home|thrown out|right to live",
    ),
    Note(
        "DV",
        "18",
        10,
        "Protection orders",
        "A Magistrate may restrict violence, contact or visits to certain places after considering the risk and giving the parties a chance to be heard.",
        "protection|protection order|protect|stop contact|stop calling|threatens|threatening|threatened|protective order",
    ),
    Note(
        "DV",
        "20",
        11,
        "Financial relief",
        "The Magistrate may award relief for financial losses caused by domestic violence, including lost earnings or medical costs. Support for the woman and her children may also be available.",
        "monetary|maintenance|expenses|medical bills|lost earnings|money|financial relief",
    ),
    Note(
        "DV",
        "21",
        11,
        "Temporary child custody",
        "The Magistrate may order temporary custody and set visiting arrangements. A visit considered harmful to the child must be refused.",
        "child|children|custody|visitation|temporary custody",
    ),
    Note(
        "DV",
        "22",
        12,
        "Compensation for injuries",
        "The person affected may ask the Magistrate for compensation for harm caused by domestic violence, including emotional distress.",
        "compensation|damages|distress|mental torture",
    ),
    Note(
        "DV",
        "23",
        12,
        "Urgent and interim orders",
        "The Magistrate can give interim relief. In certain circumstances an affidavit can support an order without first hearing the other party.",
        "interim|urgent|emergency|immediate|ex parte|without notice",
    ),
)
