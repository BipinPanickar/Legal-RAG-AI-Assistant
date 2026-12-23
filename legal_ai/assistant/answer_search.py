"""Document-scoped retrieval. Never use a model to author a citation or a URL."""

import re
from collections import defaultdict

from . import knowledge as kb, official_index, hybrid
from .research import ALIASES, terms


def clean(text):
    return " ".join(text.replace("\x02", "-").replace("\xad", "").split())


def scope(selected):
    docs = {
        d["id"]: d
        for d in kb.catalogue(True)
        if d["id"] == selected or (selected is None and d["code"] in kb.OFFICIAL)
    }
    if not docs:
        raise kb.Problem("Choose an active document in Library.")
    for d in docs.values():
        if d["code"]:
            meta = kb.OFFICIAL.get(d["code"])
            if not meta or (meta["digest"], meta["date"], meta["title"]) != (
                d["digest"],
                d["edition"],
                d["title"],
            ):
                raise kb.Problem("The selected edition differs from the official register.")
    return docs


def describe(docs):
    return {
        d["code"] or "LOCAL": kb.OFFICIAL[d["code"]]["title"] if d["code"] else "Selected file"
        for d in docs.values()
    }


def explicit(query, docs):
    """Limit an unambiguous instrument or a page lookup to the requested scope."""
    q = clean(query).lower().replace("§", " section ")
    codes = {k for k, v in ALIASES.items() if re.search(r"\b(?:" + v + r")\b", q)}
    # Accept common hyphenated citations without changing a numbered subsection.
    q = re.sub(r"\b(\d{1,3})\s*[-–]\s*([a-z])\b", r"\1\2", q)
    if codes == {"HMA"} or {d["code"] for d in docs.values()} == {"HMA"}:
        q = re.sub(r"\b13\s+b\b", "13b", q)
    refs = re.findall(
        r"\b(section|sec|article|art|para|paragraph|s)\.?\s*(\d{1,3}[a-z]{0,3})\b", q
    )
    if len(codes) == 1 and not refs:
        # Common short citations such as "BNS 115(2)".
        code = next(iter(codes))
        match = re.search(r"\b" + code.lower() + r"\s+(\d{1,3}[a-z]{0,3})\b", q)
        if match:
            refs = [("article" if code == "COI" else "section", match[1])]
    if not codes and refs and all(t in ("article", "art") for t, _ in refs):
        codes = {"COI"}
    if codes and all(d["code"] for d in docs.values()):
        if not codes.issubset({d["code"] for d in docs.values()}):
            raise kb.Problem(
                "The requested law is outside the selected documents. Check your selection."
            )
        docs = {i: d for i, d in docs.items() if d["code"] in codes}
    page = re.search(r"\b(?:pdf\s+)?page\s+(\d{1,4})\b", q)
    if page:
        if len(docs) != 1:
            raise kb.Problem("Choose one document for a page number.")
        page = int(page[1])
        if not 1 <= page <= next(iter(docs.values()))["count"]:
            raise kb.Problem("That page does not exist in the selected document.")
        return docs, [], page
    if refs and len(docs) > 1 and not codes:
        raise kb.Problem(
            "Which Act or judgment do you mean? Select it or include the name with the number."
        )
    if len(docs) == 1 and refs:
        d = next(iter(docs.values()))
        if d["code"] and d["kind"] != "Judgment":
            if any(
                (t in ("art", "article")) != (d["code"] == "COI") or t in ("para", "paragraph")
                for t, _ in refs
            ):
                raise kb.Problem("Check the reference type and the selected source.")
            return docs, list(dict.fromkeys(n.upper() for _, n in refs)), None
    return docs, [], None


def plan_items(raw, docs):
    choices = describe(docs)
    rows = raw.get("searches")
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows[:3]:
        if not isinstance(row, dict) or not all(
            type(row.get(k)) is str for k in ("code", "locator", "keywords")
        ):
            continue
        code = row["code"].upper().strip()
        if code and code not in choices:
            continue
        words = " ".join(terms(row["keywords"].casefold()[:220]))
        loc = row["locator"].strip().upper()
        if not re.fullmatch(r"\d{1,3}[A-Z]{0,3}", loc) or not code or code == "LOCAL":
            loc = ""
        if words or loc:
            out.append((code, loc, words))
    return out


