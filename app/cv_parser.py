"""CV -> facts. Rule-based on purpose: every fact we extract is a span of the CV, so an email built from these facts
cannot say anything the CV does not. Works on PDF (PyMuPDF), DOCX (python-docx) and plain text / pasted LinkedIn text.
"""
from __future__ import annotations

import io
import re

from . import vocab

HEADINGS = {
    "summary": r"(professional\s+)?summary|profile|about( me)?|objective",
    "education": r"education|academics?|academic (background|qualifications?)",
    "experience": r"(professional |work |industry )?experience|internships?|employment( history)?|work history",
    "projects": r"(personal |academic |key |product initiatives (&|and) )?projects|product initiatives.*",
    "skills": r"(technical |core )?skills|core competencies|technologies|tech stack|tools",
    "achievements": r"achievements|awards|honou?rs|leadership (&|and) honou?rs|certifications?( (&|and) achievements)?|accomplishments",
    "research": r"research( (&|and) publications)?|publications",
    "other": r"positions? of responsibility|extra[- ]?curricular|activities|volunteering|interests|hobbies|languages",
}
HEAD_RX = [(k, re.compile(rf"^\s*(?:{v})\s*:?\s*$", re.I)) for k, v in HEADINGS.items()]
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
DATE_RANGE = re.compile(rf"((?:{MONTH}\s*)?(?:19|20)\d{{2}})\s*(?:–|-|—|to)\s*((?:{MONTH}\s*)?(?:(?:19|20)\d{{2}})|Present|Current|Now|Ongoing)", re.I)
BULLET = re.compile(r"^\s*[•●▪◦‣∙·\-–*§]\s*")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE = re.compile(r"(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}")
DEGREE = re.compile(r"\b(B\.?\s?Tech|B\.?E\.?|B\.?Sc|BCA|BBA|B\.?Com|M\.?\s?Tech|M\.?E\.?|M\.?Sc|MCA|MBA|M\.?S\.?|Ph\.?D|"
                    r"Bachelor(?:'s)? of [A-Za-z ]+|Master(?:'s)? of [A-Za-z ]+|Minor in [A-Za-z ]+|Associate Degree|Diploma)\b", re.I)


def extract_text(data: bytes, filename: str) -> tuple[str, list[str]]:
    name = (filename or "").lower()
    links: list[str] = []
    if name.endswith(".pdf") or data[:4] == b"%PDF":
        import fitz  # PyMuPDF

        doc = fitz.open(stream=data, filetype="pdf")
        text = "\n".join(p.get_text() for p in doc)
        for p in doc:
            links += [l["uri"] for l in p.get_links() if l.get("uri")]
        return text, links
    if name.endswith(".docx"):
        import docx

        d = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in d.paragraphs), links
    return data.decode("utf-8", errors="replace"), links


def _sections(lines: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"header": []}
    cur = "header"
    for ln in lines:
        s = ln.strip()
        hit = next((k for k, rx in HEAD_RX if len(s) < 48 and rx.match(s)), None)
        if hit:
            cur = hit
            out.setdefault(cur, [])
            continue
        out.setdefault(cur, []).append(s)
    return out


def _bullets(lines: list[str], strict: bool = False) -> list[str]:
    """Joins wrapped lines back into whole bullets. strict=True: only lines that start with a bullet glyph open an item,
    so the next entry's title/date lines are not swallowed into the previous bullet."""
    items: list[str] = []
    open_item = False
    for ln in lines:
        if not ln:
            continue
        if BULLET.match(ln) and not ln.startswith("§"):
            items.append(BULLET.sub("", ln))
            open_item = True
        elif items and open_item and (ln[:1].islower() or not re.search(r"[.!?]$", items[-1])) and not DATE_RANGE.search(ln):
            items[-1] = items[-1][:-1] + ln if items[-1].endswith("-") else items[-1] + " " + ln
        elif not strict:
            items.append(ln)
            open_item = False
        else:
            open_item = False
    return [re.sub(r"\s+", " ", i).strip() for i in items]


