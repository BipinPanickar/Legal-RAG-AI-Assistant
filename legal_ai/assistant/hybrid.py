"""Rank current official passages by BM25 and dense meaning, then score query/document pairs."""

import re
import sqlite3
from functools import lru_cache
from collections import defaultdict
from zipfile import BadZipFile

from . import knowledge as kb
from . import local_reader, official_index
from .incident_evidence import legal_focus
from .research import terms

# Plain-language search aliases, never presented as law or used to infer an element.
# Every official passage remains eligible without any alias.
ALIASES = {
    "74": "assault or criminal force against woman outrage modesty",
    "75": "sexual harassment demand for favours unwelcome advance",
    "78": "stalking repeated unwanted pursuit contacting following woman monitoring email",
    "115": "causing bodily pain voluntary injury hurt blow punch slap kicking",
    "117": "grievous physical injury fracture dislocation broken bone",
    "118": "hurt injury cutting stabbing sharp dangerous weapon knife burning poison",
    "126": "blocking path obstructing road preventing passage in a direction",
    "127": "confinement detention captive trapped locking someone inside cannot leave",
    "131": "assault criminal force apprehension intentional physical contact",
    "303": "taking another person's belongings without consent theft stealing stolen",
    "304": "sudden grab snatch quick seizure of belongings carried by someone",
    "305": "theft inside a dwelling building home house or passenger transport",
    "308": "extortion fear injury pressure to hand over property",
    "309": "robbery taking property violence immediate injury fear",
    "316": "misuse of entrusted property money funds for personal benefit breach of trust",
    "318": "deceiving dishonest inducement cheating trick fraud false promise",
    "324": "intentional damage destruction property financial loss",
    "329": "unlawful entry trespass house occupied premises",
    "336": "forgery forged document fabricated false record fraudulent signature",
    "351": "intimidation threatening harm to reputation property death injury fear alarm compulsion",
    "356": "defamation publishing harmful allegation reputation",
}
FAILURES = (
    BadZipFile,
    EOFError,
    ImportError,
    OSError,
    RuntimeError,
    ValueError,
    KeyError,
    AttributeError,
    TypeError,
    OverflowError,
    IndexError,
)


def lexical(db, text, rows):
    words = terms(text.casefold())
    if not words:
        return []
    idx = {r["id"]: i for i, r in enumerate(rows)}
    # Use the document constraint inside the search, before applying its limit.
    docs = sorted({r["doc"] for r in rows})
    cond = ",".join("?" for _ in docs)
    sql = f"""SELECT p.id,bm25(lookup) AS cost FROM lookup JOIN parts p ON p.id=lookup.rowid
       WHERE lookup MATCH ? AND p.doc IN ({cond}) ORDER BY cost,p.id LIMIT 250"""
    query = " OR ".join('"' + w + '"' for w in words)
    return [idx[r[0]] for r in db.execute(sql, [query, *docs]) if r[0] in idx][:45]


def heading(r):
    return re.sub(
        r"^\d+[A-Z]*\.\s*", "", re.split(r"\.\s*[—―–-]", " ".join(r["body"].split()), 1)[0]
    )[:155]


def gloss(r):
    if r["code"] == "BNS":
        return ALIASES.get(r["locator"], "")
    return ""


# Generic event language helps bridge colloquial accounts and statutory headings.
# This is retrieval evidence only. A match is never an element of an offence.
EVENT_SECTIONS = {
    "blade": ("118",),
    "blow": ("115", "131"),
    "confine": ("127",),
    "block": ("126",),
    "theft": ("303",),
    "snatch": ("304", "303"),
    "threat": ("351",),
}
ORDINARY = (
    "I did some decorating and other chores around the house.",
    "We travelled and went to a celebration with friends.",
    "I went shopping and bought some things.",
    "I had an ordinary day at work.",
)


@lru_cache(maxsize=1)
def exemplars():
    from .case_semantics import EXAMPLES, checked

    pairs = [(k, sentence) for k, group in EXAMPLES.items() for sentence in group]
    pairs.extend((k, description) for k, description in ALIASES.items())
    pairs.extend(("neutral", sentence) for sentence in ORDINARY)
    return [k for k, _ in pairs], checked(
        official_index.semantic.embed([s for _, s in pairs]), len(pairs)
    )


def event_support(text, rows):
    from .case_semantics import checked

    labels, vectors = exemplars()
    sims = checked(official_index.semantic.embed([text[:800]]), 1)[0] @ vectors.T
    negative = max(s for label, s in zip(labels, sims) if label == "neutral")
    boost = {}
    lookup = {r["locator"]: i for i, r in enumerate(rows)}
    for label, similarity in zip(labels, sims):
        if label == "neutral" or similarity < max(0.36, negative + 0.045):
            continue
        for j, section in enumerate(EVENT_SECTIONS.get(label, (label,))):
            if section in lookup:
                i = lookup[section]
                boost[i] = max(boost.get(i, 0), float(similarity) / (1 + j))
    return boost


