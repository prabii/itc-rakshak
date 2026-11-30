import { currentUser, authFetch, logOut } from "/static/js/auth.js";

const $ = (s) => document.querySelector(s);
const AGENTS = [
  ["intake", "Intake", "Gemini + code"],
  ["reconcile", "Reconciliation", "Code, Gemini for ties"],
  ["risk", "Risk & Rules", "Rules + Gemini"],
  ["followup", "Vendor follow-up", "Gemini + code"],
  ["supervisor", "Supervisor", "Code checks + Gemini"],
];
let job = null, selected = null, t0 = 0, timer = null;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const inr = (n) => { let s = Math.round(Math.abs(n)).toString(); if (s.length > 3) s = s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3); return (n < 0 ? "-₹" : "₹") + s; };
const lakh = (n) => n >= 100000 ? "₹" + (n / 100000).toFixed(2) + "L" : inr(n);
const time = (iso) => new Date(iso).toLocaleTimeString("en-IN", { hour12: false });

// ---- sign-in gate ----
const user = await currentUser();
if (!user) location.replace("/login?next=" + encodeURIComponent(location.pathname + location.search));
$("#gate").hidden = true;
$("#user").textContent = user.displayName || user.email;
$("#signout").onclick = async () => { await logOut(); location.replace("/"); };

async function api(url, opts) {
  const r = await authFetch(url, opts);
  if (r.status === 401) { location.replace("/login?next=/app"); throw new Error("signed out"); }
  return r;
}
async function post(url, body) {
  const r = await api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
  return r.json();
}

// ---- trace ----
function resetPipeline() {
  $("#pipeline").innerHTML = AGENTS.map(([k, n, u], i) =>
    `<li class="agent" id="ag-${k}"><div class="n">Agent ${i + 1}</div><div class="name">${n}</div><div class="uses">${u}</div><span class="st">waiting</span></li>`).join("");
}
function logLine(ev) {
  const cls = ev.level === "warn" ? "warn" : ev.level === "error" ? "err" : "";
  const name = (AGENTS.find((a) => a[0] === ev.agent) || [, "System"])[1];
  const p = document.createElement("p");
  p.className = cls;
  p.innerHTML = `<span class="t">${time(ev.t)}</span> <span class="ag">${esc(name)}</span> ${esc(ev.msg)}${ev.ms != null ? ` <span class="t">${(ev.ms / 1000).toFixed(1)} s</span>` : ""}`;
  $("#log").appendChild(p);
  $("#log").scrollTop = 1e9;
}
function onEvent(ev) {
  if (ev.type === "job") return;
  if (ev.type === "result" || ev.type === "error") {
    clearInterval(timer);
    if (ev.type === "error") { logLine({ t: new Date().toISOString(), level: "error", msg: ev.job.error || "Run failed" }); return; }
    job = ev.job; render(); history.replaceState(null, "", `/app?job=${job.id}`); loadRecent(); return;
  }
  const el = ev.agent && $(`#ag-${ev.agent}`);
  if (el && ev.kind === "start") { el.className = "agent running"; el.querySelector(".st").textContent = "running"; }
  if (el && ev.kind === "done") { el.className = "agent done"; el.querySelector(".st").textContent = `✓ ${(ev.ms / 1000).toFixed(1)} s`; }
  logLine(ev);
}

async function run(form) {
  job = null; selected = null;
  $("#results").hidden = true; $("#log").innerHTML = ""; resetPipeline();
  document.querySelectorAll(".run button").forEach((b) => (b.disabled = true));
  t0 = Date.now(); timer = setInterval(() => ($("#elapsed").textContent = ((Date.now() - t0) / 1000).toFixed(1) + " s"), 100);
  try {
    const res = await api("/api/run", { method: "POST", body: form });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.statusText);
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n")) >= 0) { const line = buf.slice(0, i); buf = buf.slice(i + 1); if (line.trim()) onEvent(JSON.parse(line)); }
    }
  } catch (e) {
    clearInterval(timer);
    logLine({ t: new Date().toISOString(), level: "error", msg: e.message });
  } finally {
    $("#runSample").disabled = false; updateUploadBtn();
  }
}

