"use strict";
// Ил Тод Эзэмшил — UI. Бүх текстийг textContent-оор оруулна (XSS-ээс сэргийлж innerHTML ашиглахгүй).

const $ = (s) => document.querySelector(s);
const S = { token: sessionStorage.getItem("ilt.session") || "", me: null, cfg: null, cases: [], positions: [],
            current: null, caseData: null, tab: "summary", view: "cases" };

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const chip = (text, cls = "") => h("span", { class: "chip " + cls }, text);

function confirmDialog(title, text, okLabel) {
  return new Promise((resolve) => {
    const dlg = h("dialog", { class: "confirm", "aria-labelledby": "cfm-t" },
      h("h2", { id: "cfm-t" }, title), h("p", {}, text),
      h("div", { class: "row end" },
        h("button", { class: "secondary", onclick: () => dlg.close("no") }, "Болих"),
        h("button", { class: "primary", onclick: () => dlg.close("yes") }, okLabel || "Тийм")));
    dlg.addEventListener("close", () => { resolve(dlg.returnValue === "yes"); dlg.remove(); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

function toast(msg) {
  let t = $(".toast");
  if (!t) { t = h("div", { class: "toast", role: "status" }); document.body.append(t); }
  t.textContent = msg; t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2600);
}

async function api(path, opts = {}) {
  const headers = { "Authorization": "Bearer " + S.token, "Content-Type": "application/json" };
  const p = $("#purpose").value;
  if (p) headers["X-Purpose"] = encodeURIComponent(p);
  const r = await fetch(path, { ...opts, headers });
  const body = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== "/api/login") { sessionStorage.removeItem("ilt.session"); toast("Нэвтрэх хугацаа дууссан. Дахин нэвтэрнэ үү."); setTimeout(() => location.reload(), 1200); }
  if (!r.ok) throw Object.assign(new Error(body.error || r.statusText), { status: r.status });
  return body;
}

// ------------------------------------------------------------------ нэвтрэх
async function boot() {
  S.cfg = await fetch("/api/config").then((r) => r.json());
  for (const p of S.cfg.purposes) $("#purpose").append(h("option", { value: p }, p));
  $("#purpose").value = sessionStorage.getItem("ilt.purpose") || "";
  $("#purpose").addEventListener("change", () => {
    sessionStorage.setItem("ilt.purpose", $("#purpose").value);
    $("#purposeWrap").classList.toggle("need", !$("#purpose").value);
    if (S.current && $("#purpose").value) openCase(S.current);
  });
  document.querySelectorAll(".demo button").forEach((b) =>
    b.addEventListener("click", () => { $("#token").value = b.dataset.t; login(); }));
  $("#loginForm").addEventListener("submit", (e) => { e.preventDefault(); login(); });
  $("#logout").addEventListener("click", async () => {
    if (S.me && S.me.role === "guest") {               // нээлттэй горимоос ажилтнаар нэвтрэх
      $("#app").hidden = true; $("#who").hidden = true; $("#logged").hidden = true; $("#login").hidden = false; return;
    }
    try { await api("/api/logout", { method: "POST", body: "{}" }); } catch (e) {} sessionStorage.clear(); location.reload(); });
  if (S.token || S.cfg.openAccess) login(true); else $("#login").hidden = false;
}

async function login(resume) {
  try {
    if (!resume) {
      const r = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" },
                                            body: JSON.stringify({ token: $("#token").value.trim() }) });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(b.error || "Нэвтрэх код буруу байна");
      S.token = b.session; $("#token").value = "";
    }
    S.me = await api("/api/me");
  } catch (e) {
    sessionStorage.removeItem("ilt.session"); S.token = "";
    $("#login").hidden = false; $("#loginErr").textContent = e.message || "Нэвтэрч чадсангүй."; return;
  }
  sessionStorage.setItem("ilt.session", S.token);
  $("#login").hidden = true; $("#app").hidden = false; $("#who").hidden = false; $("#logged").hidden = false;
  $("#roleChip").textContent = `${S.me.displayName} · ${S.me.roleName}`;
  $("#logout").textContent = S.me.role === "guest" ? "Ажилтан нэвтрэх" : "Гарах";
  const staff = ["analyst", "supervisor"].includes(S.me.role);
  $("#purposeWrap").hidden = !staff;
  $("#purposeWrap").classList.toggle("need", staff && !$("#purpose").value);
  renderNav();
  if (S.me.role === "auditor") return showSecurity();
  await loadCases();
  if ((S.me.role === "candidate" || S.me.role === "guest") && S.cases[0]) openCase(S.cases[0].id);
  else $("#detail").replaceChildren(h("div", { class: "empty" }, "Зүүн талаас хэрэг сонгоно уу. Хэрэг нээхийн өмнө дээд хэсэгт хандах зорилгоо сонгоно."));
}

function renderNav() {
  const nav = $("#navTop"); nav.replaceChildren();
  const p = S.me.permissions;
  const btn = (id, label, fn) => h("button", { "aria-pressed": S.view === id ? "true" : "false",
    onclick: () => { S.view = id; renderNav(); fn(); } }, label);
  if (p.includes("case.list") || p.includes("case.view_own")) nav.append(btn("cases", "Хэргүүд", () => { renderList(); if (S.current) openCase(S.current); }));
  if (p.includes("security.view")) nav.append(btn("security", "Аюулгүй байдал", showSecurity));
}

async function loadCases() {
  const r = await api("/api/cases");
  S.cases = r.cases; S.positions = r.positions;
  renderList();
}

function priorityChip(c) {
  if (!c.priority || c.priority === "—") return null;
  const tone = c.priority === "Яаралтай" ? "check" : c.priority === "Дунд" ? "warn" : "muted";
  return chip((c.riskIndex !== undefined && c.riskIndex !== null ? `Эрсдэл ${c.riskIndex}% · ` : "") + c.priority, tone);
}

function renderList() {
  const list = $("#caseList"); list.replaceChildren();
  const groups = {};
  for (const c of S.cases) (groups[c.positionId || "—"] ||= []).push(c);
  for (const [pid, cs] of Object.entries(groups)) {
    const pos = S.positions.find((p) => p.positionId === pid);
    list.append(h("div", { class: "pos-h" }, pos ? `${pos.positionName}` : "Албан тушаал тодорхойгүй"));
    for (const c of cs) {
      const conf = c.matchConfirmation;
      list.append(h("button", { class: "case", "aria-current": S.current === c.id ? "true" : "false",
        onclick: () => openCase(c.id) },
        h("div", { class: "t" }, c.label, priorityChip(c)),
        h("div", { class: "m" }, `${c.masked.surname} ${c.masked.name} · ${c.masked.register}`),
        h("div", { class: "h " + (c.checkRequiredCount ? "is-check" : c.signalCount ? "is-warn" : "is-ok") }, c.headline),
        h("div", { class: "s" },
          c.match.status === "unresolved" || c.match.status === "ambiguous" ? "Бүртгэлтэй тохироогүй" :
            conf ? (conf.decision === "confirm" ? "Тохирол батлагдсан" : "Тохирол татгалзсан")
                 : "Тохирол хараахан батлагдаагүй")));
    }
  }
}

// ------------------------------------------------------------------ хэрэг
async function openCase(id) {
  S.current = id; S.view = "cases"; renderNav(); renderList();
  const staff = ["analyst", "supervisor"].includes(S.me.role);
  if (staff && !$("#purpose").value) {
    $("#purposeWrap").classList.add("need");
    $("#detail").replaceChildren(h("div", { class: "card" }, h("h2", {}, "Хандах зорилгоо сонгоно уу"),
      h("p", { class: "muted" }, "Хувь хүний мэдээлэлд хандах бүрт зорилгыг заавал бүртгэнэ. Дээд хэсгийн «Хандах зорилго» талбараас сонгоно уу.")));
    return;
  }
  try {
    S.caseData = await api("/api/cases/" + id);
  } catch (e) {
    $("#detail").replaceChildren(h("div", { class: "card" }, h("h2", {}, "Хандах боломжгүй"), h("p", { class: "err" }, e.message)));
    return;
  }
  renderCase();
}

function renderCase() {
  const c = S.caseData, d = $("#detail");
  const tabs = [["summary", "Хураангуй"], ["signals", `Илэрсэн зүйлс (${c.signalCount})`], ["timeline", "Эзэмшлийн түүх"],
                ["explain", "Нэр дэвшигчийн тайлбар"]];
  d.replaceChildren(
    h("div", { class: "ethics" }, S.cfg.ethics),
    h("h1", {}, `${c.label} — ${c.masked.surname} ${c.masked.name} · ${c.masked.register}`),
    h("div", { class: "muted small" }, `${c.organization} · ${c.positionName}`),
    h("div", { class: "tabs", role: "tablist" }, tabs.map(([k, l]) =>
      h("button", { role: "tab", "aria-selected": S.tab === k ? "true" : "false", onclick: () => { S.tab = k; renderCase(); } }, l))),
    h("div", { id: "tabBody" }));
  ({ summary: tabSummary, signals: tabSignals, timeline: tabTimeline, explain: tabExplain })[S.tab](c, $("#tabBody"));
}

function matchCard(c) {
  const m = c.match, conf = c.workflow.matchConfirmation;
  const card = h("section", { class: "card" }, h("h2", {}, "Мэдээллийн тохирол"),
    h("div", { class: "row" }, chip(m.statusText, m.status === "linked" ? "ok" : m.status === "review" ? "warn" : "muted"),
      m.confidence ? chip(`Тохирлын магадлал: ${(m.confidence * 100).toFixed(1)}%`, m.status === "linked" ? "ok" : "warn") : null,
      m.pseudonymId ? chip("Нууц нэр: " + m.pseudonymId, "muted") : null,
      conf ? chip(conf.decision === "confirm" ? `Ахлах шинжээч баталсан (${conf.at.slice(0, 10)})` : "Ахлах шинжээч татгалзсан", conf.decision === "confirm" ? "ok" : "check")
           : (m.status === "linked" || m.status === "review") ? chip("Тохирол хараахан батлагдаагүй", "hint") : null));
  if (m.criteria && m.criteria.length) card.append(h("ul", { class: "small" }, m.criteria.map((x) => h("li", {}, x))));
  if (S.me.permissions.includes("match.confirm") && (m.status === "linked" || m.status === "review")) {
    const note = h("input", { placeholder: "Тэмдэглэл (заавал биш)" });
    card.append(h("div", { class: "row" },
      h("button", { class: "primary", onclick: () => confirmMatch("confirm", note.value) }, "Тохирлыг батлах"),
      h("button", { class: "danger", onclick: () => confirmMatch("reject", note.value) }, "Татгалзах"), note));
  }
  return card;
}

async function confirmMatch(decision, note) {
  const ok = await confirmDialog(decision === "confirm" ? "Мэдээллийн тохирлыг батлах уу?" : "Мэдээллийн тохирлоос татгалзах уу?",
    decision === "confirm" ? "Батлагдсаны дараа илэрсэн зүйлс энэ нэр дэвшигчид хамаарна. Энэ үйлдэл хандалтын бүртгэлд үлдэнэ."
                           : "Татгалзвал илэрсэн зүйлсийг энэ нэр дэвшигчид хамааруулахгүй.", decision === "confirm" ? "Батлах" : "Татгалзах");
  if (!ok) return;
  try { await api(`/api/cases/${S.current}/confirm-match`, { method: "POST", body: JSON.stringify({ decision, note }) });
        toast("Шийдвэр бүртгэгдлээ"); await loadCases(); openCase(S.current); }
  catch (e) { toast(e.message); }
}

function tabSummary(c, el) {
  const conf = c.workflow.matchConfirmation;
  const big = h("section", { class: "card" },
    h("div", { class: "headline " + (c.signalCount ? "check" : "calm") }, c.headline),
    h("div", { class: "row" }, priorityChip(c)),
    c.signals.length ? h("ul", { class: "found" }, c.signals.map((s) => h("li", { class: s.severity === "Нягтлах шаардлагатай" ? "check" : "" }, s.title))) : null,
    conf && conf.decision === "reject" ? h("p", { class: "err" }, "Мэдээллийн тохирлыг ахлах шинжээч татгалзсан тул эдгээрийг энэ нэр дэвшигчид хамааруулахгүй.") : null,
    h("h3", { style: "margin-top:12px" }, "Гол дүгнэлт"), h("ul", {}, c.summary.map((s) => h("li", {}, s))),
    c.nextSteps ? h("h3", { style: "margin-top:12px" }, "Шинжээчийн дараагийн алхам") : null,
    c.nextSteps ? h("ol", { class: "steps" }, c.nextSteps.map((s) => h("li", {}, s))) : null,
    h("p", { class: "small muted", style: "margin-top:10px" }, "Анхаарах тэмдэг нь зөрчил гэсэн үг биш. Нэр дэвшигчийн тайлбарыг сонссоны дараа эрх бүхий албан тушаалтан шийднэ."));
  el.append(big);
  if (c.conflictPaths && c.conflictPaths.length) el.append(pathCard(c));
  if (c.riskIndex !== undefined && c.riskIndex !== null && c.riskBreakdown) el.append(riskCard(c));
  if (c.companies && c.companies.length)
    el.append(h("section", { class: "card" }, h("h2", {}, "Эзэмшлийн сүлжээ"),
      h("p", { class: "small muted" }, "Нэр дэвшигч, түүний холбогдох компани, бусад эзэмшигчид. Хүнийг нууц нэр эсвэл хамаарлаар нь харуулна."),
      network(c)));
  const grid = h("div", { class: "grid2" });
  grid.append(matchCard(c));
  const side = h("section", { class: "card" }, h("h2", {}, "Мэдээллийн бүрэн байдал"));
  if (c.missingData && c.missingData.length) side.append(h("ul", { class: "small" }, c.missingData.map((x) => h("li", {}, x))));
  else side.append(h("p", { class: "small muted" }, "Шаардлагатай бүх мэдээлэл бүрэн байна."));
  side.append(h("dl", { class: "kv" },
    h("dt", {}, "Ашиг сонирхлын мэдүүлэг"), h("dd", {}, c.declaration ? `${c.declaration.date} · ${c.declaration.conclusion}` : "Олдсонгүй"),
    h("dt", {}, "Холбогдох компани"), h("dd", {}, String((c.companies || []).length)),
    h("dt", {}, "Тайлбар, хүсэлт"), h("dd", {}, `${c.workflow.explanations.length} / ${c.workflow.reviewRequests.length}`)));
  grid.append(side);
  el.append(grid);
  if (c.people && c.people.length) {
    el.append(h("section", { class: "card" }, h("h2", {}, "Хамаарал бүхий хүмүүс (нууц нэрээр)"),
      h("table", {}, h("tr", {}, h("th", {}, "Хамаарал"), h("th", {}, "Түвшин"), h("th", {}, "Нууц нэр")),
        c.people.map((p) => h("tr", {}, h("td", {}, p.label),
          h("td", {}, chip(p.level, p.levelKey === "kin_hint" ? "hint" : "muted")), h("td", {}, p.pseudonymId))))));
  }
  if (c.notes && c.notes.length) el.append(h("section", { class: "card" }, h("h2", {}, "Нэмэлт мэдээлэл"),
    h("ul", { class: "small" }, c.notes.map((x) => h("li", {}, x)))));
}



function fmtMnt(x) { return x >= 1e9 ? `${(x / 1e9).toFixed(1).replace(/\.0$/, "")} тэрбум ₮` : `${Math.round(x / 1e6)} сая ₮`; }

function pathCard(c) {
  return h("section", { class: "card conflict" },
    h("h2", { style: "margin:0 0 4px" }, "Ашиг сонирхлын зөрчлийн зам"),
    h("p", { class: "small muted", style: "margin:0 0 12px" }, "Төрийн байгууллагын хөрөнгө нэр дэвшигчтэй холбоотой компани руу урссан зам."),
    c.conflictPaths.map((p) => h("div", { class: "path" },
      h("div", { class: "chain" }, p.chain.map((n, i) => [i ? h("span", { class: "arr", "aria-hidden": "true" }, "→") : null,
        h("span", { class: "node" + (i === 0 ? " self" : i === p.chain.length - 1 ? " agency" : i === p.chain.length - 2 ? " co" : "") }, n)])),
      h("div", { class: "deal" }, h("b", {}, fmtMnt(p.amount)), ` · ${p.date}${p.title ? " · " + p.title : ""}`))),
    h("p", { class: "risk-note" }, "⚠ Энэ нь гэрээг хууль бусаар байгуулсан гэсэн үг биш. Нэр дэвшигч томилогдвол энэ байгууллагын шийдвэрт оролцох тул ашиг сонирхлын зөрчил үүсэх эрсдэлийг урьдчилан харуулж байна."));
}

function riskCard(c) {
  const tone = c.riskIndex >= 55 ? "check" : c.riskIndex >= 25 ? "warn" : "ok";
  const rows = c.riskBreakdown.filter((r) => r.points > 0);
  return h("section", { class: "card risk" },
    h("div", { class: "risk-top" },
      h("div", { class: "risk-num " + tone }, `${c.riskIndex}%`),
      h("div", {},
        h("h2", { style: "margin:0" }, "Эрсдэлийн индекс"),
        h("p", { class: "small muted", style: "margin:2px 0 0" }, `Хянах зэрэг: ${c.priority}. Илэрсэн зүйлсийн жинлэсэн нийлбэр (0–100).`))),
    h("div", { class: "risk-bar", role: "img", "aria-label": `Эрсдэлийн индекс ${c.riskIndex} хувь` },
      ...rows.map((r) => h("span", { class: "seg", style: `width:${r.points}%`, title: `${r.title}: ${r.points}` }))),
    h("table", { class: "risk-tbl" },
      h("tr", {}, h("th", {}, "Бүрэлдэхүүн"), h("th", {}, "Жин"), h("th", {}, "Хүч"), h("th", {}, "Оноо")),
      c.riskBreakdown.map((r) => h("tr", { class: r.points ? "" : "zero" },
        h("td", {}, r.title), h("td", {}, `${r.weight}%`), h("td", {}, r.strength.toFixed(2)), h("td", {}, h("b", {}, String(r.points)))))),
    h("p", { class: "risk-note" }, "⚠ ", c.riskIndexNote));
}

function lastDecision(c, key) {
  const ds = c.workflow.decisions.filter((d) => d.signalKey === key);
  return ds[ds.length - 1];
}

function tabSignals(c, el) {
  if (!c.signals.length) { el.append(h("div", { class: "card empty" }, c.headline)); return; }
  const staff = S.me.permissions.includes("case.decide");
  for (const s of c.signals) {
    const dec = lastDecision(c, s.key);
    const card = h("section", { class: "card sig " + (s.severity === "Нягтлах шаардлагатай" ? "check" : "") },
      h("div", { class: "row" }, h("h2", { style: "margin:0;flex:1" }, s.title),
        chip(s.severity, s.severity === "Нягтлах шаардлагатай" ? "check" : "warn")),
      h("div", { class: "basis " + (s.basis === "Бүртгэлээр нотлогдсон" ? "ok" : "hint") }, s.basis),
      h("div", { class: "q" }, s.question),
      s.recommendation ? h("div", { class: "rec" }, h("strong", {}, "Зөвлөмж: "), s.recommendation) : null,
      h("ul", {}, s.items.map((i) => h("li", { class: i.hint ? "hint" : "" }, i.text))),
      dec ? h("p", { class: "small" }, chip("Шийдвэр: " + dec.decision, dec.decision === "Зөрчил нотлогдсон" ? "check" : "ok"),
        ` ${dec.by} · ${dec.at.replace("T", " ")}${dec.note ? " — " + dec.note : ""}`) : null);
    const acts = h("div", { class: "row" });
    if (staff) {
      const sel = h("select", {}, S.cfg.decisions.map((x) => h("option", { value: x }, x)));
      const note = h("input", { placeholder: "Үндэслэл, тэмдэглэл", style: "flex:1;min-width:200px" });
      acts.append(sel, note, h("button", { class: "secondary", onclick: async () => {
        if (!(await confirmDialog("Шийдвэр бүртгэх үү?", `«${s.title}»: ${sel.value}. Бүртгэсэн шийдвэр хандалтын бүртгэлд үлдэнэ.`, "Бүртгэх"))) return;
        try { await api(`/api/cases/${c.id}/decisions`, { method: "POST", body: JSON.stringify({ signalKey: s.key, decision: sel.value, note: note.value }) });
              toast("Шийдвэр бүртгэгдлээ"); openCase(c.id); } catch (e) { toast(e.message); } } }, "Шийдвэр бүртгэх"));
    }
    if (S.me.role === "candidate") {
      acts.append(h("button", { class: "primary", onclick: () => { S.tab = "explain"; S.preSignal = s.key; renderCase(); } }, "Тайлбар, нотлох баримт өгөх"));
    }
    if (S.me.permissions.includes("review.request"))
      acts.append(h("button", { class: "secondary", onclick: () => { S.tab = "explain"; S.preSignal = s.key; S.preReview = true; renderCase(); } }, "Хянуулах хүсэлт"));
    card.append(acts);
    el.append(card);
  }
}

function tabTimeline(c, el) {
  if (!c.companies.length) { el.append(h("div", { class: "card empty" }, "Холбогдох компани олдсонгүй.")); return; }
  for (const co of c.companies) {
    const card = h("section", { class: "card" },
      h("div", { class: "row" }, h("h2", { style: "margin:0;flex:1" }, co.name),
        chip(co.sector, co.sector === "Шууд давхцалтай" ? "check" : co.sector === "Ойролцоо салбар" ? "warn" : "muted"),
        chip(co.declared ? "Мэдүүлэгт тусгагдсан" : "Мэдүүлэгт байхгүй", co.declared ? "ok" : "check")),
      h("div", { class: "small muted" }, `${co.type} · ${co.activity} · ${co.address || ""}`),
      h("div", { class: "small", style: "margin-top:6px" }, "Одоогийн эзэмшигчид: ",
        co.ownersNow.length ? co.ownersNow.map((o, i) => [i ? ", " : "", `${o.label}${o.share ? " " + o.share + "%" : ""}`]) : "—"));
    if (co.lanes && co.lanes.length) card.append(gantt(co, c.nominationDate));
    for (const cy of co.cycles || []) {
      card.append(h("div", { class: "cyclebox" }, h("strong", {}, cy.sameParty ? "↺ Шилжүүлээд эргүүлэн авсан: " : "↪ Дамжуулж шилжүүлсэн: "),
        `${cy.out} → ${cy.back} (${cy.days} хоног) · ${cy.from} → ${cy.via} → ${cy.to}`, cy.hint ? " · нотлогдоогүй" : ""));
    }
    for (const p of co.passThrough || []) {
      card.append(h("div", { class: "cyclebox" }, h("strong", {}, "⏱ Түр зуурын эзэмшигч: "),
        `${p.party} — ${p.days} хоног (${p.start} → ${p.end})`));
    }
    card.append(h("ul", { class: "tl" }, co.events.map((e) =>
      h("li", { class: [e.kind, e.flag ? "flagged" : "", e.cycle ? "cycle" : ""].join(" ") },
        h("div", { class: "dt" }, e.date, e.flag ? "  · " + e.flag : ""),
        h("div", {}, e.text),
        e.to ? h("div", { class: "to" }, "→ " + e.to.map((t) => `${t.label}${t.share ? " (" + t.share + "%)" : ""}`).join("; ")) : null))));
    el.append(card);
  }
}


// ------------------------------------------------------------------ эзэмшлийн график (Gantt)
const LEVEL_COLOR = { self: "#1d5f7a", close: "#a8321c", indirect: "#c2410c", kin_hint: "#5b4fa8",
                      business: "#8a5a00", none: "#94a3b8" };
const LEVEL_LABEL = { self: "Нэр дэвшигч", close: "Ойрын хүн", indirect: "Дам хамаарал", kin_hint: "Нотлогдоогүй хамаатан",
                      business: "Бизнесийн хамтрагч", none: "Хамааралгүй" };

function svg(tag, attrs, text) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
}

