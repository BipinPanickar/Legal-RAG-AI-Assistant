"""Page-bounded BNS evidence for the conversational incident review."""

import re

from . import knowledge as kb
from .case_law import RULES, SourceError, Sources


# Each definition and exception is cut at its own boundary. Never retrieve the
# next offence as evidence for this one. Page numbers refer to the pinned PDF.
CLAUSES = {
    "114": ((51,), "114. Hurt", "115. Voluntarily"),
    "115(1)": ((51,), "115. Voluntarily", RULES["115(2)"].start),
    "116(g)": ((51,), "116. Grievous", "(h) Any hurt"),
    "117(1)": ((51,), "117. Voluntarily", "Illustration."),
    "130": ((56,), "130. Assault", "131. Punishment"),
    "126(1)": ((54,), "126. Wrongful", RULES["126(2)"].start),
    "127(1)": ((54,), "127. Wrongful", RULES["127(2)"].start),
    "304(1)": ((89,), "304. Snatching", "(2) Whoever commits snatching"),
    "303(1)": ((88,), "303. Theft", "Explanation 1."),
    "351(1)": ((106,), "351. Criminal", "Explanation."),
    "78(1)": ((41,), "78. Stalking", "(2) Whoever commits the offence of stalking"),
    "78(2)": ((41,), "(2) Whoever commits the offence of stalking", "79. Word"),
    "318(1)": ((95,), "318. Cheating", "Illustrations."),
    "318 illustration (g)": ((96,), "(g) A intentionally deceives", "(h) A intentionally"),
    "318(4)": ((96,), "(4) Whoever cheats and thereby", "319. Cheating"),
}
CLAUSES.update({k: (r.pages, r.start, r.end) for k, r in RULES.items()})


CLAUSES["304(2)"] = ((89,), "(2) Whoever commits snatching", "305. Theft")


def excerpts(reader, key):
    """Yield only exact within-page quotes, even when a clause crosses pages."""
    pages, left, right = CLAUSES[key]
    texts = []
    for n in pages:
        text, ref = reader.page("BNS", n)
        texts.append((re.sub(r"^\d+ ", "", text).removesuffix(" IndiaCode"), ref))
    law = " ".join(text for text, _ in texts)
    start = law.find(left)
    stop = law.find(right, start + len(left))
    if start < 0 or stop < 0 or law.count(left) != 1:
        raise SourceError("Clause boundaries")
    offset = 0
    for text, ref in texts:
        a, b = max(0, start - offset), min(len(text), stop - offset)
        if a < b and (quote := text[a:b].strip()):
            yield dict(ref, text=quote, kind="Legislation", label="Section " + key)
        offset += len(text) + 1


def attach(items, allowed):
    """Resolve a whole response in one snapshot or withhold it, including penalties."""
    points, sources, indexed = [], [], {}
    try:
        with kb.connect() as db:
            db.execute("BEGIN")
            reader = Sources(db)
            for statement, keys in items:
                ids = []
                for key in keys:
                    if key in indexed:
                        ids.extend(indexed[key])
                        continue
                    fragments = list(excerpts(reader, key))
                    if not fragments or any(s["doc"] != allowed for s in fragments):
                        raise SourceError("Scope")
                    indexed[key] = []
                    for s in fragments:
                        s["id"] = len(sources) + 1
                        indexed[key].append(s["id"])
                        ids.append(s["id"])
                        sources.append(s)
                points.append(
                    dict(
                        statement=statement,
                        source=ids[0],
                        evidence=ids,
                        quote=sources[ids[0] - 1]["text"],
                    )
                )
    except SourceError as exc:
        raise kb.Problem(
            "The BNS edition or a required page could not be verified. Check the Library."
        ) from exc
    return points, sources