# Negative details matter to the explanation. Avoid boosting a topic purely
# because its keyword appeared in an explicit denial. Keep the original for AI.
_INJURY = (
    r"(?:fractur\w*|dislocat\w*|broken (?:bones?|tooth|arm|wrist|leg|jaw)|"
    r"(?:grievous |serious |physical )?(?:injur\w*|hurt|harm|pain)|"
    r"bleeding|bruis\w*|swelling|weapons?|knife|blade|gun|acid|cuts?)"
)


def ranking_text(question):
    query = re.sub(r"(?im)^You asked me: [^\n]*", " ", question)
    query = re.sub(
        r"(?i)\b(?:no|without|denied|not|never|didn't|wasn't|did not|was not|ruled out)\s+"
        r"(?:(?:any|an?|the|using|having|suffer|sustain|use|used|signs? of|evidence of)\s+){0,3}"
        + _INJURY
        + r"(?:\s+(?:or|nor|and)\s+"
        + _INJURY
        + r")*\b",
        " ",
        query,
    )
    return re.sub(
        r"(?i)\b"
        + _INJURY
        + r"\s+(?:was |were )?(?:absent|ruled out|not (?:present|used|found|seen|detected))\b",
        " ",
        query,
    )


def anchors(question, docs):
    """Prioritise the library's existing topical and incident cross-references."""
    from .short_answers import TOPICS, has
    from .incident_help import words
    from .incident_evidence import legal_focus
    from .contact_review import signals
    from .event_review import norm

    valid = {d["code"] for d in docs.values()}
    question = ranking_text(question)
    q = words(question)
    refs = [tuple(key.split()) for key, pattern in TOPICS.items() if has(q, pattern)]
    if "following" in signals(norm(question)) or has(q, r"stalking|repeatedly follow\w*"):
        refs.append(("BNS", "78"))
    # Feed noun phrases as well as verb forms to the existing incident retrieval rules.
    physical = re.sub(
        r"\b(slap|punch|kick|push|blow)\b",
        lambda m: {
            "slap": "slapped",
            "punch": "punched",
            "kick": "kicked",
            "push": "pushed",
            "blow": "hit",
        }[m[1]],
        q,
    )
    physical = re.sub(r"\b(?:that|which) hurt\b", "it hurt", physical)
    refs.extend(("BNS", n) for n in legal_focus(question))
    if physical != q:
        refs.extend(("BNS", n) for n in legal_focus(physical))
    return list(dict.fromkeys((k, num) for k, num in refs if k in valid))[:3]


def meaning_overlap(body, words):
    # A word family in the actual text can support a lead such as "following" / "follows".
    def keywords(value):
        return {re.sub(r"(?:ing|ed|s)$", "", w) for w in terms(value.casefold()) if len(w) >= 4}

    return bool(keywords(body) & keywords(words))


