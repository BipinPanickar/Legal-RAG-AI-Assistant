"""Stateless LangGraph workflow. No remote calls, persistence or tracing."""

from functools import lru_cache
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
from langsmith import tracing_context

from . import case_analysis as law
from . import case_semantics as semantics
from . import case_discovery as discovery
from .incident_help import simple_report


class Incident(TypedDict, total=False):
    text: str
    raw: str
    prepared: str
    date: str
    answers: dict
    report: law.Report
    allowed: bool
    evidence: semantics.Evidence
    result: dict


def screen(state):
    report = law.Report(state["answers"])
    allowed = law.screen(state["text"], report, state["date"])
    q = law.prepare(state["text"], state["date"], report, state["raw"]) if allowed else None
    return {"report": report, "allowed": bool(q), "prepared": q or ""}


def match_language(state):
    if (
        simple_report(state["prepared"])
        or state["answers"].get("understood") == "yes"
        and state["prepared"] != state["text"]
    ):
        return {"evidence": semantics.Evidence()}
    return {"evidence": semantics.interpret(state["prepared"])}


def check_facts(state):
    report = state["report"]
    evidence = state["evidence"]
    report.data["analysis_mode"] = evidence.mode
    report.data["semantic_topics"] = [semantics.LABELS[t] for t in evidence.topics]
    law.assess(state["prepared"], report.data.get("date") or state["date"], report, evidence)
    if evidence.uncertain and not report.data["categories"] and not report.data["notes"]:
        report.note(
            "This account has no clear match. Specify the act, who it affected and the outcome."
        )
    return {"report": report}


def find_laws(state):
    # Retrieval sees a completed report. It can suggest reading, never add a candidate.
    data = state["result"]
    discovery.discover(state["raw"], state["date"], data, state["allowed"])
    return {"result": data}


def verify_sources(state):
    # Report.finish is the only place that attaches law, penalties or citations.
    # It accepts identifiers from the rules and rechecks the official PDFs.
    report = state["report"]
    report.data.setdefault("analysis_mode", "screened")
    return {"result": report.finish()}


@lru_cache(maxsize=1)
def workflow():
    graph = StateGraph(Incident)
    graph.add_node("screen", screen)
    graph.add_node("match_language", match_language)
    graph.add_node("check_facts", check_facts)
    graph.add_node("verify_sources", verify_sources)
    graph.add_edge(START, "screen")
    graph.add_conditional_edges(
        "screen",
        lambda state: state["allowed"],
        {True: "match_language", False: "verify_sources"},
    )
    graph.add_edge("match_language", "check_facts")
    graph.add_edge("check_facts", "verify_sources")
    graph.add_node("find_laws", find_laws)
    graph.add_edge("verify_sources", "find_laws")
    graph.add_edge("find_laws", END)
    return graph.compile(checkpointer=False)


def run(text, incident, answers, raw=None):
    # Explicitly disable LangSmith even when a developer has tracing enabled.
    with tracing_context(enabled=False, parent=False):
        out = workflow().invoke(
            {"text": text, "date": incident, "answers": dict(answers), "raw": raw or text},
            config={"callbacks": [], "recursion_limit": 8},
        )
    return out["result"]