def _education(lines: list[str]) -> list[dict]:
    text = "\n".join(lines)
    entries, cur = [], {}
    for ln in lines:
        deg = DEGREE.search(ln)
        inst = vocab.find_institutions(ln)
        years = DATE_RANGE.search(ln)
        generic_inst = re.search(r"(University|Institute|College|School|Academy)\b", ln) and not deg
        if deg and cur.get("degree"):
            entries.append(cur)
            cur = {}
        elif deg and cur.get("institution") and not cur.get("degree") and cur.get("years") and not years:
            pass
        if deg:
            cur["degree"] = ln.strip(" ,")
        if inst or generic_inst:
            if cur.get("institution"):
                entries.append(cur)
                cur = {}
            cur["institution"] = inst[0] if inst else ln.strip(" ,")
            cur["institution_raw"] = ln.strip()
        if years:
            if cur.get("years") and (cur.get("degree") or cur.get("institution")):
                entries.append(cur)
                cur = {}
            cur["years"] = years.group(0)
        g = re.search(r"(CGPA|GPA|CPI)\s*:?\s*([\d.]+\s*/\s*\d+|[\d.]+)", ln, re.I)
        if g:
            cur["grade"] = g.group(0)
    if cur:
        entries.append(cur)
    # a year line usually sits *before* its degree in two-column CVs: attach dangling years forward
    fixed, pending = [], None
    for e in entries:
        if set(e) == {"years"}:
            pending = e["years"]
            continue
        if pending and "years" not in e:
            e["years"] = pending
        pending = None
        fixed.append(e)
    if not fixed and vocab.find_institutions(text):
        fixed = [{"institution": i} for i in vocab.find_institutions(text)]
    return fixed


def _is_location(s: str) -> bool:
    return bool(re.search(r",\s*(India|USA|Remote|UK|Russia)\s*$", s, re.I) or (vocab.find_cities(s) and len(s.split()) <= 3))


def _fragment(s: str) -> bool:
    """True for wrapped sentence pieces that are not titles: lowercase start, trailing period, metrics."""
    return bool(s[:1].islower() or re.search(r"[.;]$", s) or "%" in s or len(s.split()) > 9)


def _experience(lines: list[str]) -> list[dict]:
    clean = [l for l in lines if l]
    idx = [i for i, l in enumerate(clean) if DATE_RANGE.search(l)]
    jobs = []
    for n, i in enumerate(idx):
        lo = idx[n - 1] + 1 if n else 0
        hi = idx[n + 1] if n + 1 < len(idx) else len(clean)
        head = [l for l in clean[max(lo, i - 2):i] if not BULLET.match(l) and not _fragment(l)]
        after = []
        for l in clean[i + 1:hi]:
            if BULLET.match(l) or _fragment(l):
                break
            after.append(l)
        date_line = clean[i]
        inline = DATE_RANGE.sub("", date_line).strip(" |–—-,()")
        parts = [p.strip() for p in re.split(r"\s+[|–—]\s+|\s+@\s+|\s+at\s+", inline) if p.strip()] if inline else []
        ok = lambda c: c and not _is_location(c) and not re.match(r"^\(?\d+ months", c, re.I) and len(c) > 2
        pool = [c for c in after[:2] + parts + head[::-1] if ok(c)]
        known = [c for c in pool if vocab.find_companies(c)]
        role = next((c for c in head[::-1] + parts + after[:2] if ok(c) and vocab.ROLE_WORDS.search(c) and c not in known), "")
        company = (known[0] if known else
                   next((c for c in pool if c != role and not vocab.ROLE_WORDS.search(c)), "") or
                   next((c for c in after[:1] if c != role), ""))
        if not company and role:
            m = re.search(r"\b(?:at|@)\s+(.+)$", role)
            company = m.group(1) if m else ""
        body = _bullets(clean[i + 1:hi], strict=True)
        if role or company:
            jobs.append({"role": role, "company": company, "company_canonical": vocab.find_companies(company),
                         "dates": DATE_RANGE.search(date_line).group(0), "bullets": [b for b in body if len(b) > 25][:6]})
    return jobs


def _split_title(p: dict) -> None:
    """'Price Tracker Python, Playwright, Airflow' -> title 'Price Tracker', stack 'Python, Playwright, Airflow'.
    Tries every split point whose first stack item is <=2 words and keeps the one whose stack holds the most known skills."""
    title = p["title"]
    if title.endswith(",") or title.count(",") < 2:
        return
    toks = title.split(" ")
    best = None
    for k in range(2, len(toks)):
        head, tail = " ".join(toks[:k]), " ".join(toks[k:])
        items = [i.strip() for i in tail.split(",")]
        if len(items) < 3 or len(items[0].split()) > 2 or "," in head or not re.search(r"[A-Za-z)]$", head):
            continue
        score = sum(1 for i in items if vocab.find_skills(i))
        if best is None or score >= best[0]:
            best = (score, head, tail)
    if best and best[0] >= 1:
        p["title"], p["stack"] = best[1], best[2]


