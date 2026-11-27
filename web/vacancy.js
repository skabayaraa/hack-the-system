"use strict";
// ЗОХИОМОЛ жишээ өгөгдөл. Хүн, компани бодит биш.
const NOMINATION = "2026-06";
const TODAY = "2026-11";
const DUTIES = ["Яамны төсөв, санхүүжилт", "Замын хөрөнгө оруулалтын төсөл сонгох", "Худалдан авах ажиллагаа, гэрээний санхүүжилт", "Төслийн гүйцэтгэлийн төлбөр батлах"];

const CANDS = [
  {
    reg: "УП85****45", name: "Б.Төмөр*****", now: "Хувийн хэвшил — гүйцэтгэх захирал", pct: 78,
    why: "Нэр дэвшигчийн 12 жил эзэмшсэн замын барилгын компани энэ яамнаас гэрээ авсан, эзэмшлээ томилгооноос 4 сарын өмнө эхнэр, нөхөртөө шилжүүлсэн. Нэр дэвшигч томилогдвол яг энэ компанийн гэрээний санхүүжилт, төлбөрийг батлах эрхтэй болно.",
    facts: [
      "Зам-***** ХХК 2025 оны 9 дүгээр сард Зам тээврийн яамнаас 3.4 тэрбум ₮-ийн гэрээ авсан.",
      "2016–2019 онд яамны хөрөнгө оруулалтын мэргэжилтэн байхдаа тус компанийн хувьцааг эзэмшиж байсан (давхардсан хугацаа).",
      "60%-ийн эзэмшлийг 2026 оны 2 дугаар сард эхнэр, нөхөртөө шилжүүлсэн; ашиг сонирхлын мэдүүлэгт тусгаагүй.",
      "Хайрга-*** ХХК (2020 онд байгуулсан) замын материал нийлүүлдэг — албан тушаалын чиг үүрэгтэй давхцана.",
    ],
    parts: [["Зөрчлийн зам (гэрээ)", 20], ["Салбартай давхцал", 25], ["Томилгооны өмнөх шилжүүлэг", 20], ["Мэдүүлгийн зөрүү", 10], ["Шинэ компани", 3]],
    rows: [
      { label: "ЗТЯ — хөрөнгө оруулалтын мэргэжилтэн", type: "state", from: "2016-03", to: "2019-08" },
      { label: "Зам-***** ХХК — хувьцаа эзэмшигч (60%)", type: "private", from: "2014-05", to: "2026-02" },
      { label: "Эхнэр, нөхөр — Зам-***** ХХК (60%)", type: "private", from: "2026-02", to: TODAY },
      { label: "Хайрга-*** ХХК — гүйцэтгэх захирал", type: "private", from: "2020-01", to: TODAY },
    ],
  },
  {
    reg: "ЧД79****12", name: "Г.Оюун*****", now: "Төрийн аудитын газар — ахлах аудитор", pct: 41,
    why: "Нэр дэвшигч өмнө нь ачаа тээврийн компанийг удирдаж, хувьцааг нь эзэмшиж байсан. Тээврийн салбар энэ яамны зохицуулалтад хамаарна. Эзэмшлээ 2020 онд худалдсан ч төрийн албанд орсны дараа 3 сар захирлын албан тушаалаа хавсран хашсан.",
    facts: [
      "Логистик-*** ХХК (ачаа тээвэр) — 2015–2021 онд гүйцэтгэх захирал, 2015–2020 онд 20%-ийн хувьцаа эзэмшигч.",
      "2021 оны 3–6 дугаар сард аудитор, компанийн захирал хоёр албыг давхар хашсан.",
      "Одоогоор тус компанид эзэмшилгүй; яамнаас гэрээ авсан бүртгэл олдоогүй.",
    ],
    parts: [["Салбартай давхцал", 18], ["Давхардсан хугацаа", 15], ["Мэдүүлгийн зөрүү", 8]],
    rows: [
      { label: "Логистик-*** ХХК — гүйцэтгэх захирал", type: "private", from: "2015-02", to: "2021-06" },
      { label: "Логистик-*** ХХК — хувьцаа эзэмшигч (20%)", type: "private", from: "2015-02", to: "2020-12" },
      { label: "Төрийн аудитын газар — ахлах аудитор", type: "state", from: "2021-03", to: TODAY },
    ],
  },
  {
    reg: "ИЕ90****07", name: "Д.Номин*****", now: "Сангийн яам — ахлах эдийн засагч", pct: 12,
    why: "Нэр дэвшигч хэвлэлийн жижиг компанийн хувьцааг 2 жил эзэмшээд төрийн албанд орохоосоо өмнө худалдсан. Энэ салбар зам тээврийн яамны чиг үүрэгтэй давхцахгүй, төрийн албатай давхардсан хугацаа байхгүй.",
    facts: [
      "Хэвлэл-*** ХХК — 2017–2019 онд хувьцаа эзэмшигч; төрийн албанд орохоос 3 сарын өмнө худалдсан.",
      "Ижил хаягт бүртгэлтэй нэг компани илэрсэн — хамаарал нотлогдоогүй.",
    ],
    parts: [["Эзэмшлийн өөрчлөлт", 7], ["Дам холбоо (нотлогдоогүй)", 5]],
    rows: [
      { label: "Хэвлэл-*** ХХК — хувьцаа эзэмшигч", type: "private", from: "2017-04", to: "2019-02" },
      { label: "Сангийн яам — эдийн засагч, ахлах эдийн засагч", type: "state", from: "2019-05", to: TODAY },
    ],
  },
];