def shortlist(db, text, rows, positions, pins, hint, case=False):
    """Fuse independent ranked lists. Only the original words are used for reranking."""
    scores = defaultdict(float)

    def add(indices, weight):
        for rank, i in enumerate(dict.fromkeys(indices)):
            scores[i] += weight / (10 + rank)

    add(lexical(db, text, rows), 0.9)
    dense = {}
    queries = [text[:1700]]

    for clause in re.split(r"(?<=[.!?])\s+|[;\n]+", text)[:4]:
        if (
            len(clause) > 36
            and clause != text
            and not re.match(r"(?i)^(no|neither|without) ", clause)
        ):
            queries.append(clause[:660])
    try:
        for i, s in official_index.dense_search(queries, positions, pins):
            dense[i] = max(s, dense.get(i, -1))
    except FAILURES:
        dense = {}
    add(sorted(dense, key=dense.get, reverse=True), 1)
    # A model suggestion can reorder candidates but cannot independently qualify one.
    if hint and hint != local_reader.DOMAINS[-1] and dense:
        try:
            expanded = official_index.dense_search([hint + ". " + text[:700]], positions, pins)
            add([i for i, _ in expanded if i in dense], 0.25)
        except FAILURES:
            pass
    words = set(terms(text.casefold()))
    matches = {}
    for i, row in enumerate(rows):
        if not row["locator"]:
            continue
        bag = set(terms((heading(row) + " " + gloss(row)).casefold()))
        overlap = words & bag
        if case:
            overlap -= {
                "use",
                "used",
                "using",
                "him",
                "them",
                "person",
                "another",
                "someone",
                "other",
                "anyone",
                "others",
                "woman",
                "man",
                "but",
                "own",
                "out",
                "some",
                "there",
                "only",
                "also",
                "etc",
                "when",
                "while",
                "he",
                "she",
                "had",
                "off",
                "did",
                "day",
                "told",
                "without",
            }
        if overlap:
            matches[i] = len(overlap) / (len(bag) ** 0.4)
    add(sorted(matches, key=matches.get, reverse=True)[:10], 0.8)
    support = {}
    if case and dense:
        try:
            support = event_support(text, rows)
        except FAILURES:
            pass
        for i, strength in support.items():
            scores[i] += 0.49 * strength
    if case:
        # Link the evidence to the current verified opening, never to an index offset.
        focus = list(dict.fromkeys(legal_focus(text)))
        for i, row in enumerate(rows):
            if row["locator"] in focus and row["code"]=="BNS":
                rank=focus.index(row["locator"])
                scores[i] += 0.65 / (1 + rank)
                support[i] = max(support.get(i,0),0.5)
    ordered = sorted(scores, key=scores.get, reverse=True)[:18]
    return ordered, scores, dense, matches, support


def ranked(text, codes, case=False):
    """Revalidate the current SQLite snapshot. No user-derived vectors on disk."""
    with kb.connect() as db:
        db.execute("BEGIN")
        rows, positions, pins = official_index.material(db, codes, section_only=case)
        if not rows:
            return [], []
        hint = ""
        if case:
            try:
                hint = local_reader.topic(text)
            except FAILURES:
                pass
        pool, prior, dense, matches, support = shortlist(
            db, text, rows, positions, pins, hint, case
        )
        modes = ["BM25"]
        if dense:
            modes.append("MiniLM / FAISS")
        if hint:
            modes.append("Qwen")
        if not pool:
            return [], modes
        try:
            scores = local_reader.rerank(
                text,
                [
                    (gloss(rows[i]) + " " + " ".join(rows[i]["body"].split()))[:610]
                    for i in pool
                ],
            )
        except FAILURES:
            scores = []
        if scores:
            modes.append("Cross-encoder")
            order = sorted(pool, key=dict(zip(pool, scores)).get, reverse=True)
            for rank, i in enumerate(order):
                prior[i] += 0.38 / (2 + rank)
        ordered = sorted(pool, key=prior.get, reverse=True)
        out = []
        focus = set(legal_focus(text)) if case else set()
        seen = set()
        checked = set()
        for i in ordered:
            r = rows[i]
            if focus and r["locator"] not in focus and i not in support:
                if dense.get(i,-1) < 0.40 or i not in matches:
                    continue
            if case and i not in support and support and dense.get(i, -1) < 0.30:
                continue
            if case and i not in support and i not in matches:
                if dense.get(i, -1) < 0.33 or (scores and scores[pool.index(i)] < -5):
                    continue
            # Avoid publishing weak, unrelated text. Scores are not probabilities.
            if (
                dense
                and i not in support
                and dense.get(i, -1) < 0.24
                and i not in matches
                and (not scores or scores[pool.index(i)] < -4)
            ):
                continue
            if not dense and i not in support and i not in matches and (not scores or scores[pool.index(i)] < -3):
                continue
            if case and (not r["locator"] or r["code"] != "BNS"):
                continue
            key = (r["code"], r["locator"] or r["page"])
            if key in seen:
                continue
            if r["doc"] not in checked:
                kb.original(db, r["doc"])
                checked.add(r["doc"])
            seen.add(key)
            out.append(r)
            if len(out) >= 5:
                break
        return out, modes


def search_library(text, docs, selected):
    """Preserve exact references and the separate local-upload search."""
    from .research import results

    codes = {
        v["code"]
        for v in docs.values()
        if v["code"] and (selected is None or v["id"] == selected)
    }
    if not codes:
        return None
    try:
        rows, modes = ranked(text, codes)
        if (
            rows
            and "MiniLM / FAISS" in modes
            and all(r["doc"] in docs and docs[r["doc"]]["code"] == r["code"] for r in rows)
        ):
            return results(rows, docs, "Official library · " + " + ".join(modes))
    except kb.Problem:
        raise
    except FAILURES + (sqlite3.Error,):
        pass
    return None
