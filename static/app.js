/* CommonGround front end: vanilla JS, no build step. The user's data stays in localStorage. */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const LS = {
  get: (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set: (k, v) => localStorage.setItem(k, JSON.stringify(v)),
};
const S = {
  profile: LS.get("cg_profile", null),
  drafts: LS.get("cg_drafts", {}),
  tracker: LS.get("cg_tracker", {}),
  options: null, results: null, filters: { q: "", sector: "", city: "", strong: false }, current: LS.get("cg_current", null),
};
const ROLE_SUGGEST = ["Software Engineer", "Backend Engineer", "Data Engineer", "ML Engineer", "AI Engineer", "Full-Stack Engineer",
  "Product Manager", "Founder's Office", "Hardware / Embedded Engineer", "Data Analyst"];
const STATUSES = ["Drafted", "Sent", "Replied", "Meeting booked", "Not interested", "No reply"];
const EMAIL_STATUS = {
  published: ["green", "Published on company site"], pattern_from_published: ["green", "Pattern from company site"],
  smtp_verified: ["green", "SMTP verified"], pattern_guess: ["amber", "Pattern guess"], no_mx: ["red", "Domain takes no mail"],
  no_domain: ["grey", "No domain"],
};
const REASON_ICON = { school: "🎓", family: "🏛️", company: "💼", sector: "🧭", skills: "🛠️", city: "📍", role: "👤", semantic: "🔗", reachable: "✉️" };

function save() {
  LS.set("cg_profile", S.profile); LS.set("cg_drafts", S.drafts); LS.set("cg_tracker", S.tracker); LS.set("cg_current", S.current);
  updateNav();
}
async function api(path, body, method) {
  const opt = body instanceof FormData ? { method: "POST", body } :
    body !== undefined ? { method: method || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const r = await fetch(path, opt);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : r.statusText);
  return data;
}
function toast(msg, ms = 2600) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), ms);
}
const PALETTE = ["#0f766e", "#b45309", "#7c3aed", "#2563eb", "#be123c", "#15803d", "#c2410c", "#0e7490", "#6d28d9", "#a16207"];
function avatar(name, cls = "") {
  let h = 0; for (const ch of name || "?") h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const ini = (name || "?").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
  return `<div class="avatar ${cls}" style="background:${PALETTE[h % PALETTE.length]}">${esc(ini)}</div>`;
}
function ring(score, label) {
  const c = score >= 55 ? "#0f766e" : score >= 35 ? "#f59e0b" : "#a8a29e";
  return `<div class="score"><div style="text-align:right"><div style="font-weight:600">${esc(label)} match</div></div>
    <div class="ring" style="--p:${score};--c:${c}"><span>${score}</span></div></div>`;
}
function emailBadge(status, conf) {
  const [cls, txt] = EMAIL_STATUS[status] || ["grey", status || "unknown"];
  return `<span class="badge ${cls}" title="Confidence ${Math.round((conf || 0) * 100)}%">✉ ${esc(txt)}</span>`;
}
function updateNav() {
  const d = Object.keys(S.drafts).length, s = Object.values(S.tracker).filter((t) => t.status && t.status !== "Drafted").length;
  $("#nav-drafts").textContent = d || ""; $("#nav-sent").textContent = s || "";
}
function selfEmail() { return (S.profile && S.profile.email) || ""; }
function testTarget() {
  const o = S.options || {};
  return o.test_send ? `server owner's inbox (${o.test_inbox})` : "off on this server · use Open in mail app";
}

