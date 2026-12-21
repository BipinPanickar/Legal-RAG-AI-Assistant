"""An incident is a transient, local POST. Do not record summaries, even on errors."""

from datetime import datetime

from django.core.exceptions import RequestDataTooBig, TooManyFieldsSent
from django.shortcuts import render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_protect

from .case_analysis import QUESTIONS, analyse
from .time_scope import IST
from .case_scenarios import CASE_13
from .knowledge_views import local

EXAMPLES = (
    (
        "Unarmed hurt",
        "An adult intentionally punched another adult, causing a bruise and minor pain. No weapon was used. There was no provocation and no self-defence claim.",
    ),
    ("Missing details", "A person was assaulted during an argument."),
    ("Threat", "A neighbour threatened to kill me to force me to withdraw my complaint."),
    (
        "Family law",
        "Both spouses want a divorce by mutual consent under the Hindu Marriage Act. They have lived separately for two years.",
    ),
    ("Forearm injury", CASE_13),
)


@local
@require_http_methods(["GET", "POST"])
@csrf_protect
@sensitive_post_parameters()
def cases(request):
    context = dict(examples=EXAMPLES, today=datetime.now(IST).date().isoformat())
    status = 200
    if request.method == "POST":
        try:
            if (
                request.content_type != "application/x-www-form-urlencoded"
                or int(request.META.get("CONTENT_LENGTH") or 0) > 16384
            ):
                raise ValueError
            form = request.POST
            allowed = {"csrfmiddlewaretoken", "summary", "incident", *QUESTIONS}
            if any(k not in allowed or len(form.getlist(k)) != 1 for k in form):
                raise ValueError
            summary = form.get("summary", "").strip()
            incident = form.get("incident", "")
            answers = {k: form[k] for k in QUESTIONS if form.get(k)}
            if (
                not 10 <= len(summary) <= 2000
                or "\0" in summary
                or len(incident) > 10
                or any(v not in dict(QUESTIONS[k][1]) for k, v in answers.items())
            ):
                raise ValueError
            report = analyse(summary, incident, answers)
            context.update(report=report, summary=summary, incident=report["date"] or incident)
        except (ValueError, RequestDataTooBig, TooManyFieldsSent, OverflowError):
            context["error"] = "Use 10 to 2,000 characters and the choices shown in this form."
            status = 400
    response = render(request, "cases.html", context, status=status)
    # Cross-origin links still get no referrer. A normal HTML form needs its
    # same-origin Origin header for Django CSRF (no-referrer can send "null").
    response["Referrer-Policy"] = "same-origin"
    response["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'none'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    )
    return response
