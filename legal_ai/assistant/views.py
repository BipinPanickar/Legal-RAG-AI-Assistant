import json
from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST
from .rag_pipeline import get_rag_instance


def error(message, status=400):
    return JsonResponse({"status": "error", "answer": message, "sources": []}, status=status)


@never_cache
@require_GET
def home(request):
    return render(request, "index.html")


@never_cache
@require_POST
@csrf_protect
def ask_question(request):
    if request.content_type != "application/json":
        return error("Send the question as JSON.", 415)
    try:
        if len(request.body) > 12000:
            return error("Please shorten your question.", 413)
        obj = json.loads(request.body)
    except RequestDataTooBig:
        return error("Please shorten your question.", 413)
    except (ValueError, RecursionError):
        return error("The request could not be read.")
    if not isinstance(obj, dict) or set(obj) - {"query", "use_ai", "use_semantic"}:
        return error("Unexpected request format.")
    query = obj.get("query")
    if (
        not isinstance(query, str)
        or not 5 <= len(query.strip()) <= 1500
        or not any(c.isalpha() for c in query)
        or "\0" in query
        or any(0xD800 <= ord(c) <= 0xDFFF for c in query)
    ):
        return error("Enter a question between 5 and 1,500 characters.")
    if not all(isinstance(obj.get(k, False), bool) for k in ("use_ai", "use_semantic")):
        return error("Invalid search options.")
    try:
        result = get_rag_instance().ask(
            query.strip(),
            use_ai=obj.get("use_ai", False),
            use_semantic=obj.get("use_semantic", False),
        )
        return JsonResponse(result)
    except Exception:
        return error("The library is temporarily unavailable. Please try again.", 503)
