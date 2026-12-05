"""Build data/commonground.db: Indian startups + their founders + founder-email assessment.

Sources (all public, all sanctioned):
  * Wikipedia + Wikidata APIs: company infobox (founders, HQ, industry, founded, type), intro text, founder pages.
  * Company websites (robots.txt-respecting, <=3 pages each): published contact emails, and to confirm curated founders.
  * pipeline/curated_founders.csv: founders added by hand for startups Wikipedia does not cover, each with a source URL;
    a curated founder is kept only if their name actually appears on that source page.
Selection: seed_startups.csv (why I'd want to work there) -> drop publicly listed companies -> keep those with >=1 founder.

  python pipeline/build_db.py            # full build (uses the on-disk cache after the first run)
  python pipeline/build_db.py --no-web   # Wikipedia only, skip company websites
"""
from __future__ import annotations

import csv
import html
import json
import os
import re
import sqlite3
import sys
import time

import mwparserfromhell as mwp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import emailfinder, vocab  # noqa: E402
from pipeline.fetch import get_json, get_page  # noqa: E402

WIKI = "https://en.wikipedia.org/w/api.php"
DB_PATH = os.path.join(ROOT, "data", "commonground.db")
SNAPSHOT = os.path.join(ROOT, "data", "snapshot.json")
NO_WEB = "--no-web" in sys.argv


# ---------------------------------------------------------------- Wikipedia
def wiki_page(title: str) -> dict | None:
    d = get_json(WIKI, {"action": "query", "format": "json", "formatversion": 2, "redirects": 1, "titles": title,
                        "prop": "revisions|extracts|pageprops|info", "rvprop": "content", "rvslots": "main",
                        "explaintext": 1, "exsectionformat": "plain", "inprop": "url"})
    p = d["query"]["pages"][0]
    if p.get("missing") or "revisions" not in p:
        return None
    return {"title": p["title"], "url": p.get("fullurl", f"https://en.wikipedia.org/wiki/{p['title'].replace(' ', '_')}"),
            "wikitext": p["revisions"][0]["slots"]["main"]["content"], "text": p.get("extract", ""),
            "qid": p.get("pageprops", {}).get("wikibase_item")}


def wiki_search(name: str) -> str | None:
    d = get_json(WIKI, {"action": "query", "format": "json", "list": "search", "srsearch": f'"{name}" Indian company',
                        "srlimit": 3})
    for hit in d["query"]["search"]:
        if name.split()[0].lower() in hit["title"].lower():
            return hit["title"]
    return None


def infobox(wikitext: str) -> dict[str, mwp.wikicode.Wikicode]:
    code = mwp.parse(wikitext)
    for t in code.filter_templates(recursive=False):
        if str(t.name).strip().lower().startswith("infobox"):
            return {str(p.name).strip().lower(): p.value for p in t.params}
    return {}


def clean(v) -> str:
    if v is None:
        return ""
    raw = str(v).replace("\n*", " ; ").replace("\n", " ")
    raw = re.sub(r"<br\s*/?>", " ; ", raw, flags=re.I)
    s = mwp.parse(raw)
    for t in s.filter_templates():  # unwrap list templates so their items survive strip_code
        n = str(t.name).strip(" ;\n").lower().replace("_", " ")
        if n in {"ubl", "unbulleted list", "plainlist", "flatlist", "hlist", "plain list", "url", "nowrap", "nobr", "start date",
                 "start date and age", "small"}:
            try:
                s.replace(t, " ; ".join(str(p.value) for p in t.params if not str(p.name).strip().isalpha() or n in {"url"}))
            except ValueError:
                pass
    txt = s.strip_code()
    txt = re.sub(r"<ref[^>]*?/>|<ref[^>]*>.*?</ref>", "", txt, flags=re.S)
    txt = re.sub(r"<br\s*/?>", " ; ", txt)
    txt = re.sub(r"<[^>]+>", "", txt)
    return html.unescape(re.sub(r"\s+", " ", txt)).strip(" ;,")


