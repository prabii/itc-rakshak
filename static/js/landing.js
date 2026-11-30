(() => {
  document.documentElement.classList.remove("no-js");
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- rupees, Indian grouping ----------
  const inr = (n) => {
    let s = Math.round(Math.abs(n)).toString();
    if (s.length > 3) s = s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3);
    return (n < 0 ? "-₹" : "₹") + s;
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // ---------- live fact: days to the next GSTR-3B (20th) ----------
  const today = new Date(); today.setHours(0, 0, 0, 0);
  let due = new Date(today.getFullYear(), today.getMonth(), 20);
  if (today > due) due = new Date(today.getFullYear(), today.getMonth() + 1, 20);
  const days = Math.round((due - today) / 864e5);
  $("#days-left").textContent = days === 0 ? "Today" : `${days} day${days === 1 ? "" : "s"}`;
  $("#days-left-note").textContent = `until GSTR-3B on ${due.toLocaleDateString("en-IN", { day: "numeric", month: "short" })}, counted from today`;

  // ---------- the matcher: same rules as the reconciliation agent ----------
  const key = (s) => String(s || "").toUpperCase().replace(/[^0-9A-Z]/g, "").replace(/(?<![0-9])0+(?=[0-9])/g, "");
  const lev = (a, b) => {
    const m = a.length, n = b.length, d = Array.from({ length: m + 1 }, (_, i) => [i, ...Array(n).fill(0)]);
    for (let j = 1; j <= n; j++) d[0][j] = j;
    for (let i = 1; i <= m; i++) for (let j = 1; j <= n; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return d[m][n];
  };
  const sim = (a, b) => (a || b ? 1 - lev(a, b) / Math.max(a.length, b.length) : 1);
  const days2 = (a, b) => Math.abs((new Date(a) - new Date(b)) / 864e5) || 0;
  const score = (b, g) => {
    const big = Math.max(b.taxable_value, g.taxable_value, 1);
    return 0.5 * sim(key(b.invoice_no), key(g.invoice_no)) + 0.35 * (1 - Math.min(Math.abs(b.taxable_value - g.taxable_value) / big, 1))
      + 0.15 * (1 - Math.min(days2(b.invoice_date, g.invoice_date) / 30, 1));
  };
  const D = window.DEMO;
  const fmtDate = (iso) => iso ? iso.split("-").reverse().join("-") : "";

  function match(raw) {
    const k = key(raw);
    if (!k) return null;
    const b = D.books.find((r) => key(r.invoice_no) === k);
    if (!b) {
      const best = D.gstr2b.map((g) => ({ g, s: sim(k, key(g.invoice_no)) })).sort((x, y) => y.s - x.s)[0];
      return { kind: "unknown", raw, best };
    }
    const exact = D.gstr2b.find((g) => g.gstin === b.gstin && key(g.invoice_no) === k);
    if (exact) {
      const diff = b.itc - exact.itc;
      if (Math.abs(diff) <= 10) return { kind: "matched", b, g: exact, normalised: exact.invoice_no !== b.invoice_no };
      const cause = exact.amended ? "amended" : Math.abs(b.rate - exact.rate) >= 0.5 ? "rate" : "value";
      return { kind: "mismatch", cause, b, g: exact, risk: Math.max(diff, 0) };
    }
    const cands = D.gstr2b.filter((g) => g.gstin === b.gstin && !D.books.some((x) => x.gstin === g.gstin && key(x.invoice_no) === key(g.invoice_no)))
      .map((g) => ({ g, s: score(b, g) })).sort((x, y) => y.s - x.s);
    if (cands[0] && cands[0].s >= 0.75) return { kind: "typo", b, g: cands[0].g, s: cands[0].s, risk: b.itc };
    return { kind: "missing", b, risk: b.itc };
  }

  function render(res) {
    const el = $("#answer");
    if (!res) { el.innerHTML = '<p class="row"><span class="k">Waiting</span><span class="v">Type an invoice number.</span></p>'; return; }
    if (res.kind === "unknown") {
      el.innerHTML = `<div class="row"><span class="k">In your books</span><span class="v">Not in this demo client's purchase register</span></div>
        <div class="row"><span class="k">Closest in 2B</span><span class="v"><b>${esc(res.best.g.invoice_no)}</b> · ${esc(res.best.g.vendor_name)} · ${Math.round(res.best.s * 100)}% similar</span></div>
        <p class="verdict">Try one of the examples below: they are real rows from the demo client.</p>`;
      return;
    }
    const b = res.b;
    const books = `<div class="row"><span class="k">In your books</span><span class="v"><b>${esc(b.invoice_no)}</b> · ${esc(b.vendor_name)} · ${fmtDate(b.invoice_date)} · taxable ${inr(b.taxable_value)} · GST ${inr(b.itc)}</span></div>`;
    let g2b, verdict;
    if (res.kind === "matched") {
      g2b = `<b>${esc(res.g.invoice_no)}</b> · GST ${inr(res.g.itc)}${res.normalised ? " · matched after normalising the number" : ""}`;
      verdict = `<span class="tag tag-ok">Matched</span>Credit is safe. Suggested IMS action: <b>Accept</b>.`;
    } else if (res.kind === "mismatch") {
      const what = { rate: `Vendor reported ${res.g.rate}% instead of ${b.rate}%.`, value: `Vendor reported taxable ${inr(res.g.taxable_value)}.`,
        amended: `Vendor amended it down to ${inr(res.g.taxable_value)}.` }[res.cause];
      g2b = `<b>${esc(res.g.invoice_no)}</b> · GST ${inr(res.g.itc)}`;
      verdict = `<span class="tag tag-bad">${inr(res.risk)} at risk</span>${what} Suggested IMS action: <b>${res.cause === "amended" ? "Pending" : "Reject"}</b>, and a follow-up to the vendor.`;
    } else if (res.kind === "typo") {
      g2b = `<b>${esc(res.g.invoice_no)}</b> · same vendor and value · ${Math.round(res.s * 100)}% match`;
      verdict = `<span class="tag tag-mid">${inr(res.risk)} at risk</span>The vendor mistyped the invoice number. Suggested IMS action: <b>Reject</b>, so they correct it in GSTR-1A.`;
    } else {
      g2b = `Not found. Nothing similar from this vendor either.`;
      verdict = `<span class="tag tag-bad">${inr(res.risk)} at risk</span>The vendor has not filed this invoice. No IMS record yet: chase them before the 2B cut-off.`;
    }
    el.innerHTML = `${books}<div class="row"><span class="k">In GSTR-2B</span><span class="v">${g2b}</span></div><p class="verdict">${verdict}</p>`;
  }

  const inv = $("#inv");
  inv.addEventListener("input", () => render(match(inv.value)));
  $$(".examples button").forEach((b) => b.addEventListener("click", () => { inv.value = b.dataset.ex; render(match(inv.value)); inv.focus(); }));
  render(match(inv.value));

  // ---------- small UI feedback ----------
  const fa = $("#fake-approve");
  fa.addEventListener("click", () => { fa.textContent = "Approved, queued ✓"; fa.classList.add("done"); });

  // ---------- header takes the ink of the chapter beneath it ----------
  const bar = $("#bar");
  const chapters = $$("[data-chapter]");
  const setBar = () => {
    const y = bar.offsetHeight / 2;
    const under = chapters.find((c) => { const r = c.getBoundingClientRect(); return r.top <= y && r.bottom > y; });
    if (under) bar.dataset.on = under.dataset.chapter;
    bar.classList.toggle("scrolled", scrollY > 40);
  };

  // ---------- entrances, staggered per section ----------
  if (!reduce && "IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => {
        if (!e.isIntersecting) return;
        const group = e.target.closest("section, footer, figure") || document.body;
        const items = $$(".reveal:not(.in)", group).filter((x) => x.getBoundingClientRect().top < innerHeight * 1.05);
        items.forEach((x, i) => setTimeout(() => x.classList.add("in"), i * 75));
        items.forEach((x) => io.unobserve(x));
      });
    }, { threshold: 0.12 });
    $$(".reveal").forEach((x) => io.observe(x));
  } else {
    $$(".reveal").forEach((x) => x.classList.add("in"));
  }

  // ---------- one moving picture: slow drift on the band photo ----------
  const drift = $(".drift");
  const onScroll = () => {
    setBar();
    if (drift && !reduce) {
      const r = drift.getBoundingClientRect();
      const p = Math.min(Math.max(1 - (r.top + r.height) / (innerHeight + r.height), 0), 1);
      drift.style.transform = `scale(${1.08 - p * 0.08}) translateY(${(p - 0.5) * -30}px)`;
    }
  };
  addEventListener("scroll", onScroll, { passive: true });
  addEventListener("resize", onScroll);
  onScroll();
})();