function gantt(co, nomination) {
  const day = (s) => new Date(s + "T00:00:00Z").getTime();
  const nom = day(nomination || new Date().toISOString().slice(0, 10));
  const starts = co.lanes.flatMap((l) => l.segments.map((g) => day(g.start)));
  if (co.founded) starts.push(day(co.founded));
  const t0 = Math.min(...starts), t1 = nom + 180 * 864e5;
  const W = Math.max(520, Math.min(900, (document.querySelector(".detail")?.clientWidth || 900) - 80));
  const L = W < 700 ? 150 : 250, R = 20, top = 30, row = 38, H = top + co.lanes.length * row + 48;
  const maxChars = W < 700 ? 20 : 34;
  const x = (t) => L + (W - L - R) * (t - t0) / (t1 - t0);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img",
                            "aria-label": `${co.name}: эзэмшлийн түүхийн график` });
  // жилийн шугам
  for (let y = new Date(t0).getUTCFullYear() + 1; y <= new Date(t1).getUTCFullYear(); y++) {
    const xx = x(Date.UTC(y, 0, 1));
    root.append(svg("line", { x1: xx, x2: xx, y1: top - 6, y2: H - 44, stroke: "#e3e7ec" }));
    root.append(svg("text", { x: xx, y: top - 12, "text-anchor": "middle", "font-size": 12, fill: "#5f6b76" }, String(y)));
  }
  // эргүүлэн авсан хугацааг тодруулах
  for (const cy of co.cycles || []) {
    root.append(svg("rect", { x: x(day(cy.out)), y: top - 4, width: Math.max(2, x(day(cy.back)) - x(day(cy.out))),
                              height: co.lanes.length * row + 4, fill: "#fbece8", opacity: 0.9 }));
    root.append(svg("text", { x: (x(day(cy.out)) + x(day(cy.back))) / 2, y: H - 28, "text-anchor": "middle", "font-size": 12,
                              fill: "#a8321c", "font-weight": 600 }, `↺ ${cy.days} хоног`));
  }
  co.lanes.forEach((ln, i) => {
    const y = top + i * row;
    const color = LEVEL_COLOR[ln.level] || LEVEL_COLOR.none;
    const name = ln.label.length > maxChars ? ln.label.slice(0, maxChars - 1) + "…" : ln.label;
    const t = svg("text", { x: 0, y: y + 22, "font-size": 13, fill: "#1c2a33" }, name);
    t.append(svg("title", {}, `${ln.label} · ${LEVEL_LABEL[ln.level] || ""}`));
    root.append(t);
    for (const g of ln.segments) {
      const x0 = x(day(g.start)), x1 = x(g.end ? day(g.end) : t1);
      const bar = svg("rect", { x: x0, y: y + 8, width: Math.max(3, x1 - x0), height: 20, rx: 4, fill: color,
                                opacity: ln.level === "none" ? 0.55 : 0.9,
                                ...(ln.level === "kin_hint" ? { "stroke-dasharray": "4 3", stroke: "#fff", "stroke-width": 1.5 } : {}) });
      bar.append(svg("title", {}, `${ln.label}: ${g.start} → ${g.end || "одоо"}${g.share ? " · " + g.share + "%" : ""}`));
      root.append(bar);
      if (g.share && x1 - x0 > 44) root.append(svg("text", { x: x0 + 8, y: y + 22, "font-size": 12, fill: "#fff", "font-weight": 600 }, `${g.share}%`));
    }
  });
  // нэр дэвшсэн өдөр
  root.append(svg("line", { x1: x(nom), x2: x(nom), y1: top - 6, y2: H - 20, stroke: "#1c2a33", "stroke-width": 1.5, "stroke-dasharray": "5 4" }));
  root.append(svg("text", { x: x(nom) - 4, y: H - 6, "text-anchor": "end", "font-size": 12, fill: "#1c2a33", "font-weight": 600 }, "Нэр дэвшсэн ▸"));
  const legend = h("div", { class: "legend" }, [...new Set(co.lanes.map((l) => l.level))].map((lv) =>
    h("span", {}, h("i", { style: `background:${LEVEL_COLOR[lv] || LEVEL_COLOR.none}` }), LEVEL_LABEL[lv] || lv)));
  return h("figure", { class: "gantt" }, root, legend);
}