const TYPE = {
  state: { name: "Төрийн албан тушаал", color: "var(--state)" },
  private: { name: "Хувийн компанийн эзэмшил, албан тушаал", color: "var(--private)" },
  overlap: { name: "Давхардсан хугацаа (төрийн алба + хувийн ашиг сонирхол)", color: "var(--overlap)" },
};
const level = (p) => p >= 55 ? { k: "hi", t: "Яаралтай нягтлах", c: "var(--hi)" }
  : p >= 25 ? { k: "mid", t: "Дунд эрсдэл", c: "var(--mid)" } : { k: "lo", t: "Энгийн", c: "var(--lo)" };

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

const tip = $("tip");
function showTip(e, html) {
  tip.innerHTML = html; tip.hidden = false;
  const r = (e.currentTarget || e.target).getBoundingClientRect();
  const x = e.clientX ?? r.left + r.width / 2, y = e.clientY ?? r.top;
  tip.style.left = Math.min(x + 14, innerWidth - tip.offsetWidth - 8) + "px";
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

function timeline(c) {
  const Y0 = 2014, Y1 = 2027, W = 1000, LW = 330, PAD = 14, RH = 34, TOP = 8;
  const H = TOP + c.rows.length * RH + 30;
  const x = (s) => LW + ((ym(s) - Y0) / (Y1 - Y0)) * (W - LW - PAD);
  const svg = el("svg:svg", { viewBox: `0 0 ${W} ${H}`, role: "img",
    "aria-label": `${c.name}: эзэмшил, албан тушаалын хугацааны шугам` });
  for (let y = Y0; y <= Y1; y++) {
    const gx = x(`${y}-01`);
    svg.append(el("svg:line", { x1: gx, x2: gx, y1: TOP - 4, y2: H - 24, stroke: "#e6eef6", "stroke-width": 1 }));
    if (y % 2 === 0 || y === Y1) svg.append(el("svg:text", { x: gx, y: H - 8, "text-anchor": "middle", class: "yr", text: y }));
  }
  const seg = (r, i, type, extra) => {
    const x1 = x(r.from), x2 = Math.max(x(r.to), x1 + 3), yy = TOP + i * RH + 7;
    const title = `${type === "overlap" ? "Давхардсан хугацаа" : r.label}`;
    const g = el("svg:g", { class: "seg", tabindex: 0, "aria-label": `${title}: ${fmtYm(r.from)} – ${fmtYm(r.to)}, ${dur(r.from, r.to)}`,
      onmousemove: (e) => showTip(e, `<b>${title}</b>${fmtYm(r.from)} – ${fmtYm(r.to)} · ${dur(r.from, r.to)}${extra || ""}`),
      onmouseleave: hideTip, onfocus: (e) => showTip(e, `<b>${title}</b>${fmtYm(r.from)} – ${fmtYm(r.to)} · ${dur(r.from, r.to)}${extra || ""}`), onblur: hideTip },
      el("svg:rect", { x: x1, y: yy - 4, width: x2 - x1, height: 26, fill: "transparent" }),
      el("svg:rect", { x: x1, y: yy, width: x2 - x1, height: 18, rx: 4, fill: TYPE[type].color,
        stroke: type === "overlap" ? "#fff" : "none", "stroke-width": type === "overlap" ? 2 : 0 }));
    svg.append(g);
  };
  c.rows.forEach((r, i) => {
    svg.append(el("svg:text", { x: 0, y: TOP + i * RH + 20, class: "lbl", text: r.label }));
    seg(r, i, r.type);
  });
  overlaps(c.rows).forEach((o) => seg(o, o.row, "overlap", `<br>Тэр үед: ${o.with}`));
  const nx = x(NOMINATION);
  svg.append(el("svg:line", { x1: nx, x2: nx, y1: TOP - 6, y2: H - 24, stroke: "#13263a", "stroke-width": 1.5, "stroke-dasharray": "4 3" }));
  svg.append(el("svg:text", { x: nx - 4, y: TOP + 2, "text-anchor": "end", class: "yr", text: "томилгоо" }));
  return el("div", { class: "tl" }, el("h4", { text: "Эзэмшил, албан тушаалын хугацааны шугам" }), svg);
}

// ------------------------------------------------------------------ карт
function card(c, i) {
  const L = level(c.pct);
  return el("article", { class: "card cand", "aria-labelledby": `c${i}` },
    el("div", { class: "cand-h" },
      el("div", { class: "who" },
        el("div", { class: "id", text: `РД: ${c.reg}  |  Нэр: ${c.name}` }),
        el("h3", { id: `c${i}`, text: `Нэр дэвшигч ${i + 1}` }),
        el("div", { class: "now", text: `Одоогийн ажил: ${c.now}` })),
      el("div", { class: `badge ${L.k}` },
        el("span", { class: "pct", text: `${c.pct}%` }),
        el("span", { class: "lvl" }, el("span", { class: "dot", style: `background:${L.c}`, "aria-hidden": "true" }), L.t),
        el("div", { class: "meter", "aria-hidden": "true" }, el("b", { style: `width:${c.pct}%;background:${L.c}` })))),
    el("p", { class: "why", text: c.why }),
    el("ul", { class: "facts" }, c.facts.map((f) => el("li", { text: f }))),
    el("div", { class: "parts", "aria-label": "Эрсдэлийн индексийн задаргаа" },
      c.parts.map(([n, v]) => el("span", {}, `${n} `, el("b", { text: `+${v}` })))),
    timeline(c));
}

// ------------------------------------------------------------------ харьцуулалт
function compare() {
  const box = $("cmp");
  CANDS.forEach((c, i) => {
    const L = level(c.pct);
    const html = `<b>Нэр дэвшигч ${i + 1} · ${c.name}</b>${c.pct}% — ${L.t}`;
    box.append(el("div", { class: "cmp-row" },
      el("div", { class: "nm" }, `Нэр дэвшигч ${i + 1}`, el("small", { text: c.name })),
      el("div", { class: "track", tabindex: 0, "aria-label": `Нэр дэвшигч ${i + 1}: ${c.pct}%, ${L.t}`,
        onmousemove: (e) => showTip(e, html), onmouseleave: hideTip, onfocus: (e) => showTip(e, html), onblur: hideTip },
        el("div", { class: "bar", style: `width:${c.pct}%;background:${L.c}` }),
        el("span", { class: "th", style: "left:25%", "aria-hidden": "true" }),
        el("span", { class: "th", style: "left:55%", "aria-hidden": "true" })),
      el("div", { class: "v", text: `${c.pct}%` })));
  });
  box.append(el("div", { class: "axis", "aria-hidden": "true" }, el("i"),
    el("div", {}, [0, 25, 55, 100].map((v) => el("span", { style: `left:${v}%`, text: `${v}%` }))), el("i")));
  $("cmpTable").append(
    el("tr", {}, ["Нэр дэвшигч", "РД", "Эрсдэл", "Түвшин"].map((t) => el("th", { text: t }))),
    CANDS.map((c, i) => el("tr", {}, [`${i + 1}. ${c.name}`, c.reg, `${c.pct}%`, level(c.pct).t].map((t) => el("td", { text: t })))));
}

// ------------------------------------------------------------------ эхлэх
$("duties").append(...DUTIES.map((d) => el("li", { text: d })));
$("legend").append(
  ...["state", "private", "overlap"].map((k) => el("span", {}, el("i", { style: `background:${TYPE[k].color}` }), TYPE[k].name)),
  el("span", {}, el("i", { class: "nom" }), "Томилгооны огноо"));
CANDS.forEach((c, i) => $("cands").append(card(c, i)));
compare();
