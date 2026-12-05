"""Fact-grounded cold email composer.

Every sentence is assembled from a fact we can point to: a line of the user's CV, a field of the founder's record
(with its Wikipedia/company-site source) or the user's own answers. Nothing is invented, so the email stays true;
the UI shows the facts used next to the draft. claims_check() flags anything an edit adds that we cannot ground.
"""
from __future__ import annotations

import datetime as dt
import json
import re

from . import matcher

FIELD_ABBR = [(r"Electronics (?:&|and) Communication", "ECE"), (r"Computer Science", "CS"), (r"Information Technology", "IT"),
              (r"Electrical", "EE"), (r"Mechanical", "Mechanical"), (r"Civil", "Civil"), (r"Chemical", "Chemical"),
              (r"Data Science", "Data Science"), (r"Mathematics", "Maths")]
IRREGULAR_PAST = {"built", "led", "ran", "wrote", "won", "made", "drove", "grew", "took", "set", "taught", "brought", "sold", "spent", "cut"}


def _first(name: str) -> str:
    return (name or "").split()[0] if name else ""


def degree_short(degree: str) -> str:
    if not degree:
        return ""
    kind = re.match(r"\s*([A-Za-z.]+(?:\s?Tech)?)", degree)
    kind = kind.group(1).strip(" ,") if kind else ""
    field = next((abbr for rx, abbr in FIELD_ABBR if re.search(rx, degree, re.I)), "")
    return f"{kind} ({field})" if kind and field else kind or degree


def year_phrase(grad: str | None) -> str:
    if not grad:
        return ""
    now = dt.date.today()
    left = int(grad) - now.year + (0 if now.month < 7 else 0)
    if left <= 0:
        return "recent graduate"
    return {1: "final-year", 2: "third-year", 3: "second-year"}.get(left, "")


def _short_company(name: str) -> str:
    return re.split(r"\s+[–—-]\s+|,|\(", name or "")[0].strip()


def _trim(text: str, words: int = 28) -> str:
    t = re.sub(r"\s*\([^)]*\)", "", text).replace("; ", ", ").strip()
    toks = t.split()
    if len(toks) > words:
        cut = " ".join(toks[:words])
        m = re.search(r"^(.*[a-z0-9%])(?:,|;| —| -| and)\s", cut + " ")
        t = m.group(1) if m and len(m.group(1).split()) >= 12 else cut
    return t.rstrip(" ,;:.—-") + "."


def _as_i(text: str) -> str:
    """'Designed X' -> 'designed X' so it reads 'I designed X'."""
    w = text.split()[0] if text.split() else ""
    if re.match(r"^[A-Z][a-z]+ed$", w) or w.lower() in IRREGULAR_PAST:
        return w.lower() + text[len(w):]
    return "worked on " + text[0].lower() + text[1:]


def proof_sentence(h: dict) -> str:
    body = _as_i(_trim(h["text"]))
    if h["kind"] == "experience":
        at = _short_company(h["source"].split(" at ", 1)[-1]) if " at " in h["source"] else ""
        return f"At {at}, I {body}" if at else f"I {body}"
    if h["kind"] == "project":
        return f"In my project {h['source']}, I {body}"
    return f"I {body}"


def _edu_entry(profile: dict, inst: str) -> dict:
    return next((e for e in profile.get("education", []) if e.get("institution") == inst), {})


def _still_studying(e: dict) -> bool:
    yrs = e.get("years", "")
    if re.search(r"present|current", yrs, re.I):
        return True
    m = re.findall(r"(?:19|20)\d{2}", yrs)
    return bool(m) and int(m[-1]) >= dt.date.today().year