// ------------------------------------------------------------------ эзэмшлийн сүлжээ (network)
function network(c) {
  const W = Math.max(520, Math.min(860, (document.querySelector(".detail")?.clientWidth || 860) - 80)), H = 460, cx = W / 2, cy = H / 2;
  const FS = 13;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img",
                            "aria-label": "Нэр дэвшигч, компани, эзэмшигчдийн холбоо" });
  const cos = c.companies || [];
  const n = Math.max(cos.length, 1), R1 = cos.length > 1 ? 120 : 0, R2 = 190;
  const nodes = new Map(), edges = [];
  const add = (key, label, kind, x, y) => { if (!nodes.has(key)) nodes.set(key, { label, kind, x, y }); return nodes.get(key); };
  add("self", "Нэр дэвшигч", "self", cx, cy);
  cos.forEach((co, i) => {
    const a = (2 * Math.PI * i) / n - Math.PI / 2;
    const cxo = cos.length > 1 ? cx + R1 * Math.cos(a) * (W / 470) : cx + W / 4, cyo = cos.length > 1 ? cy + R1 * Math.sin(a) : cy;
    add("co:" + co.id, co.name.replace(/^SYN /, ""), co.sector === "Шууд давхцалтай" ? "company-hot" : "company", cxo, cyo);
    const owners = (co.lanes || []).filter((l) => l.level !== "self");
    const selfLane = (co.lanes || []).find((l) => l.level === "self");
    if (selfLane) edges.push(["self", "co:" + co.id, selfLane.segments.some((g) => !g.end)]);
    const dir = Math.atan2(cyo - cy, cxo - cx) || 0;           // төвөөс гадагш чиглэл
    (co.contracts || []).forEach((k) => {
      const key = "ag:" + k.agency;
      add(key, k.agency, "agency", cxo + 170 * Math.cos(dir + 0.75), cyo + 120 * Math.sin(dir + 0.75));
      edges.push(["co:" + co.id, key, true, "money", fmtMnt(k.amount)]);
    });
    owners.forEach((l, j) => {
      const b = dir - ((co.contracts || []).length ? 0.6 : 0) + (j - (owners.length - 1) / 2) * 1.0;
      const ownerCo = cos.find((o) => o.id !== co.id && l.label.split(" — ")[0] === o.name);   // эзэмшигч нь өөр компани
      const key = ownerCo ? "co:" + ownerCo.id : "p:" + l.label;
      if (!ownerCo) add(key, l.label.replace(/^SYN /, ""), l.level, cxo + 120 * Math.cos(b), cyo + 95 * Math.sin(b));
      const active = l.segments.some((g) => !g.end);
      edges.push([key, "co:" + co.id, active]);
    });
  });
  const clampX = (x) => Math.max(90, Math.min(W - 90, x)), clampY = (y) => Math.max(36, Math.min(H - 34, y));
  for (const nd of nodes.values()) { nd.x = clampX(nd.x); nd.y = clampY(nd.y); }
  for (const [a, b, active, kind, lbl] of edges) {
    const A = nodes.get(a), B = nodes.get(b);
    const money = kind === "money";
    root.append(svg("line", { x1: A.x, y1: A.y, x2: B.x, y2: B.y, stroke: money ? "#a8321c" : active ? "#5f6b76" : "#c3cbd3",
                              "stroke-width": money ? 3.5 : active ? 2 : 1.5, "stroke-dasharray": money || active ? "" : "5 4" }));
    if (money) root.append(svg("text", { x: (A.x + B.x) / 2 + 6, y: (A.y + B.y) / 2 - 6, "font-size": 12, fill: "#a8321c", "font-weight": 700 }, "₮ " + lbl));
  }
  const color = (k) => k === "company-hot" ? "#a8321c" : k === "company" ? "#5f6b76" : (LEVEL_COLOR[k] || LEVEL_COLOR.none);
  for (const nd of nodes.values()) {
    const isCo = nd.kind.startsWith("company");
    if (nd.kind === "agency") root.append(svg("polygon", { points: `${nd.x},${nd.y - 13} ${nd.x + 13},${nd.y} ${nd.x},${nd.y + 13} ${nd.x - 13},${nd.y}`, fill: "#a8321c" }));
    else if (isCo) root.append(svg("rect", { x: nd.x - 9, y: nd.y - 9, width: 18, height: 18, rx: 3, fill: "#fff", stroke: color(nd.kind), "stroke-width": 3 }));
    else root.append(svg("circle", { cx: nd.x, cy: nd.y, r: nd.kind === "self" ? 14 : 10, fill: color(nd.kind),
                                     ...(nd.kind === "kin_hint" ? { "stroke-dasharray": "3 2", stroke: "#fff", "stroke-width": 2 } : {}) }));
    const lbl = nd.label.length > 24 ? nd.label.slice(0, 23) + "…" : nd.label;
    const above = !isCo && nd.kind !== "self" && nd.y < cy - 40;          // дээд талын зангилааны шошгыг дээр нь
    const t = svg("text", { x: nd.x, y: above ? nd.y - 16 : nd.y + (nd.kind === "self" ? 32 : 26), "text-anchor": "middle", "font-size": FS,
                              fill: "#1c2a33", "font-weight": nd.kind === "self" || isCo ? 600 : 400 }, lbl);
    t.append(svg("title", {}, nd.label));
    root.append(t);
  }
  const legend = h("div", { class: "legend" },
    h("span", {}, h("i", { style: "background:#a8321c;border-radius:2px" }), "Салбартай давхцсан компани"),
    h("span", {}, h("i", { style: "background:#5f6b76;border-radius:2px" }), "Бусад компани"),
    h("span", {}, h("i", { style: "background:#a8321c;transform:rotate(45deg);width:10px" }), "Төрийн байгууллага (гэрээ, ₮)"),
    ...[...new Set([...nodes.values()].map((n) => n.kind).filter((k) => !k.startsWith("company") && k !== "agency"))].map((k) =>
      h("span", {}, h("i", { style: `background:${LEVEL_COLOR[k] || LEVEL_COLOR.none}` }), LEVEL_LABEL[k] || k)),
    h("span", {}, "Бүтэн шугам — одоо эзэмшиж буй; тасархай шугам — өмнө эзэмшиж байсан"));
  return h("figure", { class: "gantt network" }, root, legend);
}

