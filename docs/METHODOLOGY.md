# CommonGround: Methodology

Harsh Gupta · IIIT Bhopal (B.Tech ECE, 2027) · Tool: [[TOOL_URL]] · Code: https://github.com/harshgupta170704/commonground

## Approach

**The problem as I understood it.** mpped is not really an email tool. Sending an email is easy. The hard parts come before it:
1. Knowing who is worth writing to.
2. Having a true reason for that person to reply.

A founder replies to a stranger when the email is short and specific, and when it rests on something real that both share: a college, an employer, a problem the sender has already worked on. So I treated the product as a common-ground engine on top of a people database I can trust. Drafting is the last step, not the core.

**What I built.** A working web tool with the same four steps as the brief, plus a database page:
1. **Your background.** Upload a CV (PDF/DOCX/text), or try a fictional sample. The tool extracts education, experience, projects, achievements, skills and likely sectors. Every fact can be edited. Then you answer a few questions: internship or full-time, roles, sectors, cities, start date.
2. **Find people.** Founders are ranked from my own database of 72 Indian startups and 143 founders. Each one comes with a score out of 100 and plain-English reasons, such as "You both studied at IIT Bombay" or "Your Kafka, Go and Redis skills fit a fintech company".
3. **Profile view.** The founder's education and earlier companies, each quoting the source sentence it came from. Also the startup card, and the email address with its confidence and verification trail.
4. **Review and send.** A 90–130 word draft in one of three tones, built only from facts on both sides, with the facts it used listed beside it. When you edit, any number or name the tool cannot find in your CV or the founder's record gets flagged. Sending is test-only: the server delivers to your own address, and no code path can email a founder.
5. **Track outreach.** Drafted → Sent → Replied → Meeting booked / Not interested / No reply. Follow-ups fall due 5 days after sending, with notes, reply rate and a CSV export.

**From a minimal brief to a product.** I listed what makes a founder answer a student: shared ground, relevance to their problem, proof of work, and a small ask. Every screen serves one of these. Four decisions shaped the build:
- **Truth over fluency.** Extraction is rule-based and drafting uses grounded templates, not a generative model. An LLM that invents a shared college does more damage than a slightly plainer sentence.
- **Explainability.** The score is a sum of named signals. The user always sees why someone is on the list, and so do I while debugging.
- **Privacy.** The CV is parsed in memory and never stored. Profile, drafts and tracker stay in the browser.
- **Frugality.** No API keys and no paid services. It runs on a free 512 MB instance.

## Data sourcing

**Which startups.** I started from a list of 91 startups I would want to work at as a final-year ECE student who builds data, AI and product systems. The criteria:
- Headquartered in India and founder-led.
- Engineering-heavy product companies, as opposed to service firms.
- Areas where my background fits: data and AI, fintech infrastructure, developer tools, and deep tech/space/EV for the ECE side.
- Known to hire interns or new graduates.

Each startup carries my one-line reason in the database, and the app shows it. Listed companies (Zomato, Swiggy, Freshworks and others) were left out by hand. I removed them because a cold email to a listed company's founder is not the same product. The pipeline enforces the same rules automatically. It drops a company if its Wikipedia infobox says it is public, if Wikipedia describes it in the past tense (Dunzo was dropped this way), or if it is headquartered outside India with no Indian base in the summary (CleverTap was dropped this way).

**How founders were collected** (`pipeline/build_db.py`, reproducible, cached):
1. **Wikipedia and Wikidata through their public APIs.** This is the sanctioned way to read them, and the content is CC BY-SA.
   - From the company infobox: founders, key people (for roles), HQ, founded year, industry, and type (to detect listed companies).
   - From each founder's own page: alma mater.
   - From article text: education and previous employers are extracted at sentence level, and the sentence is kept as evidence. The profile view quotes it, so every fact about a founder can be traced.