def common_ground(profile: dict, person: dict, reasons: list[dict]) -> tuple[str, list[dict], str]:
    """Returns (sentence, grounding, shared_institution_if_primary)."""
    kinds = {r["kind"] for r in reasons}
    first = _first(person["name"])
    if "school" in kinds:
        inst = next(i for i in profile.get("institutions", []) if i in person["education"])
        e = _edu_entry(profile, inst)
        g = [{"fact": f"{first} studied at {inst}", "source": person["source"]},
             {"fact": f"You: {e.get('degree', 'studied')} at {inst}", "source": "Your CV"}]
        if inst == (profile.get("institutions") or [""])[0]:
            return "", g, inst  # folded into the intro: "... student at X, where you studied too."
        what = f"my {e['degree'].split(',')[0]}" if e.get("degree") else "my studies"
        verb = "I'm doing" if _still_studying(e) else "I did"
        return f"You studied at {inst}, where {verb} {what}.", g, ""
    if "company" in kinds:
        co = next(x for x in profile.get("companies", []) if x in person["past_companies"])
        job = next((j for j in profile.get("experience", []) if co in (j.get("company_canonical") or []) or co in j.get("company", "")), {})
        role = (job.get("role") or "").split("/")[0].strip()
        mine = f"I was {'an' if role[:1] in 'AEIOU' else 'a'} {role} there" if role else "I worked there too"
        return (f"You were at {co} before {person['company']['name']}, and {mine}.",
                [{"fact": f"{first} worked at {co}", "source": person["source"]}, {"fact": f"You: {role or 'worked'} at {co}", "source": "Your CV"}], "")
    return "", [], ""


def compose(profile: dict, person: dict, reasons: list[dict], tone: str = "concise") -> dict:
    c = person["company"]
    first = _first(person["name"])
    me = (profile.get("name") or "").strip()
    inst = (profile.get("institutions") or [""])[0]
    deg = degree_short(profile.get("degree", ""))
    yr = year_phrase(profile.get("graduation_year"))
    role = (profile.get("target_roles") or ["Software Engineering"])[0]
    looking = profile.get("looking_for") or "Internship"
    kind = "internship" if looking.lower().startswith("intern") else "role"
    focus = c.get("focus") or (c["sectors"][0].lower() if c["sectors"] else "what you are building")
    grounding: list[dict] = []

    cg, g, shared_inst = common_ground(profile, person, reasons)
    who = f"I'm {_first(me)}, a" if me else "I'm a"
    intro = (f"{who} {yr + ' ' if yr else ''}{deg + ' ' if deg else ''}student at {inst}"
             f"{', where you studied too' if shared_inst else ''}." if inst else (f"I'm {_first(me)}." if me else ""))
    intro = re.sub(r"\s+", " ", intro)
    if inst:
        grounding.append({"fact": f"You: {deg or 'student'} at {inst}{', graduating ' + profile['graduation_year'] if profile.get('graduation_year') else ''}",
                          "source": "Your CV"})
    grounding += g
    why = {
        "concise": f"I've been following {c['name']}'s work on {focus}, and it's the kind of problem I want to work on next.",
        "warm": f"I've been following what you're building at {c['name']} ({focus}) and would love to be part of it.",
        "formal": f"{c['name']}'s work on {focus} closely matches the problems I want to work on.",
    }.get(tone, "")
    grounding.append({"fact": f"{c['name']}: {focus}", "source": c.get("wiki_url") or f"https://{c['domain']}"})
    hs = matcher.best_highlights(profile, c, k=1)
    proof = proof_sentence(hs[0]) if hs else ""
    if hs:
        grounding.append({"fact": hs[0]["text"], "source": f"Your CV ({hs[0]['source']})"})
    ach = next((a for a in profile.get("achievements", []) if len(a) > 10), "")
    also = ""
    if ach:
        short = re.split(r"\s+[—–]\s+|;", ach)[0].strip().rstrip(".")
        also = f"Also: {short}."
        grounding.append({"fact": ach, "source": "Your CV (achievements)"})
    when = f" I can start {profile['availability']}." if profile.get("availability") else ""
    what = f"a {role} {kind}" if kind == "internship" else f"joining {c['name']} as a {role}"
    ask = {
        "concise": f"Would you be open to a 15-minute call about {what}{' at ' + c['name'] if kind == 'internship' else ''}?{when}",
        "warm": f"Would you be up for a quick 15-minute chat about {what}{' at ' + c['name'] if kind == 'internship' else ''}?{when}",
        "formal": f"I would welcome a short conversation about {what}{' at ' + c['name'] if kind == 'internship' else ''}.{when}",
    }.get(tone, "")
    def _profile_link(l: str) -> int:  # profile pages first, never deep links to single repos or posts
        if re.search(r"linkedin\.com/in/[^/]+/?$", l): return 0
        if re.search(r"github\.com/[^/]+/?$", l): return 1
        if re.search(r"github\.io|portfolio|behance\.net/[^/]+/?$|kaggle\.com/[^/]+/?$", l): return 2
        return 9
    links = sorted([l for l in profile.get("links", []) if _profile_link(l) < 9], key=_profile_link)[:2]
    if profile.get("cv_link"):
        links.insert(0, profile["cv_link"])
    hello = {"formal": f"Dear {first},", "warm": f"Hi {first},"}.get(tone, f"Hi {first},")
    opener = "Hope your week is going well. " if tone == "warm" else ""
    sign = {"formal": "Kind regards,", "warm": "Thanks so much,"}.get(tone, "Thanks,")
    para1 = f"{opener}{intro} {cg}".strip()
    para2 = f"{why} {proof}".strip()
    body_parts = [hello, "", para1, "", para2]
    if also:
        body_parts[-1] += f" {also}"
    body_parts += ["", ask, "", sign] + ([me] if me else []) + ([" | ".join(links)] if links else [])
    body = "\n".join(body_parts)
    if len(body.split()) > 150 and also:
        body = body.replace(f" {also}", "")
    shared = next((r for r in reasons if r["kind"] in ("school", "company")), None)
    if shared and shared["kind"] == "school":
        subject = f"Fellow {next(i for i in profile.get('institutions', []) if i in person['education'])} student: {role} {kind} at {c['name']}?"
    elif shared:
        co = next(x for x in profile.get("companies", []) if x in person["past_companies"])
        subject = f"Ex-{co} intern: {role} {kind} at {c['name']}?"
    else:
        subject = f"{role} {kind} at {c['name']}: {_first(me)}{', ' + inst if inst else ''}"
    return {"subject": subject, "body": body, "grounding": grounding, "word_count": len(body.split()), "tone": tone}


