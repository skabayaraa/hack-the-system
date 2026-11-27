"use strict";
// Өгөгдлийг серверээс авна: олон нийтэд /api/vacancy (нууцалсан), ажилтанд /api/vacancy/unlock (кодоор, нууцлалгүй).
// Бүтэн хувилбар зөвхөн санах ойд — хуудсыг шинэчлэхэд дахин нууцлагдана.
let D = null;

const TYPE = {
  state: { name: "Төрийн албан тушаал", color: "var(--state)" },
  private: { name: "Хувийн компанийн эзэмшил, албан тушаал", color: "var(--private)" },
  overlap: { name: "Давхардсан хугацаа (төрийн алба + хувийн ашиг сонирхол)", color: "var(--overlap)" },
};
const level = (p) => p >= 55 ? { k: "hi", t: "Өндөр эрсдэл", c: "var(--hi)" }
  : p >= 25 ? { k: "mid", t: "Дунд эрсдэл", c: "var(--mid)" } : { k: "lo", t: "Бага эрсдэл", c: "var(--lo)" };

// ------------------------------------------------------------------ туслах
const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";
function el(tag, attrs = {}, ...kids) {
  const n = tag.startsWith("svg:") ? document.createElementNS(NS, tag.slice(4)) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") n.textContent = v; else if (k.startsWith("on")) n.addEventListener(k.slice(2), v); else n.setAttribute(k, v);
  }
  kids.flat().forEach((c) => c != null && n.append(c));
  return n;
}
const ym = (s) => { const [y, m] = s.split("-").map(Number); return y + (m - 1) / 12; };
const months = (a, b) => Math.round((ym(b) - ym(a)) * 12);
const fmtYm = (s) => { const [y, m] = s.split("-"); return `${y}.${m}`; };
const dur = (a, b) => { const n = months(a, b), y = Math.floor(n / 12), m = n % 12; return [y ? `${y} жил` : "", m ? `${m} сар` : ""].filter(Boolean).join(" ") || "1 сараас бага"; };
// Компанийн нэр («Замын Хөгжил ХХК», «Зам-***** ХХК»), тоо, он сарыг тодоор: текстийг хэсэгчлэн <b>/tspan болгоно
// (innerHTML ашиглахгүй). Хүний нүд урт өгүүлбэр биш тоо, он жил, түлхүүр үг дээр тогтдог.
// Компанийн нэрсийг сервер өгнө (D.companies — олон нийтэд нууцалсан хэлбэрээр), тиймээс таах шаардлагагүй.
const NUM = [
  String.raw`\d{4}\.\d{2}(?:–\d{4}\.\d{2})?`,     // 2021.03–2021.06, 2025.09
  String.raw`\d{4}–\d{4}(?: онд)?`,              // 2015–2021 онд
  String.raw`\d+(?:\.\d+)? (?:тэрбум ₮|сая ₮)`,  // 3.4 тэрбум ₮
  String.raw`\d+ (?:жил|сарын|сар|удаа|компани)`, // 12 жил, 4 сарын, 3 сар
  String.raw`\d+(?:\.\d+)?%(?:-ийн|-ийг)?`,                // 20%-ийн
  String.raw`\d{4} он(?:д|ы)?`,                  // 2020 онд
].join("|");
const reEsc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
let TOK, IS_CO, IS_NUM;
function buildTokens(companies) {
  const co = companies.map(reEsc).sort((a, b) => b.length - a.length).join("|") || "(?!)";
  TOK = new RegExp(`(${co}|${NUM})`, "g");
  IS_CO = new RegExp(`^(?:${co})$`);
  IS_NUM = new RegExp(`^(?:${NUM})$`);
}
function rich(text, svg) {
  return String(text).split(TOK).filter((p) => p).map((p) => {
    const kind = IS_CO.test(p) ? "co" : IS_NUM.test(p) ? "num" : "";
    if (svg) return el("svg:tspan", kind === "co" ? { "font-weight": 700, fill: "#13263a", text: p } : { text: p });
    return kind ? el("b", { class: kind, text: p }) : document.createTextNode(p);
  });
}
const fmtPts = (v) => Number.isInteger(v) ? String(v) : v.toFixed(1);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const tip = $("tip");
function showTip(e, html) {
  tip.innerHTML = html; tip.hidden = false;
  const r = (e.currentTarget || e.target).getBoundingClientRect();
  const x = e.clientX ?? r.left + r.width / 2, y = e.clientY ?? r.top;
  tip.style.left = Math.max(8, Math.min(x + 14, innerWidth - tip.offsetWidth - 8)) + "px";
  tip.style.top = Math.max(y - tip.offsetHeight - 12, 8) + "px";
}
const hideTip = () => { tip.hidden = true; };

