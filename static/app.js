const $ = (s) => document.querySelector(s);
const AGENTS = [
  ["intake", "Intake Agent", "Gemini + code"],
  ["reconcile", "Reconciliation Agent", "Code + Gemini for ties"],
  ["risk", "Risk & Rules Agent", "Rules + Gemini"],
  ["followup", "Vendor Follow-up Agent", "Gemini + code"],
  ["supervisor", "Supervisor / Critic", "Code checks + Gemini"],
];
let job = null, selected = null, t0 = 0, timer = null;

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function inr(n) {
  const neg = n < 0; let s = Math.round(Math.abs(n)).toString();
  if (s.length > 3) s = s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3);
  return (neg ? "-₹" : "₹") + s;
}
const lakh = (n) => n >= 100000 ? "₹" + (n / 100000).toFixed(2) + "L" : inr(n);
const time = (iso) => new Date(iso).toLocaleTimeString("en-IN", { hour12: false });

async function init() {
  const c = await (await fetch("/api/config")).json();
  $("#client").textContent = `${c.buyer.name} · ${c.buyer.gstin}`;
  const m = $("#mode");
  m.textContent = c.gemini ? `Vertex AI · ${c.model}` : "Demo-safe mode (no AI calls)";
  if (!c.gemini) m.classList.add("warn");
  resetPipeline();
  const id = new URLSearchParams(location.search).get("job");
  if (id) {  // shareable link to a saved run: replay its trace and results
    const r = await fetch(`/api/jobs/${encodeURIComponent(id)}`);
    if (!r.ok) return;
    const saved = await r.json();
    $("#log").innerHTML = "";
    saved.trace.forEach((ev) => onEvent(ev));
    job = saved; render();
  }
}

function resetPipeline() {
  $("#pipeline").innerHTML = AGENTS.map(([k, n, u], i) =>
    `<li class="agent" id="ag-${k}"><div class="n">Agent ${i + 1}</div><div class="name">${n}</div><div class="uses">${u}</div><span class="st">waiting</span></li>`).join("");
}

function logLine(ev) {
  const cls = ev.level === "warn" ? "warn" : ev.level === "error" ? "err" : "";
  const name = (AGENTS.find((a) => a[0] === ev.agent) || [, "system"])[1];
  const d = document.createElement("div");
  d.className = cls;
  d.innerHTML = `<span class="t">${time(ev.t)}</span> <span class="ag">[${esc(name)}]</span> ${esc(ev.msg)}${ev.ms != null ? ` <span class="t">(${(ev.ms / 1000).toFixed(1)}s)</span>` : ""}`;
  $("#log").appendChild(d);
  $("#log").scrollTop = 1e9;
}

function onEvent(ev) {
  if (ev.type === "job") return;
  if (ev.type === "result" || ev.type === "error") {
    clearInterval(timer);
    if (ev.type === "error") { logLine({ t: new Date().toISOString(), level: "error", msg: ev.job.error || "Run failed" }); return; }
    job = ev.job; render(); history.replaceState(null, "", `?job=${job.id}`); return;
  }
  const el = ev.agent && $(`#ag-${ev.agent}`);
  if (el && ev.kind === "start") { el.className = "agent running"; el.querySelector(".st").textContent = "running"; }
  if (el && ev.kind === "done") { el.className = "agent done"; el.querySelector(".st").textContent = `✓ ${(ev.ms / 1000).toFixed(1)}s`; }
  logLine(ev);
}

