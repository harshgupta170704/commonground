"""Founder email finding and verification without paid APIs.

Pipeline for one founder (name + company domain):
  1. MX lookup: does the domain take mail at all, and who hosts it (Google Workspace, Microsoft 365, Zoho, ...).
  2. Public evidence: emails the company itself publishes on its site (robots.txt-respecting fetch, done in the
     data pipeline). A founder's own address published there wins outright; a colleague's published personal
     address tells us the company's pattern.
  3. Pattern candidates ranked by a prior (first@ is the norm for founders at Indian startups, then first.last@ ...).
  4. Optional SMTP mailbox check (RCPT TO without sending any mail) with catch-all detection. It needs outbound
     port 25, which home ISPs block, so it runs only where SMTP_PROBE=1 is set on a server that allows it.
Nothing here ever sends an email.
"""
from __future__ import annotations

import os
import random
import re
import smtplib
import socket
import string
import unicodedata
from functools import lru_cache

try:
    import dns.resolver
except ImportError:  # dnspython missing -> MX step reports "unknown"
    dns = None

# Prior that a founder's address follows each pattern, before any evidence. Hand-set from how Indian startup
# founders' public addresses tend to look; meant to be re-fit once verified addresses accumulate.
PATTERNS: list[tuple[str, float]] = [
    ("{first}", 0.42), ("{first}.{last}", 0.18), ("{first}{last}", 0.10), ("{f}{last}", 0.08), ("{first}{l}", 0.05),
    ("{first}_{last}", 0.03), ("{f}.{last}", 0.03), ("{last}", 0.03), ("{first}.{l}", 0.02),
]
ROLE_LOCALS = {"info", "hello", "contact", "support", "help", "care", "careers", "jobs", "hr", "hiring", "press", "media", "pr",
               "sales", "partners", "partnerships", "team", "admin", "office", "legal", "privacy", "grievance", "compliance",
               "security", "investors", "ir", "billing", "accounts", "noreply", "no-reply", "feedback", "marketing", "business",
               "talent", "people", "recruitment", "dpo", "nodal", "grievances", "abuse", "founders", "ceo", "cto", "sayhi", "hi"}
# Functional inboxes seen on Indian startup sites that are not in ROLE_LOCALS verbatim (vcare@, contact-mea@,
# whistleblower@, humancapital@, investorrelations@ ...). Anything matching is a team inbox, not a person.
ROLE_HINT = re.compile(r"support|contact|care|info|relation|investor|whistle|vendor|alliance|communit|connect|people|"
                       r"capital|payload|curious|^work$|^cs$|grievance|helpdesk|desk|enquir|query|order|refund", re.I)
EMAIL_RX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def name_parts(full: str) -> tuple[str, str]:
    toks = [t for t in re.split(r"[\s]+", re.sub(r"\b(Dr|Mr|Ms|Mrs|Prof)\.?\s+", "", full).strip()) if t]
    # Leading initials ("S. Ramesh Kumar", "SR Rishikesh", "M. Somasundaram"): with two or more full words the
    # initials are dropped; with a single full word it becomes the first name and the initials go to the end.
    k = 0
    while k < len(toks) - 1 and re.fullmatch(r"(?:[A-Z]\.?){1,3}", toks[k]):
        k += 1
    if k:
        toks = toks[k:] if len(toks) - k >= 2 else toks[k:] + toks[:k]
    toks = [re.sub(r"[^a-z]", "", _ascii(t)) for t in toks]
    toks = [t for t in toks if t]
    if not toks:
        return "", ""
    first = toks[0]
    last = toks[-1] if len(toks) > 1 else ""
    if len(first) <= 1 and len(toks) > 2:  # "S. Ramesh Kumar" -> ramesh / kumar
        first = toks[1]
    return first, last


def candidates(full_name: str, domain: str) -> list[dict]:
    first, last = name_parts(full_name)
    out, seen = [], set()
    for pat, prior in PATTERNS:
        if ("{last}" in pat or "{l}" in pat) and not last:
            continue
        local = pat.format(first=first, last=last, f=first[:1], l=last[:1])
        if not local or local in seen:
            continue
        seen.add(local)
        out.append({"email": f"{local}@{domain}", "pattern": pat, "prior": prior})
    total = sum(c["prior"] for c in out) or 1
    for c in out:
        c["prior"] = round(c["prior"] / total, 3)
    return out


def provider_from_mx(hosts: list[str]) -> str:
    h = " ".join(hosts).lower()
    if "google" in h or "googlemail" in h:
        return "Google Workspace"
    if "outlook" in h or "protection.outlook" in h or "microsoft" in h:
        return "Microsoft 365"
    if "zoho" in h:
        return "Zoho Mail"
    if "pphosted" in h or "mimecast" in h or "barracuda" in h:
        return "Secure email gateway"
    return "Other" if hosts else "None"


@lru_cache(maxsize=2048)
def mx_lookup(domain: str) -> tuple[str, ...]:
    if dns is None:
        return ()
    try:
        ans = dns.resolver.resolve(domain, "MX", lifetime=8)
        return tuple(str(r.exchange).rstrip(".") for r in sorted(ans, key=lambda r: r.preference))
    except Exception:
        return ()


