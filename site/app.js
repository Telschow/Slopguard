/* SlopGuard product site — i18n switching + interactive offline-replay demo.
 * The demo renders genuine SlopGuard pipeline outputs exported to demo-data.json
 * (scripts/export_demo_data.py). It is NOT a live inference backend.
 */
"use strict";

(function () {
  const LANGS = ["en", "de", "es"];
  const params = new URLSearchParams(location.search);
  let lang = params.get("lang") || localStorage.getItem("sg-site-lang") ||
    (navigator.language || "en").slice(0, 2);
  if (!LANGS.includes(lang)) lang = "en";
  const t = (k) => (window.I18N[lang] && window.I18N[lang][k]) || window.I18N.en[k] || k;
  const v = (p, val) => t(p + "." + val) !== p + "." + val ? t(p + "." + val) : val.replace(/_/g, " ");

  function applyLang() {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
    document.querySelectorAll("[data-i18n-attr]").forEach((n) => {
      n.dataset.i18nAttr.split(":").forEach(() => {});
      const [attr, key] = n.dataset.i18nAttr.split(":");
      n.setAttribute(attr, t(key));
    });
    document.querySelectorAll(".lang button").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.lang === lang));
    });
    document.title = "SlopGuard — " + t("hero.title");
    localStorage.setItem("sg-site-lang", lang);
    renderDemo();
  }
  document.querySelectorAll(".lang button").forEach((b) => {
    b.addEventListener("click", () => { lang = b.dataset.lang; applyLang(); });
  });

  /* ---------- demo ---------- */
  let DATA = null;
  let profile = "pm";
  let selectedId = null;
  const REL_RANK = { high: 0, medium: 1, low: 2, unknown: 3 };
  const REL_CLASS = { high: "rel-high", medium: "rel-medium", low: "rel-low", unknown: "rel-low" };

  function fraudClass(f) {
    return ["high", "critical"].includes(f) ? "fraud-warn" : "fraud-ok";
  }

  function renderDemo() {
    if (!DATA) return;
    const tabs = document.getElementById("profile-tabs");
    tabs.textContent = "";
    for (const [pid, p] of Object.entries(DATA.profiles)) {
      const b = document.createElement("button");
      b.textContent = p.name;
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", String(pid === profile));
      b.dataset.pid = pid;
      b.addEventListener("click", () => { profile = pid; selectedId = null; renderDemo(); });
      tabs.appendChild(b);
    }
    const list = document.getElementById("msg-list");
    list.textContent = "";
    const results = DATA.profiles[profile].results;
    const order = [...DATA.messages].sort((a, b) => {
      const ra = results[a.id], rb = results[b.id];
      return (REL_RANK[ra.relevance] - REL_RANK[rb.relevance]) || a.id.localeCompare(b.id);
    });
    for (const m of order) {
      const r = results[m.id];
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.setAttribute("aria-current", String(m.id === selectedId));
      const subject = document.createElement("span");
      subject.className = "subject";
      subject.textContent = m.subject || m.id;
      const sender = document.createElement("span");
      sender.className = "sender";
      sender.textContent = m.sender || "";
      const badges = document.createElement("span");
      badges.className = "badges";
      const rel = document.createElement("span");
      rel.className = "tag " + (REL_CLASS[r.relevance] || "rel-low");
      rel.textContent = t("demo.relevance") + ": " + t("rel." + r.relevance);
      const fraud = document.createElement("span");
      fraud.className = "tag " + fraudClass(r.fraud_risk);
      fraud.textContent = t("demo.fraud") + ": " + v("fraud", r.fraud_risk);
      badges.append(rel, fraud);
      b.append(subject, sender, badges);
      b.addEventListener("click", () => { selectedId = m.id; renderDemo(); });
      li.appendChild(b);
      list.appendChild(li);
    }
    renderDetail();
  }

  function renderDetail() {
    const box = document.getElementById("msg-detail");
    box.textContent = "";
    if (!selectedId) {
      const p = document.createElement("p");
      p.className = "muted";
      p.textContent = t("demo.empty");
      box.appendChild(p);
      return;
    }
    const m = DATA.messages.find((x) => x.id === selectedId);
    const r = DATA.profiles[profile].results[selectedId];
    const h = document.createElement("h3");
    h.textContent = m.subject || m.id;
    const s = document.createElement("span");
    s.className = "sender";
    s.textContent = m.sender || "";
    const dl = document.createElement("dl");
    const rows = [
      [t("demo.relevance"), t("rel." + r.relevance)],
      [t("demo.fraud"), v("fraud", r.fraud_risk)],
      [t("demo.importance"), v("imp", r.importance)],
      [t("demo.action"), v("act", r.proposed_action)],
    ];
    for (const [k, v] of rows) {
      const dt = document.createElement("dt"); dt.textContent = k;
      const dd = document.createElement("dd"); dd.textContent = v;
      dl.append(dt, dd);
    }
    const why = document.createElement("div");
    why.className = "why";
    const wh = document.createElement("strong");
    wh.textContent = t("demo.why") + ":";
    why.appendChild(wh);
    const ul = document.createElement("ul");
    for (const reason of r.reasons || []) {
      const li = document.createElement("li");
      li.textContent = reason;
      ul.appendChild(li);
    }
    why.appendChild(ul);
    box.append(h, s, dl, why);
  }

  fetch("./demo-data.json")
    .then((r) => r.json())
    .then((d) => { DATA = d; applyLang(); })
    .catch(() => {
      const list = document.getElementById("msg-list");
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "demo-data.json failed to load";
      list.appendChild(li);
      applyLang();
    });
})();
