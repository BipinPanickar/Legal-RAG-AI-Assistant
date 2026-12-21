"""Local, versioned PDF library. SQLite owns the original file, extracted text and index."""

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import uuid
from contextlib import contextmanager
from functools import lru_cache
from datetime import date
from pathlib import Path
from threading import BoundedSemaphore
from django.conf import settings

HERE = Path(__file__).resolve().parent
OFFICIAL = json.loads((HERE / "sources.json").read_text(encoding="utf8"))
KIND = ("Book", "Legislation", "Judgment", "Commentary", "Other")
MAX_BYTES = 32 * 1024 * 1024
slots = BoundedSemaphore(2)
SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
 id INTEGER PRIMARY KEY, series TEXT NOT NULL, replaces INTEGER REFERENCES documents(id),
 status TEXT NOT NULL CHECK(status IN ('draft','active','archived')),
 code TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, kind TEXT NOT NULL,
 issuer TEXT NOT NULL, jurisdiction TEXT NOT NULL, edition TEXT NOT NULL, topic TEXT NOT NULL,
 digest TEXT UNIQUE NOT NULL, count INTEGER NOT NULL, scans INTEGER NOT NULL, missing INTEGER NOT NULL,
 created TEXT DEFAULT CURRENT_TIMESTAMP, reviewed TEXT, original BLOB NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS current_edition ON documents(series) WHERE status='active';
CREATE TABLE IF NOT EXISTS pages(
 doc INTEGER NOT NULL REFERENCES documents(id), page INTEGER NOT NULL,
 content TEXT NOT NULL, method TEXT NOT NULL, PRIMARY KEY(doc,page)
);
CREATE TABLE IF NOT EXISTS parts(
 id INTEGER PRIMARY KEY, doc INTEGER NOT NULL, page INTEGER NOT NULL,
 label TEXT NOT NULL, locator TEXT NOT NULL, body TEXT NOT NULL,
 FOREIGN KEY(doc,page) REFERENCES pages(doc,page)
);
CREATE INDEX IF NOT EXISTS by_law ON parts(doc,locator);
CREATE VIRTUAL TABLE IF NOT EXISTS lookup USING fts5(body,content='parts',content_rowid='id',tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS index_part AFTER INSERT ON parts BEGIN
 INSERT INTO lookup(rowid,body) VALUES(new.id,new.body);
END;
CREATE TRIGGER IF NOT EXISTS remove_part AFTER DELETE ON parts BEGIN
 INSERT INTO lookup(lookup,rowid,body) VALUES('delete',old.id,old.body);
END;
CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY,doc INTEGER REFERENCES documents(id),
 action TEXT NOT NULL, happened TEXT DEFAULT CURRENT_TIMESTAMP);
