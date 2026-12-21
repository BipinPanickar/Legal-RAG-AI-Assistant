"""One conservative incident-date check for both Research and Case analysis."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re
import unicodedata

IST = timezone(timedelta(hours=5, minutes=30))
START = date(2024, 7, 1)
MONTHS = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DAY = r"\d{1,2}(?:st|nd|rd|th)?"
DATE_RE = re.compile(
    rf"\b(?:\d{{4}}[-/.]\d{{1,2}}[-/.]\d{{1,2}}|\d{{1,2}}[-/.]\d{{1,2}}[-/.]\d{{4}}|{DAY}\s+{MONTHS},?\s+\d{{4}}|{MONTHS}\s+{DAY},?\s+\d{{4}})\b"
)
EARLY = "Before 1 July 2024 the earlier law may apply. This case tool does not assign IPC offences. Check the earlier law in force on the incident date."
BOUNDARY = "Which date in 2024? The criminal law changed on 1 July 2024. Specify the day and month before choosing the applicable law."


@dataclass(frozen=True)
class Period:
    status: str = "unknown"
    message: str = ""
    day: date = None


def timing(text, supplied=""):
    q = unicodedata.normalize("NFKC", text).lower()
    q = "".join(str(unicodedata.decimal(c, c)) for c in q)
    now = datetime.now(IST).date()
    bad = Period("invalid", "Check the date in the summary. Use DD/MM/YYYY.")
    conflict = Period("conflict", "Dates conflict. Describe one incident and enter its date.")
    # Mask enactment years and amounts, not actual incident dates.
    q = re.sub(
        r"\b(bns|bnss|bsa|sanhita|adhiniyam|act|code|ipc),? (?:of )?(?:18|19|20)\d{2}\b", r"\1", q
    )
    q = re.sub(r"(?:₹|rs\.?|inr|worth|valued at)\s*[\d,]+|\b[\d,]+\s*(?:rupees|inr|रुपये)\b", " ", q)
    prior_to_start = bool(
        re.search(
            r"\b(?:before|prior to)\s+(?:1(?:st)? (?:july|jul) 2024|0?1[./-]0?7[./-]2024|2024-07-01)\b",
            q,
        )
    )
    found = set()
    for raw in DATE_RE.findall(q):
        value = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b|,", "", raw).replace("sept ", "sep ")
        value = re.sub(r"[/\.]", "-", value)
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
            try:
                found.add(datetime.strptime(value, fmt).date())
                break
            except ValueError:
                continue
        else:
            return bad
    if supplied:
        try:
            found.add(date.fromisoformat(supplied))
        except (TypeError, ValueError):
            return bad
    if len(found) > 1:
        return conflict
    remaining = DATE_RE.sub(" ", q)
    if re.search(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2}\b", remaining):
        return bad
    years = {int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", remaining)}
    if found:
        d = found.pop()
        if years - {d.year}:
            return conflict
        if d > now:
            return Period("future", "The incident date is in the future. Check the date.")
        if prior_to_start:
            if supplied:
                return conflict
            return Period("prior", EARLY)
        if d < START:
            return Period("prior", EARLY, d)
        return Period("current", day=d)
    if bool(
        re.search(
            r"\b(?:in|during|before|prior to)\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?)\s+2024\b|\b(?:before|prior to)\s+july\s+2024\b",
            remaining,
        )
    ) and years == {2024}:
        return Period("prior", EARLY)
    if len(years) > 1:
        return conflict
    if years:
        year = years.pop()
        if year < START.year:
            return Period("prior", EARLY)
        if year > now.year:
            return Period("future", "The incident year is in the future. Check the date.")
        if year == START.year:
            return Period("boundary", BOUNDARY)
    return Period()


def incident_date(text, supplied):
    period = timing(text, supplied)
    if period.status == "current":
        return period.day, ""
    return (
        None,
        period.message
        or "When did this happen? Enter the incident date to check the criminal law in force.",
    )