def links(v) -> list[tuple[str, str]]:
    return [(str(l.title).strip(), str(l.text or l.title).strip()) for l in mwp.parse(str(v or "")).filter_wikilinks()]


def _root(d: str) -> str:
    d = re.sub(r"^https?://", "", (d or "").lower()).split("/")[0]
    return re.sub(r"^www\.", "", d)


def page_matches(page: dict, box: dict, seed: dict, domain: str, via_search: bool) -> tuple[bool, str]:
    """A Wikipedia page is used only if it is provably about this startup: its infobox website is the startup's domain,
    or (no website listed) it is the exact title I chose, not a search hit. Search hits matched a film studio, a TV
    series and a bridge in testing, so they must prove themselves by domain."""
    site = clean(box.get("website") or box.get("url") or box.get("homepage"))
    if site:
        sr = _root(site.split(";")[0].split()[0]) if site.split() else ""
        if domain and sr and (sr == domain or sr.endswith("." + domain) or domain.endswith("." + sr) or
                              sr.split(".")[0] == domain.split(".")[0]):
            return True, ""
        # Exact title I chose (not a search hit) about an Indian company: the brand often runs on a second domain
        # (Zepto: zepto.com on Wikipedia vs zeptonow.com) -- accept it, because the title was picked by hand.
        intro = " ".join(sentences(page["text"])[:8])
        if (not via_search and page["title"].lower() == seed["wiki_title"].strip().lower()
                and (re.search(r"\bIndia|\bIndian", intro) or vocab.find_cities(intro))):
            return True, ""
        return False, f"website {sr or site[:30]} != {domain}"
    if via_search:
        return False, "search hit without a website to confirm it"
    return (page["title"].lower() == seed["wiki_title"].strip().lower() or
            page["title"].lower().startswith(seed["name"].lower())), "title mismatch"


def defunct(text: str) -> bool:
    first = sentences(text)[0] if sentences(text) else ""
    return bool(re.search(r"\b(was|were) an? ", first)) and not re.search(r"\bis an? ", first)


JUNK_DESC = re.compile(r"sale is live|buy ?1|% off|free shipping|shop now|log ?in|sign ?in|cookies|^india$", re.I)


NAME_RX = re.compile(r"^[A-Z][A-Za-z.'-]+(?: [A-Z][A-Za-z.'-]+){1,3}$")


def split_names(text: str) -> list[str]:
    parts = re.split(r"\s*(?:;|,|\band\b|&|\n|\*)\s*", text)
    out = []
    for p in parts:
        p = re.sub(r"\(.*?\)", "", p).strip(" .")
        if NAME_RX.match(p) and not re.search(r"\b(Ltd|Limited|Inc|Group|Capital|Ventures|Technologies|Pvt)\b", p):
            out.append(p)
    return out


def sentences(text: str) -> list[str]:
    text = re.sub(r"(?m)^[A-Z][^.!?\n]{0,60}$", " ", text or "")  # drop plain-text section headings ("History", "Funding")
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if s.strip()]


def mentions(text: str, name: str) -> list[str]:
    first, last = name.split()[0], name.split()[-1]
    return [s for s in sentences(text) if (last in s and len(last) > 2) or name in s or (first in s and len(first) > 3)]


PAST_RX = re.compile(r"\b(worked|working|previously|formerly|former|ex-|joined|served|career|before founding|prior to|stint|"
                     r"spent|employee|engineer at|manager at|consultant at|was at|left)\b", re.I)


