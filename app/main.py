"""CommonGround API + static UI. Stateless: the user's profile, drafts and outreach tracker live in their browser
(localStorage), so the server never stores a CV. The startup/founder database is a read-only SQLite file."""
from __future__ import annotations

import os

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import composer, cv_parser, mailer, matcher, store, vocab

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = FastAPI(title="CommonGround", version="1.0")
MAX_CV = 5 * 1024 * 1024


class Profile(BaseModel):
    name: str = ""
    email: str = ""
    headline: str = ""
    pitch: str = ""
    location: str = ""
    institutions: list[str] = []
    education: list[dict] = []
    degree: str = ""
    graduation_year: str | None = None
    companies: list[str] = []
    experience: list[dict] = []
    projects: list[dict] = []
    achievements: list[str] = []
    skills: list[str] = []
    interests: list[str] = []
    highlights: list[dict] = []
    links: list[str] = []
    target_roles: list[str] = []
    looking_for: str = "Internship"
    preferred_cities: list[str] = []
    availability: str = ""
    cv_link: str = ""


class MatchReq(BaseModel):
    profile: Profile
    sector: str | None = None
    city: str | None = None
    q: str | None = None
    limit: int = Field(60, le=200)


class DraftReq(BaseModel):
    profile: Profile
    person_id: int
    tone: str = "concise"


class CheckReq(BaseModel):
    profile: Profile
    person_id: int
    body: str


class SendReq(BaseModel):
    subject: str = Field(..., max_length=300)
    body: str = Field(..., max_length=6000)
    person_id: int | None = None


def _person(pid: int) -> dict:
    p = store.load()["people"].get(pid)
    if not p:
        raise HTTPException(404, "Unknown person")
    return p


@app.get("/api/health")
def health():
    return {"ok": True, "db": store.stats(), "embeddings": matcher.engine_name(), "test_send": mailer.configured()}


@app.get("/api/options")
def options():
    d = store.load()
    cities = sorted({c["city"] for c in d["companies"].values() if c["city"]})
    return {"sectors": list(vocab.SECTORS), "cities": cities + ["Remote", "Anywhere in India"],
            "skills": sorted(vocab.SKILLS), "institutions": sorted(vocab.INSTITUTIONS), "stats": store.stats(),
            "test_inbox": mailer.masked_self(), "test_send": mailer.configured()}


@app.post("/api/profile/parse")
async def parse_profile(file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > MAX_CV:
        raise HTTPException(413, "CV must be under 5 MB")
    try:
        return cv_parser.parse_upload(data, file.filename or "cv")
    except ValueError as e:
        raise HTTPException(422, str(e))


class TextReq(BaseModel):
    text: str = Field(..., max_length=40000)


@app.post("/api/profile/parse-text")
def parse_profile_text(req: TextReq):
    return cv_parser.parse_cv(req.text)


@app.post("/api/match")
def match(req: MatchReq):
    return {"results": matcher.rank(req.profile.model_dump(), req.limit, req.sector, req.city, req.q), "engine": matcher.engine_name()}


@app.get("/api/people/{pid}")
def person(pid: int):
    return store.person_public(_person(pid))


@app.post("/api/draft")
def draft(req: DraftReq):
    prof = req.profile.model_dump()
    p = _person(req.person_id)
    s = matcher.score_person(prof, p, float(matcher.embed([matcher.profile_doc(prof) or "x"])[0] @
                                           matcher.embed([matcher.company_doc(p["company"])])[0]))
    out = composer.compose(prof, store.person_public(p), s["reasons"], req.tone)
    out["to"] = p["email_best"]
    out["email_confidence"] = p["email_confidence"]
    out["email_status"] = p["email_status"]
    return out


@app.post("/api/draft/check")
def check(req: CheckReq):
    return {"flags": composer.claims_check(req.body, req.profile.model_dump(), store.person_public(_person(req.person_id)))}


@app.post("/api/send-test")
def send_test(req: SendReq):
    intended = _person(req.person_id)["email_best"] if req.person_id else None
    try:
        r = mailer.send_test(req.subject, req.body, intended)
    except Exception as e:  # SMTP auth/network errors -> readable message
        raise HTTPException(502, f"Send failed: {type(e).__name__}: {e}")
    if not r["ok"]:
        raise HTTPException(400, r["error"])
    return r


@app.get("/api/companies")
def companies():
    d = store.load()
    by_co: dict[int, list] = {}
    for p in d["people"].values():
        by_co.setdefault(p["company_id"], []).append({"id": p["id"], "name": p["name"], "role": p["role"],
                                                       "email_status": p["email_status"], "email_confidence": p["email_confidence"],
                                                       "source_kind": p["source_kind"], "verified": bool(p["verified"])})
    out = []
    for c in d["companies"].values():
        out.append({k: c[k] for k in ("id", "name", "domain", "city", "founded", "sectors", "description", "why", "wiki_url",
                                      "published_emails", "focus") if k in c} | {"founders": by_co.get(c["id"], [])})
    return sorted(out, key=lambda x: x["name"].lower())


app.mount("/static", StaticFiles(directory=os.path.join(ROOT, "static")), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(ROOT, "static", "index.html"))
