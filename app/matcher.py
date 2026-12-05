"""Rank founders for a user. Score = transparent sum of explainable signals (each one becomes a "why" line) plus a
semantic-similarity term from a small open-source static embedding model (model2vec potion-base-8M, CPU, ~30 MB,
no API key). If the model can't load (offline), a bag-of-words cosine stands in so ranking still works.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache

import numpy as np

from . import store, vocab

W = {"school": 30, "family": 8, "company": 25, "sector1": 14, "sector2": 6, "skills_max": 15, "skill_each": 3, "city": 6,
     "role": 5, "semantic": 20, "reachable": 3}


# ------------------------------------------------------------------ embeddings
@lru_cache(maxsize=1)
def _model():
    try:
        from model2vec import StaticModel

        return StaticModel.from_pretrained("minishlab/potion-base-8M")
    except Exception:
        return None


def _bow(texts: list[str]) -> np.ndarray:
    vocab_ = {}
    rows = []
    for t in texts:
        c = Counter(re.findall(r"[a-z][a-z+#.]{1,}", t.lower()))
        rows.append(c)
        for w in c:
            vocab_.setdefault(w, len(vocab_))
    m = np.zeros((len(texts), max(1, len(vocab_))), dtype=np.float32)
    for i, c in enumerate(rows):
        for w, n in c.items():
            m[i, vocab_[w]] = 1 + math.log(n)
    return m


def embed(texts: list[str]) -> np.ndarray:
    m = _model()
    v = m.encode(texts) if m is not None else _bow(texts)
    v = np.asarray(v, dtype=np.float32)
    return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)


def engine_name() -> str:
    return "model2vec/potion-base-8M" if _model() is not None else "bag-of-words fallback"


def company_doc(c: dict) -> str:
    return f"{c['name']}. {c.get('focus') or ''}. {c['description']} {c.get('why') or ''} Sectors: {', '.join(c['sectors'])}."


@lru_cache(maxsize=1)
def _person_matrix() -> tuple[list[int], np.ndarray]:
    d = store.load()
    ids = list(d["people"])
    docs = [company_doc(d["people"][i]["company"]) + " " + (d["people"][i]["bio"] or "") for i in ids]
    return ids, embed(docs)


def profile_doc(profile: dict) -> str:
    parts = [profile.get("headline", ""), profile.get("pitch", ""), "Looking for: " + ", ".join(profile.get("target_roles", [])),
             "Interests: " + ", ".join(profile.get("interests", [])), "Skills: " + ", ".join(profile.get("skills", []))]
    parts += [h["text"] for h in profile.get("highlights", [])[:12]]
    return " ".join(p for p in parts if p)


# ------------------------------------------------------------------ scoring
def _fam(insts: list[str]) -> set[str]:
    return {f for f in (vocab.institution_family(i) for i in insts) if f}


def _is_eng(profile: dict) -> bool:
    roles = " ".join(profile.get("target_roles", [])).lower()
    return not roles or bool(re.search(r"engineer|developer|sde|data|ml|ai|backend|frontend|full|hardware|embedded|research", roles))


def score_person(profile: dict, p: dict, sim: float) -> dict:
    c = p["company"]
    reasons = []
    u_inst, p_inst = profile.get("institutions", []), p["education"]
    shared = [i for i in u_inst if i in p_inst]
    if shared:
        reasons.append({"kind": "school", "w": W["school"], "text": f"You both studied at {shared[0]}."})
    else:
        fam = _fam(u_inst) & _fam(p_inst)
        if fam:
            f = sorted(fam)[0]
            theirs = next(i for i in p_inst if vocab.institution_family(i) == f)
            yours = next(i for i in u_inst if vocab.institution_family(i) == f)
            reasons.append({"kind": "family", "w": W["family"], "text": f"Both {f} network: you at {yours}, {p['name'].split()[0]} at {theirs}."})
    for co in [x for x in profile.get("companies", []) if x in p["past_companies"]][:2]:
        reasons.append({"kind": "company", "w": W["company"], "text": f"You both worked at {co}."})
    interests = profile.get("interests", [])
    hits = [s for s in c["sectors"] if s in interests]
    if hits:
        reasons.append({"kind": "sector", "w": W["sector1"] + (W["sector2"] if len(hits) > 1 else 0),
                        "text": f"{c['name']} works in {' and '.join(hits[:2])}, which you said you care about."})
    fit = []
    for s in c["sectors"]:
        fit += [k for k in profile.get("skills", []) if k in vocab.SECTOR_SKILLS.get(s, set()) and k not in fit]
    if fit:
        reasons.append({"kind": "skills", "w": min(W["skills_max"], W["skill_each"] * len(fit)),
                        "text": f"Your {', '.join(fit[:4])} skills fit {'an' if c['sectors'][0][0] in 'AEIOU' else 'a'} {c['sectors'][0]} company."})
    cities = set(profile.get("preferred_cities", [])) | ({profile["location"]} if profile.get("location") else set())
    if c.get("city") and (c["city"] in cities or "Anywhere in India" in cities):
        reasons.append({"kind": "city", "w": W["city"], "text": f"Based in {c['city']}, where you want to work."})
    role = (p["role"] or "").lower()
    if _is_eng(profile) and re.search(r"\bcto\b|chief technology|engineering", role):
        reasons.append({"kind": "role", "w": W["role"], "text": "As CTO they run the engineering team you would join."})
    elif not _is_eng(profile) and re.search(r"\bceo\b|chief executive", role):
        reasons.append({"kind": "role", "w": W["role"], "text": "As CEO they own the product and founder's-office hires."})
    sem = W["semantic"] * max(0.0, min(1.0, (sim - 0.15) / 0.5))
    if sem >= 6:
        reasons.append({"kind": "semantic", "w": round(sem, 1), "text": f"Your work is close to what {c['name']} builds."})
    if (p["email_confidence"] or 0) >= 0.8:
        reasons.append({"kind": "reachable", "w": W["reachable"], "text": "Email confirmed from the company's own site."})
    total = min(100.0, sum(r["w"] for r in reasons))
    reasons.sort(key=lambda r: -r["w"])
    label = "Strong" if total >= 55 else "Good" if total >= 35 else "Fair"
    return {"score": round(total), "label": label, "reasons": reasons, "similarity": round(float(sim), 3)}


def rank(profile: dict, limit: int = 50, sector: str | None = None, city: str | None = None, q: str | None = None) -> list[dict]:
    d = store.load()
    ids, mat = _person_matrix()
    uvec = embed([profile_doc(profile) or "software engineering intern"])[0]
    sims = mat @ uvec
    out = []
    for pid, sim in zip(ids, sims):
        p = d["people"][pid]
        c = p["company"]
        if sector and sector not in c["sectors"]:
            continue
        if city and c.get("city") != city:
            continue
        if q and q.lower() not in f"{p['name']} {c['name']} {c['description']} {' '.join(c['sectors'])}".lower():
            continue
        s = score_person(profile, p, float(sim))
        out.append({"person": store.person_public(p), **s})
    out.sort(key=lambda r: (-r["score"], -r["similarity"]))
    # one founder per company in the top of the list keeps it varied; the rest follow
    seen, top, rest = set(), [], []
    for r in out:
        (rest if r["person"]["company"]["id"] in seen else top).append(r)
        seen.add(r["person"]["company"]["id"])
    return (top + rest)[:limit]


def best_highlights(profile: dict, company: dict, k: int = 2) -> list[dict]:
    hs = [h for h in profile.get("highlights", []) if len(h.get("text", "")) > 30 and h.get("kind") in ("experience", "project")]
    if not hs:
        return []
    v = embed([h["text"] for h in hs])
    cv = embed([company_doc(company)])[0]
    sims = v @ cv
    bonus = np.array([0.04 if h["kind"] == "experience" else 0 for h in hs]) + \
        np.array([0.03 if re.search(r"\d", h["text"]) else 0 for h in hs])
    order = np.argsort(-(sims + bonus))
    return [hs[i] | {"similarity": round(float(sims[i]), 3)} for i in order[:k]]
