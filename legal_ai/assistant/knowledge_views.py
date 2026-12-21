"""Loopback-only, CSRF-protected library operations."""

import json
import sqlite3
from functools import wraps

from django.core.exceptions import RequestDataTooBig, TooManyFilesSent
from django.http import HttpResponse, JsonResponse, Http404
from django.shortcuts import render, redirect
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.cache import never_cache

from . import knowledge as kb
from .short_answers import resolve
from .generation import SummaryUnavailable, explain_public_passage
from .retrieval import is_urgent, normalize, CRISIS
from .incident_help import personal_incident


def local(view):
    @never_cache
    @wraps(view)
    def checked(request, *args, **kwargs):
        if request.META.get("REMOTE_ADDR") not in {"127.0.0.1", "::1"}:
            return HttpResponse("This library runs on the local computer only.", status=403)
        return view(request, *args, **kwargs)

    return checked


@local
@require_GET
def dashboard(request):
    response = render(request, "research.html", {"docs": kb.catalogue(True)})
    # Native POST from Research to Cases needs a same-site Origin for Django CSRF.
    response["Referrer-Policy"] = "same-origin"
    return response


def list_view(request, problem=None):
    docs = kb.catalogue()
    active = [d for d in docs if d["status"] == "active"]
    return render(
        request,
        "knowledge.html",
        dict(
            docs=docs,
            kinds=kb.KIND,
            total=len(active),
            official=sum(bool(d["url"]) for d in active),
            pages=sum(d["count"] for d in active),
            drafts=sum(d["status"] == "draft" for d in docs),
            problem=problem,
        ),
        status=400 if problem else 200,
    )


@local
@require_GET
def library(request):
    return list_view(request)


@local
@require_POST
def upload(request):
    try:
        if int(request.META.get("CONTENT_LENGTH") or "0") > kb.MAX_BYTES + 32768:
            raise kb.Problem("Choose a PDF no larger than 32 MB.")
        f = request.FILES.get("pdf")
        if not f or f.size > kb.MAX_BYTES or not f.name.lower().endswith(".pdf"):
            raise kb.Problem("Please choose a PDF up to 32 MB.")
        if request.POST.get("rights") != "yes":
            raise kb.Problem("Confirm you can store and index this PDF locally.")
        prior = request.POST.get("replaces")
        doc, created = kb.ingest(f.read(), request.POST, replaces=int(prior) if prior else None)
        return redirect(f"/library/{doc}/?event={'uploaded' if created else 'duplicate'}")
    except kb.Problem as exc:
        return list_view(request, str(exc))
    except (RequestDataTooBig, TooManyFilesSent, ValueError, OverflowError, sqlite3.Error):
        return list_view(request, "The upload could not be saved. Check the fields and file size.")


def detail_page(request, doc, page=1, error=None):
    try:
        with kb.connect() as db:
            item = kb.lookup_doc(db, doc)
            row = db.execute("SELECT * FROM pages WHERE doc=? AND page=?", (doc, page)).fetchone()
            if not row:
                raise Http404
            history = db.execute(
                "SELECT action,happened FROM changes WHERE doc=? ORDER BY id DESC LIMIT 8", (doc,)
            ).fetchall()
            issues = db.execute(
                "SELECT page,method FROM pages WHERE doc=? AND method!='text' ORDER BY page", (doc,)
            ).fetchall()
            versions = db.execute(
                "SELECT id,edition,status FROM documents WHERE series=? ORDER BY id DESC",
                (item["series"],),
            ).fetchall()
    except (kb.Problem, OverflowError):
        raise Http404
    return render(
        request,
        "document.html",
        dict(
            d=item,
            p=row,
            history=history,
            issues=issues,
            versions=versions,
            problem=error,
            event=request.GET.get("event"),
            kinds=kb.KIND,
        ),
        status=400 if error else 200,
    )


@local
@require_GET
def detail(request, doc):
    try:
        page = int(request.GET.get("page", 1))
    except ValueError:
        raise Http404
    return detail_page(request, doc, page)


@local
@require_GET
def preview(request, doc, page):
    try:
        with kb.connect() as db:
            d = kb.lookup_doc(db, doc)
            if not 1 <= page <= d["count"]:
                raise Http404
            pdf = kb.original(db, doc)
        return HttpResponse(kb.reader(pdf, page), content_type="image/png")
    except (kb.Problem, OverflowError):
        raise Http404


@local
@require_POST
def change(request, doc):
    try:
        kb.action(doc, request.POST.get("action"), request.POST.get("confirm") == "yes")
        return redirect("edition", doc=doc)
    except kb.Problem as exc:
        return detail_page(request, doc, error=str(exc))
    except (OverflowError, sqlite3.Error):
        return detail_page(request, doc, error="The library did not change. Try again.")


@local
@require_POST
def find(request):
    try:
        if request.content_type != "application/json" or len(request.body) > 12000:
            raise kb.Problem("Use a short question in the search box.")
        payload = json.loads(request.body)
        if not isinstance(payload, dict) or set(payload) - {
            "query",
            "document",
            "use_ai",
            "use_semantic",
        }:
            raise kb.Problem("Incorrect search format.")
        query = payload.get("query")
        doc = payload.get("document")
        if (
            not isinstance(query, str)
            or not 2 <= len(query.strip()) <= 1500
            or (doc is not None and type(doc) is not int)
            or any(type(payload.get(k, False)) is not bool for k in ("use_ai", "use_semantic"))
            or any(0xD800 <= ord(c) <= 0xDFFF for c in query)
        ):
            raise kb.Problem("Check your search options. Enter 2 to 1,500 characters.")
        alert = CRISIS if personal_incident(query) or is_urgent(normalize(query)) else ""
        try:
            result = resolve(query, doc, payload.get("use_semantic", False))
        except kb.Problem as exc:
            return JsonResponse(
                dict(status="unsupported", sources=[], answer=str(exc), notice=alert)
            )
        result["notice"] = alert
        if payload.get("use_ai") and result["sources"] and not result.get("case"):
            top = result["sources"][0]
            try:
                result["ai_summary"] = explain_public_passage(top)
            except SummaryUnavailable as exc:
                result.update(status="partial", warning=str(exc))
        return JsonResponse(result)
    except kb.Problem as exc:
        return JsonResponse({"status": "error", "answer": str(exc)}, status=400)
    except (ValueError, RecursionError, RequestDataTooBig, OverflowError):
        return JsonResponse({"status": "error", "answer": "Invalid request."}, status=400)
    except Exception:
        return JsonResponse(
            {"status": "error", "answer": "Library unavailable. Try again locally."}, status=503
        )