// Hero: count-up stats and a looping live result card
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const inr = (n) => { let s = Math.round(n).toString(); if (s.length > 3) s = s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3); return "₹" + s; };
  document.querySelectorAll("[data-count]").forEach((el, i) => {
    const to = +el.dataset.count, money = el.hasAttribute("data-inr"), fmt = (v) => (money ? inr(v) : Math.round(v).toString());
    if (reduce) { el.textContent = fmt(to); return; }
    const t0 = performance.now() + 950 + i * 120, dur = 1600;
    const tick = (now) => { const t = Math.min(Math.max((now - t0) / dur, 0), 1); el.textContent = fmt(to * (1 - (1 - t) ** 3)); if (t < 1) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  });
  const cards = [
    ["Reconciling", "Narmada Packaging Pvt Ltd", 126000, "4 invoices missing from GSTR-2B · Hindi draft ready"],
    ["Priced", "Pithampur Chemicals LLP", 27000, "PC/2026/0457 reported as 0475 · IMS: Reject"],
    ["Drafted", "Deccan Electricals", 21000, "Charged 12% instead of 18% · English draft ready"],
  ];
  const amt = document.getElementById("fx-amt"), why = document.getElementById("fx-why"), ven = document.getElementById("fx-vendor"),
        step = document.getElementById("fx-step"), bars = [...document.querySelectorAll(".fx-steps i")];
  if (!amt) return;
  let k = 0;
  const show = () => {
    const [s, v, a, w] = cards[k % cards.length];
    amt.style.opacity = why.style.opacity = 0;
    setTimeout(() => { step.textContent = s; ven.textContent = v; amt.textContent = inr(a) + " at risk"; why.textContent = w; amt.style.opacity = why.style.opacity = 1; }, 250);
    bars.forEach((b, j) => b.classList.toggle("on", j <= k % 3));
    k++;
  };
  show();
  if (!reduce) setInterval(show, 3200);
})();
