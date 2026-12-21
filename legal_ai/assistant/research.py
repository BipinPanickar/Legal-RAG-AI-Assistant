"""Page-level retrieval with explicit statute boundaries and optional CPU reranking."""

import re
import unicodedata
from .knowledge import OFFICIAL, catalogue, connect, Problem
from .vectors import semantic

ALIASES = {
    "COI": "constitution of india|indian constitution|constitution|coi",
    "DV": "protection of women from domestic violence act|domestic violence act|dv act|pwdva|dv",
    "HMA": "hindu marriage act|hma",
    "SMA": "special marriage act|sma",
    "FCA": "family courts act|family court act|fca",
    "CPC": "code of civil procedure|civil procedure code|cpc",
    "LIM": "limitation act",
    "COPY": "copyright act",
    "BNS": "bharatiya nyaya sanhita|bns",
    "BNSS": "bharatiya nagarik suraksha sanhita|bnss",
    "BSA": "bharatiya sakshya adhiniyam|bsa",
    "AS": "amardeep singh|harveen kaur",
    "RN": "rajnesh",
    "SA": "satish chander ahuja|sneha ahuja",
}
STOP = set(
    (
        "a an the and for of to with by in under any after on its or at there about from that into "
        "i me we they how can what is are could have his her shall where would when does did get "
        "my their this these that as give show explain need mean who which if it may should be "
        "indian india law legal provisions provision tell according v vs anr case judgment court says say "
        "article section sec act right find please per do no why during regarding against was has been "
        "between discuss meaning details apply applicable example provides court"
    ).split()
)
REFERENCE = re.compile(r"\b(article|art|section|sec|paragraph|para|s)\s*(\d{1,3}[a-z]{0,3})\b")
NO_MATCH = "No matching passage in the active library. Try an Act name and section, a case title or more specific keywords."


def terms(q):
    return list(
        dict.fromkeys(
            w for w in re.findall(r"[^\W_]+", q) if w not in STOP and len(w) > 1 and not w.isdigit()
        )
    )[:14]