// ------------------------------------------------------------------ хугацааны шугам
function overlaps(rows) {
  const st = rows.filter((r) => r.type === "state"), out = [];
  rows.forEach((r, i) => {
    if (r.type !== "private") return;
    st.forEach((s) => {
      const a = ym(r.from) > ym(s.from) ? r.from : s.from, b = ym(r.to) < ym(s.to) ? r.to : s.to;
      if (ym(b) > ym(a)) out.push({ row: i, from: a, to: b, with: s.label });
    });
  });
  return out;
}

// compact: нарийн багана (ажилтны горим) — нэрийг баганын дээр, мөрийг бүтэн өргөнөөр
function timeline(c, compact) {
  const Y0 = 2014, Y1 = 2027, W = compact ? 400 : 1000, LW = compact ? 0 : 330, PAD = compact ? 30 : 34;
  const RH = compact ? 46 : 34, TOP = compact ? 18 : 8, BAR = compact ? 22 : 7;
  const H = TOP + c.rows.length * RH + 30;
  const x = (s) => LW + PAD / 2 + ((ym(s) - Y0) / (Y1 - Y0)) * (W - LW - PAD);
  const svg = el("svg:svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `${c.name}: эзэмшил, албан тушаалын хугацааны шугам` });
  for (let y = Y0; y <= Y1; y++) {
    const gx = x(`${y}-01`);
    svg.append(el("svg:line", { x1: gx, x2: gx, y1: TOP - 4, y2: H - 24, stroke: "#e6eef6", "stroke-width": 1 }));
    if (y % (compact ? 3 : 2) === 0 || y === Y1) svg.append(el("svg:text", { x: gx, y: H - 8, "text-anchor": "middle", class: "yr", text: y }));
  }
  const seg = (r, i, type, extra) => {
    const x1 = x(r.from), x2 = Math.max(x(r.to), x1 + 3), yy = TOP + i * RH + BAR;
    const title = type === "overlap" ? "Давхардсан хугацаа" : r.label;
    const html = `<b>${esc(title)}</b>${fmtYm(r.from)} – ${fmtYm(r.to)} · ${dur(r.from, r.to)}${extra || ""}`;
    svg.append(el("svg:g", { class: "seg", tabindex: 0, "aria-label": `${title}: ${fmtYm(r.from)} – ${fmtYm(r.to)}, ${dur(r.from, r.to)}`,
      onmousemove: (e) => showTip(e, html), onmouseleave: hideTip, onfocus: (e) => showTip(e, html), onblur: hideTip },
      el("svg:rect", { x: x1, y: yy - 4, width: x2 - x1, height: 26, fill: "transparent" }),
      el("svg:rect", { x: x1, y: yy, width: x2 - x1, height: 18, rx: 4, fill: TYPE[type].color,
        stroke: type === "overlap" ? "#fff" : "none", "stroke-width": type === "overlap" ? 2 : 0 })));
  };
  c.rows.forEach((r, i) => {
    svg.append(el("svg:text", { x: compact ? PAD / 2 : 0, y: TOP + i * RH + (compact ? 14 : 20), class: compact ? "lbl sm" : "lbl" }, rich(r.label, true)));
    seg(r, i, r.type);
  });
  overlaps(c.rows).forEach((o) => seg(o, o.row, "overlap", `<br>Тэр үед: ${esc(o.with)}`));
  const nx = x(D.nomination);
  svg.append(el("svg:line", { x1: nx, x2: nx, y1: TOP - 6, y2: H - 24, stroke: "#13263a", "stroke-width": 1.5, "stroke-dasharray": "4 3" }));
  svg.append(el("svg:text", { x: nx - 4, y: TOP - 8, "text-anchor": "end", class: "yr", text: "томилгоо" }));
  return el("div", { class: "tl" }, el("h4", { text: "Хугацааны шугам" }), svg);
}

// ------------------------------------------------------------------ карт
// Хүний дүрс (нэр, зураг биш): эрсдэлийн өнгөөр хүрээлсэн энгийн дүрс
function avatar(L, size) {
  return el("svg:svg", { class: `ava ${L.k}`, viewBox: "0 0 56 56", width: size, height: size, "aria-hidden": "true" },
    el("svg:circle", { cx: 28, cy: 28, r: 26, class: "ava-bg" }),
    el("svg:circle", { cx: 28, cy: 21, r: 9, class: "ava-fg" }),
    el("svg:path", { d: "M11 46c2.5-9.5 9.5-14 17-14s14.5 4.5 17 14", class: "ava-fg" }));
}
const MAX_PTS = 20;   // нэг бүрэлдэхүүний дээд жин (%)
const rankOf = (c) => 1 + D.candidates.filter((x) => x.pct > c.pct).length;
function card(c, i, compact) {
  const L = level(c.pct);
  return el("article", { class: "card cand", "aria-labelledby": `c${i}` },
    el("div", { class: "cand-h" },
      el("div", { class: "who-row" }, avatar(L, 60),
        el("div", { class: "who" },
          el("h3", { id: `c${i}` }, `Горилогч ${i + 1} `, el("span", { class: `rank ${L.k}`, text: `эрсдэлээр ${rankOf(c)}-р` })),
          el("div", { class: "id", text: `${c.name} · ${c.reg}` }),
          el("div", { class: "now" }, rich(c.now)))),
      el("div", { class: `badge ${L.k}` },
        el("span", { class: "pct", text: `${c.pct}%` }),
        el("span", { class: "lvl" }, el("span", { class: "dot", style: `background:${L.c}`, "aria-hidden": "true" }), L.t),
        el("div", { class: "meter", "aria-hidden": "true" }, el("b", { style: `width:${c.pct}%;background:${L.c}` })))),
    el("div", { class: "tldr" }, el("span", { class: "tldr-k", text: "Гол дүгнэлт" }), el("p", {}, rich(c.summary))),
    el("h4", { class: "sec", text: "Шалтгаан (бүрэлдэхүүн бүр 0–20%)" }),
    c.reasons.length ? null : el("p", { class: "none", text: "Эрсдэл нэмэгдүүлэх зүйл илрээгүй." }),
    el("ul", { class: "reasons" }, c.reasons.map((r) => el("li", {},
      el("span", { class: "r-h" }, el("b", { text: r.label }), el("span", { class: `pts ${L.k}`, text: `+${fmtPts(r.pts)}%`, title: "Эрсдэлийн индекст нэмэгдсэн хувь" })),
      el("span", { class: "r-bar", role: "img", "aria-label": `${r.label}: ${fmtPts(r.pts)}% / ${MAX_PTS}%` },
        el("b", { style: `width:${Math.min(100, (r.pts / MAX_PTS) * 100)}%;background:${L.c}` })),
      el("span", { class: "r-t" }, rich(r.text))))),
    el("h4", { class: "sec", text: "Анхаарах" }),
    el("ul", { class: "status" }, c.status.map((t) => el("li", {}, rich(t)))),
    timeline(c, compact));
}

// ------------------------------------------------------------------ харьцуулалт
function compare() {
  const box = $("cmp"), C = D.candidates;
  box.replaceChildren();
  C.forEach((c, i) => {
    const L = level(c.pct);
    const html = `<b>Горилогч ${i + 1} · ${esc(c.name)}</b>${c.pct}% — ${L.t}`;
    box.append(el("div", { class: "cmp-row" },
      el("div", { class: "nm" }, avatar(L, 34), el("span", {}, `Горилогч ${i + 1}`, el("small", { text: c.name }))),
      el("div", { class: "track", tabindex: 0, "aria-label": `Горилогч ${i + 1}: ${c.pct}%, ${L.t}`,
        onmousemove: (e) => showTip(e, html), onmouseleave: hideTip, onfocus: (e) => showTip(e, html), onblur: hideTip },
        el("div", { class: "bar", style: `width:${c.pct}%;background:${L.c}` }),
        el("span", { class: "th", style: "left:25%", "aria-hidden": "true" }),
        el("span", { class: "th", style: "left:55%", "aria-hidden": "true" })),
      el("div", { class: "v", text: `${c.pct}%` })));
  });
  box.append(el("div", { class: "axis", "aria-hidden": "true" }, el("i"),
    el("div", {}, [0, 25, 55, 100].map((v) => el("span", { style: `left:${v}%`, text: `${v}%` }))), el("i")));
  $("cmpTable").replaceChildren(
    el("tr", {}, ["Горилогч", "РД", "Эрсдэл", "Түвшин"].map((t) => el("th", { text: t }))),
    ...C.map((c, i) => el("tr", {}, [`${i + 1}. ${c.name}`, c.reg, `${c.pct}%`, level(c.pct).t].map((t) => el("td", { text: t })))));
}

// ------------------------------------------------------------------ зурах
function render() {
  const staff = !D.masked;
  buildTokens(D.companies || []);
  document.body.classList.toggle("staff", staff);
  $("staffBar").hidden = !staff;
  $("privBar").hidden = staff;
  $("loginT").textContent = staff ? "Гарах" : "Ажилтны нэвтрэх";
  $("loginS").textContent = staff ? "Ажилтны горим — дахин нууцлах" : "Нэвтэрвэл нууцлалгүй дэлгэрэнгүй мэдээлэл харагдана";
  $("vacT").textContent = D.vacancy.post;
  $("post").textContent = `${D.vacancy.title} · ${D.candidates.length} горилогчийг харьцуулж байна`;
  $("duties").replaceChildren(...D.vacancy.duties.map((d) => el("li", { text: d })));
  $("cands").replaceChildren(...D.candidates.map((c, i) => card(c, i, true)));
  compare();
}

async function loadPublic() {
  const r = await fetch("/api/vacancy");
  D = await r.json();
  render();
}

// ------------------------------------------------------------------ ажилтны нэвтрэлт
const dlg = $("dlg");
$("loginBtn").addEventListener("click", () => {
  if (D && !D.masked) { loadPublic(); return; }          // гарах → дахин далдална
  $("code").value = ""; $("dlgErr").textContent = "";
  dlg.showModal(); $("code").focus();
});
$("dlgCancel").addEventListener("click", () => dlg.close());
$("dlgForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await fetch("/api/vacancy/unlock", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code: $("code").value }) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { $("dlgErr").textContent = j.error || "Алдаа гарлаа"; $("code").select(); return; }
  dlg.close();
  D = j;
  render();
  window.scrollTo({ top: 0 });
});

$("legend").append(
  ...["state", "private", "overlap"].map((k) => el("span", {}, el("i", { style: `background:${TYPE[k].color}` }), TYPE[k].name)),
  el("span", {}, el("i", { class: "nom" }), "Томилгооны огноо"));
loadPublic();