async function run(form) {
  job = null; selected = null;
  $("#results").hidden = true; $("#log").innerHTML = ""; resetPipeline();
  document.querySelectorAll(".run button").forEach((b) => (b.disabled = true));
  t0 = Date.now(); timer = setInterval(() => ($("#elapsed").textContent = ((Date.now() - t0) / 1000).toFixed(1) + "s"), 100);
  try {
    const res = await fetch("/api/run", { method: "POST", body: form });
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

function render() {
  const t = job.totals, d = job.deadlines;
  $("#results").hidden = false;
  const passed = job.checks.filter((c) => c.ok).length;
  $("#kpis").innerHTML = [
    ["risk", lakh(t.at_risk), `ITC at risk of ${lakh(t.itc_books)} booked`],
    ["", t.vendors, "vendors to chase"],
    ["deadline", `${d.days_to_3b} days`, `to GSTR-3B (${d.period_label}, due ${new Date(d.gstr3b_due).toLocaleDateString("en-IN", { day: "numeric", month: "short" })})`],
    ["", `${t.matched}/${t.invoices_books}`, "invoices matched to GSTR-2B"],
    ["", `${passed}/${job.checks.length}`, "critic checks passed"],
  ].map(([c, v, l]) => `<div class="kpi ${c}"><div class="v">${esc(v)}</div><div class="l">${esc(l)}</div></div>`).join("");

  $("#headline").textContent = job.summary.headline;
  $("#bullets").innerHTML = job.summary.bullets.map((b) => `<li>${esc(b)}</li>`).join("");
  $("#briefBy").textContent = job.summary.by === "gemini" ? "Gemini" : "Template";
  $("#briefBy").className = "tag" + (job.summary.by === "gemini" ? "" : " tpl");
  $("#checkScore").textContent = `(${passed}/${job.checks.length} passed)`;
  $("#checks").innerHTML = job.checks.map((c) => `<li class="${c.ok ? "ok" : "bad"}">${esc(c.check)} <span class="muted">· ${esc(c.detail)}</span></li>`).join("");

  renderIssues(); renderVendors(); renderAudit();
}

function renderIssues() {
  const review = new Map(job.review.map((r) => [r.issue_id, r.reasons]));
  const rows = [...job.issues].sort((a, b) => b.at_risk - a.at_risk);
  $("#issues tbody").innerHTML = rows.map((i) => `<tr>
    <td><b>${esc(i.vendor_name)}</b><div class="sub mono">${esc(i.gstin)}</div></td>
    <td class="mono">${esc(i.invoice_no)}${i.invoice_no_2b && i.invoice_no_2b !== i.invoice_no ? `<div class="sub">2B: ${esc(i.invoice_no_2b)}</div>` : ""}</td>
    <td>${esc(i.cause_label)}</td>
    <td class="num">${i.at_risk ? inr(i.at_risk) : "–"}</td>
    <td><span class="sev ${i.severity}">${i.severity}</span></td>
    <td><span class="ims ${esc(i.ims_action)}">${esc(i.ims_action)}</span>${i.ims_approved ? ' <span class="st-approved">✓</span>' : ""}
      ${i.ims_action !== i.ims_rule_action ? `<div class="flag">AI changed from ${esc(i.ims_rule_action)}</div>` : ""}</td>
    <td class="why">${esc(i.explanation)}${review.has(i.id) ? `<div class="flag">Review: ${esc(review.get(i.id).join("; "))}</div>` : ""}</td>
  </tr>`).join("");
  const done = job.issues.every((i) => !["Accept", "Reject", "Pending"].includes(i.ims_action) || i.ims_approved);
  $("#approveIms").disabled = done;
  $("#approveIms").textContent = done ? "IMS actions approved ✓" : "Approve suggested IMS actions";
}

function renderVendors() {
  if (!selected && job.vendors.length) selected = job.vendors[0].gstin;
  $("#vlist").innerHTML = job.vendors.map((v) => `<li data-g="${v.gstin}" class="${v.gstin === selected ? "sel" : ""}">
    <div class="vn">${esc(v.vendor_name)}</div>
    <div class="vr"><span>${v.invoice_ids.length} invoice${v.invoice_ids.length > 1 ? "s" : ""} · ${v.language === "hi" ? "हिंदी" : "English"}</span><span class="amt">${inr(v.at_risk)}</span></div>
    <div class="vr"><span>${esc(v.state)}</span><span class="${v.status === "approved" ? "st-approved" : ""}">${v.status === "approved" ? "Approved ✓" : "Awaiting approval"}</span></div>
  </li>`).join("");
  document.querySelectorAll("#vlist li").forEach((li) => (li.onclick = () => { selected = li.dataset.g; renderVendors(); }));
  const v = job.vendors.find((x) => x.gstin === selected);
  if (!v) { $("#vdetail").innerHTML = '<p class="muted">No vendor follow-ups needed.</p>'; return; }
  const approved = v.status === "approved";
  $("#vdetail").innerHTML = `
    <div class="vh"><div><b>${esc(v.vendor_name)}</b> <span class="muted mono">${esc(v.gstin)}</span><div class="muted">${inr(v.at_risk)} ITC at risk · drafted by ${v.draft.drafted_by === "gemini" ? "Gemini" : "template"}</div></div>
      <div class="lang"><button data-l="en" class="${v.language === "en" ? "on" : ""}">English</button><button data-l="hi" class="${v.language === "hi" ? "on" : ""}">हिंदी</button></div></div>
    <div class="wa"><textarea id="waText" ${approved ? "readonly" : ""} lang="${v.language}">${esc(v.draft.whatsapp)}</textarea></div>
    <div class="email"><b>Email subject:</b> ${esc(v.draft.email_subject)}</div>
    <div class="vfoot"><span class="muted">${approved ? `Approved ${time(v.approved_at)}; queued for WhatsApp/email (prototype does not send)` : "You can edit the text before approving."}</span>
      <button id="approveV" class="btn ${approved ? "ok" : "primary"}" ${approved ? "disabled" : ""}>${approved ? "Approved ✓" : "Approve & queue message"}</button></div>`;
  document.querySelectorAll(".lang button").forEach((b) => (b.onclick = () => redraft(v, b.dataset.l)));
  if (!approved) $("#approveV").onclick = () => approve(v);
}

function renderAudit() {
  $("#audit").innerHTML = [...job.audit].reverse().map((a) =>
    `<li><span class="muted">${time(a.t)}</span> <span class="who">${esc(a.actor)}</span> ${esc(a.action.replace(/_/g, " "))}: ${esc(a.detail)}</li>`).join("");
}

async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || r.statusText);
  return r.json();
}