// ---- results ----
function render() {
  const t = job.totals, d = job.deadlines;
  $("#results").hidden = false;
  const passed = job.checks.filter((c) => c.ok).length;
  $("#kpis").innerHTML = [
    ["risk", lakh(t.at_risk), `input tax credit at risk, of ${lakh(t.itc_books)} booked`],
    ["", t.vendors, "vendors to chase"],
    ["deadline", `${d.days_to_3b} days`, `to GSTR-3B for ${d.period_label}`],
    ["", `${t.matched}/${t.invoices_books}`, "invoices matched to GSTR-2B"],
    ["", `${passed}/${job.checks.length}`, "critic checks passed"],
  ].map(([c, v, l]) => `<div class="kpi ${c}"><div class="v">${esc(v)}</div><div class="l">${esc(l)}</div></div>`).join("");
  $("#headline").textContent = job.summary.headline;
  $("#bullets").innerHTML = job.summary.bullets.map((b) => `<li>${esc(b)}</li>`).join("");
  $("#briefBy").textContent = job.summary.by === "gemini" ? "Written by Gemini, checked by code" : "Template briefing";
  $("#checkScore").textContent = `(${passed} of ${job.checks.length} passed)`;
  $("#checks").innerHTML = job.checks.map((c) => `<li class="${c.ok ? "ok" : "bad"}">${esc(c.check)} <span class="muted">· ${esc(c.detail)}</span></li>`).join("");
  renderIssues(); renderVendors(); renderAudit();
}

function renderIssues() {
  const review = new Map(job.review.map((r) => [r.issue_id, r.reasons]));
  const rows = [...job.issues].sort((a, b) => b.at_risk - a.at_risk);
  $("#issues tbody").innerHTML = rows.map((i) => `<tr>
    <td><b>${esc(i.vendor_name)}</b><div class="sub">${esc(i.gstin)}</div></td>
    <td>${esc(i.invoice_no)}${i.invoice_no_2b && i.invoice_no_2b !== i.invoice_no ? `<div class="sub">2B: ${esc(i.invoice_no_2b)}</div>` : ""}</td>
    <td>${esc(i.cause_label)}</td>
    <td class="num">${i.at_risk ? inr(i.at_risk) : "–"}</td>
    <td><span class="sev ${i.severity}">${i.severity[0] + i.severity.slice(1).toLowerCase()}</span></td>
    <td><span class="ims ${esc(i.ims_action)}">${esc(i.ims_action)}</span>${i.ims_approved ? ' <span class="st-approved">✓</span>' : ""}
      ${i.ims_action !== i.ims_rule_action ? `<div class="flag">AI changed this from ${esc(i.ims_rule_action)}</div>` : ""}</td>
    <td class="why">${esc(i.explanation)}${review.has(i.id) ? `<div class="flag">Review: ${esc(review.get(i.id).join("; "))}</div>` : ""}</td>
  </tr>`).join("");
  const done = job.issues.every((i) => !["Accept", "Reject", "Pending"].includes(i.ims_action) || i.ims_approved);
  $("#approveIms").disabled = done;
  $("#approveIms").textContent = done ? "IMS actions approved ✓" : "Approve suggested IMS actions";
}

function renderVendors() {
  if (!selected && job.vendors.length) selected = job.vendors[0].gstin;
  $("#vlist").innerHTML = job.vendors.map((v) => `<li data-g="${v.gstin}" class="${v.gstin === selected ? "sel" : ""}" tabindex="0" role="button" aria-pressed="${v.gstin === selected}">
    <div class="vn">${esc(v.vendor_name)}</div>
    <div class="vr"><span>${v.invoice_ids.length} invoice${v.invoice_ids.length > 1 ? "s" : ""} · ${v.language === "hi" ? "हिंदी" : "English"}</span><span class="amt">${inr(v.at_risk)}</span></div>
    <div class="vr"><span>${esc(v.state)}</span><span class="${v.status === "approved" ? "st-approved" : ""}">${v.status === "approved" ? "Approved ✓" : "Awaiting approval"}</span></div>
  </li>`).join("");
  document.querySelectorAll("#vlist li").forEach((li) => {
    const pick = () => { selected = li.dataset.g; renderVendors(); };
    li.onclick = pick; li.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } };
  });
  const v = job.vendors.find((x) => x.gstin === selected);
  if (!v) { $("#vdetail").innerHTML = '<p class="muted">No vendor follow-ups needed.</p>'; return; }
  const approved = v.status === "approved";
  $("#vdetail").innerHTML = `
    <div class="vh"><div><b>${esc(v.vendor_name)}</b> <span class="muted">${esc(v.gstin)}</span><div class="muted">${inr(v.at_risk)} at risk · drafted by ${v.draft.drafted_by === "gemini" ? "Gemini" : "template"}</div></div>
      <div class="lang" role="group" aria-label="Message language"><button data-l="en" class="${v.language === "en" ? "on" : ""}">English</button><button data-l="hi" class="${v.language === "hi" ? "on" : ""}">हिंदी</button></div></div>
    <div class="wa"><label class="sr-only" for="waText">WhatsApp message</label><textarea id="waText" ${approved ? "readonly" : ""} lang="${v.language}">${esc(v.draft.whatsapp)}</textarea></div>
    <p class="email"><b>Email subject:</b> ${esc(v.draft.email_subject)}</p>
    <div class="vfoot"><span class="muted">${approved ? `Approved at ${time(v.approved_at)} and queued. The prototype does not send messages.` : "Edit the text if you like, then approve."}</span>
      <button id="approveV" class="btn ${approved ? "btn-ok" : "btn-primary"}" ${approved ? "disabled" : ""}>${approved ? "Approved ✓" : "Approve and queue"}</button></div>`;
  document.querySelectorAll(".lang button").forEach((b) => (b.onclick = () => redraft(v, b.dataset.l)));
  if (!approved) $("#approveV").onclick = () => approve(v);
}