PRAGMA user_version=1;
"""
FIELDS = """id,series,replaces,status,code,title,kind,issuer,jurisdiction,edition,topic,digest,
 count,scans,missing,created,reviewed"""


class Problem(ValueError):
    pass


@contextmanager
def connect(write=False):
    path = Path(settings.KNOWLEDGE_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=12)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        if not con.execute("PRAGMA user_version").fetchone()[0]:
            con.executescript(SCHEMA)
        if write:
            con.execute("BEGIN IMMEDIATE")
        else:
            con.execute("PRAGMA query_only=ON")
        with con:
            yield con
    finally:
        con.close()


def reader(data, page=None):
    if not (0 < len(data) <= MAX_BYTES and data.startswith(b"%PDF-") and b"%%EOF" in data[-4096:]):
        raise Problem("Choose an intact PDF up to 32 MB.")
    if not slots.acquire(timeout=4):
        raise Problem("A PDF is still processing. Try again in a moment.")
    try:
        command = [sys.executable, "-I", "-B", "-X", "utf8", str(HERE / "pdf_reader.py")]
        if page is not None:
            command.append(str(int(page)))
        env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "SYSTEMROOT",
                "WINDIR",
                "TEMP",
                "TMP",
                "USERPROFILE",
                "LOCALAPPDATA",
                "APPDATA",
                "LANG",
                "PATH",
            }
        }
        result = subprocess.run(
            command,
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            timeout=150,
            check=True,
        )
        return result.stdout if page else json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        raise Problem(
            "PDF could not be read. Check encryption, damage or size. Limit each file to 1,000 pages or 60 scanned pages."
        ) from None
    finally:
        slots.release()


def lookup_doc(db, doc):
    row = db.execute(f"SELECT {FIELDS} FROM documents WHERE id=?", (doc,)).fetchone()
    if not row:
        raise Problem("Document not found.")
    return decorate(row)


def decorate(row):
    d = dict(row)
    source = OFFICIAL.get(d["code"], {})
    d["url"] = source.get("url", "") if source.get("digest") == d["digest"] else ""
    d["citation"] = source.get("citation", "") if d["url"] else ""
    return d


def catalogue(active=False):
    with connect() as db:
        condition = "WHERE status='active'" if active else ""
        return [
            decorate(r)
            for r in db.execute(f"""SELECT {FIELDS} FROM documents {condition}
         ORDER BY CASE status WHEN 'draft' THEN 0 WHEN 'active' THEN 1 ELSE 2 END, title, id DESC""")
        ]


def original(db, doc):
    row = db.execute("SELECT digest,original FROM documents WHERE id=?", (doc,)).fetchone()
    if not row or hashlib.sha256(row["original"]).hexdigest() != row["digest"]:
        raise Problem("The original PDF failed its integrity check.")
    return row["original"]


# Require the punctuation that separates Indian statutory headings from the text.
# Do not infer a section from a reference in a sentence or a table of contents.
HEADING = re.compile(
    r"(?m)^[ \t]*(?:(?:\d+[ \t]*)?\[)?(\d{1,3}[A-Z]{0,3})\.[ \t]*(?:\d*\[)?(?=[A-Z])"
    r"(?!Subs\.|Ins\.|Rep\.|Omitted by|The words|The figures|For |Added by|See |Amended)"
    r"[^\n]{1,180}?(?:\n(?!\s*\d+\.|\s*\()[^\n]{1,135}?){0,3}?\. *[—―–-]"
)
PARA = re.compile(r"(?m)^[ \t]*(\d{1,3})\.[ \t]+(?=\S)")


@lru_cache(maxsize=1)
def splitter():
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    return RecursiveCharacterTextSplitter(
        chunk_size=900, chunk_overlap=105, separators=["\n\n", "\n", ". ", " ", ""]
    )


def split_page(text, code, number):
    # PDFium combines superscript amendment markers with headings on these pinned pages.
    # Keep original extraction intact for comparison, correct only indexed heading text.
    for key, pg, old, new in (
        ("CPC", 55, "860. Property liable", "60. Property liable"),
        ("CPC", 66, "392. Public charities", "92. Public charities"),
        ("BNS", 72, "another person—Whoever", "another person.—Whoever"),
        ("BNS", 80, "255.—Public servant", "255. Public servant"),
    ):
        if (key, pg) == (code, number):
            text = text.replace(old, new, 1)
    meta = OFFICIAL.get(code, {})
    judgment = meta.get("kind") == "Judgment"
    prefix = "Paragraph" if judgment else "Article" if code == "COI" else "Section"
    starts = [(0, "")]
    if meta and code != "RN" and meta["first"] <= number <= meta["last"]:
        for match in (PARA if judgment else HEADING).finditer(text):
            if (code, number, match.group(1)) in {
                ("CPC", 73, "3"),
                ("COI", 49, "731D"),
                ("SA", 133, "282"),
                ("SA", 46, "601"),
            }:
                continue
            starts.append((match.start(), match.group(1)))
    starts.append((len(text), ""))
    for (start, ref), (end, _) in zip(starts, starts[1:]):
        part = text[start:end].strip()
        if not part or (part.isdigit() and len(part) < 6):
            continue
        for i, chunk in enumerate(splitter().split_text(part)):
            # Only the fragment containing the heading claims that locator.
            label = f"{prefix} {ref}" if ref and i == 0 else ""
            if label and code == "CPC" and ref == "115" and number in (72, 73):
                label += " (state amendment)"
            yield label, (ref if label else ""), chunk


def index_pages(db, doc):
    d = lookup_doc(db, doc)
    db.execute("DELETE FROM parts WHERE doc=?", (doc,))
    for page in db.execute("SELECT * FROM pages WHERE doc=? ORDER BY page", (doc,)):
        if page["method"] == "unreadable":
            continue
        db.executemany(
            "INSERT INTO parts(doc,page,label,locator,body) VALUES(?,?,?,?,?)",
            (
                (doc, page["page"], *part)
                for part in split_page(page["content"], d["code"], page["page"])
            ),
        )
    if (
        db.execute("SELECT count(DISTINCT page) FROM parts WHERE doc=?", (doc,)).fetchone()[0]
        != d["count"]
    ):
        raise Problem("Some pages lack searchable text. Please supply a complete text PDF.")


def clean_meta(meta):
    fields = {}
    for key, limit in (
        ("title", 180),
        ("issuer", 140),
        ("jurisdiction", 90),
        ("topic", 90),
        ("edition", 50),
        ("kind", 25),
    ):
        val = " ".join(meta.get(key, "").split())
        if not val or len(val) > limit or "\x00" in val:
            raise Problem(f"Please supply a valid {key} (up to {limit} characters).")
        fields[key] = val
    if fields["kind"] not in KIND:
        raise Problem("Select a valid type.")
    return fields


def validate_source(meta, pages):
    front = " ".join(pages[0][0].casefold().split())
    if len(pages) != meta["pages"] or any(m != "text" for _, m in pages):
        raise Problem("Page verification failed.")
    if meta["kind"] == "Judgment":
        if "supreme court of india" not in front or not all(
            name.lower() in front for name in meta["title"].split(" v. ")[0].split()
        ):
            raise Problem("Judgment identity failed.")
    else:
        stamp = date.fromisoformat(meta["date"])
        normal = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", front)
        if (
            meta["title"].casefold() not in front
            or f"{stamp.day} {stamp.strftime('%B').lower()}, {stamp.year}" not in normal
        ):
            raise Problem("Act title or edition does not match the official manifest.")


def ingest(data, fields=None, *, code="", replaces=None):
    """Only the management command supplies an official code. Web metadata is untrusted."""
    digest = hashlib.sha256(data).hexdigest()
    if code:
        meta = OFFICIAL[code]
        if digest != meta["digest"]:
            raise Problem("PDF checksum does not match the verified source.")
        fields = {**meta, "edition": meta["date"]}
    else:
        fields = clean_meta(fields or {})
    with connect() as db:
        exists = db.execute("SELECT id,code FROM documents WHERE digest=?", (digest,)).fetchone()
        if exists:
            if code and exists["code"] != code:
                raise Problem("This PDF already exists as a local item. Review it first.")
            return exists["id"], False
    pages = reader(data)
    if code:
        validate_source(meta, pages)
        splitter()
    missing = sum(method == "unreadable" for _, method in pages)
    if not pages or missing == len(pages):
        raise Problem("No readable pages were found. Please provide a searchable PDF.")
    with connect(True) as db:
        existing = db.execute("SELECT id,code FROM documents WHERE digest=?", (digest,)).fetchone()
        if existing:
            if code and existing["code"] != code:
                raise Problem("This PDF already exists as a local item.")
            return existing["id"], False
        series = code or uuid.uuid4().hex
        if replaces:
            previous = lookup_doc(db, replaces)
            if previous["code"] or previous["status"] != "active" or code:
                raise Problem("Only active local editions can be replaced by an upload.")
            series = previous["series"]
        params = dict(
            fields,
            series=series,
            replaces=replaces,
            code=code,
            digest=digest,
            count=len(pages),
            scans=sum(method == "ocr" for _, method in pages),
            missing=missing,
            original=data,
        )
        doc = db.execute(
            """INSERT INTO documents
            (series,replaces,status,code,title,kind,issuer,jurisdiction,edition,topic,digest,count,scans,missing,original)
            VALUES(:series,:replaces,'draft',:code,:title,:kind,:issuer,:jurisdiction,:edition,:topic,
                   :digest,:count,:scans,:missing,:original)""",
            params,
        ).lastrowid
        db.executemany(
            "INSERT INTO pages VALUES(?,?,?,?)",
            ((doc, n, t, method) for n, (t, method) in enumerate(pages, 1)),
        )
        log(db, doc, "Verified source" if code else "Uploaded for review")
        if code:
            publish(db, doc)
        return doc, True


def log(db, doc, action):
    db.execute("INSERT INTO changes(doc,action) VALUES(?,?)", (doc, action))


def publish(db, doc):
    d = lookup_doc(db, doc)
    original(db, doc)
    if d["status"] == "active":
        raise Problem("This edition is already active.")
    current = db.execute(
        "SELECT id FROM documents WHERE series=? AND status='active'", (d["series"],)
    ).fetchone()
    if current and (d["status"] != "draft" or current["id"] != d["replaces"]):
        raise Problem("Another edition is active. Archive it before restoring this version.")
    if d["missing"]:
        raise Problem("Some pages were unreadable. Review them and upload a complete OCR copy.")
    index_pages(db, doc)
    if current:
        archive(db, current["id"])
    db.execute("UPDATE documents SET status='active',reviewed=CURRENT_TIMESTAMP WHERE id=?", (doc,))
    log(db, doc, "Activated")


def archive(db, doc):
    d = lookup_doc(db, doc)
    if d["status"] == "archived":
        raise Problem("This edition is already archived.")
    db.execute("DELETE FROM parts WHERE doc=?", (doc,))
    db.execute("UPDATE documents SET status='archived' WHERE id=?", (doc,))
    log(db, doc, "Archived")


def action(doc, verb, confirmed):
    if not confirmed:
        raise Problem("Please confirm the action and your right to use this material.")
    if verb in ("publish", "reindex"):
        splitter()
    with connect(True) as db:
        if verb == "archive":
            archive(db, doc)
        elif verb == "publish":
            publish(db, doc)
        elif verb == "reindex" and lookup_doc(db, doc)["status"] == "active":
            original(db, doc)
            index_pages(db, doc)
            log(db, doc, "Rebuilt search index")
        else:
            raise Problem("Invalid action for this edition.")