async function approve(v) {
  $("#approveV").disabled = true;
  const r = await post(`/api/jobs/${job.id}/vendors/${v.gstin}/approve`, { whatsapp: $("#waText").value });
  Object.assign(v, r.vendor); job.audit = r.audit; renderVendors(); renderAudit();
}

async function redraft(v, lang) {
  if (lang === v.language || v.status === "approved") return;
  $("#waText").value = lang === "hi" ? "मसौदा तैयार हो रहा है…" : "Drafting…";
  try {
    const r = await post(`/api/jobs/${job.id}/vendors/${v.gstin}/redraft`, { lang });
    Object.assign(v, r.vendor); job.audit = r.audit;
  } catch (e) { alert(e.message); }
  renderVendors(); renderAudit();
}

$("#approveIms").onclick = async () => {
  $("#approveIms").disabled = true;
  const r = await post(`/api/jobs/${job.id}/ims/approve`);
  job.issues = r.issues; job.audit = r.audit; renderIssues(); renderAudit();
};

function updateUploadBtn() { $("#runUpload").disabled = !($("#books").files.length && $("#g2b").files.length); }
for (const id of ["#books", "#g2b"]) {
  $(id).onchange = (e) => {
    const lbl = e.target.parentElement; const f = e.target.files[0];
    lbl.classList.toggle("has", !!f); if (f) lbl.querySelector("span").textContent = f.name;
    updateUploadBtn();
  };
}
$("#runSample").onclick = () => { const f = new FormData(); f.append("use_sample", "1"); run(f); };
$("#runUpload").onclick = () => { const f = new FormData(); f.append("books", $("#books").files[0]); f.append("gstr2b", $("#g2b").files[0]); run(f); };
init();