function renderAudit() {
  $("#audit").innerHTML = [...job.audit].reverse().map((a) =>
    `<li><span class="muted">${time(a.t)}</span> <span class="who2">${esc(a.actor)}</span> ${esc(a.action.replace(/_/g, " "))}: ${esc(a.detail)}</li>`).join("");
}

async function approve(v) {
  $("#approveV").disabled = true;
  const r = await post(`/api/jobs/${job.id}/vendors/${v.gstin}/approve`, { whatsapp: $("#waText").value });
  Object.assign(v, r.vendor); job.audit = r.audit; renderVendors(); renderAudit();
}
async function redraft(v, lang) {
  if (lang === v.language || v.status === "approved") return;
  $("#waText").value = lang === "hi" ? "मसौदा तैयार हो रहा है…" : "Drafting…";
  try { const r = await post(`/api/jobs/${job.id}/vendors/${v.gstin}/redraft`, { lang }); Object.assign(v, r.vendor); job.audit = r.audit; }
  catch (e) { alert(e.message); }
  renderVendors(); renderAudit();
}
$("#approveIms").onclick = async () => {
  $("#approveIms").disabled = true;
  const r = await post(`/api/jobs/${job.id}/ims/approve`);
  job.issues = r.issues; job.audit = r.audit; renderIssues(); renderAudit();
};

// ---- recent runs ----
async function loadRecent() {
  const r = await api("/api/jobs");
  const list = await r.json();
  $("#recent").innerHTML = list.length ? list.map((j) => `<li><a href="/app?job=${j.id}">${new Date(j.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })} · ${esc(j.trigger)}</a>
    <span class="muted num">${j.totals ? inr(j.totals.at_risk) + " at risk" : "failed"}</span></li>`).join("") : '<li class="muted">No runs yet.</li>';
}

// ---- inputs ----
function updateUploadBtn() { $("#runUpload").disabled = !($("#books").files.length && $("#g2b").files.length); }
for (const id of ["#books", "#g2b"]) {
  $(id).onchange = (e) => { const lbl = e.target.parentElement, f = e.target.files[0]; lbl.classList.toggle("has", !!f); if (f) lbl.querySelector("span").textContent = f.name; updateUploadBtn(); };
}
const sampleRun = () => { const f = new FormData(); f.append("use_sample", "1"); run(f); };
$("#runSample").onclick = sampleRun;
$("#runUpload").onclick = () => { const f = new FormData(); f.append("books", $("#books").files[0]); f.append("gstr2b", $("#g2b").files[0]); run(f); };

// ---- boot ----
const cfg = await (await fetch("/api/config")).json();
$("#client").textContent = `${cfg.buyer.name} · ${cfg.buyer.gstin}`;
$("#mode").textContent = cfg.gemini ? `Vertex AI · ${cfg.model}` : "Demo-safe mode, no AI calls";
if (!cfg.gemini) $("#mode").classList.add("warn");
resetPipeline();
loadRecent();
const q = new URLSearchParams(location.search);
if (q.get("job")) {
  const r = await api(`/api/jobs/${encodeURIComponent(q.get("job"))}`);
  if (r.ok) { const saved = await r.json(); $("#log").innerHTML = ""; saved.trace.forEach(onEvent); job = saved; render(); }
} else if (q.get("demo") === "1") {
  history.replaceState(null, "", "/app");
  sampleRun();
}