/* ------------------------------------------------------------------ router */
const ROUTES = { profile: renderProfile, people: renderPeople, emails: renderEmails, tracker: renderTracker, data: renderData };
function route() {
  const name = (location.hash.replace(/^#\//, "").split("?")[0]) || "profile";
  $$("nav a").forEach((a) => a.classList.toggle("active", a.dataset.route === name));
  closeDrawer();
  (ROUTES[name] || renderProfile)();
  $("#app").focus({ preventScroll: true }); window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);

/* ------------------------------------------------------------------ step 1: background */
function renderProfile() {
  const app = $("#app");
  if (!S.profile) {
    app.innerHTML = `
      <div class="page-head"><div><h1>Start with your background</h1>
        <p>Upload your CV. We pull out the facts we will use (education, past companies, skills, interests) and you can correct every one of them before anything is matched or written.</p></div></div>
      <div class="hero">
        <div class="card">
          <label class="drop" id="drop">
            <input type="file" id="cv" accept=".pdf,.docx,.txt" hidden>
            <div style="font-size:30px">📄</div>
            <div class="big">Drop your CV here, or click to choose</div>
            <div class="muted">PDF, DOCX or TXT, up to 5 MB. It is read in memory and never stored on the server.</div>
          </label>
          <div class="row" style="margin-top:14px">
            <button class="btn ghost" id="paste-toggle">Paste text instead</button>
            <span class="spacer"></span>
            <button class="btn" id="sample">Try a sample CV (a fictional student)</button>
          </div>
          <div id="paste" style="display:none;margin-top:10px">
            <textarea id="paste-text" rows="9" placeholder="Paste your CV or LinkedIn 'About' and experience here"></textarea>
            <div class="row" style="margin-top:8px"><button class="btn primary" id="paste-go">Read this text</button></div>
          </div>
        </div>
        <div class="card how">
          <h2>How it works</h2>
          <div class="s"><div class="n">1</div><div><b>Your facts.</b> <span class="ink2">We read your CV and you confirm what is true.</span></div></div>
          <div class="s"><div class="n">2</div><div><b>The right founders.</b> <span class="ink2">Ranked from our own database of Indian startups by what you share: college, past companies, interests, skills and city.</span></div></div>
          <div class="s"><div class="n">3</div><div><b>Emails that stay true.</b> <span class="ink2">Each draft is built only from facts on both sides, and shows you which ones it used.</span></div></div>
          <div class="s"><div class="n">4</div><div><b>Track it.</b> <span class="ink2">See who you wrote to, who replied and whose follow-up is due.</span></div></div>
          <div class="muted small" id="hero-stats"></div>
        </div>
      </div>`;
    const drop = $("#drop"), inp = $("#cv");
    inp.onchange = () => inp.files[0] && uploadCV(inp.files[0]);
    ["dragenter", "dragover"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach((e) => drop.addEventListener(e, (ev) => { ev.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", (ev) => ev.dataTransfer.files[0] && uploadCV(ev.dataTransfer.files[0]));
    $("#paste-toggle").onclick = () => { const p = $("#paste"); p.style.display = p.style.display === "none" ? "block" : "none"; };
    $("#paste-go").onclick = async () => parsed(await api("/api/profile/parse-text", { text: $("#paste-text").value }));
    $("#sample").onclick = async () => { const t = await (await fetch("/static/sample_cv.txt")).text(); parsed(await api("/api/profile/parse-text", { text: t })); };
    if (S.options) $("#hero-stats").textContent = `Database: ${S.options.stats.startups} startups, ${S.options.stats.founders} founders, built ${S.options.stats.built_at}.`;
    return;
  }
  renderFacts();
}
async function uploadCV(file) {
  const fd = new FormData(); fd.append("file", file);
  $("#drop").innerHTML = `<div class="loading"><span class="spinner"></span> Reading ${esc(file.name)}…</div>`;
  try { parsed(await api("/api/profile/parse", fd)); } catch (e) { toast(e.message, 5000); S.profile = null; renderProfile(); }
}
function parsed(f) {
  S.profile = Object.assign({ target_roles: [], looking_for: "Internship", preferred_cities: [], availability: "", pitch: "", cv_link: "" }, f);
  S.profile.highlights = (f.highlights || []).map((h, i) => ({ ...h, on: i < 14 }));
  const kinds = (f.experience || []).map((j) => (j.role || "").toLowerCase()).join(" ");
  if (!S.profile.target_roles.length) S.profile.target_roles = [/product/.test(kinds) ? "Product Manager" : /data/.test(kinds) ? "Data Engineer" : "Software Engineer"];
  if (f.location) S.profile.preferred_cities = [f.location];
  S.results = null; save(); toast("CV read. Check the facts below."); renderFacts();
}
function chipList(key, items, removable = true) {
  return items.map((v, i) => `<span class="chip on">${esc(v)}${removable ? `<span class="x" data-rm="${key}" data-i="${i}">×</span>` : ""}</span>`).join("");
}
function renderFacts() {
  const p = S.profile, o = S.options || { sectors: [], cities: [], skills: [], institutions: [] };
  const sectors = o.sectors.map((s) => `<span class="chip toggle ${p.interests.includes(s) ? "on" : ""}" data-toggle="interests" data-v="${esc(s)}">${esc(s)}</span>`).join("");
  const cities = o.cities.map((s) => `<span class="chip toggle ${p.preferred_cities.includes(s) ? "on" : ""}" data-toggle="preferred_cities" data-v="${esc(s)}">${esc(s)}</span>`).join("");
  const roleSug = ROLE_SUGGEST.filter((r) => !p.target_roles.includes(r)).map((r) => `<span class="chip toggle" data-addv="target_roles" data-v="${esc(r)}">+ ${esc(r)}</span>`).join("");
  $("#app").innerHTML = `
    <div class="page-head"><div><h1>Your background</h1><p>These are the only facts CommonGround will use about you. Remove anything wrong, add anything missing.</p></div>
      <div class="row"><button class="btn ghost" id="reset">Upload a different CV</button><a class="btn primary" href="#/people">Find people →</a></div></div>
    <div class="grid2">
      <div class="stack">
        <div class="card"><h3>Basics</h3>
          <div class="grid2">
            <label class="field">Name<input type="text" data-f="name" value="${esc(p.name)}"></label>
            <label class="field">Your email (test sends go here)<input type="email" data-f="email" value="${esc(p.email)}"></label>
            <label class="field">Graduation year<input type="text" data-f="graduation_year" value="${esc(p.graduation_year || "")}"></label>
            <label class="field">Current city<input type="text" data-f="location" value="${esc(p.location)}"></label>
          </div>
          <label class="field" style="margin-top:10px">Degree<input type="text" data-f="degree" value="${esc(p.degree)}"></label>
          <label class="field" style="margin-top:10px">Headline<input type="text" data-f="headline" value="${esc(p.headline)}"></label>
        </div>
        <div class="card"><h3>Education</h3>
          <div class="fact-list">${(p.education || []).map((e) => `<div class="fact"><div class="t"><b>${esc(e.institution || e.institution_raw || "")}</b><div class="ink2">${esc(e.degree || "")}</div></div><div class="src">${esc(e.years || "")}</div></div>`).join("") || `<div class="muted">No education found.</div>`}</div>
          <div class="muted small" style="margin:12px 0 6px">Colleges used for matching</div>
          <div class="chips">${chipList("institutions", p.institutions)}<input class="chip-input" list="dl-inst" placeholder="+ add college" data-add="institutions"></div>
          <datalist id="dl-inst">${o.institutions.map((i) => `<option value="${esc(i)}">`).join("")}</datalist>
        </div>
        <div class="card"><h3>Experience</h3>
          <div class="fact-list">${(p.experience || []).map((j) => `<div class="fact"><div class="t"><b>${esc(j.role)}</b><div class="ink2">${esc(j.company)}</div></div><div class="src">${esc(j.dates)}</div></div>`).join("") || `<div class="muted">No experience found.</div>`}</div>
          <div class="muted small" style="margin:12px 0 6px">Companies used for matching</div>
          <div class="chips">${chipList("companies", p.companies)}<input class="chip-input" placeholder="+ add company" data-add="companies"></div>
        </div>
        <div class="card"><h3>Skills</h3>
          <div class="chips">${chipList("skills", p.skills)}<input class="chip-input" list="dl-skill" placeholder="+ add skill" data-add="skills"></div>
          <datalist id="dl-skill">${o.skills.map((i) => `<option value="${esc(i)}">`).join("")}</datalist>
        </div>
      </div>
      <div class="stack">
        <div class="card"><h3>A few answers</h3>
          <div class="field" style="margin-bottom:12px">Looking for
            <div class="seg" style="margin-top:5px">${["Internship", "Full-time"].map((v) => `<button data-seg="looking_for" data-v="${v}" class="${p.looking_for === v ? "on" : ""}">${v}</button>`).join("")}</div></div>
          <div class="field">Roles you want</div>
          <div class="chips" style="margin:6px 0">${chipList("target_roles", p.target_roles)}<input class="chip-input" placeholder="+ add role" data-add="target_roles"></div>
          <div class="chips" style="margin-bottom:12px">${roleSug}</div>
          <div class="field">Sectors you care about</div>
          <div class="chips" style="margin:6px 0 12px">${sectors}</div>
          <div class="field">Where you want to work</div>
          <div class="chips" style="margin:6px 0 12px">${cities}</div>
          <div class="grid2">
            <label class="field">Available from<input type="text" data-f="availability" placeholder="e.g. January 2027" value="${esc(p.availability)}"></label>
            <label class="field">Link to your CV (optional)<input type="text" data-f="cv_link" placeholder="Drive / portfolio link" value="${esc(p.cv_link)}"></label>
          </div>
        </div>
        <div class="card"><h3>Proof points we may quote</h3>
          <div class="muted small" style="margin-bottom:8px">Each email quotes at most one of these, picked for its closeness to that startup. Untick anything you don't want quoted.</div>
          <div class="fact-list">${p.highlights.map((h, i) => `<label class="fact"><input type="checkbox" data-hl="${i}" ${h.on ? "checked" : ""}><div class="t">${esc(h.text)}<div class="src">${esc(h.source)}</div></div></label>`).join("") || `<div class="muted">No bullet points found.</div>`}</div>
        </div>
      </div>
    </div>`;
  const app = $("#app");
  app.oninput = (e) => { const f = e.target.dataset.f; if (f) { S.profile[f] = e.target.value; S.results = null; save(); } };
  app.onchange = (e) => {
    if (e.target.dataset.hl !== undefined) { S.profile.highlights[+e.target.dataset.hl].on = e.target.checked; save(); }
  };
  app.onkeydown = (e) => {
    const k = e.target.dataset.add;
    if (k && e.key === "Enter" && e.target.value.trim()) { (S.profile[k] = S.profile[k] || []).push(e.target.value.trim()); S.results = null; save(); renderFacts(); $(`[data-add="${k}"]`).focus(); }
  };
  app.onclick = (e) => {
    const t = e.target;
    if (t.dataset.rm) { S.profile[t.dataset.rm].splice(+t.dataset.i, 1); S.results = null; save(); renderFacts(); }
    else if (t.dataset.toggle) { const a = S.profile[t.dataset.toggle]; const i = a.indexOf(t.dataset.v); i >= 0 ? a.splice(i, 1) : a.push(t.dataset.v); S.results = null; save(); renderFacts(); }
    else if (t.dataset.addv) { S.profile[t.dataset.addv].push(t.dataset.v); S.results = null; save(); renderFacts(); }
    else if (t.dataset.seg) { S.profile[t.dataset.seg] = t.dataset.v; S.results = null; save(); renderFacts(); }
    else if (t.id === "reset") { if (confirm("Replace your facts with a new CV? Drafts and tracker stay.")) { S.profile = null; save(); renderProfile(); } }
  };
}
function profileForApi() {
  const p = { ...S.profile };
  p.highlights = (p.highlights || []).filter((h) => h.on !== false).map(({ on, ...h }) => h);
  return p;
}

/* ------------------------------------------------------------------ step 2: people */
function needProfile() {
  $("#app").innerHTML = `<div class="card empty"><div class="big">Add your background first</div><p>We rank founders by what you have in common, so we need your facts.</p><a class="btn primary" href="#/profile">Go to step 1</a></div>`;
}
async function renderPeople() {
  if (!S.profile) return needProfile();
  const o = S.options;
  $("#app").innerHTML = `
    <div class="page-head"><div><h1>People worth writing to</h1><p>Founders and leaders of Indian startups, ranked by what you share with each one. Every reason comes from your facts and their sourced record.</p></div>
      <div class="muted small" id="engine"></div></div>
    <div class="filters">
      <input type="search" id="f-q" placeholder="Search name, startup, sector" value="${esc(S.filters.q)}">
      <select id="f-sector"><option value="">All sectors</option>${o.sectors.map((s) => `<option ${S.filters.sector === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>
      <select id="f-city"><option value="">All cities</option>${o.cities.filter((c) => !/Remote|Anywhere/.test(c)).map((s) => `<option ${S.filters.city === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>
      <label class="row small ink2"><input type="checkbox" id="f-strong" ${S.filters.strong ? "checked" : ""}> Strong matches only</label>
      <span class="spacer"></span><span class="muted small" id="count"></span>
    </div>
    <div class="card list-card" id="results"><div class="loading"><span class="spinner"></span> Ranking founders…</div></div>`;
  let t;
  $("#f-q").oninput = (e) => { clearTimeout(t); t = setTimeout(() => { S.filters.q = e.target.value; S.results = null; loadPeople(); }, 300); };
  $("#f-sector").onchange = (e) => { S.filters.sector = e.target.value; S.results = null; loadPeople(); };
  $("#f-city").onchange = (e) => { S.filters.city = e.target.value; S.results = null; loadPeople(); };
  $("#f-strong").onchange = (e) => { S.filters.strong = e.target.checked; drawPeople(); };
  loadPeople();
}
async function loadPeople() {
  try {
    if (!S.results) {
      const r = await api("/api/match", { profile: profileForApi(), sector: S.filters.sector || null, city: S.filters.city || null, q: S.filters.q || null, limit: 120 });
      S.results = r.results; S.engine = r.engine;
    }
    drawPeople();
  } catch (e) { $("#results").innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
}
function drawPeople() {
  const rows = (S.results || []).filter((r) => !S.filters.strong || r.label === "Strong");
  $("#count").textContent = `${rows.length} founders`;
  if ($("#engine")) $("#engine").textContent = `Similarity: ${S.engine}`;
  if (!rows.length) { $("#results").innerHTML = `<div class="empty"><div class="big">No founders match these filters</div>Try clearing a filter.</div>`; return; }
  $("#results").innerHTML = rows.map((r, i) => {
    const p = r.person, c = p.company, drafted = !!S.drafts[p.id];
    return `<div class="person">
      <div class="rank">${i + 1}</div>${avatar(p.name)}
      <div><div class="pname"><a href="javascript:void 0" data-open="${p.id}">${esc(p.name)}</a></div>
        <div class="prole">${esc(p.role)} · <b>${esc(c.name)}</b>${c.city ? ` · ${esc(c.city)}` : ""}</div>
        <div class="muted small">${esc(c.focus || "")}</div>
        <ul class="reasons">${r.reasons.slice(0, 3).map((x) => `<li><span class="ic">${REASON_ICON[x.kind] || "•"}</span>${esc(x.text)}</li>`).join("")}</ul></div>
      <div class="scorebox">${ring(r.score, r.label)}${emailBadge(p.email.status, p.email.confidence)}
        <div class="row"><button class="btn sm ghost" data-open="${p.id}">Profile</button>
        <button class="btn sm ${drafted ? "" : "primary"}" data-draft="${p.id}">${drafted ? "Open draft" : "Draft email"}</button></div></div>
    </div>`;
  }).join("");
  $("#results").onclick = (e) => {
    const o = e.target.closest("[data-open]"), d = e.target.closest("[data-draft]");
    if (o) openPerson(+o.dataset.open); else if (d) startDraft(+d.dataset.draft);
  };
}

/* ------------------------------------------------------------------ profile drawer */
function closeDrawer() { $("#drawer").classList.remove("open"); $("#scrim").classList.remove("open"); }
$("#scrim").onclick = closeDrawer;
document.addEventListener("keydown", (e) => e.key === "Escape" && closeDrawer());
async function openPerson(pid) {
  const hit = (S.results || []).find((r) => r.person.id === pid);
  const p = hit ? hit.person : await api(`/api/people/${pid}`);
  const c = p.company, e = p.email;
  const ev = p.evidence || {};
  $("#drawer-body").innerHTML = `
    <div class="row" style="justify-content:space-between"><span class="muted small">Profile</span><button class="btn ghost sm" id="dclose">Close ✕</button></div>
    <div class="row" style="margin-top:10px;gap:16px">${avatar(p.name, "lg")}<div><h1 style="font-size:22px">${esc(p.name)}</h1>
      <div class="ink2">${esc(p.role)} · <b>${esc(c.name)}</b></div>
      <div class="small" style="margin-top:4px">Source: <a href="${esc(p.source)}" target="_blank" rel="noopener">${p.source_kind === "wikipedia" ? "Wikipedia" : "Company page"}</a>
        ${p.source_kind === "curated" ? (p.verified ? ` <span class="badge green">name found on source page</span>` : ` <span class="badge amber">not yet confirmed</span>`) : ""}</div></div></div>
    ${hit ? `<div class="sec"><h3>Why they are relevant to you · ${hit.score}/100</h3><ul class="reasons">${hit.reasons.map((x) => `<li><span class="ic">${REASON_ICON[x.kind] || "•"}</span>${esc(x.text)} <span class="muted small">+${x.w}</span></li>`).join("")}</ul></div>` : ""}
    <div class="sec"><h3>Background</h3>
      <div class="kv"><div class="k">Education</div><div>${p.education.length ? p.education.map(esc).join(", ") : `<span class="muted">Not in our sources</span>`}</div>
      <div class="k">Before ${esc(c.name)}</div><div>${p.past_companies.length ? p.past_companies.map(esc).join(", ") : `<span class="muted">Not in our sources</span>`}</div></div>
      ${(ev.education || []).concat(ev.past || []).slice(0, 3).map((q) => `<div class="quote">“${esc(q)}”</div>`).join("")}
      ${p.bio ? `<p class="ink2" style="margin-top:10px">${esc(p.bio)}</p>` : ""}
    </div>
    <div class="sec"><h3>The startup</h3>
      <div class="card" style="padding:14px"><b>${esc(c.name)}</b> <span class="muted">· ${esc(c.focus || "")}</span>
        <p class="ink2" style="margin:8px 0">${esc(c.description)}</p>
        <div class="kv"><div class="k">HQ</div><div>${esc(c.city || c.hq || "—")}</div><div class="k">Founded</div><div>${esc(c.founded || "—")}</div>
        <div class="k">Website</div><div><a href="https://${esc(c.domain)}" target="_blank" rel="noopener">${esc(c.domain)}</a></div>
        <div class="k">Why it's on our list</div><div class="ink2">${esc(c.why)}</div></div>
        <div class="chips" style="margin-top:10px">${c.sectors.map((s) => `<span class="chip">${esc(s)}</span>`).join("")}</div></div>
    </div>
    <div class="sec"><h3>Email</h3>
      <div class="row"><b style="font-size:15px">${esc(e.best || "—")}</b>${emailBadge(e.status, e.confidence)}
        <span class="meter"><i style="width:${Math.round((e.confidence || 0) * 100)}%"></i></span><span class="small muted">${Math.round((e.confidence || 0) * 100)}%</span></div>
      <ol class="trail">${(e.trail || []).map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
      ${(e.candidates || []).length ? `<table style="margin-top:10px"><tr><th>Candidate</th><th>Pattern</th><th>Confidence</th></tr>${e.candidates.map((x) => `<tr><td>${esc(x.email)}</td><td class="muted">${esc(x.pattern)}@</td><td>${Math.round((x.confidence || 0) * 100)}%</td></tr>`).join("")}</table>` : ""}
    </div>
    <div class="row" style="margin-top:24px"><button class="btn primary" id="ddraft">${S.drafts[pid] ? "Open draft" : "Draft email"}</button></div>`;
  $("#dclose").onclick = closeDrawer;
  $("#ddraft").onclick = () => { closeDrawer(); startDraft(pid); };
  $("#drawer").classList.add("open"); $("#scrim").classList.add("open"); $("#drawer").scrollTop = 0;
}

/* ------------------------------------------------------------------ step 3: review & send */
async function startDraft(pid, tone = "concise") {
  if (!S.drafts[pid]) {
    toast("Writing the draft…");
    const r = await api("/api/draft", { profile: profileForApi(), person_id: pid, tone });
    const hit = (S.results || []).find((x) => x.person.id === pid);
    const person = hit ? hit.person : await api(`/api/people/${pid}`);
    S.drafts[pid] = { pid, name: person.name, company: person.company.name, role: person.role, ...r, edited: false, updated: Date.now() };
    S.tracker[pid] = S.tracker[pid] || { status: "Drafted", created: Date.now(), notes: "" };
  }
  S.current = pid; save(); location.hash = "#/emails";
}
function renderEmails() {
  const list = Object.values(S.drafts).sort((a, b) => b.updated - a.updated);
  if (!list.length) {
    $("#app").innerHTML = `<div class="page-head"><div><h1>Review &amp; send</h1></div></div><div class="card empty"><div class="big">No drafts yet</div><p>Pick founders in step 2 and click "Draft email".</p><a class="btn primary" href="#/people">Find people</a></div>`;
    return;
  }
  if (!S.drafts[S.current]) S.current = list[0].pid;
  const d = S.drafts[S.current], tr = S.tracker[d.pid] || {};
  const me = selfEmail();
  $("#app").innerHTML = `
    <div class="page-head"><div><h1>Review &amp; send</h1><p>Edit freely. Anything you add that we can't find in your CV or the founder's record gets flagged so the email stays true.</p></div></div>
    <div class="composer">
      <div class="card queue">${list.map((x) => `<div class="qitem ${x.pid === d.pid ? "on" : ""}" data-q="${x.pid}">${avatar(x.name)}<div style="min-width:0"><div style="font-weight:600">${esc(x.name)}</div><div class="muted small">${esc(x.company)} · ${esc((S.tracker[x.pid] || {}).status || "Drafted")}</div></div></div>`).join("")}</div>
      <div class="card editor stack">
        <div class="to"><span class="muted">To</span><b>${esc(d.name)}</b>&lt;${esc(d.to || "no address")}&gt; ${emailBadge(d.email_status, d.email_confidence)}
          <span class="spacer"></span><span class="badge blue" title="Send test delivers only to the address configured on the server (SELF_EMAIL). Open in mail app drafts it to your own email from step 1.">Test send → ${esc(testTarget())}</span></div>
        <label class="field">Subject<input type="text" id="subj" value="${esc(d.subject)}"></label>
        <div class="row"><span class="muted small">Tone</span><div class="seg">${["concise", "warm", "formal"].map((t) => `<button data-tone="${t}" class="${d.tone === t ? "on" : ""}">${t[0].toUpperCase() + t.slice(1)}</button>`).join("")}</div>
          <span class="spacer"></span><span class="muted small" id="wc">${d.body.split(/\s+/).length} words</span></div>
        <textarea id="body">${esc(d.body)}</textarea>
        <div id="flags" class="stack" style="gap:6px"></div>
        <div class="row">
          <button class="btn primary" id="send">Send test copy</button>
          <a class="btn" id="mailto">Open in mail app</a>
          <button class="btn" id="copy">Copy</button>
          <span class="spacer"></span>
          <select id="status" style="width:auto">${STATUSES.map((s) => `<option ${tr.status === s ? "selected" : ""}>${s}</option>`).join("")}</select>
          <button class="btn ghost" id="del" title="Delete draft">🗑</button>
        </div>
        <div class="muted small" id="sendinfo">${d.test_sent_at ? `Test copy sent on ${new Date(d.test_sent_at).toLocaleString()}.` : ""}</div>
        <div><h3 style="margin-top:6px">Built from these facts</h3><div class="ground">${(d.grounding || []).map((g) => `<div class="g">${esc(g.fact)}<small>${/^https?:/.test(g.source) ? `<a href="${esc(g.source)}" target="_blank" rel="noopener">${esc(g.source)}</a>` : esc(g.source)}</small></div>`).join("")}</div></div>
      </div>
    </div>`;
  const setMailto = () => { $("#mailto").href = `mailto:${encodeURIComponent(me)}?subject=${encodeURIComponent("[TEST] " + d.subject)}&body=${encodeURIComponent(d.body)}`; };
  setMailto();
  let t;
  const check = async () => {
    try {
      const r = await api("/api/draft/check", { profile: profileForApi(), person_id: d.pid, body: d.body });
      $("#flags").innerHTML = r.flags.map((f) => `<div class="warn">⚠ ${esc(f)}</div>`).join("");
    } catch { /* checking is best-effort */ }
  };
  if (d.edited) check();
  $("#body").oninput = (e) => { d.body = e.target.value; d.edited = true; d.updated = Date.now(); $("#wc").textContent = `${d.body.split(/\s+/).length} words`; setMailto(); save(); clearTimeout(t); t = setTimeout(check, 600); };
  $("#subj").oninput = (e) => { d.subject = e.target.value; d.edited = true; setMailto(); save(); };
  $$(".qitem").forEach((q) => (q.onclick = () => { S.current = +q.dataset.q; save(); renderEmails(); }));
  $$("[data-tone]").forEach((b) => (b.onclick = async () => {
    if (d.edited && !confirm("Rewrite the draft in this tone? Your edits will be replaced.")) return;
    const r = await api("/api/draft", { profile: profileForApi(), person_id: d.pid, tone: b.dataset.tone });
    Object.assign(d, r, { edited: false, updated: Date.now() }); save(); renderEmails();
  }));
  $("#copy").onclick = async () => { await navigator.clipboard.writeText(`Subject: ${d.subject}\n\n${d.body}`); toast("Copied"); };
  $("#status").onchange = (e) => setStatus(d.pid, e.target.value);
  $("#del").onclick = () => { if (confirm("Delete this draft?")) { delete S.drafts[d.pid]; if (S.tracker[d.pid]?.status === "Drafted") delete S.tracker[d.pid]; save(); renderEmails(); } };
  $("#send").onclick = async () => {
    const b = $("#send"); b.disabled = true; b.innerHTML = `<span class="spinner"></span> Sending`;
    try {
      const r = await api("/api/send-test", { subject: d.subject, body: d.body, person_id: d.pid });
      d.test_sent_at = Date.now(); save(); toast(`Test copy delivered to ${r.delivered_to}`);
      $("#sendinfo").textContent = `Test copy sent on ${new Date(d.test_sent_at).toLocaleString()}.`;
    } catch (e) { toast(e.message, 6000); }
    b.disabled = false; b.textContent = "Send test copy";
  };
}
function setStatus(pid, status) {
  const tr = S.tracker[pid] = S.tracker[pid] || { created: Date.now(), notes: "" };
  tr.status = status; tr.history = (tr.history || []).concat([{ status, at: Date.now() }]);
  if (status === "Sent" && !tr.sent_at) tr.sent_at = Date.now();
  if (["Replied", "Meeting booked"].includes(status) && !tr.replied_at) tr.replied_at = Date.now();
  save(); toast(`Marked as ${status}`);
}

/* ------------------------------------------------------------------ step 4: tracker */
const DAY = 86400000;
function renderTracker() {
  const ids = [...new Set([...Object.keys(S.tracker), ...Object.keys(S.drafts)])].map(Number);
  const rows = ids.map((id) => ({ id, d: S.drafts[id] || {}, t: S.tracker[id] || { status: "Drafted" } }));
  const n = (s) => rows.filter((r) => r.t.status === s).length;
  const sent = rows.filter((r) => r.t.sent_at).length, replies = n("Replied") + n("Meeting booked");
  $("#app").innerHTML = `
    <div class="page-head"><div><h1>Track outreach</h1><p>Who you contacted and what happened next. Follow-ups fall due 5 days after sending.</p></div>
      <button class="btn" id="csv" ${rows.length ? "" : "disabled"}>Export CSV</button></div>
    <div class="stats">
      <div class="card stat"><b>${n("Drafted")}</b><span>Drafted</span></div>
      <div class="card stat"><b>${sent}</b><span>Sent</span></div>
      <div class="card stat"><b>${replies}</b><span>Replied</span></div>
      <div class="card stat"><b>${n("Meeting booked")}</b><span>Meetings</span></div>
      <div class="card stat"><b>${sent ? Math.round((100 * replies) / sent) : 0}%</b><span>Reply rate</span></div>
    </div>
    ${rows.length ? `<div class="card list-card"><table><tr><th>Founder</th><th>Status</th><th>Sent</th><th>Follow-up</th><th>Notes</th><th></th></tr>
      ${rows.sort((a, b) => (b.t.sent_at || b.t.created || 0) - (a.t.sent_at || a.t.created || 0)).map(({ id, d, t }) => {
        const due = t.sent_at && t.status === "Sent" ? t.sent_at + 5 * DAY : null;
        const left = due ? Math.ceil((due - Date.now()) / DAY) : null;
        return `<tr><td><div style="font-weight:600">${esc(d.name || "#" + id)}</div><div class="muted small">${esc(d.company || "")}</div></td>
          <td><select data-st="${id}" style="width:auto">${STATUSES.map((s) => `<option ${t.status === s ? "selected" : ""}>${s}</option>`).join("")}</select></td>
          <td>${t.sent_at ? new Date(t.sent_at).toLocaleDateString() : `<span class="muted">—</span>`}</td>
          <td>${due ? (left < 0 ? `<span class="overdue">Overdue ${-left}d</span>` : `Due in ${left}d`) : `<span class="muted">—</span>`}</td>
          <td><input type="text" data-note="${id}" value="${esc(t.notes || "")}" placeholder="Add a note"></td>
          <td>${S.drafts[id] ? `<button class="btn sm ghost" data-edit="${id}">Draft</button>` : ""}</td></tr>`;
      }).join("")}</table></div>` : `<div class="card empty"><div class="big">Nothing to track yet</div><p>Drafts you create show up here.</p></div>`}`;
  $("#app").onchange = (e) => { if (e.target.dataset.st) { setStatus(+e.target.dataset.st, e.target.value); renderTracker(); } };
  $("#app").oninput = (e) => { if (e.target.dataset.note) { const id = +e.target.dataset.note; (S.tracker[id] = S.tracker[id] || { status: "Drafted" }).notes = e.target.value; save(); } };
  $("#app").onclick = (e) => { if (e.target.dataset.edit) { S.current = +e.target.dataset.edit; save(); location.hash = "#/emails"; } };
  if ($("#csv")) $("#csv").onclick = () => {
    const lines = [["Founder", "Company", "Email", "Status", "Sent", "Notes"]].concat(rows.map(({ id, d, t }) => [d.name || id, d.company || "", d.to || "", t.status, t.sent_at ? new Date(t.sent_at).toISOString().slice(0, 10) : "", t.notes || ""]));
    const csv = lines.map((l) => l.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "outreach.csv"; a.click();
  };
}

/* ------------------------------------------------------------------ the database */
async function renderData() {
  $("#app").innerHTML = `<div class="loading"><span class="spinner"></span> Loading the database…</div>`;
  const [cos, h] = await Promise.all([api("/api/companies"), api("/api/health")]);
  const st = h.db, es = st.email_status || {};
  $("#app").innerHTML = `
    <div class="page-head"><div><h1>The database</h1><p>Indian startups I would want to work at, with their founders. Sourced from Wikipedia/Wikidata APIs and the startups' own sites (robots.txt respected), plus a few hand-added founders that are kept only if their name appears on the cited page.</p></div></div>
    <div class="stats">
      <div class="card stat"><b>${st.startups}</b><span>Startups</span></div>
      <div class="card stat"><b>${st.founders}</b><span>Founders</span></div>
      <div class="card stat"><b>${(es.published || 0) + (es.pattern_from_published || 0) + (es.smtp_verified || 0)}</b><span>Emails confirmed from sources</span></div>
      <div class="card stat"><b>${es.pattern_guess || 0}</b><span>Pattern guesses (MX valid)</span></div>
      <div class="card stat"><b>${st.with_education}</b><span>Founders with known education</span></div>
    </div>
    <div class="filters"><input type="search" id="dq" placeholder="Filter startups"><span class="muted small">Built ${esc(st.built_at || "")} · embeddings: ${esc(h.embeddings)}</span></div>
    <div class="card list-card"><table id="dt"></table></div>`;
  const draw = (q) => {
    const rows = cos.filter((c) => !q || JSON.stringify(c).toLowerCase().includes(q.toLowerCase()));
    $("#dt").innerHTML = `<tr><th>Startup</th><th>Sectors</th><th>Founders and email status</th><th>Published inboxes</th></tr>` + rows.map((c) => `
      <tr><td style="min-width:190px"><b>${esc(c.name)}</b>${c.wiki_url ? ` <a class="small" href="${esc(c.wiki_url)}" target="_blank" rel="noopener">wiki</a>` : ""}<div class="muted small">${esc(c.focus || "")}</div><div class="small">${esc(c.city || "")}${c.founded ? " · est. " + esc(c.founded) : ""} · <a href="https://${esc(c.domain)}" target="_blank" rel="noopener">${esc(c.domain)}</a></div></td>
      <td><div class="chips">${c.sectors.map((s) => `<span class="chip">${esc(s)}</span>`).join("")}</div></td>
      <td>${c.founders.map((f) => `<div class="row" style="gap:6px;margin-bottom:4px"><a href="javascript:void 0" data-open="${f.id}">${esc(f.name)}</a><span class="muted small">${esc(f.role)}</span>${emailBadge(f.email_status, f.email_confidence)}${f.source_kind === "curated" ? `<span class="badge ${f.verified ? "green" : "amber"}">${f.verified ? "curated ✓" : "curated"}</span>` : ""}</div>`).join("")}</td>
      <td class="small ink2">${((c.published_emails || {}).role || []).slice(0, 3).map(esc).join("<br>") || `<span class="muted">—</span>`}</td></tr>`).join("");
  };
  draw("");
  $("#dq").oninput = (e) => draw(e.target.value);
  $("#dt").onclick = (e) => { const o = e.target.closest("[data-open]"); if (o) openPerson(+o.dataset.open); };
}

/* ------------------------------------------------------------------ boot */
(async function boot() {
  try {
    S.options = await api("/api/options");
    $("#db-stats").textContent = `${S.options.stats.startups} startups · ${S.options.stats.founders} founders`;
  } catch (e) { toast("Could not reach the server: " + e.message, 6000); }
  updateNav(); route();
})();
