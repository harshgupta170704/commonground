# CommonGround

**Cold emails to Indian startup founders, built on what you actually have in common.**

You upload a CV. CommonGround pulls out the facts it will use (colleges, past companies, skills, interests) and lets you correct them. It ranks founders from its own database of Indian startups by what you share with each one, and explains every ranking. It then writes a short email built only from facts on both sides, and shows which facts it used. You edit the draft, send a test copy to yourself, and track who you wrote to and what happened next.

No API keys and no paid services: the only model is an open-source 8M-parameter static embedding model that runs on CPU.

- **Live demo:** _see the submission form_ (Render free tier: the first load after idle takes ~40 s to wake up)
- **Methodology doc:** https://docs.google.com/document/d/1KtdwHXTBPo0jZU1GiLOWOzQKfVyNMerkm01QqIUkPLw/edit?usp=sharing (same text as [docs/METHODOLOGY.md](docs/METHODOLOGY.md))

## The flow

| Step | What happens |
|---|---|
| 1. Your background | Upload a PDF/DOCX CV, paste text, or try the built-in fictional sample. A rule-based parser extracts education, experience, projects, achievements, skills and likely sectors. Every fact is editable, and you add a few answers: internship or full-time, target roles, sectors, cities, start date. |
| 2. Find people | Founders are ranked by a transparent score: shared college (+30), shared employer (+25), sectors you chose (+14/+6), relevant skills (≤15), preferred city (+6), founder role vs your goal (+5), semantic similarity of your work to the startup (≤20), and a published email (+3). Each signal becomes a plain-English reason. |
| Profile view | Founder background (education, earlier companies, with the source sentence quoted), the startup card, and the email: best guess, confidence, the full verification trail and the other candidate addresses. |
| 3. Review & send | The draft is 90–130 words: who you are, the shared ground, why this startup, one proof point from your CV picked by similarity to the startup, and a 15-minute ask. Three tones are available. When you edit, any number or name that appears in neither your CV nor the founder's record is flagged. **Sending is test-only:** "Send test copy" delivers only to the `SELF_EMAIL` inbox configured on the server (the operator's own; the UI shows it masked), and "Open in mail app" drafts the email to your own address from step 1. There is no code path that emails a founder. |
| 4. Track outreach | Drafted → Sent → Replied → Meeting booked / Not interested / No reply. A follow-up falls due 5 days after sending, and you can add notes, see a reply rate, and export CSV. |
| The database | Every startup and founder, with sources, email status and published inboxes. |

Screenshots (with the fictional sample CV): [upload](docs/screens/1_upload.png) · [extracted facts](docs/screens/2_facts.png) · [ranked founders](docs/screens/3_people.png) · [profile view](docs/screens/4_profile.png) · [review & send](docs/screens/5_review.png) · [claim flags](docs/screens/6_flags.png) · [tracker](docs/screens/7_tracker.png) · [database](docs/screens/8_database.png)

![Ranked founders](docs/screens/3_people.png)

## Run it locally

```bash
git clone https://github.com/harshgupta170704/commonground && cd commonground
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload                      # open http://127.0.0.1:8000
```

The first request downloads the embedding model (~30 MB) from Hugging Face. If it can't, ranking falls back to bag-of-words cosine.

**Optional test send to yourself:** copy `.env.example` to `.env`, fill in SMTP (e.g. a Gmail app password) and `SELF_EMAIL`, then start with `uvicorn app.main:app --env-file .env`. Never commit `.env`.

**Tests:** `pip install -r requirements-dev.txt && pytest -q`

**Rebuild the database** (needs internet; polite and cached): `python pipeline/build_db.py`

**Deploy:** `render.yaml` is a one-service Render Blueprint (free plan). The model is downloaded at build time.

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/harshgupta170704/commonground)

**Database numbers** (from `data/stats.json`): 91 seed startups → 72 startups, 143 founders (74 from Wikipedia, 69 hand-curated and verified on the company's own page). All 72 domains accept mail; all 143 emails are ranked pattern guesses, since no company site published a founder's personal address. The full reasoning is in the methodology doc and in `data/build_log.txt`.

## How it is built

```
app/
  main.py         FastAPI: /api/profile/parse, /api/match, /api/draft, /api/draft/check, /api/send-test, /api/companies
  cv_parser.py    PDF/DOCX/text -> facts (sections, date ranges, bullets, vocab matching). No LLM, so no invented facts.
  vocab.py        Shared vocabularies: ~60 institutions with aliases, companies, ~100 skills, 15 sectors, cities
  matcher.py      Explainable score + model2vec similarity (minishlab/potion-base-8M, CPU, no key)
  composer.py     Fact-grounded email templates (3 tones) + claims_check() for edits
  emailfinder.py  MX lookup, pattern candidates with priors, published-email evidence, optional SMTP RCPT check
  mailer.py       Test send to SELF_EMAIL only, rate-limited
  store.py        Read-only SQLite access
pipeline/
  seed_startups.csv     The startups I'd want to work at, with my reason for each
  curated_founders.csv  Founders for startups Wikipedia doesn't cover (kept only if their name is on the cited page)
  build_db.py           Wikipedia/Wikidata APIs + company sites (robots.txt) -> data/commonground.db
static/                 Vanilla JS single-page app, no build step. Your data stays in your browser (localStorage).
data/commonground.db    The database (also as data/snapshot.json for reading)
```

The server is stateless. Your CV is parsed in memory and never stored. Profile, drafts and tracker live in your browser.

## Ground rules this project keeps

- No founder is emailed. Test sends go only to you.
- Sources are used the way their owners allow. Wikipedia and Wikidata are read through their public APIs. Company sites are read only where robots.txt allows, at most three pages per site, slowly, and cached. LinkedIn is not scraped.
- No API keys exist in the repo or anywhere in the code path.
