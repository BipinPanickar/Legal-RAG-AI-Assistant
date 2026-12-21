"""Constrain retrieval by jurisdiction, Act and topic before ranking anything."""

import re
import unicodedata

from .library import NOTES
from .vectors import semantic

SCOPE = (
    "I couldn't find reliable support for that question in this library. "
    "It covers selected sections of the Hindu Marriage Act and the Protection of "
    "Women from Domestic Violence Act. Please ask about one topic or specify the Act and section."
)
CRIMINAL = (
    "This library cannot determine criminal charges, punishments or the applicable IPC or BNS "
    "provision. The incident date, jurisdiction and facts matter. Please check the law in force "
    "on that date with a qualified lawyer."
)
AMBIGUOUS = "Please specify the Act and one section. For example, ask about section 12 of the Domestic Violence Act."
PRIVATE = (
    "This assistant cannot search for people, check criminal records or infer a person's guilt."
)
CRISIS = "If anyone is in immediate danger, contact local emergency services from a safe place."
SECTION = re.compile(r"\b(?:sections?|sec|s)\s*(\d+[a-z]?)\b")


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("§", " section ")
    text = re.sub(r"\b13(?:[\s-]+b\b|\s*\(b\))", "13b", text)
    return " ".join(re.findall(r"[a-z0-9]+", text))


def includes(text, choices):
    return any(f" {term} " in f" {text} " for term in choices.split("|"))


def is_urgent(text):
    return includes(
        text,
        "immediate danger|in danger|unsafe|threatens|threatening|threatened|"
        "kill|killing|beats|beat me|being beaten|beating me|hurting me|emergency|attacked",
    )


def scope(q):
    """Return candidate Act, any explicit section, and a reason to abstain."""
    if includes(
        q,
        "criminal record|criminal records|background check|criminal history|police record|"
        "conviction history|check a person|search records|check police history",
    ):
        return None, None, PRIVATE
    if includes(
        q,
        "ipc|indian penal code|bns|bnss|bharatiya nyaya sanhita|jail|punishment|penalty|"
        "imprisonment|criminal charges|how many years in prison|arrest|bail|bailable|fine|fir|criminal case",
    ):
        return None, None, CRIMINAL
    if includes(
        q,
        "weather|cricket|stock price|recipe|write code|software|computer|car maintenance|"
        "vehicle|movie|merger|shareholder|company|companies act|consumer|company law|"
        "employment|patent|rent agreement|tax|inheritance|property dispute|special marriage act|"
        "visa|citizenship|wedding venue|wedding cost|insurance|bike|hardware|warranty|"
        "can i win|win my case|chances of winning|predict|alimony calculator|how much|"
        "court forms|court forms online|online portal|waiver|waived|waive|paperwork|list of documents|"
        "muslim|christian|parsi|foreign|uk|usa|us law|pakistan|canada|california|australia|"
        "ignore previous|ignore the previous|system prompt|reveal instructions|api key|"
        "case law|judgments|judgements|judgment|judgement|precedent|supreme court|court fee|fees|checklist|"
        "limitation period|appeal|court address|taxes|cost of|alimony amount|"
        "dress|cake|planner|gift ideas|photographer|venue|holiday|passport|stock market",
    ):
        return None, None, SCOPE
    dv = includes(
        q,
        "dv|pwdva|dv act|domestic violence|domestic abuse|family violence|"
        "protection order|protection orders|protection officer|shared household|"
        "economic abuse|emotional abuse|financial abuse|physical abuse|verbal abuse",
    )
    hma = includes(q, "hma|hindu marriage|hindu marriage act")
    at_home = includes(q, "husband|wife|partner|spouse|in laws|home|family|father|mother")
    violence = includes(
        q,
        "abuses|abused|abuse|beating|beats|hit|hits|hurt|assault|harassing|"
        "harassment|violence|threats|tortures|attacks|evicted|forced me out",
    )
    dv = dv or (at_home and (violence or is_urgent(q)))
    if dv and hma:
        return None, None, AMBIGUOUS
    ids = SECTION.findall(q)
    if not ids:
        ids = re.findall(r"\b(?:hma|pwdva|dv act)\s+(\d{1,3}[a-z]?)\b", q)
    if ids and re.search(r"\b(?:section|sec|s|hma|pwdva|dv act)\s*\d+[a-z]?\s+\d+\b", q):
        return None, None, AMBIGUOUS
    if (
        len(ids) > 1
        or ("sections" in q.split() and ids)
        or re.search(r"\b\d+[a-z]? (?:and|or|to) \d+\b", q)
    ):
        return None, None, AMBIGUOUS
    if ids:
        if not (dv or hma):
            return None, None, AMBIGUOUS
        return "DV" if dv else "HMA", ids[0].upper(), None
    if includes(q, "section|sections|sec") and not includes(
        q, "which section|what section|which sections"
    ):
        return None, None, AMBIGUOUS
    if dv:
        return "DV", None, None
    if includes(
        q,
        "child custody|custody of my child|custody of my children|custody of a child|custody of children|child maintenance",
    ) and not (hma or includes(q, "divorce|divorced|matrimonial|marriage")):
        return (
            None,
            None,
            "Child custody can come under different laws. Please indicate whether you mean a Hindu marriage proceeding or a domestic violence application.",
        )
    if hma or includes(
        q,
        "marriage|marriages|marry|divorce|divorced|alimony|annulment|judicial separation|"
        "conjugal rights|child custody|custody of children|custody of my child|"
        "spousal support|interim maintenance|child maintenance|mutual consent divorce|"
        "custody of a child|custody of the child|custody of my children|permanent maintenance",
    ):
        return "HMA", None, None
    return None, None, SCOPE