function fileToB64(file) {
  return new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result).split(",")[1]);
    r.onerror = rej; r.readAsDataURL(file);
  });
}

function tabExplain(c, el) {
  const w = c.workflow;
  const sigTitle = (k) => (c.signals.find((s) => s.key === k) || {}).title || "Ерөнхий";
  const items = [
    ...w.explanations.map((x) => ({ ...x, kind: "exp" })),
    ...w.reviewRequests.map((x) => ({ ...x, kind: "req" })),
    ...w.decisions.map((x) => ({ ...x, kind: "dec" })),
  ].sort((a, b) => a.at.localeCompare(b.at));
  const intro = h("section", { class: "card" }, h("h2", {}, "Тайлбар өгөх, хянуулах журам"),
    h("ol", { class: "small" },
      h("li", {}, "Нэр дэвшигч өөрт хамаарах зүйлстэй танилцаж, тус бүрд нь албан ёсны тайлбар, нотлох баримт (PDF, PNG, JPEG, 2MB хүртэл) хавсаргана."),
      h("li", {}, "Мэдээлэл алдаатай эсвэл өөр хүнтэй андуурсан гэж үзвэл «Хянуулах хүсэлт» гаргана."),
      h("li", {}, "Шинжээч тайлбарыг үнэлж, зүйл бүр дээр шийдвэр бүртгэнэ."),
      h("li", {}, "Бүх алхам хандалтын хяналтын бүртгэлд үлдэнэ. Эцсийн шийдвэрийг эрх бүхий албан тушаалтан гаргана.")));
  el.append(intro);
  const thread = h("section", { class: "card thread" }, h("h2", {}, "Түүх"));
  if (!items.length) thread.append(h("p", { class: "muted small" }, "Одоогоор тайлбар, хүсэлт, шийдвэр алга."));
  for (const x of items) {
    const label = x.kind === "exp" ? "Тайлбар" : x.kind === "req" ? "Хянуулах хүсэлт" : "Шинжээчийн шийдвэр";
    thread.append(h("div", { class: "item " + x.kind },
      h("div", { class: "meta" }, `${label} · ${sigTitle(x.signalKey)} · ${x.by} · ${x.at.replace("T", " ")}`),
      x.kind === "dec" ? h("div", {}, h("strong", {}, x.decision), x.note ? " — " + x.note : "") : h("div", {}, x.text || x.reason),
      (x.attachments || []).length ? h("div", { class: "small" }, "Хавсралт: ",
        x.attachments.map((a, i) => [i ? ", " : "", h("a", { href: "#", onclick: (ev) => { ev.preventDefault(); download(a); } }, `${a.name} (${Math.round(a.size / 1024)} KB)`)])) : null));
  }
  el.append(thread);

  const sigSel = () => h("select", {}, h("option", { value: "" }, "Ерөнхий"),
    c.signals.map((s) => h("option", { value: s.key, selected: S.preSignal === s.key }, s.title)));
  if (S.me.permissions.includes("explanation.submit")) {
    const sel = sigSel(), ta = h("textarea", { placeholder: "Албан ёсны тайлбар (жишээ нь: шилжүүлэг ямар үндэслэлээр хийгдсэн, хамаарлын талаар)", maxlength: "5000" });
    const file = h("input", { type: "file", accept: ".pdf,.png,.jpg,.jpeg", multiple: true });
    el.append(h("section", { class: "card" }, h("h2", {}, "Тайлбар, нотлох баримт хавсаргах"),
      h("div", { class: "row" }, "Аль зүйлд:", sel), ta, h("div", { class: "row", style: "margin-top:8px" }, file,
        h("button", { class: "primary", onclick: async () => {
          try {
            const atts = [];
            for (const f of file.files) atts.push({ name: f.name, data: await fileToB64(f) });
            await api(`/api/cases/${c.id}/explanations`, { method: "POST", body: JSON.stringify({ signalKey: sel.value, text: ta.value, attachments: atts }) });
            toast("Тайлбар илгээгдлээ"); S.preSignal = null; openCase(c.id);
          } catch (e) { toast(e.message); } } }, "Илгээх"))));
  }
  if (S.me.permissions.includes("review.request")) {
    const sel = sigSel(), ta = h("textarea", { placeholder: "Юуг хянуулах вэ? (жишээ нь: өөр хүнтэй андуурсан, бүртгэлийн огноо алдаатай)", maxlength: "2000" });
    const sec = h("section", { class: "card" }, h("h2", {}, "Хянуулах хүсэлт гаргах"),
      h("div", { class: "row" }, "Аль зүйлд:", sel), ta,
      h("button", { class: "secondary", style: "margin-top:8px", onclick: async () => {
        try { await api(`/api/cases/${c.id}/review-requests`, { method: "POST", body: JSON.stringify({ signalKey: sel.value, reason: ta.value }) });
              toast("Хүсэлт бүртгэгдлээ"); S.preReview = false; openCase(c.id); } catch (e) { toast(e.message); } } }, "Хүсэлт илгээх"));
    el.append(sec);
    if (S.preReview) { sec.scrollIntoView({ behavior: "smooth" }); S.preReview = false; }
  }
}