2. **The startups' own websites, only where robots.txt allows.** A few pages per site (home, /contact, /about, and the team page cited for a founder), one request at a time per host, and cached. These pages give published emails, and they confirm hand-added founders.
3. **Hand-curated founders for startups Wikipedia does not cover, or covers without a founder list.** Each name cites a company page, and it is kept only if the name actually appears on that page. 69 founders in the database came in this way. 57 names I proposed were dropped because the cited page did not show them; a name I believe is right but cannot show on the company's own site does not go in.
4. **A Wikipedia page is used only if it is provably the right one.** Its infobox website must match the startup's domain, or it must be the exact title I picked for an Indian company. Search hits had to prove themselves by domain: in testing they returned a film studio for Jupiter, a TV series for Udaan and a state park for Bluestone.

**What came out:**
- 72 startups and 143 founders.
- 8 founders with a sourced college and 7 with sourced earlier employers.
- Of the 91 seeds, 17 were dropped because no founder could be sourced and verified, 1 as defunct and 1 as headquartered abroad.
- Every founder record links to its source (a Wikipedia article or the company page), and the profile view quotes the sentence each education or employer fact came from.

LinkedIn was not used. Its terms forbid scraping, and it is the source I would most like to have.

**Honest gaps.** Wikipedia covers well-funded startups better than early-stage ones, so the database leans towards later-stage companies. Education coverage is thin: only 8 of 143 founders have a sourced college and 7 a sourced earlier employer, because a fact goes in only if I can quote the sentence it came from. Founders' personal Wikipedia pages and company team pages are where more of it would come from. A founder with no known college still ranks on sector, skills, city and similarity, just without the strongest signal.

## Email-finding method

**The pipeline** (`app/emailfinder.py`). It runs per founder and never sends an email.
1. **Domain and MX lookup.** Does the domain accept mail, and who hosts it (Google Workspace, Microsoft 365, Zoho)?
2. **Published evidence.** Emails the company publishes on its own pages.
   - A founder's own address published there wins outright (confidence 0.95).
   - A colleague's published personal address shows the company's pattern, which is then applied to the founder (0.8).
   - Role inboxes such as careers@ or hello@ are kept as a fallback channel.
3. **Pattern candidates with priors.** first@, first.last@, firstlast@, flast@ and so on. For founders at Indian startups, first@ dominates, then first.last@. The priors are hand-set now and meant to be re-fitted from verified outcomes.
4. **SMTP mailbox check.** Open the MX server, send RCPT TO for the candidate and for a random address on the same domain, then quit without sending.
   - 250 for the candidate and 550 for the random address means deliverable.
   - 250 for both means a catch-all domain, which is unverifiable this way.
5. **Paid fallback, in production only.** For catch-all or unknown domains, use a finder or verifier API.
6. **Feedback loop.** Bounces and replies from real sends update the per-domain pattern and the global priors.

**What actually ran on the real sample.**
- MX lookup on all 72 domains: all 72 accept mail. 51 are on Google Workspace, 15 on Microsoft 365, 3 behind a secure email gateway, 1 on Zoho Mail and 2 on other hosts.
- 25 company sites publish addresses at their own domain, 49 in all. Every one of them was a team inbox (careers@, info@, press@, support@, grievance@ and similar). None was a founder's own address or a colleague's personal one, so no founder was confirmed directly or by a published pattern. Indian startups simply do not put personal addresses on their sites. Those team inboxes are shown in the profile view as a fallback channel.
- So all 143 founder emails are ranked pattern guesses on domains that do accept mail, labelled as guesses in the UI with the candidate list and the reasoning trail.
- The SMTP check is implemented but did not run. My home ISP blocks outbound port 25, as most do. It is switched on with `SMTP_PROBE=1` on a server that allows port 25. I would rather say this plainly than show numbers I could not produce.

**Cost per 1,000 founders.** Third-party list prices, December 2026; to be re-checked on vendor pages.