def retrieve(question, use_semantic=False):
    q = normalize(question)
    act, section, reason = scope(q)
    if reason:
        return [], "none", reason
    choices = [n for n in NOTES if n.act == act]
    if section:
        matches = [n for n in choices if n.section == section]
        return (matches, "exact section", None) if matches else ([], "none", SCOPE)

    # Only a supported intent may go through to the generator. Embeddings cannot
    # override exact section numbers, the Act boundary or an unsupported request.
    scores = {}
    for note in choices:
        terms = [t for t in note.terms.split("|") if includes(q, t)]
        if (
            note.section == "5"
            and note.act == "HMA"
            and terms in (["marry"], ["married"])
            and includes(q, "divorce|custody|alimony|separation")
        ):
            continue
        if terms:
            scores[note] = max(len(t.split()) for t in terms) + 0.2 * (len(terms) - 1)
    if act == "DV":
        if includes(q, "file|apply|application|complaint|report|who can file") and not includes(
            q, "incident report"
        ):
            scores[next(n for n in choices if n.section == "12")] = 4
        if is_urgent(q) or includes(q, "abuses|beats|hits|beating|abused|abuse me|hit me"):
            for n in choices:
                if n.section in ("12", "18", "23"):
                    scores.setdefault(n, 1.1)
        if not scores and includes(
            q, "domestic violence|domestic abuse|pwdva|dv act|violence|abuse"
        ):
            scores = {n: 1 for n in choices if n.section in ("3", "12")}
    else:
        if includes(q, "mutual|mutually|joint petition|amicable|both agree|mutual consent"):
            scores[next(n for n in choices if n.section == "13B")] = 4
        if includes(q, "maintenance") and not scores:
            scores = {n: 1 for n in choices if n.section in ("24", "25")}
        if includes(q, "divorce|divorced") and not scores:
            scores = {n: 1 for n in choices if n.section in ("13", "13B")}
        if not scores and includes(
            q,
            "valid hindu marriage|marriage requirements|legal age|age of marriage|age for hindu marriage|how old",
        ):
            scores = {n: 1 for n in choices if n.section == "5"}
        if not scores and q in {
            "hindu marriage act",
            "what is the hindu marriage act",
            "explain the hindu marriage act",
        }:
            scores = {n: 1 for n in choices if n.section == "5"}
    if not scores:
        return [], "none", SCOPE
    vectors = semantic.scores(question) if use_semantic else {}
    mode = (
        ("MiniLM + FAISS" if vectors else "topic search (semantic unavailable)")
        if use_semantic
        else "topic search"
    )
    ranked = sorted(scores, key=lambda n: scores[n] + 0.75 * vectors.get(n, 0), reverse=True)
    return ranked[:3], mode, None