async function download(a) {
  const r = await fetch("/api/attachments/" + a.sha256, { headers: { Authorization: "Bearer " + S.token } });
  if (!r.ok) return toast("Татах эрх байхгүй");
  const url = URL.createObjectURL(await r.blob());
  const link = h("a", { href: url, download: a.name }); document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}

// ------------------------------------------------------------------ аюулгүй байдал / audit
async function showSecurity() {
  S.view = "security"; renderNav();
  if (S.me.role === "auditor") $("#caseList").replaceChildren(h("p", { class: "small muted" },
    "Аудитор нэр дэвшигчийн мэдээллийг харахгүй. Зөвхөн хэн, хэзээ, ямар зорилгоор хандсаныг хянана."));
  const d = $("#detail");
  let sec, aud;
  try { [sec, aud] = await Promise.all([api("/api/security"), api("/api/audit")]); }
  catch (e) { d.replaceChildren(h("div", { class: "card err" }, e.message)); return; }
  const chain = sec.chain;
  d.replaceChildren(
    h("h1", {}, "Аюулгүй байдал"),
    h("div", { class: "grid2" },
      h("section", { class: "card" }, h("h2", {}, "Хандалтын хяналтын бүртгэл"),
        h("div", { class: "headline " + (chain.ok ? "calm" : "check") }, chain.ok ? `✓ Бүртгэл бүрэн (${chain.entries} бичлэг)` : `✖ Бүртгэл өөрчлөгдсөн: ${chain.brokenAt}-р бичлэг`),
        h("p", { class: "small muted" }, "Бичлэг бүр өмнөхтэйгээ холбоотой тул нэг мөр засах, устгахад шууд илэрнэ."),
        h("p", { class: "small" }, sec.anchors.ok ? `✓ Баталгаажуулалт бүрэн (${sec.anchors.checked} шалгасан)` : `✖ Баталгаажуулалт зөрсөн: ${sec.anchors.mismatch.join(", ")}`),
        sec.anchors.last ? h("p", { class: "small muted" }, `Сүүлийн баталгаажуулалт: #${sec.anchors.last.seq} · ${sec.anchors.last.hash.slice(0, 16)}… · ${sec.anchors.last.ts}`) : null,
        h("p", { class: "small" }, chip(sec.attachmentsEncrypted ? "Хавсралт шифрлэгдсэн (AES-256-GCM)" : "Хавсралт шифрлэгдээгүй", sec.attachmentsEncrypted ? "ok" : "check")),
        h("dl", { class: "kv" }, h("dt", {}, "Тохиргооны хувилбар"), h("dd", {}, sec.configVersion),
          h("dt", {}, "Үнэлгээ хийсэн"), h("dd", {}, sec.generatedAt),
          h("dt", {}, "Тайлбар, хүсэлт, шийдвэр"), h("dd", {}, `${sec.store.explanations} / ${sec.store.reviewRequests} / ${sec.store.decisions}`))),
      h("section", { class: "card" }, h("h2", {}, "Хамгаалалтын арга хэмжээ"), h("ul", { class: "small" }, sec.controls.map((x) => h("li", {}, x))))),
    evalCard(sec.eval),
    h("section", { class: "card" }, h("h2", {}, `Сэрэмжлүүлэг (${sec.alerts.length})`),
      sec.alerts.length ? auditTable(sec.alerts) : h("p", { class: "small muted" }, "Сэрэмжлүүлэг алга.")),
    h("section", { class: "card" }, h("h2", {}, "Сүүлийн хандалтууд"), auditTable(aud.entries.slice(0, 60))),
    sec.dataReport && sec.dataReport.warnings.length ? h("section", { class: "card" }, h("h2", {}, "Өгөгдлийн чанарын анхааруулга"),
      h("ul", { class: "small" }, sec.dataReport.warnings.map((x) => h("li", {}, x)))) : null);
}

