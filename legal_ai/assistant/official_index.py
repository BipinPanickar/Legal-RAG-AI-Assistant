"""Precompute MiniLM vectors for the official release. No uploads or case files."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from . import knowledge as kb
from .config import ROOT, MODEL_ID, REVISION
from .vectors import semantic
from .case_semantics import checked

INDEX = ROOT / "legal_ai" / "faiss_index" / "official-v1.npz"
PINS = Path(__file__).with_name("official_index.json")


def signature(rows):
    return hashlib.sha256(
        json.dumps([tuple(row) for row in rows], ensure_ascii=False).encode()
    ).hexdigest()


def public_docs(db, codes):
    return {
        d["code"]: d["id"]
        for d in db.execute(
            "SELECT id,code,digest,edition FROM documents WHERE status='active' AND code<>''"
        )
        if d["code"] in codes
        and d["code"] in kb.OFFICIAL
        and (d["digest"], d["edition"])
        == (kb.OFFICIAL[d["code"]]["digest"], kb.OFFICIAL[d["code"]]["date"])
    }


def sections(db, doc):
    return list(
        db.execute(
            "SELECT id,page,label,locator,body FROM parts WHERE doc=? ORDER BY id", (doc,)
        )
    )


def source_hash(db, doc, rows):
    pages = db.execute("SELECT page,content FROM pages WHERE doc=? ORDER BY page", (doc,))
    return signature(pages) + signature([row[1:] for row in rows])


def representation(code, row):
    body = " ".join(row["body"].split())
    return code + " " + body[:600]


def build(log):
    release = {}
    passages = []
    with kb.connect() as db:
        db.execute("BEGIN")
        docs = public_docs(db, kb.OFFICIAL)
        if set(docs) != set(kb.OFFICIAL):
            raise kb.Problem("All official editions must be active for a release build.")
        for code in sorted(docs):
            doc = docs[code]
            kb.original(db, doc)
            rows = sections(db, doc)
            if code == "BNS" and [int(r["locator"]) for r in rows if r["locator"]] != list(
                range(1, 359)
            ):
                raise kb.Problem("Incomplete BNS section index.")
            release[code] = {
                "start": len(passages),
                "count": len(rows),
                "hash": source_hash(db, doc, rows),
            }
            passages.extend(representation(code, r) for r in rows)
    log(f"Encoding {len(passages)} public passages on CPU.")
    batches = []
    for j in range(0, len(passages), 256):
        batches.append(
            checked(semantic.embed(passages[j : j + 256]), len(passages[j : j + 256]))
        )
        if j % 1024 == 0:
            log(f"Encoded {j + len(batches[-1])} passages.")
    x = np.concatenate(batches).astype(np.float32)
    INDEX.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=INDEX.parent, suffix=".npz", delete=False) as f:
        np.savez(f, vectors=x)
        tmp = Path(f.name)
    manifest = dict(
        model=MODEL_ID,
        revision=REVISION,
        rows=len(x),
        checksum=hashlib.sha256(x.tobytes()).hexdigest(),
        sources=release,
    )
    tmp.replace(INDEX)
    PINS.write_text(json.dumps(manifest, indent=2), encoding="utf8")
    log("Verified official matrix and release manifest written.")


@lru_cache(maxsize=1)
def _matrix(index, stamp, pins):
    with np.load(index, allow_pickle=False) as data:
        x = data["vectors"]
    if x.dtype != np.float32 or hashlib.sha256(x.tobytes()).hexdigest() != pins[0]:
        raise kb.Problem("Unexpected official matrix.")
    x.setflags(write=False)
    return checked(x, pins[1])


def material(db, codes, *, section_only=False):
    """Drop inactive sources and recheck the current pages, text and labels before using any vector."""
    manifest = json.loads(PINS.read_text(encoding="utf8"))
    if (manifest["model"], manifest["revision"]) != (MODEL_ID, REVISION):
        raise kb.Problem("Encoder changed.")
    rows = []
    positions = []
    docs = public_docs(db, codes)
    active = {
        r[0]
        for r in db.execute("SELECT code FROM documents WHERE status='active'")
        if r[0] in kb.OFFICIAL and r[0] in codes
    }
    if set(docs) != active:
        raise kb.Problem("An active edition differs from the official release.")
    for code in sorted(docs):
        doc = docs[code]
        pin = manifest["sources"][code]
        source = sections(db, doc)
        if len(source) != pin["count"] or source_hash(db, doc, source) != pin["hash"]:
            raise kb.Problem("The library text has changed. Verify the original release.")
        for i, r in enumerate(source):
            if r["page"] < kb.OFFICIAL[code]["first"]:
                continue
            if section_only and not r["locator"]:
                continue
            rows.append(dict(r, doc=doc, code=code))
            positions.append(pin["start"] + i)
    return rows, positions, manifest


def dense_search(texts, positions, manifest):
    import faiss

    matrix = _matrix(INDEX, INDEX.stat().st_mtime_ns, (manifest["checksum"], manifest["rows"]))
    index = faiss.IndexFlatIP(384)
    index.add(matrix[positions])
    q = checked(semantic.embed(texts), len(texts))
    scores, ids = index.search(q, min(48, len(positions)))
    return [(int(i), float(s)) for ix, sx in zip(ids, scores) for i, s in zip(ix, sx) if i >= 0]
