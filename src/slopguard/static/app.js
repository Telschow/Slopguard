/* SlopGuard UI JS — intentionally minimal. No frameworks, no external requests. */
"use strict";

/* CSRF: mutating fetches carry the nonce from the page (cookie auth path). */
function csrfHeaders() {
  const t = document.body.dataset.csrf || "";
  return t ? { "X-CSRF-Token": t } : {};
}

/* Demo page: run the comparison and render the result table. */
async function runCompare() {
  const profile = document.body.dataset.profile || "pm";
  const mode = (document.querySelector('input[name="mode"]:checked') || {}).value || "offline";
  const status = document.getElementById("status");
  const out = document.getElementById("demo-results");
  const summary = document.getElementById("demo-summary");
  if (status) status.textContent = "…";
  let data;
  try {
    const r = await fetch("/api/demo/compare?profile=" + encodeURIComponent(profile) + "&mode=" + mode, { method: "POST", headers: csrfHeaders() });
    data = await r.json();
    if (!r.ok) throw new Error(data.error || r.statusText);
  } catch (e) {
    if (status) status.textContent = "Error: " + e.message;
    return;
  }
  if (summary) {
    const s = data.summary;
    summary.innerHTML = "";
    const banner = document.createElement("div");
    banner.className = "notice" + (data.live_inference ? "" : " warn");
    banner.textContent = data.live_inference
      ? data._live_banner || "LIVE inference: the always-on and adaptive columns were computed by real API calls just now (" + s.always_tokens_in + " input tokens for always-on)."
      : "OFFLINE REPLAY: the always-on / adaptive columns are prerecorded outputs recorded " +
        ((data.replay_meta && data.replay_meta.recorded_at || "").slice(0, 10)) + " via " +
        ((data.replay_meta && (data.replay_meta.provider + "/" + data.replay_meta.model)) || "the LLM provider") +
        " (examples/demo_replay.json). Only the deterministic column was computed live.";
    summary.appendChild(banner);
    const p = document.createElement("p");
    p.className = "small muted";
    p.textContent = "Adaptive routing invoked the LLM on " + s.adaptive_routed_to_llm + "/" + s.messages +
      " messages; always-on invoked it on " + s.always_llm_calls + "/" + s.messages +
      ". Adaptive input tokens: " + s.adaptive_tokens_in + " vs always-on " + s.always_tokens_in + ".";
    summary.appendChild(p);
  }
  if (out) {
    const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const badge = (v, kind) => {
      let cls = "badge";
      if (kind === "fraud") cls += (v === "high" || v === "critical") ? " danger" : (v === "moderate" || v === "low") ? " warn" : "";
      return '<span class="' + cls + '">' + esc(v) + "</span>";
    };
    const cell = (m) => {
      if (!m) return '<td class="muted small">—</td>';
      const routed = m.routed_to_llm;
      const routeTxt = routed === null || routed === undefined ? "" :
        (routed ? '<br><span class="small" style="color:var(--accent)">LLM invoked</span>'
                 : '<br><span class="small muted">router skipped LLM</span>');
      const why = (m.routing_reasons || []).length ? '<br><span class="small muted">' + esc(m.routing_reasons.join("; ")) + "</span>" : "";
      const llm = m.llm_intent ? '<br><span class="small">LLM: ' + esc(m.llm_intent) + " · fraud " + esc(m.llm_fraud) + (m.llm_abstained ? " · abstained" : "") + " · " + m.input_tokens + " tok</span>" : "";
      const manip = (m.llm_manipulation || []).length ? '<br><span class="small" style="color:var(--warn)">manipulation: ' + esc(m.llm_manipulation.join(", ")) + "</span>" : "";
      return '<td class="small">rel ' + esc(m.relevance) + "<br>fraud " + badge(m.fraud_risk, "fraud") + "<br>" + esc(m.quality) + " · " + esc(m.importance) +
        "<br><strong>" + esc(m.proposed_action) + "</strong><br><span class=\"muted\">" + esc((m.reason_codes || []).join(", ")) + "</span>" + routeTxt + why + llm + manip + "</td>";
    };
    let html = '<div class="demo-grid"><table class="data"><tr><th>Message</th><th>Deterministic only<br><span class="small muted">no LLM (live)</span></th><th>Always-on LLM<br><span class="small muted">' + (data.live_inference ? "live" : "prerecorded") + '</span></th><th>Adaptive routing<br><span class="small muted">' + (data.live_inference ? "live" : "prerecorded") + "</span></th></tr>";
    for (const m of data.messages) {
      html += '<tr><td><strong>' + esc(m.subject || m.id) + '</strong><br><span class="small muted">' + esc(m.id) + " · " + esc(m.sender || "") + "</span></td>" +
        cell(m.det) + cell(m.always) + cell(m.adaptive) + "</tr>";
    }
    html += "</table></div>";
    out.innerHTML = html;
  }
  if (status) status.textContent = "done — mode " + data.mode + (data.live_inference ? " (LIVE)" : " (prerecorded LLM)");
}

