(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const money = (n) => Math.round(n).toLocaleString("en-US");

  // ---------- scroll reveal ----------
  const reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
    reveals.forEach((el) => io.observe(el));
  } else reveals.forEach((el) => el.classList.add("in"));

  // ---------- count-up ----------
  function countUp(el, to, ms = 1100) {
    if (reduce) { el.textContent = money(to); return; }
    const t0 = performance.now();
    const tick = (now) => {
      const p = Math.min(1, (now - t0) / ms), eased = 1 - Math.pow(1 - p, 4);
      el.textContent = money(to * eased);
      if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  // ---------- estimator ----------
  const form = $("#estimate-form"), btn = $("#submit-btn"), errBox = $("#form-error");
  let lastEstimate = null;

  const LIMITS = { age: [18, 100, "an age between 18 and 100"], bmi: [10, 80, "a BMI between 10 and 80"] };
  function validate() {
    for (const [name, [lo, hi, msg]] of Object.entries(LIMITS)) {
      const el = form.elements[name], v = parseFloat(el.value);
      el.classList.remove("invalid");
      if (!(v >= lo && v <= hi)) { el.classList.add("invalid"); el.focus(); return `Please enter ${msg}.`; }
    }
    return null;
  }
  const showError = (m) => { errBox.hidden = !m; errBox.textContent = m || ""; if (m) { errBox.style.animation = "none"; void errBox.offsetWidth; errBox.style.animation = ""; } };

  function renderResult(d) {
    lastEstimate = d.estimated_annual_cost;
    $("#result-empty").hidden = true;
    const ready = $("#result-ready");
    ready.hidden = false;
    ready.style.animation = "none"; void ready.offsetWidth; ready.style.animation = "";
    countUp($("#amount"), d.estimated_annual_cost);
    $("#monthly").textContent = "$" + money(d.estimated_monthly_cost);
    const ul = $("#impacts");
    ul.replaceChildren(...d.impacts.map((i) => {
      const li = document.createElement("li"), a = document.createElement("span"), b = document.createElement("b");
      a.textContent = i.label;
      b.className = i.value > 0 ? "up" : "down";
      b.textContent = (i.value > 0 ? "+" : "−") + "$" + money(Math.abs(i.value));
      li.append(a, b); return li;
    }));
    if (matchMedia("(max-width:960px)").matches) $("#result-card").scrollIntoView({ behavior: "smooth", block: "center" });
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    showError(null);
    const bad = validate();
    if (bad) return showError(bad);
    btn.classList.add("loading"); btn.disabled = true;
    const fd = Object.fromEntries(new FormData(form));
    try {
      const r = await fetch("/api/predict", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(fd) });
      const d = await r.json();
      if (!r.ok) throw new Error(d.error || "Something went wrong.");
      renderResult(d);
    } catch (err) { showError(err.message || "Network error. Please try again."); }
    finally { btn.classList.remove("loading"); btn.disabled = false; }
  });
  form.addEventListener("input", (e) => e.target.classList.remove("invalid"));
  $("#print-btn")?.addEventListener("click", () => window.print());

  // pre-rendered (no-JS fallback) result: animate it once
  const amt = $("#amount");
  if (amt && +amt.dataset.value > 0) { lastEstimate = +amt.dataset.value; countUp(amt, lastEstimate); }

  // ---------- RAG assistant ----------
  const log = $("#chat-log"), chatForm = $("#chat-form"), input = $("#chat-input");
  const scrollDown = () => log.scrollTo({ top: log.scrollHeight, behavior: reduce ? "auto" : "smooth" });

  function addMsg(text, who, sources) {
    const m = document.createElement("div"); m.className = "msg " + who;
    const b = document.createElement("div"); b.className = "bubble"; b.textContent = text; m.append(b);
    if (sources && sources.length) {
      const s = document.createElement("div"); s.className = "sources";
      const lab = document.createElement("em"); lab.textContent = "Sources:"; s.append(lab);
      sources.forEach((x) => { const t = document.createElement("span"); t.textContent = x.title; s.append(t); });
      m.append(s);
    }
    log.append(m); scrollDown(); return m;
  }
  function typing() {
    const m = document.createElement("div"); m.className = "msg bot typing";
    m.innerHTML = '<div class="bubble"><i></i><i></i><i></i></div>';
    log.append(m); scrollDown(); return m;
  }

  async function ask(q) {
    q = q.trim(); if (!q) return;
    addMsg(q, "user"); input.value = "";
    const t = typing();
    try {
      const r = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: q, estimate: lastEstimate }) });
      const d = await r.json();
      await new Promise((ok) => setTimeout(ok, reduce ? 0 : 450));
      t.remove();
      if (!r.ok) throw new Error(d.error || "Something went wrong.");
      addMsg(d.answer, "bot", d.sources);
    } catch (err) { t.remove(); addMsg(err.message || "Sorry, I couldn't reach the assistant. Please try again.", "bot"); }
  }
  chatForm.addEventListener("submit", (e) => { e.preventDefault(); ask(input.value); });
  $("#suggest").addEventListener("click", (e) => { if (e.target.tagName === "BUTTON") ask(e.target.textContent); });
  $("#explain-btn")?.addEventListener("click", () => {
    $("#assistant").scrollIntoView({ behavior: "smooth", block: "start" });
    setTimeout(() => ask("How does the model work and why is my estimate this amount?"), reduce ? 0 : 600);
  });
})();