def person_facts(name: str, company: str, company_text: str, ptext: str, pbox: dict) -> dict:
    edu_src = " ; ".join(clean(pbox.get(k)) for k in ("alma_mater", "education", "alma mater") if pbox.get(k))
    ev = mentions(company_text, name) + sentences(ptext)[:12]
    edu = vocab.find_institutions(edu_src)
    edu_evidence = [edu_src] if edu_src else []
    for s in ev:
        if len(s) > 350:
            continue
        if re.search(r"\b(graduat|alumn|studied|degree|B\.?Tech|M\.?Tech|MBA|dropout|dropped out|educated|attended)", s, re.I):
            found = vocab.find_institutions(s)
            if found:
                edu += [x for x in found if x not in edu]
                edu_evidence.append(s)
    past, past_evidence = [], []
    for s in ev:
        if len(s) > 350 or re.search(r"\b(backed|invest|funding|funded|raised|round|valuation|acquired by)\b", s, re.I):
            continue
        if PAST_RX.search(s):
            for c in vocab.find_companies(s):
                if c in ("LinkedIn", "Twitter") and not re.search(r"(worked|engineer|manager|employee) at (LinkedIn|Twitter)", s):
                    continue
                if c.lower() not in company.lower() and company.lower() not in c.lower() and c not in past:
                    past.append(c)
                    past_evidence.append(s)
    bio = " ".join(sentences(ptext)[:3]) if ptext else " ".join(mentions(company_text, name)[:2])
    return {"education": edu, "education_evidence": edu_evidence[:3], "past_companies": past, "past_evidence": past_evidence[:3],
            "bio": bio[:700]}


def role_map(key_people: str, founders: list[str]) -> dict[str, str]:
    roles = {}
    for name in founders:
        m = re.search(re.escape(name) + r"\s*[\(,]\s*([^);]+)", key_people)
        if m and len(m.group(1)) < 45 and re.search(r"founder|CEO|CTO|COO|CFO|chair|director|president|officer|head|MD", m.group(1), re.I):
            roles[name] = m.group(1).strip()
    return roles


def is_public(box: dict) -> bool:
    typ = clean(box.get("type")).lower()
    return "public" in typ or bool(clean(box.get("traded_as")))


# ---------------------------------------------------------------- company websites
CONTACT_PATHS = ["/", "/contact", "/about"]


def site_pages(domain: str) -> list[dict]:
    if NO_WEB or not domain:
        return []
    return [get_page(f"https://{domain}{p}") for p in CONTACT_PATHS]


def page_text(pg: dict) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", pg.get("text", ""), flags=re.S | re.I)
    t = re.sub(r"mailto:", " ", t)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


