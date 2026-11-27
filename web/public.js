"use strict";
// Нийтийн хуудас: зөвхөн нэгтгэсэн тоо. Текстийг textContent-оор оруулна.
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
const show = (c) => (c.hidden ? "<3" : String(c.value));
let DATA = null;

function opt(sel, values) {
  for (const v of [...new Set(values)].sort()) sel.append(Object.assign(document.createElement("option"), { value: v, textContent: v }));
}

function card(p) {
  const c = el("section", "pos");
  const head = el("div", "pos-head");
  const t = el("div");
  t.append(el("h2", "", p.position), el("div", "org", p.organization));
  head.append(t, el("div", "date", `Шинэчилсэн: ${DATA.updated}`));
  c.append(head);
  const grid = el("div", "stats");
  for (const [label, v] of Object.entries(p.stats)) {
    const box = el("div", "stat" + (label === "Анхаарах тэмдэгтэй" && v.value > 0 ? " warn" : ""));
    box.append(el("span", "n" + (v.hidden ? " hidden" : ""), show(v)), el("span", "l", label));
    grid.append(box);
  }
  c.append(grid, el("h3", "", "Илэрсэн зүйлс"));
  const ul = el("ul", "sig");
  for (const s of p.signals) {
    const li = el("li", s.value === 0 ? "zero" : "");
    li.append(el("span", "", s.title), el("span", "pill " + (s.hidden ? "hid" : s.value > 0 ? "on" : "off"), show(s)));
    ul.append(li);
  }
  c.append(ul);
  return c;
}

function render() {
  const org = $("fOrg").value, pos = $("fPos").value, sig = $("fSig").value, q = $("fText").value.trim().toLowerCase();
  const rows = DATA.positions.filter((p) =>
    (!org || p.organization === org) && (!pos || p.position === pos) &&
    (sig === "" || (sig === "1") === (p.stats["Анхаарах тэмдэгтэй"].value > 0)) &&
    (!q || [p.position, p.organization, ...p.signals.map((s) => s.title)].join(" ").toLowerCase().includes(q)));
  $("list").replaceChildren(...rows.map(card));
  $("empty").hidden = rows.length > 0;
}

fetch("/api/public").then((r) => r.json()).then((d) => {
  DATA = d;
  $("note").textContent = d.note;
  const n = d.positions.reduce((a, p) => a + (p.stats["Нэр дэвшигч"].value || 0), 0);
  $("lead").textContent = `${d.positions.length} албан тушаал · ${n} нэр дэвшигч хянагдсан`;
  opt($("fOrg"), d.positions.map((p) => p.organization));
  opt($("fPos"), d.positions.map((p) => p.position));
  render();
}).catch(() => { $("lead").textContent = "Мэдээлэл ачаалж чадсангүй."; });

$("search").addEventListener("submit", (e) => { e.preventDefault(); render(); document.getElementById("top").scrollIntoView({ behavior: "smooth" }); });
for (const id of ["fOrg", "fPos", "fSig"]) $(id).addEventListener("change", render);

fetch("/api/insights").then((r) => r.json()).then((d) => {
  if (!d.tiles || !d.tiles.length) return;
  $("insSrc").textContent = `${d.source} · ${d.asOf}. Зөвхөн нэгтгэсэн тоо.`;
  $("insGrid").replaceChildren(...d.tiles.map((t) => {
    const box = el("div", "ins");
    const v = typeof t.value === "number" ? t.value.toLocaleString("en-US") : t.value;
    box.append(el("span", "n", (t.approx ? "≈" : "") + v), el("span", "l", t.label));
    return box;
  }));
  $("insConcl").textContent = d.conclusion;
  $("insights").hidden = false;
}).catch(() => {});

fetch("/api/sectors").then((r) => r.json()).then((d) => {
  const rows = (d.rows || []).filter((r) => r.roundTripPer1000 !== null);
  if (!rows.length) return;
  const max = Math.max(...rows.map((r) => r.roundTripPer1000));
  const avg = rows.reduce((a, r) => a + (r.roundTrip || 0), 0) / rows.reduce((a, r) => a + r.companies, 0) * 1000;
  $("secSrc").textContent = `${d.source} · ${d.asOf}. 1000 компанид ногдох тоо. Компани, хүний нэр гаргаагүй.`;
  $("secChart").replaceChildren(...rows.slice(0, 10).map((r) => {
    const row = el("div", "sec-row" + (r.section === "B" ? " hot" : ""));
    const bar = el("span", "sec-bar"); bar.style.width = `${(100 * r.roundTripPer1000 / max).toFixed(1)}%`;
    const track = el("span", "sec-track"); track.append(bar);
    row.append(el("span", "sec-name", r.name), track, el("span", "sec-val", `${r.roundTripPer1000}‰`),
               el("span", "sec-n", `${r.roundTrip.toLocaleString("en-US")} / ${r.companies.toLocaleString("en-US")}`));
    return row;
  }));
  const top = rows[0];
  $("secConcl").textContent = `${top.name} салбарт 1000 компани тутмын ${Math.round(top.roundTripPer1000)} нь эзэмшлээ 2 жилийн дотор эргүүлэн авсан — ` +
    `бүх салбарын дунджаас (${avg.toFixed(0)}‰) ${(top.roundTripPer1000 / avg).toFixed(1)} дахин их. Энэ салбарыг хариуцах албан тушаалд томилгооны өмнөх шалгалт хамгийн чухал. ` +
    `Хэв маяг нь өөрөө зөрчил биш.`;
  $("sectors").hidden = false;
}).catch(() => {});
