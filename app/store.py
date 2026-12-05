"""Read-only access to the startup/founder database built by pipeline/build_db.py (SQLite, shipped in the repo)."""
from __future__ import annotations

import json
import os
import sqlite3
from functools import lru_cache

DB_PATH = os.environ.get("CG_DB", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "commonground.db"))


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


@lru_cache(maxsize=1)
def load() -> dict:
    con = _con()
    companies = {}
    for r in con.execute("SELECT * FROM companies"):
        c = dict(r)
        c["sectors"] = json.loads(c["sectors"] or "[]")
        c["published_emails"] = json.loads(c["published_emails"] or "{}")
        c["site_pages"] = json.loads(c["site_pages"] or "[]")
        companies[c["id"]] = c
    people = {}
    for r in con.execute("SELECT * FROM people"):
        p = dict(r)
        for k in ("education", "past_companies", "evidence", "email_detail"):
            p[k] = json.loads(p[k] or ("[]" if k in ("education", "past_companies") else "{}"))
        p["company"] = companies[p["company_id"]]
        people[p["id"]] = p
    meta = {r["k"]: r["v"] for r in con.execute("SELECT k, v FROM meta")}
    con.close()
    return {"companies": companies, "people": people, "meta": meta}


def person_public(p: dict) -> dict:
    """Person record for the API (company inlined, no internal ids leaking beyond what the UI needs)."""
    c = p["company"]
    e = p["email_detail"] or {}
    return {
        "id": p["id"], "name": p["name"], "role": p["role"], "education": p["education"], "past_companies": p["past_companies"],
        "bio": p["bio"], "evidence": p["evidence"], "source": p["source"], "source_kind": p["source_kind"], "verified": bool(p["verified"]),
        "email": {"best": p["email_best"], "confidence": p["email_confidence"], "status": p["email_status"],
                  "candidates": e.get("candidates", [])[:5], "provider": e.get("provider"), "mx": e.get("mx", [])[:3],
                  "trail": e.get("trail", [])},
        "company": {k: c[k] for k in ("id", "name", "domain", "city", "hq", "founded", "employees", "industry", "description",
                                      "why", "sectors", "wiki_url", "focus") if k in c},
    }


def stats() -> dict:
    d = load()
    people = list(d["people"].values())
    by_status: dict[str, int] = {}
    for p in people:
        by_status[p["email_status"]] = by_status.get(p["email_status"], 0) + 1
    return {"startups": len(d["companies"]), "founders": len(people), "email_status": by_status,
            "with_education": sum(1 for p in people if p["education"]), "with_past_companies": sum(1 for p in people if p["past_companies"]),
            "built_at": d["meta"].get("built_at")}