# ---------------------------------------------------------------- build
def main() -> None:
    seeds = list(csv.DictReader(open(os.path.join(ROOT, "pipeline", "seed_startups.csv"), encoding="utf-8")))
    curated_path = os.path.join(ROOT, "pipeline", "curated_founders.csv")
    curated = list(csv.DictReader(open(curated_path, encoding="utf-8"))) if os.path.exists(curated_path) else []
    companies, people, log = [], [], []
    for s in seeds:
        name, domain = s["name"].strip(), (s.get("domain") or "").strip().lower()
        entry = {"name": name, "domain": domain, "why": s.get("why", "").strip(), "focus": s.get("focus", "").strip(),
                 "wiki_url": None, "status": None}
        page = wiki_page(s["wiki_title"]) if s.get("wiki_title") else None
        via_search = False
        if page is None and s.get("wiki_title"):
            alt = wiki_search(name)
            page = wiki_page(alt) if alt else None
            via_search = page is not None
        box = infobox(page["wikitext"]) if page else {}
        if page:
            ok, why_not = page_matches(page, box, s, domain, via_search)
            if not ok:
                log.append(f"REJECT wiki page for {name}: {page['title']} ({why_not})")
                page, box = None, {}
        if page and is_public(box):
            log.append(f"SKIP public company: {name}")
            continue
        hq_raw = clean(box.get("hq_location_country") or box.get("hq_location") or box.get("location") or box.get("headquarters"))
        intro_txt = " ".join(sentences(page["text"])[:8]) if page else ""
        if page and hq_raw and "india" not in hq_raw.lower() and not vocab.find_cities(hq_raw)                 and not re.search(r"\bIndia|\bIndian", intro_txt) and not vocab.find_cities(intro_txt):
            log.append(f"SKIP headquartered outside India with no India base in the summary: {name} ({hq_raw[:40]})")
            continue
        text = page["text"] if page else ""
        if text and defunct(text):
            log.append(f"SKIP defunct (Wikipedia describes it in the past tense): {name}")
            continue
        founders_raw = box.get("founders") or box.get("founder") or box.get("founded_by")
        linked = links(founders_raw)
        founder_names = [disp if NAME_RX.match(disp) else t for t, disp in linked]
        for n in split_names(clean(founders_raw)):
            if not any(n.split()[-1] in f for f in founder_names):
                founder_names.append(n)
        kp_text = clean(box.get("key_people"))
        if not founder_names:  # leadership named in the infobox (CEO/CTO/co-founder) is still the right person to write to
            for part in re.split(r"\s*;\s*", kp_text):
                m = re.match(r"^([A-Z][A-Za-z.'-]+(?: [A-Z][A-Za-z.'-]+){1,3})\s*[(,]\s*(.*?)\)?$", part.strip())
                if m and re.search(r"founder|CEO|CTO|chief executive|chief technology|managing director", m.group(2), re.I):
                    founder_names.append(m.group(1))
        if not founder_names and text:
            m = re.search(r"founded (?:in \d{4} )?(?:\w+ )?by ((?:[A-Z][a-z.'-]+ ?){2,4}(?:(?:, | and |, and )(?:[A-Z][a-z.'-]+ ?){2,4}){0,4})", text)
            if m:
                founder_names = split_names(m.group(1))
        founder_names = [n for n in founder_names if NAME_RX.match(n)][:5]
        roles = role_map(kp_text, founder_names)
        intro = " ".join(sentences(text)[:3])
        hq = clean(box.get("hq_location_city") or box.get("hq_location") or box.get("location_city") or box.get("location")
                   or box.get("headquarters"))
        founded = re.search(r"(19|20)\d{2}", clean(box.get("foundation") or box.get("founded") or ""))
        entry.update({
            "wiki_url": page["url"] if page else None,
            "description": intro, "industry": clean(box.get("industry"))[:200], "products": clean(box.get("products"))[:200],
            "hq": hq[:120], "city": (vocab.find_cities(hq) or vocab.find_cities(intro) or [""])[0],
            "founded": founded.group(0) if founded else "", "employees": clean(box.get("num_employees"))[:60],
            "website_wiki": clean(box.get("website") or box.get("url"))[:120],
        })
        entry["sectors"] = vocab.find_sectors(" ".join([intro, entry["industry"], entry["products"], entry["why"], entry["focus"]]))[:4]
        pages = site_pages(domain)
        texts = [page_text(p) for p in pages if p.get("text")]
        entry["site_pages"] = [{"url": p["url"], "status": p["status"], "skipped": p["skipped"]} for p in pages]
        if not entry["description"] and texts:
            m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)', pages[0].get("text", ""), re.I)
            entry["description"] = html.unescape(m.group(1)).strip() if m else ""
        if not entry["description"] or len(entry["description"]) < 40 or JUNK_DESC.search(entry["description"]):
            entry["description"] = entry["why"]
        published = emailfinder.published_emails(texts, domain) if domain else {"role": [], "personal": []}
        entry["published_emails"] = published

        fset = []
        for fname in founder_names:
            title = next((t for t, disp in linked if disp == fname or t == fname), None)
            ppage = wiki_page(title) if title else None
            if ppage and not re.search(r"\b(born|entrepreneur|businessman|businesswoman|founder|engineer|executive)\b",
                                       ppage["text"][:600], re.I):
                ppage = None  # link points at something that is not a person page
            pbox = infobox(ppage["wikitext"]) if ppage else {}
            facts = person_facts(fname, name, text, ppage["text"] if ppage else "", pbox)
            fset.append({"name": fname, "company": name, "role": roles.get(fname, "Co-founder"),
                         "source": ppage["url"] if ppage else (page["url"] if page else ""),
                         "source_kind": "wikipedia", "verified": True, **facts})
        for c in curated:
            if c["company"].strip() != name or any(c["name"].strip() == f["name"] for f in fset):
                continue
            ok, src_url, src_txt = False, "", ""
            for url in [u.strip() for u in c["source_url"].split("|") if u.strip()] if not NO_WEB else []:
                src = get_page(url)
                src_txt = re.sub(r"\s+", " ", page_text(src)) if src.get("text") else ""
                if src_txt and (c["name"].split()[-1].lower() in src_txt.lower() or c["name"].lower() in src.get("text", "").lower()):
                    ok, src_url = True, src["url"]
                    break
            if not ok:
                log.append(f"DROP curated founder not found on any cited page: {c['name']} ({name})")
                continue
            facts = person_facts(c["name"].strip(), name, src_txt, "", {})  # only facts stated on the cited page
            facts["bio"] = " ".join(mentions(src_txt, c["name"].strip())[:2])[:500]
            fset.append({"name": c["name"].strip(), "company": name, "role": c.get("role", "Co-founder").strip() or "Co-founder",
                         "source": src_url, "source_kind": "curated", "verified": ok, **facts})
        if not fset:
            log.append(f"SKIP no founders found: {name} (wiki={'yes' if page else 'no'})")
            continue
        if domain and not emailfinder.mx_lookup(domain):
            log.append(f"SKIP {name}: {domain} has no MX record (cannot receive email)")
            continue
        for f in fset:
            f["email"] = emailfinder.assess(f["name"], domain, published, [x["name"] for x in fset])
        companies.append(entry)
        people.extend(fset)
        log.append(f"OK {name}: {len(fset)} founder(s) | {entry['city'] or '?'} | {', '.join(entry['sectors'])}")
    write_db(companies, people)
    print("\n".join(log))
    print(f"\n{len(companies)} startups, {len(people)} founders -> {DB_PATH}")