def retrieve(question, docs, references=(), page=None, plans=(), semantic=False):
    with kb.connect() as db:
        db.execute("BEGIN")
        codes = {d["code"] for d in docs.values()}
        if "" in codes:
            d = next(iter(docs.values()))
            if (
                len(docs) != 1
                or not db.execute(
                    "SELECT 1 FROM documents WHERE id=? AND digest=? AND status='active' AND code=''",
                    (d["id"], d["digest"]),
                ).fetchone()
            ):
                raise kb.Problem("Choose one active local edition.")
            rows = [
                dict(r, doc=d["id"], code="LOCAL") for r in official_index.sections(db, d["id"])
            ]
        else:
            rows, _, _ = official_index.material(db, codes)
            if any(r["doc"] not in docs or docs[r["doc"]]["code"] != r["code"] for r in rows):
                raise kb.Problem("The library has changed. Please refresh.")
        if not rows:
            return [], []
        weights = defaultdict(float)
        lookup = {(r["code"], r["locator"]): i for i, r in enumerate(rows) if r["locator"]}
        grouped = []
        allowed = None
        modes = []

        def span(index):
            hit = rows[index]
            # Keep continuations until the next heading, including the following PDF page.
            end = index + 1
            while (
                end < len(rows)
                and rows[end]["doc"] == hit["doc"]
                and not rows[end]["locator"]
                and end - index < 16
            ):
                end += 1
            indices = list(range(index, end))
            return indices[:2] + indices[-1:] + indices[2:-1] if len(indices) > 3 else indices

        if page:
            allowed = {i for i, r in enumerate(rows) if r["page"] == page}
            if not allowed:
                # Cover sheets and contents are excluded from the semantic release.
                d = next(iter(docs.values()))
                rows = [
                    dict(r, doc=d["id"], code=d["code"] or "LOCAL")
                    for r in official_index.sections(db, d["id"])
                    if r["page"] == page
                ]
                allowed = set(range(len(rows)))
            modes.append("Selected page")
            for i in sorted(allowed):
                weights[i] += 0.01
        if references:
            if len(references) > 4:
                raise kb.Problem("Compare up to four provisions at a time.")
            code = next(iter(codes))
            for ref in references:
                if (code, ref) not in lookup:
                    raise kb.Problem(
                        "That heading was not found in this edition. Check the reference."
                    )
                grouped.append(span(lookup[(code, ref)]))
            allowed = set(i for g in grouped for i in g)
            modes.append("Exact heading")

        def keywords(text, code="", factor=1):
            if not text:
                return
            for j, i in enumerate(hybrid.lexical(db, text, rows)):
                if code and rows[i]["code"] != code:
                    continue
                if allowed is None or i in allowed:
                    weights[i] += factor / (1 + j / 5)

        query = ranking_text(question) if not (references or page) else question
        keywords(query)
        modes.append("BM25")
        if not references and page is None:
            # Prefer checked local cross-references over numbers guessed by the model.
            # Apply the same topic lookup to translated search terms, within the chosen scope.
            leads = anchors(query, docs)
            for code, _, words in plans:
                if code != "LOCAL" and words:
                    leads.extend(anchors(words, docs))
            for key in dict.fromkeys(leads):
                if key in lookup and len(grouped) < 4:
                    grouped.append(span(lookup[key]))
            if grouped:
                modes.append("Topic headings")
            for code, loc, words in plans:
                # Model locators are hints. Require independent support in the actual text.
                if (code, loc) in lookup and len(grouped) < 4:
                    index = lookup[(code, loc)]
                    if meaning_overlap(rows[index]["body"], words) and not any(
                        g[0] == index for g in grouped
                    ):
                        grouped.append(span(index))
                keywords(words, code, 1.25)
            if plans:
                modes.append("AI search terms")
            if semantic and "" not in codes:
                try:
                    related, used = hybrid.ranked(query, codes)
                    if "MiniLM / FAISS" in used:
                        idx = {r["id"]: i for i, r in enumerate(rows)}
                        for j, r in enumerate(related):
                            if r["id"] in idx:
                                weights[idx[r["id"]]] += 1.6 / (1 + j / 4)
                        modes.append("MiniLM / FAISS")
                except kb.Problem:
                    raise
                except hybrid.FAILURES:
                    modes.append("Meaning search unavailable")
        for group in grouped:
            for j, i in enumerate(group):
                weights[i] += (4.5 if references or "Topic headings" in modes else 2.40) / (
                    1 + j / 4
                )
        # A continuation inherits a locator only up to the next heading in this same source.
        section_labels = {}
        for g in grouped:
            for i in g:
                section_labels[i] = rows[g[0]]["label"]
        # With a confirmed topic, keep its continuations. A weak keyword-only hit
        # (for example the word "hurt" in an unrelated provision) is too broad.
        ranked = sorted(weights, key=lambda i: (-weights[i], i))
        if "Topic headings" in modes:
            ranked = [i for i in ranked if i in section_labels or weights[i] > 1.0]
        if (
            not weights
            and len(docs) == 1
            and re.search(
                r"(?i)\b(?:overview|summari[sz]e|summary|main points|what is this document)\b",
                question,
            )
        ):
            ranked = list(dict.fromkeys([0, 1, len(rows) // 3, len(rows) // 2, len(rows) - 1]))
            modes.append("Sampled passages only")
        # Each possible lead keeps its heading. Never send more than eight fragments.
        # Avoid losing the last sentence of a provision to loosely related keyword matches.
        # Keep complete short provisions together when the evidence budget allows it.
        priority = [g[0] for g in grouped]
        for group in grouped:
            if len(set(priority + group)) <= 8:
                priority.extend(group)
        order = list(dict.fromkeys(priority + ranked))
        chosen = []
        verified = set()
        for i in order:
            if i >= len(rows):
                continue
            r = rows[i]
            doc = r["doc"]
            d = docs[doc]
            if doc not in verified:
                kb.original(db, doc)
                verified.add(doc)
            pg = db.execute(
                "SELECT content FROM pages WHERE doc=? AND page=?", (doc, r["page"])
            ).fetchone()
            if not pg:
                raise kb.Problem("A source page could not be checked.")
            passage = clean(r["body"])
            if not passage or passage not in clean(pg[0]):
                # Do not cite corrected headings or arbitrary text absent from the page.
                continue
            chosen.append(
                dict(
                    id=len(chosen) + 1,
                    doc=doc,
                    parts=[(r["id"], passage)],
                    digest=d["digest"],
                    title=d["title"],
                    edition=d["edition"],
                    kind=d["kind"],
                    code=d["code"],
                    label=section_labels.get(i, r["label"]),
                    page=r["page"],
                    url=d["url"] + "#page=" + str(r["page"]) if d["url"] else "",
                    text=passage,
                )
            )
            if len(chosen) >= (8 if references or page else max(6, len(set(priority)))):
                break
        return join_neighbours(db, chosen), modes


def join_neighbours(db, selected):
    """Restore continuous source text on the same page, including overlapping fragments."""
    groups = []
    for hit in sorted(selected, key=lambda x: (x["doc"], x["page"], x["parts"][0])):
        if groups:
            prev = groups[-1]
            if (prev["doc"], prev["page"], prev["label"], prev["parts"][-1][0] + 1) == (
                hit["doc"],
                hit["page"],
                hit["label"],
                hit["parts"][0][0],
            ):
                page = clean(
                    db.execute(
                        "SELECT content FROM pages WHERE doc=? AND page=?",
                        (hit["doc"], hit["page"]),
                    ).fetchone()[0]
                )
                start = page.find(prev["text"])
                end = page.find(hit["text"], start + 1)
                limit = start + len(prev["text"])
                if (
                    start >= 0
                    and page.count(prev["text"]) == 1
                    and start < end <= limit + 1
                    and not page[limit:end].strip()
                    and limit < end + len(hit["text"]) <= start + 3700
                ):
                    prev["text"] = page[start : end + len(hit["text"])]
                    prev["parts"].extend(hit["parts"])
                    prev["id"] = min(prev["id"], hit["id"])
                    continue
        groups.append(hit)
    groups.sort(key=lambda x: x["id"])
    for rank, item in enumerate(groups, 1):
        item["id"] = rank
    return groups


def recheck(sources):
    with kb.connect() as db:
        db.execute("BEGIN")
        checked = set()
        for s in sources:
            for part, expected in s["parts"]:
                check_fragment(db, s, part, expected)
            if s["doc"] not in checked:
                kb.original(db, s["doc"])
                checked.add(s["doc"])


def check_fragment(db, s, part, expected):
    row = db.execute(
        """SELECT d.digest,d.code,d.edition,p.body,g.content
                FROM documents d JOIN parts p ON p.doc=d.id JOIN pages g ON g.doc=d.id AND g.page=p.page
                WHERE d.id=? AND d.status='active' AND p.page=? AND p.id=?""",
        (s["doc"], s["page"], part),
    ).fetchone()
    if (
        not row
        or (row[0], row[1], row[2]) != (s["digest"], s["code"], s["edition"])
        or clean(row[3]) != expected
        or expected not in s["text"]
        or s["text"] not in clean(row[4])
    ):
        raise kb.Problem("A source changed during research. Refresh and ask again.")
