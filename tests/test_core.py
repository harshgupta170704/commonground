import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import composer, cv_parser, emailfinder, matcher, store  # noqa: E402

SAMPLE = open(os.path.join(ROOT, "static", "sample_cv.txt"), encoding="utf-8").read()


@pytest.fixture(scope="module")
def profile():
    p = cv_parser.parse_cv(SAMPLE)
    p.update({"target_roles": ["Backend Engineer"], "looking_for": "Internship", "preferred_cities": ["Bengaluru"],
              "interests": ["Fintech", "AI"]})
    return p


def test_name_parts_and_candidates():
    assert emailfinder.name_parts("Dr. Kunal Shah") == ("kunal", "shah")
    assert emailfinder.name_parts("S. Ramesh Kumar") == ("ramesh", "kumar")
    c = emailfinder.candidates("Harshil Mathur", "razorpay.com")
    assert c[0]["email"] == "harshil@razorpay.com"
    assert {"harshil.mathur@razorpay.com", "hmathur@razorpay.com"} <= {x["email"] for x in c}
    assert abs(sum(x["prior"] for x in c) - 1) < 0.01


def test_published_emails_split_role_and_personal():
    out = emailfinder.published_emails(["write to hello@acme.in or priya@acme.in, logo@2x.png", "x@other.com"], "acme.in")
    assert out == {"role": ["hello@acme.in"], "personal": ["priya@acme.in"]}
    assert emailfinder.infer_pattern(["pn.work@acme.in"], ["Priya Nair"], "acme.in") is None
    assert emailfinder.infer_pattern(["priya.n@acme.in"], ["Priya Nair"], "acme.in") == "{first}.{l}"
    assert emailfinder.infer_pattern(["priya@acme.in"], ["Priya Nair"], "acme.in") == "{first}"


def test_smtp_probe_is_off_by_default():
    os.environ.pop("SMTP_PROBE", None)
    assert emailfinder.smtp_probe("a@b.com", ("mx.b.com",))["status"] == "unknown"


def test_cv_parser_reads_sample(profile):
    assert profile["name"].startswith("Aarav Mehta")
    assert "IIT Bombay" in profile["institutions"]
    assert {"Flipkart", "Microsoft Research"} <= set(profile["companies"])
    assert {"Go", "Kafka", "Redis", "PyTorch"} <= set(profile["skills"])
    assert profile["graduation_year"] == "2027"
    assert any("Kafka consumer" in h["text"] for h in profile["highlights"])
    assert [p["title"] for p in profile["projects"]] == ["UPI Spend Analyser", "Voice Notes Summariser"]


def test_rank_returns_explained_results(profile):
    res = matcher.rank(profile, limit=20)
    assert len(res) == min(20, len(store.load()["people"]))
    assert res[0]["score"] >= res[-1]["score"]
    assert all(r["reasons"] for r in res[:5])
    assert all(0 <= r["score"] <= 100 for r in res)


def test_draft_is_grounded_and_short(profile):
    top = matcher.rank(profile, limit=5)[0]
    pid = top["person"]["id"]
    d = composer.compose(profile, top["person"], top["reasons"])
    assert d["subject"] and top["person"]["name"].split()[0] in d["body"]
    assert d["word_count"] <= 160
    assert composer.claims_check(d["body"], profile, store.person_public(store.load()["people"][pid])) == []
    flags = composer.claims_check(d["body"] + "\nI grew revenue 47% at Google.", profile, top["person"])
    assert any("47%" in f for f in flags)


def test_api_end_to_end(profile):
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    assert c.get("/api/health").json()["ok"]
    parsed = c.post("/api/profile/parse-text", json={"text": SAMPLE}).json()
    assert "IIT Bombay" in parsed["institutions"]
    res = c.post("/api/match", json={"profile": profile, "limit": 5}).json()["results"]
    pid = res[0]["person"]["id"]
    d = c.post("/api/draft", json={"profile": profile, "person_id": pid, "tone": "warm"}).json()
    assert d["body"].startswith("Hi ")
    for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "SELF_EMAIL"):
        os.environ.pop(k, None)
    r = c.post("/api/send-test", json={"subject": "x", "body": "y", "person_id": pid})
    assert r.status_code == 400 and "not configured" in r.json()["detail"]