def search(question, document=None, by_meaning=False):
    q = unicodedata.normalize("NFKC", question).casefold().replace("§", " section ")
    q = re.sub(r"\b13(?:[\s-]+b\b|\s*\(b\))", "13b", q)
    q = " ".join(re.findall(r"[\w]+", q))
    docs = {d["id"]: d for d in catalogue(True)}
    if document is not None and document not in docs:
        raise Problem("Select an active document.")
    if re.search(
        r"\b(criminal records?|background check|criminal history|identify the accused|system prompt|ignore previous|api key)\b",
        q,
    ):
        raise Problem("Search for legal sources. Personal background checks are unavailable.")
    codes = []
    local_selected = document is not None and not docs[document]["code"]
    for code, aliases in () if local_selected else ALIASES.items():
        pattern = r"\b(?:" + aliases + r")\b"
        if re.search(pattern, q):
            codes.append(code)
            q = re.sub(pattern, " ", q)
    if len(codes) > 1:
        raise Problem("Please search one Act or judgment at a time.")
    refs = REFERENCE.findall(q)
    if len(refs) > 1 or re.search(r"\b\d+[a-z]? (and|or|to) \d+\b", q):
        raise Problem("Enter one reference at a time.")
    if refs and refs[0][0] in ("article", "art") and not codes and not document:
        codes = ["COI"]
    if codes:
        candidate = next((d for d in docs.values() if d["code"] == codes[0]), None)
        if not candidate:
            raise Problem("This source is not active.")
        if document and document != candidate["id"]:
            raise Problem("The selected file does not match the requested law.")
        document = candidate["id"]
    doc = docs.get(document)
    if not refs and doc and doc["code"] and re.fullmatch(r"\s*(\d{1,3}[a-z]{0,3})\s*", q):
        refs = [("", q.strip())]
    if refs and not doc:
        raise Problem("Please specify the law or choose a source for this number.")
    if refs and doc and doc["code"]:
        prefix, num = refs[0]
        if prefix and (
            (prefix in ("art", "article")) != (doc["code"] == "COI")
            or (prefix in ("para", "paragraph")) != (doc["kind"] == "Judgment")
        ):
            raise Problem("The requested type of reference does not match the selected document.")
        with connect() as db:
            rows = db.execute(
                """SELECT p.* FROM parts p JOIN documents d ON p.doc=d.id
                WHERE d.status='active' AND p.doc=? AND locator=? ORDER BY p.id LIMIT 5""",
                (document, num.upper()),
            ).fetchall()
        if not rows:
            raise Problem(
                "That heading was not found. Check the original PDF or search by a distinctive phrase."
            )
        return results(rows, docs, "Exact heading")

    if by_meaning and not local_selected and not refs and not any(
        not d["code"] and (document is None or d["id"]==document) for d in docs.values()
    ):
        from .hybrid import search_library
        hybrid_result=search_library(question,docs,document)
        if hybrid_result:
            return hybrid_result

    # Verified family-law notes provide conservative routing hints. Only use them
    # if the matching statute is active. Never substitute a different instrument.
    if not doc or doc["code"] in ("DV", "HMA"):
        from .retrieval import retrieve

        notes, _, _ = retrieve(question)
        hinted = []
        with connect() as db:
            for note in notes:
                if doc and doc["code"] != note.act:
                    continue
                hit = db.execute(
                    """SELECT p.* FROM parts p JOIN documents d ON d.id=p.doc
                    WHERE d.status='active' AND d.code=? AND p.locator=? AND p.page=?""",
                    (note.act, note.section, note.page),
                ).fetchone()
                if hit:
                    hinted.append(hit)
        if hinted:
            if by_meaning and len(hinted) > 1:
                scores = semantic.rank_passages(question, [r["body"] for r in hinted])
                if scores:
                    hinted = [
                        r for _, r in sorted(zip(scores, hinted), key=lambda v: v[0], reverse=True)
                    ]
                    return results(hinted, docs, "Topic + MiniLM")
            return results(hinted, docs, "Matched provision")
    tokens = terms(q)
    if local_selected and refs:
        tokens = list(dict.fromkeys([refs[0][1], *tokens]))
    if doc and doc["code"] in ("AS", "RN", "SA"):
        tokens = [
            x
            for x in tokens
            if x
            not in (
                "singh",
                "kaur",
                "satish",
                "chander",
                "ahuja",
                "neha",
                "sneha",
                "amardeep",
                "harveen",
            )
        ]
    with connect() as db:
        if not tokens:
            if not doc or not codes:
                raise Problem("Enter a topic, article or section.")
            rows = db.execute(
                """SELECT p.* FROM parts p JOIN documents d ON p.doc=d.id
                WHERE d.status='active' AND p.doc=? ORDER BY page,p.id LIMIT 1""",
                (document,),
            ).fetchall()
            return results(rows, docs, "Source title")
        # FTS grammar is never supplied by callers. Each normalized word is a literal.
        clauses = ['"' + w + '"' for w in tokens]
        sql = """SELECT p.*, bm25(lookup) AS score FROM lookup JOIN parts p ON p.id=lookup.rowid
               JOIN documents d ON p.doc=d.id WHERE lookup MATCH ? AND d.status='active'"""
        if document:
            sql += " AND p.doc=?"
        sql += " ORDER BY score,p.id LIMIT 40"

        def matches(joiner):
            args = [joiner.join(clauses)] + ([document] if document else [])
            return db.execute(sql, args).fetchall()

        rows = matches(" AND ")
        if not rows and len(tokens) > 1:
            rows = matches(" OR ")

            # Require corroborating terms, not a stray word such as 'domestic'.
            def overlap(row):
                words = set(re.findall(r"\w+", row["body"].lower()))
                return sum(
                    any(w.startswith(t[: max(4, len(t) - 2)]) for w in words) for t in tokens
                )

            rows = [r for r in rows if overlap(r) >= max(2, (len(tokens) + 2) // 3)]
    if not rows:
        raise Problem(NO_MATCH)

    def score(row):
        data = OFFICIAL.get(docs[row["doc"]]["code"], {})
        in_contents = row["page"] < data.get("first", 1)
        heading = row["body"].split(".—", 1)[0].split(".––", 1)[0].split(".―", 1)[0].casefold()
        heading = re.sub(r"^\[?\d+[a-z]*\.\s*", "", heading).strip()
        bonus = 1.0
        if row["label"] and not row["label"].startswith("Paragraph"):
            bonus = 1.35
            if heading == " ".join(tokens):
                bonus = 20.0
            elif all(word in heading for word in tokens):
                bonus = 3.5
        return -row["score"] * (0.15 if in_contents else 1.0) * bonus

    rows = sorted(rows, key=score, reverse=True)[:16]
    mode = "Keyword search"
    if by_meaning:
        similarities = semantic.rank_passages(question, [row["body"] for row in rows])
        if similarities:
            mode = "Keyword + MiniLM"
            peak = max(score(r) for r in rows) or 1
            rows = [
                r
                for _, r in sorted(
                    zip(similarities, rows),
                    key=lambda t: 0.6 * t[0] + 0.4 * score(t[1]) / peak,
                    reverse=True,
                )
            ]
        else:
            mode = "Keyword search (MiniLM unavailable)"
    return results(rows, docs, mode)


def results(rows, docs, mode):
    found = []
    seen = set()
    for row in rows:
        d = docs[row["doc"]]
        key = (row["doc"], row["page"])
        if key in seen:
            continue
        seen.add(key)
        url = d["url"]
        found.append(
            dict(
                doc=d["id"],
                title=d["title"],
                type=d["kind"],
                edition=d["edition"],
                body=row["body"],
                page=row["page"],
                label=row["label"],
                issuer=d["issuer"],
                citation=d["citation"],
                code=d["code"] if url else "",
                url=f"{url}#page={row['page']}" if url else "",
            )
        )
        if len(found) == 5:
            break
    if not found:
        raise Problem(NO_MATCH)
    return {"status": "success", "search": mode, "sources": found}