/* Analyze page: fetch-based submit with loading state. */
async function submitAnalyze(ev) {
  ev.preventDefault();
  const form = ev.target;
  const btn = form.querySelector("button[type=submit]");
  const err = document.getElementById("analyze-error");
  if (err) err.textContent = "";
  btn.disabled = true;
  btn.textContent = "…";
  try {
    const r = await fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...csrfHeaders() },
      body: JSON.stringify({
        text: form.text.value,
        sender: form.sender.value || null,
        subject: form.subject.value || null,
        language: form.language.value || null,
      }),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || r.statusText);
    const box = document.getElementById("analyze-result");
    const a = data.assessment;
    // Safe rendering: assessment fields can contain message-derived or LLM-derived text.
    // Build DOM nodes and assign textContent only — never innerHTML with untrusted data.
    box.textContent = "";
    const panel = document.createElement("div");
    panel.className = "panel";
    const h = document.createElement("h2");
    h.style.marginTop = "0";
    h.textContent = "Result";
    const dl = document.createElement("dl");
    dl.className = "kv";
    const rows = [
      ["Intent", a.llm_routing ? "routed" : "deterministic"],
      ["Fraud risk", a.fraud_risk.level],
      ["Quality", a.quality.classification],
      ["Relevance", a.relevance.level],
      ["Importance", a.importance.category],
      ["Proposed action", data.decision.proposed_action.action],
      ["Reasons", (a.human_readable_reasons || []).join("; ")],
      ["Cloud transmission", (data.external_transmission || {}).status || "not_sent"],
    ];
    for (const [k, v] of rows) {
      const dt = document.createElement("dt");
      dt.textContent = k;
      const dd = document.createElement("dd");
      if (k === "Proposed action") {
        const strong = document.createElement("strong");
        strong.textContent = v;
        dd.appendChild(strong);
      } else {
        dd.textContent = v;
      }
      dl.append(dt, dd);
    }
    panel.append(h, dl);
    box.appendChild(panel);
    box.scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    if (err) err.textContent = e.message;
  } finally {
    btn.disabled = false;
    btn.textContent = btn.dataset.label || "Analyze";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const demoBtn = document.getElementById("run-demo");
  if (demoBtn) demoBtn.addEventListener("click", runCompare);
  if (location.search.indexOf("autorun=1") !== -1 && demoBtn) runCompare();
  const af = document.getElementById("analyze-form");
  if (af) af.addEventListener("submit", submitAnalyze);
  // queue: arrow-key navigation between rows
  const list = document.querySelector(".msg-list");
  if (list) {
    const rows = Array.from(list.querySelectorAll(".msg-row"));
    list.setAttribute("tabindex", "0");
    list.addEventListener("keydown", (ev) => {
      const i = rows.indexOf(document.activeElement);
      if (ev.key === "ArrowDown" && i >= 0 && i < rows.length - 1) { ev.preventDefault(); rows[i + 1].focus(); }
      if (ev.key === "ArrowUp" && i > 0) { ev.preventDefault(); rows[i - 1].focus(); }
      if (ev.key === "Enter" && i >= 0) { ev.preventDefault(); window.location = rows[i].getAttribute("href"); }
    });
    rows.forEach((r) => r.setAttribute("tabindex", "0"));
  }
});

/* Header prefs form: submit on change (no inline handlers — CSP script-src 'self'). */
for (const id of ["lang", "theme"]) {
  const el = document.getElementById(id);
  if (el) el.addEventListener("change", () => {
    const f = document.getElementById("pref-form");
    if (f) f.submit();
  });
}