def write_db(companies: list[dict], people: list[dict]) -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    con.executescript("""
    CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT UNIQUE, domain TEXT, city TEXT, hq TEXT, founded TEXT,
        employees TEXT, industry TEXT, description TEXT, why TEXT, focus TEXT, sectors TEXT, wiki_url TEXT, published_emails TEXT,
        site_pages TEXT);
    CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT, role TEXT, company_id INTEGER REFERENCES companies(id),
        education TEXT, past_companies TEXT, bio TEXT, evidence TEXT, source TEXT, source_kind TEXT, verified INTEGER,
        email_best TEXT, email_confidence REAL, email_status TEXT, email_detail TEXT);
    CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT);
    """)
    ids = {}
    for c in companies:
        cur = con.execute("INSERT INTO companies (name, domain, city, hq, founded, employees, industry, description, why, focus,"
                          " sectors, wiki_url, published_emails, site_pages) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (c["name"], c["domain"], c["city"], c["hq"], c["founded"], c["employees"], c["industry"],
                           c["description"], c["why"], c["focus"], json.dumps(c["sectors"]), c["wiki_url"], json.dumps(c["published_emails"]),
                           json.dumps(c["site_pages"])))
        ids[c["name"]] = cur.lastrowid
    for p in people:
        e = p["email"]
        con.execute("INSERT INTO people (name, role, company_id, education, past_companies, bio, evidence, source, source_kind,"
                    " verified, email_best, email_confidence, email_status, email_detail) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (p["name"], p["role"], ids[p["company"]], json.dumps(p["education"]), json.dumps(p["past_companies"]), p["bio"],
                     json.dumps({"education": p["education_evidence"], "past": p["past_evidence"]}), p["source"], p["source_kind"],
                     int(p["verified"]), e["best"], e["confidence"], e["status"], json.dumps(e)))
    con.execute("INSERT INTO meta VALUES ('built_at', ?)", (time.strftime("%Y-%m-%d %H:%M"),))
    con.commit()
    con.close()
    with open(SNAPSHOT, "w", encoding="utf-8") as f:
        json.dump({"companies": companies, "people": people}, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