| Route | How | Cost per 1,000 founders |
|---|---|---|
| DIY only | DNS + published-evidence crawl + SMTP RCPT checks from a small VPS that allows port 25 (~US$5/month), ~9 RCPT checks per founder | ≈ US$0.5–1 (compute), but catch-all domains stay unverified |
| Paid finder only | Hunter Starter: US$49 for 2,000 credits; 1 credit per find, 0.5 per verification | ≈ US$25 to find + ≈ US$12 to verify ≈ **US$37** |
| Verifier only (you already have guesses) | MillionVerifier ≈ US$3.7/1,000 at 10k; NeverBounce ≈ US$8/1,000 | US$4–8 |
| **What I would run (blended)** | DIY first. Paid finder only for the ~35% left catch-all or unknown. Verifier pass on final picks before sending | ≈ 0.35 × 1,000 × US$0.025 + US$4 ≈ **US$13–15** |

## Matching and personalisation

**Ranking.** Each founder gets a transparent score out of 100. The weights reflect how much each signal moves reply rates in my judgement, and they live in one dictionary.

| Signal | Points |
|---|---|
| Shared college (exact, alias-normalised: "IIT-B" = "Indian Institute of Technology Bombay") | +30 |
| Same institute family when colleges differ (both IIT / NIT / IIIT) | +8 |
| Shared past employer | +25 |
| Startup's sector is one the user chose | +14, +6 for a second |
| User skills that matter in that sector | +3 each, up to 15 |
| Startup in a city the user wants | +6 |
| Founder role fits the goal (CTO for engineering seekers, CEO for product or founder's office) | +5 |
| Semantic similarity between the user's work and the startup, from an open-source static embedding model (model2vec potion-base-8M, CPU, ~30 MB) | up to +20 |
| Email confirmed from the company's own site | +3 |

Each signal that fires becomes a sentence the user can read, so the ranking is never a black box. The list shows one founder per startup first so it stays varied.

**Personalisation without making things up.** Every sentence of the draft is filled from a specific fact:
- **Intro:** your degree, year and college, from the CV.
- **Shared ground:** the school or company match, with the founder fact's source.
- **Why this startup:** a one-line focus I wrote for each startup.
- **Proof point:** one bullet from your CV, chosen by embedding similarity to the startup. A cold email to a payments founder quotes the Kafka work; one to a space startup quotes the embedded telemetry work.
- **Ask:** a 15-minute call about your target role, built from your answers.

The draft lists the facts it used. When the user edits, `claims_check()` flags any number or proper noun that appears in neither the CV nor the founder record. "I grew revenue 47% at Google" gets flagged unless it is in the CV. That is how each email stays both personal and true.

## Tools and AI used

- **AI coding tool:** Claude Code (Anthropic) as my pair programmer. It scaffolded modules, wrote the first versions of the parser and UI, and reviewed my changes. I directed the product decisions and tested against my real CVs, then fixed what broke:
  - section detection on two-column CVs;
  - wrapped bullet lines;
  - a regex mangled by shell escaping.
- **Runtime AI:** model2vec `minishlab/potion-base-8M`, an open-source distilled static embedding model, used for similarity. There is no LLM at runtime, by choice (see Limitations).
- **Free tools and data:**
  - Wikipedia and Wikidata APIs.
  - dnspython for MX lookups.
  - PyMuPDF and python-docx for CV text.
  - mwparserfromhell for wikitext.
  - Python's robots.txt parser.

## Tech stack and architecture

- **Backend:** Python 3.12, FastAPI, Uvicorn.
  - Endpoints: `/api/profile/parse`, `/api/match`, `/api/draft`, `/api/draft/check`, `/api/send-test`, `/api/companies`.
  - The server is stateless.
- **Data:** a read-only SQLite file (`data/commonground.db`) built offline by `pipeline/build_db.py`, shipped in the repo with a JSON snapshot for review. It needs no database server, and rebuilds are reproducible from the cache.
- **Frontend:** vanilla JS single-page app and CSS, with no build step. Profile, drafts and tracker are stored in the browser's localStorage, so the server never keeps a CV.
- **Email:** `mailer.py` sends over SMTP only to `SELF_EMAIL`, rate-limited. Credentials come from environment variables and are never in the repo.
- **Hosting:** one free Render web service. The embedding model is downloaded at build time.
- **Why this stack:**
  - Every part runs on a free 512 MB instance.
  - Each piece can be swapped: SQLite for Postgres with pgvector, templates for a small local model.
  - A reviewer can run it with `pip install` and one command.

## Costs

- **Running the tool today:** about US$0. That covers Render free tier, an embedding model that runs on CPU, and SQLite. The only cost is a ~40 s cold start after idle.
- **At scale (10,000 users/month, 50 drafts each):**
  - Compute and storage: a US$7–25/month instance plus managed Postgres.
  - Embeddings run on CPU at microseconds per text.
- **Data is the real cost:**
  - Founder email finding and verification at the blended ≈ US$15 per 1,000 founders.
  - Re-verification every quarter for a 20,000-founder database: ≈ US$300/quarter in total.
- **Optional LLM polish:**
  - A self-hosted 3B model on CPU/llama.cpp costs ≈ US$0.
  - Through an API: ≈ US$0.0005 per email, ≈ US$250/month at 500k drafts.

## Limitations and trade-offs

- **SMTP verification did not run** from my network (port 25 blocked). Most founder emails are therefore ranked guesses on domains that accept mail, and are labelled that way in the UI.
- **Coverage leans to later-stage startups** because Wikipedia is a main source. Early-stage teams need curated sources, which I limited to pages I could verify.
- **No LLM drafting.** Drafts are grounded and true but less varied than an LLM's. I cut generative drafting on purpose; the next step would be a small local model rewriting only within the fact list, with `claims_check` as a guard.
- **The CV parser is rule-based.** It is strong on standard Indian student CVs but weaker on creative layouts and scanned PDFs, and every fact is editable to compensate.
- **The tracker is per-browser** (localStorage). There are no accounts, no Gmail sync and no automatic reply detection.
- **The score weights are judgement, not learned.** They should be fitted on reply outcomes once real sends exist.
- **Cut for time:** Gmail OAuth sending, follow-up sequences, CSV import of the user's own contact lists, and team features.

## Beyond the product (brownie points)

**What I would add:**
- **Reply-likelihood ranking.** Log outcomes (replied, meeting) against which signals fired, and learn the weights. The common-ground score becomes a predicted reply rate per founder.
- **Proof-of-work attachments.** For each startup, help the user make one small, specific artifact: a one-page teardown, a bug report, a tiny feature prototype. The email then links it. This is the single biggest lever on founder replies, and it fits a community product.
- **Warm paths.** If someone in the Proofr community shares a college or company with the founder, suggest an intro request instead of a cold email.
- **Hiring signals.** Ingest public funding news and careers pages, so founders are ranked partly by "hiring now" and emails reference the actual opening.
- **Real sending done right.** Gmail/Outlook OAuth so mail goes from the user's own inbox, daily caps, follow-ups that stop on reply, and reply detection through the Gmail API.

**How I would engineer it to scale:**
- Postgres + pgvector for people and companies.
- A background job queue for enrichment and verification, with per-domain rate limits and a verification cache with TTL.
- Event-sourced outreach tracking.
- A founder-side opt-out and data-subject request flow to stay on the right side of India's DPDP Act (2023).

**Direction, if I were the founder.** I would start where Proofr already has distribution: students and early-career people writing to startups for jobs. There, cold email is the job search. The north-star metric is interviews per 10 emails, not emails sent.

The moat is a shared, continuously verified founder graph. Every bounce, reply and opt-out from every user improves it for everyone. Over time it becomes a two-sided product: founders opt in to "open to student outreach" with the roles they are hiring for. That turns cold email into a high-intent marketplace, which is where Proofr's hiring business already wants to be.