def _projects(lines: list[str]) -> list[dict]:
    projects, cur, open_item = [], None, False
    for ln in [l for l in lines if l]:
        if BULLET.match(ln) and not ln.startswith("§"):
            if cur is None:
                cur = {"title": "Project", "bullets": [], "stack": ""}
                projects.append(cur)
            cur["bullets"].append(BULLET.sub("", ln))
            open_item = True
        elif cur and open_item and cur["bullets"] and (ln[:1].islower() or not re.search(r"[.!?]$", cur["bullets"][-1])):
            cur["bullets"][-1] += " " + ln
        elif cur and not cur["bullets"] and not cur["stack"] and cur["title"].endswith(","):
            cur["title"] += " " + ln  # title + stack wrapped onto two lines
            _split_title(cur)
        elif cur and not cur["bullets"] and cur["stack"].endswith(","):
            cur["stack"] += " " + ln  # stack line wrapped
        elif ln.startswith("§") or (len(ln) < 150 and not ln[:1].islower() and not re.search(r"[.;]$", ln)
                                     and (cur is None or cur["bullets"] or cur["stack"])):
            cur = {"title": ln.lstrip("§ ").strip(), "bullets": [], "stack": ""}
            _split_title(cur)
            projects.append(cur)
            open_item = False
        elif cur is not None and not cur["stack"] and not cur["bullets"] and ln.count(",") >= 2:
            cur["stack"] = ln
            open_item = False
    for p in projects:
        p["bullets"] = [re.sub(r"\s+", " ", b).strip() for b in p["bullets"]]
    return [p for p in projects if p["bullets"]][:8]


def parse_cv(text: str, links: list[str] | None = None) -> dict:
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\uf000-\uf8ff]", " ", text)
    lines = [re.sub(r"^[^\w(•●▪◦‣∙·\-–*§]+\s*", "", l).rstrip() if l.strip() else ""
             for l in text.replace("\r", "").split("\n")]
    secs = _sections(lines)
    header = [l for l in secs.get("header", []) if l][:8]
    name = next((l for l in header if re.fullmatch(r"[A-Za-z][A-Za-z.' -]{2,40}", l) and 1 < len(l.split()) <= 4), "")
    email = EMAIL.search(text)
    phone = PHONE.search(text)
    all_links = sorted(set((links or []) + re.findall(r"https?://[^\s)>\]]+", text)))
    education = _education(secs.get("education", []))
    experience = _experience(secs.get("experience", []))
    projects = _projects(secs.get("projects", []) + secs.get("research", []))
    achievements = _bullets(secs.get("achievements", []) + secs.get("other", []), strict=True) or         _bullets(secs.get("achievements", []))
    summary = " ".join(secs.get("summary", []))
    skills = vocab.find_skills(text)
    companies = []
    for j in experience:
        for c in j["company_canonical"] or ([j["company"].split("–")[0].split(",")[0].strip()] if j["company"] else []):
            if c and c not in companies:
                companies.append(c)
    institutions = []
    for e in education:
        if e.get("institution") and e["institution"] not in institutions:
            institutions.append(e["institution"])
    for i in vocab.find_institutions(" ".join(secs.get("education", []))):
        if i not in institutions:
            institutions.append(i)
    location = (vocab.find_cities(" ".join(header)) or [""])[0]
    highlights = []
    for j in experience:
        for b in j["bullets"]:
            highlights.append({"text": b, "source": " at ".join(x for x in (j["role"], j["company"]) if x), "kind": "experience"})
    for p in projects:
        for b in p["bullets"][:3]:
            highlights.append({"text": b, "source": p["title"], "kind": "project"})
    for a in achievements[:6]:
        highlights.append({"text": a, "source": "Achievements", "kind": "achievement"})
    grad = None
    for e in education:
        m = re.search(r"(?:–|-|to)\s*((?:19|20)\d{2})", e.get("years", ""))
        if m and re.search(r"B\.?\s?Tech|B\.?E|Bachelor|B\.?Sc|BCA", e.get("degree", ""), re.I):
            grad = m.group(1)
    degree = next((e.get("degree") for e in education if e.get("degree")), "")
    interests = vocab.find_sectors(" ".join([summary] + [b for j in experience for b in j["bullets"]] +
                                            [p["title"] + " " + " ".join(p["bullets"]) for p in projects]))[:5]
    headline = summary.split(". ")[0][:200] if summary else ""
    if not headline and degree:
        headline = f"{degree} student at {institutions[0]}" if institutions else degree
    return {
        "name": name, "email": email.group(0) if email else "", "phone": phone.group(0) if phone else "",
        "location": location, "links": [l for l in all_links if "mailto:" not in l][:8], "headline": headline,
        "education": education, "institutions": institutions, "degree": degree, "graduation_year": grad,
        "experience": experience, "companies": companies, "projects": projects, "achievements": achievements[:8],
        "skills": skills, "interests": interests, "highlights": highlights[:30],
    }


def parse_upload(data: bytes, filename: str) -> dict:
    text, links = extract_text(data, filename)
    if len(text.strip()) < 40:
        raise ValueError("Could not read text from this file (is it a scanned image?). Try a text-based PDF or paste your CV.")
    facts = parse_cv(text, links)
    facts["raw_chars"] = len(text)
    return facts