def published_emails(texts: list[str], domain: str) -> dict:
    """Emails at the company's own domain found on its public pages, split into role inboxes and personal ones."""
    found = set()
    for t in texts:
        for e in EMAIL_RX.findall(t or ""):
            e = e.strip(".").lower()
            if e.endswith("@" + domain) or e.endswith("." + domain):
                if not re.search(r"\.(png|jpg|jpeg|gif|svg|webp)$", e):
                    found.add(e)
    role = sorted(e for e in found if e.split("@")[0] in ROLE_LOCALS or not re.search(r"[a-z]{2}", e.split("@")[0])
                  or ROLE_HINT.search(e.split("@")[0]))
    personal = sorted(found - set(role))
    return {"role": role, "personal": personal}


def infer_pattern(personal_emails: list[str], people: list[str], domain: str) -> str | None:
    """If a published personal address matches a known person at the company, return the pattern it reveals."""
    for name in people:
        for c in candidates(name, domain):
            if c["email"] in personal_emails:
                return c["pattern"]
    return None


def smtp_probe(email: str, mx_hosts: tuple[str, ...], helo: str = "verify.local", timeout: int = 10) -> dict:
    """RCPT TO check without DATA (no message is sent). Returns status: deliverable | undeliverable | catch_all | unknown."""
    if os.environ.get("SMTP_PROBE") != "1":
        return {"status": "unknown", "reason": "SMTP probe disabled (needs outbound port 25; set SMTP_PROBE=1 on a host that allows it)"}
    if not mx_hosts:
        return {"status": "undeliverable", "reason": "no MX record"}
    domain = email.split("@")[1]
    junk = "".join(random.choices(string.ascii_lowercase + string.digits, k=14)) + "@" + domain
    try:
        with smtplib.SMTP(mx_hosts[0], 25, timeout=timeout, local_hostname=helo) as s:
            s.ehlo_or_helo_if_needed()
            s.mail(f"probe@{helo}")
            junk_code, _ = s.rcpt(junk)
            code, msg = s.rcpt(email)
            s.rset()
    except (socket.timeout, OSError, smtplib.SMTPException) as e:
        return {"status": "unknown", "reason": f"{type(e).__name__}: {e}"[:160]}
    if 200 <= junk_code < 300:
        return {"status": "catch_all", "reason": "server accepts any address on this domain"}
    if 200 <= code < 300:
        return {"status": "deliverable", "reason": f"{code} accepted"}
    if code in (550, 551, 553):
        return {"status": "undeliverable", "reason": f"{code} {msg[:80]!r}"}
    return {"status": "unknown", "reason": f"{code} {msg[:80]!r}"}


def assess(full_name: str, domain: str, published: dict | None = None, company_people: list[str] | None = None,
           probe: bool = False) -> dict:
    """Best guess + ranked candidates + a plain-language verification trail for one founder."""
    mx = mx_lookup(domain) if domain else ()
    cands = candidates(full_name, domain) if domain else []
    published = published or {"role": [], "personal": []}
    trail = []
    if not domain:
        return {"best": None, "confidence": 0.0, "status": "no_domain", "candidates": [], "mx": [], "provider": "None",
                "trail": ["No company domain on record."]}
    trail.append(f"MX for {domain}: {', '.join(mx[:2]) if mx else 'none found'} ({provider_from_mx(list(mx))}).")
    status, best, conf = "pattern_guess", cands[0]["email"] if cands else None, cands[0]["prior"] if cands else 0.0

    own = [c for c in cands if c["email"] in published["personal"]]
    pattern = infer_pattern(published["personal"], company_people or [], domain)
    if own:
        best, conf, status = own[0]["email"], 0.95, "published"
        trail.append("This exact address is published on the company's own website.")
    elif pattern:
        hit = next((c for c in cands if c["pattern"] == pattern), None)
        if hit:
            best, conf, status = hit["email"], 0.8, "pattern_from_published"
            trail.append(f"The company publishes a colleague's address in the form {pattern}@ -> applied to this founder.")
    if not mx:
        conf, status = 0.0, "no_mx"
        trail.append("Domain has no MX record, so no address there can receive mail.")
    elif status == "pattern_guess":
        trail.append(f"No published evidence; ranked by pattern prior ({cands[0]['pattern']}@ is the most common founder format).")
    if published["role"]:
        trail.append("Role inboxes published on the site: " + ", ".join(published["role"][:4]) + ".")
    if probe and mx and best:
        r = smtp_probe(best, mx)
        trail.append(f"SMTP check: {r['status']} ({r['reason']}).")
        if r["status"] == "deliverable":
            conf, status = max(conf, 0.9), "smtp_verified"
        elif r["status"] == "undeliverable":
            conf = 0.05
    for c in cands:
        c["confidence"] = round(c["prior"] * (1 if mx else 0), 3)
        if c["email"] == best:
            c["confidence"] = round(conf, 3)
    return {"best": best, "confidence": round(conf, 3), "status": status, "candidates": cands, "mx": list(mx),
            "provider": provider_from_mx(list(mx)), "trail": trail}