# ------------------------------------------------------------------ edit guard
TEMPLATE_WORDS = {"hi", "dear", "thanks", "kind", "regards", "would", "i", "i'm", "also", "at", "we", "you", "hope", "like", "my",
                  "in", "before", "outside", "most", "recently", "our", "your", "thank", "best", "cheers", "looking"}
TEMPLATE_TEXT = "15-minute call chat 15 minutes"


def claims_check(body: str, profile: dict, person: dict) -> list[str]:
    """Numbers and proper nouns in an edited draft that appear nowhere in the user's facts or the founder's record."""
    own = " ".join([degree_short(profile.get("degree", "")), year_phrase(profile.get("graduation_year"))] + [a for _, a in FIELD_ABBR])
    corpus = (json.dumps(profile, ensure_ascii=False) + " " + json.dumps(person, ensure_ascii=False) + " " + TEMPLATE_TEXT + " " + own).lower()
    corpus = re.sub(r"\s+", " ", corpus)
    flags = []
    for num in set(re.findall(r"\b\d[\d,.]*\s?(?:%|\+|x|k|lpa|cr|crore|lakh|users|months|years)?", body, re.I)):
        n = num.strip()
        if n and n.lower() not in corpus and re.sub(r"[^\d]", "", n) not in re.sub(r"[^\d ]", " ", corpus).split():
            flags.append(f"“{n}” is not in your CV or the founder's record. Make sure it is true.")
    lines = body.split("\n")
    sentences = re.split(r"(?<=[.!?])\s+|\n", "\n".join(lines[1:]))
    for s in sentences:
        for m in re.finditer(r"(?<!^)(?<![.!?]\s)\b([A-Z][a-zA-Z0-9&.+-]+(?:\s+[A-Z][a-zA-Z0-9&.+-]+)*)", s.strip()):
            ph = m.group(1).strip(".")
            if len(ph) < 3 or ph.lower() in TEMPLATE_WORDS or ph.lower() in corpus:
                continue
            if all(w.lower() in corpus for w in ph.split()):
                continue
            flags.append(f"“{ph}” is not in your CV or the founder's record. Make sure it is true.")
    return sorted(set(flags))[:8]