function auditTable(rows) {
  return h("table", {}, h("tr", {}, ["#", "Цаг", "Хэрэглэгч", "Үйлдэл", "Хэрэг", "Зорилго", "Үр дүн"].map((x) => h("th", {}, x))),
    rows.map((e) => h("tr", {}, h("td", {}, e.seq), h("td", {}, e.ts.replace("T", " ")), h("td", {}, `${e.user} (${e.role || "—"})`),
      h("td", {}, e.action), h("td", {}, e.target || ""), h("td", {}, e.purpose || ""),
      h("td", {}, chip(e.result, e.result === "ok" ? "ok" : "check")))));
}

function evalCard(ev) {
  if (!ev) return h("section", { class: "card" }, h("h2", {}, "Загварын нарийвчлал"), h("p", { class: "small muted" }, "Нарийвчлалын хэмжилт хараахан хийгдээгүй байна."));
  const pct = (x) => (x === null || x === undefined) ? "—" : (100 * x).toFixed(1) + "%";
  return h("section", { class: "card" }, h("h2", {}, "Загварын нарийвчлал (туршилтын багц)"),
    h("p", { class: "small muted" }, ev.note),
    h("table", {}, h("tr", {}, ["Хэмжүүр", "Буруу эерэг (FP)", "Буруу сөрөг (FN)", "Нарийвчлал", "Бүрэн хамрал", "Тоо"].map((x) => h("th", {}, x))),
      ev.rows.map((r) => h("tr", {}, h("td", {}, r.name), h("td", {}, pct(r.fpRate)), h("td", {}, pct(r.fnRate)),
        h("td", {}, pct(r.precision)), h("td", {}, pct(r.recall)), h("td", {}, r.n)))));
}

boot();
