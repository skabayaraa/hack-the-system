/**
 * Ил Тод Эзэмшил — томилгооны өмнөх ашиг сонирхлын урьдчилсан хяналт.
 * Нэг файлтай React + Tailwind компонент (Vite, Next.js, Lovable, CodeSandbox-д шууд ажиллана).
 *
 * Хэрэглэх:
 *   1) index.html-д фонт:  <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
 *   2) tailwind.config.js:  theme.extend.fontFamily = { sans: ['"IBM Plex Sans"', 'system-ui', 'sans-serif'], mono: ['"JetBrains Mono"', 'monospace'] }
 *   3) <App apiBase="http://127.0.0.1:8780" />  — apiBase хоосон бол туршилтын (SYN) өгөгдлөөр ажиллана.
 *
 * Зарчим: бүтэн нэр, регистр хэзээ ч харуулахгүй · эрсдэлийн хувь, оноо гаргахгүй ·
 * нийтийн хэсэгт 1–2 гэсэн тоог «<3» гэж нууна · чухал шийдвэр бүрт баталгаажуулах цонх.
 */
import { useEffect, useMemo, useState } from "react";

/* ----------------------------------------------------------------- туршилтын өгөгдөл (SYN) */
const MOCK_PUBLIC = {
  updated: "2026-11-27",
  note: "Хувь хүний мэдээлэл агуулаагүй. Энд гарсан зүйл буруутгал биш.",
  positions: [
    {
      position: "Уул уурхайн бодлогын хэрэгжилтийг зохицуулах хэлтсийн дарга",
      organization: "Аж үйлдвэр, эрдэс баялгийн яам",
      stats: { "Нэр дэвшигч": { value: 4 }, "Шалгасан": { value: 4 }, "Анхаарах тэмдэгтэй": { value: 3 },
               "Тайлбар өгсөн": { value: 0 }, "Хаагдсан": { value: 0 } },
      signals: [
        { title: "Албан тушаалын салбартай давхцал", value: 3 },
        { title: "Томилгооны өмнөх эзэмшлийн өөрчлөлт", value: 3 },
        { title: "Шилжүүлээд эргүүлэн авсан, түр зуурын эзэмшил", value: 1 },
        { title: "Хөрөнгө орлогын мэдүүлэг ба улсын бүртгэлийн зөрүү", value: 2 },
        { title: "Томилгооны өмнө шинээр байгуулсан компани", value: 1 },
        { title: "Дам холбоо (нотлогдоогүй)", value: 0 },
      ],
    },
  ],
};

const MOCK_CASES = [
  {
    id: "cand-1", label: "Нэр дэвшигч 1", priority: "Яаралтай",
    masked: { surname: "Ал***", name: "ДО**", register: "жш****1111" },
    positionName: "Уул уурхайн бодлогын хэрэгжилтийг зохицуулах хэлтсийн дарга",
    organization: "Аж үйлдвэр, эрдэс баялгийн яам",
    headline: "Нягтлах 4 асуудал", signalCount: 4, checkRequiredCount: 3,
    match: { status: "linked", statusText: "Мэдээллийн тохирол өндөр — ахлах шинжээч батална", pseudonymId: "PSN-1A7C21",
             criteria: ["Овог: эхний үсэг ба урт таарсан", "Нэр: эхний үсэг ба урт таарсан", "Регистрийн 2 үсэг таарсан", "Регистрийн сүүлийн 4 орон таарсан"] },
    summary: ["2026-06-20-нд (нэр дэвшихээс 4 сарын өмнө) нэр дэвшигч SYN Алтан Хүдэр Майнинг ХХК-ийн 70%-ийг эхнэр/нөхөр болон хамаатны компанид шилжүүлсэн."],
    signals: [
      { key: "sector_overlap", title: "Албан тушаалын салбартай давхцал", severity: "Нягтлах шаардлагатай", basis: "Бүртгэлээр нотлогдсон",
        question: "Холбогдох компани энэ албан тушаалын хариуцах салбарт үйл ажиллагаа явуулдаг уу?",
        items: [{ text: "SYN Алтан Хүдэр Майнинг ХХК өнгөт металлын хүдэр олборлодог. Одоо эзэмшиж буй: эхнэр/нөхөр 40%.", hint: false }] },
      { key: "pre_nomination_transfer", title: "Томилгооны өмнөх эзэмшлийн өөрчлөлт", severity: "Нягтлах шаардлагатай", basis: "Бүртгэлээр нотлогдсон",
        question: "Нэр дэвшихээс өмнө эзэмшлээ хэн нэгэнд шилжүүлсэн үү?",
        items: [{ text: "2026-06-20-нд 70%-ийг шилжүүлсэн: 40% эхнэр/нөхөрт, 30% хамаатны компанид.", hint: false }] },
      { key: "declaration_gap", title: "Хөрөнгө орлогын мэдүүлэг ба улсын бүртгэлийн зөрүү", severity: "Нягтлах шаардлагатай", basis: "Бүртгэлээр нотлогдсон",
        question: "Ашиг сонирхлын мэдүүлэг улсын бүртгэлтэй таарч байна уу?",
        items: [{ text: "Компани мэдүүлэгт тусгагдаагүй.", hint: false }] },
      { key: "new_entity", title: "Томилгооны өмнө шинээр байгуулсан компани", severity: "Анхаарах", basis: "Бүртгэлээр нотлогдсон",
        question: "Нэр дэвшихээс өмнөх жилд холбогдох хүн шинэ компани байгуулсан уу?",
        items: [{ text: "SYN Шинэ Эрин Холдинг ХХК нэр дэвшихээс 5 сарын өмнө байгуулагдсан.", hint: false }] },
    ],
    companies: [{ id: "c1", name: "SYN Алтан Хүдэр Майнинг ХХК", sector: "Шууд давхцалтай", declared: false,
      events: [
        { date: "2014-04-01", text: "Байгууллага бүртгэгдсэн" },
        { date: "2014-04-01", text: "Нэр дэвшигч өөрөө эзэмшигч болсон — 70%" },
        { date: "2026-06-20", text: "Нэр дэвшигч эзэмшлээ (70%) шилжүүлсэн", flag: "Нэр дэвшихээс 4 сарын өмнө" },
      ], cycles: [] }],
    workflow: { explanations: [], reviewRequests: [], decisions: [], matchConfirmation: null },
  },
  {
    id: "cand-3", label: "Нэр дэвшигч 3", priority: "Энгийн",
    masked: { surname: "Да*******", name: "НЯ******", register: "жш****3333" },
    positionName: "Уул уурхайн бодлогын хэрэгжилтийг зохицуулах хэлтсийн дарга",
    organization: "Аж үйлдвэр, эрдэс баялгийн яам",
    headline: "Онцгой зөрчил ажиглагдаагүй", signalCount: 0, checkRequiredCount: 0,
    match: { status: "review", statusText: "Мэдээллийн тохирол дунд — шинжээч хянана", pseudonymId: "PSN-3A66F0",
             criteria: ["Регистрийн сүүлийн орон улсын бүртгэлд байхгүй"] },
    summary: ["Холбогдох компаниуд энэ албан тушаалын салбартай давхцахгүй."],
    signals: [], companies: [],
    workflow: { explanations: [], reviewRequests: [], decisions: [], matchConfirmation: null },
  },
];

const DECISIONS = ["Нэмэлт шалгалт шаардлагатай", "Тайлбараар хаагдсан", "Үндэслэлгүй болох нь тогтоогдсон", "Зөрчил нотлогдсон"];

/* ----------------------------------------------------------------- туслахууд */
const show = (c) => (c.hidden || (c.value > 0 && c.value < 3) ? "<3" : String(c.value ?? 0));
const isCheck = (s) => s.severity === "Нягтлах шаардлагатай";

function useApi(apiBase) {
  return useMemo(() => {
    const mock = !apiBase;
    const call = async (path, opts = {}) => {
      const r = await fetch(apiBase + path, { ...opts, headers: { "Content-Type": "application/json", ...(opts.headers || {}) } });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(b.error || r.statusText);
      return b;
    };
    return {
      mock,
      publicSummary: () => (mock ? Promise.resolve(MOCK_PUBLIC) : call("/api/public")),
      cases: () => (mock ? Promise.resolve({ cases: MOCK_CASES }) : call("/api/cases")),
      caseDetail: (id) => (mock ? Promise.resolve(MOCK_CASES.find((c) => c.id === id)) : call(`/api/cases/${id}`)),
      decide: (id, body) => (mock ? Promise.resolve({ ...body, at: new Date().toISOString(), by: "демо" })
                                  : call(`/api/cases/${id}/decisions`, { method: "POST", body: JSON.stringify(body) })),
      confirmMatch: (id, body) => (mock ? Promise.resolve({ ...body, at: new Date().toISOString() })
                                        : call(`/api/cases/${id}/confirm-match`, { method: "POST", body: JSON.stringify(body) })),
    };
  }, [apiBase]);
}

/* ----------------------------------------------------------------- жижиг бүрэлдэхүүн */
function Tag({ tone = "muted", children }) {
  const tones = {
    check: "bg-red-50 text-red-800 ring-red-200",
    warn: "bg-amber-50 text-amber-800 ring-amber-200",
    ok: "bg-emerald-50 text-emerald-800 ring-emerald-200",
    hint: "bg-violet-50 text-violet-800 ring-violet-200 border border-dashed border-violet-300",
    muted: "bg-slate-100 text-slate-600 ring-slate-200",
  };
  return <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ${tones[tone]}`}>{children}</span>;
}

function Card({ children, className = "" }) {
  return <section className={`rounded-xl border border-slate-200 bg-white p-5 shadow-sm ${className}`}>{children}</section>;
}

function ConfirmDialog({ open, title, text, okLabel = "Тийм", onClose }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0b2f3d]/60 p-4" role="dialog" aria-modal="true" aria-labelledby="cfm-title">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
        <h2 id="cfm-title" className="text-lg font-semibold text-slate-900">{title}</h2>
        <p className="mt-2 text-slate-600">{text}</p>
        <div className="mt-6 flex justify-end gap-3">
          <button className="rounded-lg border border-slate-300 px-4 py-2 font-medium text-slate-700 hover:bg-slate-50" onClick={() => onClose(false)}>Болих</button>
          <button className="rounded-lg bg-[#1d5f7a] px-4 py-2 font-semibold text-white hover:bg-[#174d63]" onClick={() => onClose(true)} autoFocus>{okLabel}</button>
        </div>
      </div>
    </div>
  );
}

function useConfirm() {
  const [state, setState] = useState(null);
  const ask = (title, text, okLabel) => new Promise((resolve) => setState({ title, text, okLabel, resolve }));
  const dialog = <ConfirmDialog open={!!state} {...(state || {})} onClose={(v) => { state?.resolve(v); setState(null); }} />;
  return [ask, dialog];
}

/* ----------------------------------------------------------------- толгой хэсэг */
function Header({ view, setView }) {
  return (
    <header className="bg-gradient-to-br from-[#0f3d4f] to-[#14596d] text-white">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6">
        <div className="grid h-10 w-10 place-items-center rounded-full bg-white text-xl text-[#1d5f7a]" aria-hidden="true">◎</div>
        <div className="leading-tight">
          <div className="text-base font-bold tracking-wide">ИЛ ТОД ЭЗЭМШИЛ</div>
          <div className="hidden text-[11px] font-medium uppercase tracking-wider text-white/75 sm:block">Томилгооны өмнөх хяналт</div>
        </div>
        <nav className="ml-auto flex gap-1 rounded-lg bg-white/10 p-1 text-sm">
          {[["public", "Нийтийн мэдээлэл"], ["cases", "Хэргүүд"]].map(([k, l]) => (
            <button key={k} onClick={() => setView(k)}
              className={`rounded-md px-3 py-1.5 font-medium ${view === k ? "bg-white text-[#0f3d4f]" : "text-white/90 hover:bg-white/10"}`}>{l}</button>
          ))}
        </nav>
      </div>
    </header>
  );
}

/* ----------------------------------------------------------------- нийтийн хэсэг */
function PublicView({ api }) {
  const [data, setData] = useState(null);
  useEffect(() => { api.publicSummary().then(setData); }, [api]);
  if (!data) return <p className="p-8 text-slate-500">Ачаалж байна…</p>;
  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900 sm:text-3xl">Томилгооны өмнөх хяналтын нээлттэй мэдээлэл</h1>
      <p className="mt-3 rounded-lg border border-[#c7e1e7] bg-[#e9f4f6] px-4 py-2.5 text-[15px] text-[#164a5c]" role="status">ⓘ {data.note}</p>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {data.positions.map((p) => (
          <Card key={p.position}>
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-4">
              <div>
                <h2 className="text-lg font-semibold leading-snug text-slate-900">{p.position}</h2>
                <p className="text-sm text-slate-500">{p.organization}</p>
              </div>
              <span className="text-sm text-slate-500">Шинэчилсэн: {data.updated}</span>
            </div>
            <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-5">
              {Object.entries(p.stats).map(([label, c]) => {
                const warn = label === "Анхаарах тэмдэгтэй" && c.value > 0;
                return (
                  <div key={label} className={`rounded-lg border p-3 text-center ${warn ? "border-amber-200 bg-amber-50" : "border-slate-200 bg-slate-50"}`}>
                    <div className={`text-2xl font-bold ${warn ? "text-amber-800" : "text-slate-900"}`}>{show(c)}</div>
                    <div className="mt-1 text-xs text-slate-500">{label}</div>
                  </div>
                );
              })}
            </div>
            <h3 className="mt-5 text-sm font-semibold text-slate-700">Илэрсэн зүйлс</h3>
            <ul className="mt-2 divide-y divide-slate-100 rounded-lg border border-slate-200">
              {p.signals.map((s) => (
                <li key={s.title} className={`flex items-center justify-between gap-3 px-4 py-2.5 text-[15px] ${s.value === 0 ? "text-slate-400" : "text-slate-800"}`}>
                  <span>{s.title}</span>
                  <span className={`min-w-[42px] rounded-full px-2.5 py-0.5 text-center text-sm font-bold ${s.value > 0 ? "bg-amber-50 text-amber-800 ring-1 ring-amber-200" : "bg-slate-100 text-slate-400"}`}>{show(s)}</span>
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
      <p className="mt-4 text-sm text-slate-500">«&lt;3» — 1 эсвэл 2 хүн тул нууцалсан.</p>
    </div>
  );
}

/* ----------------------------------------------------------------- хэргийн хэсэг */
function CaseList({ cases, current, onOpen }) {
  const prioTone = { "Яаралтай": "check", "Дунд": "warn", "Энгийн": "muted" };
  return (
    <ul className="space-y-2">
      {cases.map((c) => (
        <li key={c.id}>
          <button onClick={() => onOpen(c.id)}
            className={`w-full rounded-xl border bg-white p-4 text-left transition hover:border-[#1d5f7a] ${current === c.id ? "border-[#1d5f7a] ring-2 ring-[#1d5f7a]/15" : "border-slate-200"}`}>
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-900">{c.label}</span>
              {c.priority && <Tag tone={prioTone[c.priority]}>Хянах зэрэг: {c.priority}</Tag>}
            </div>
            <div className="mt-1 font-mono text-xs text-slate-500">{c.masked.surname} {c.masked.name} · {c.masked.register}</div>
            <div className={`mt-2 text-[15px] font-semibold ${c.checkRequiredCount ? "text-red-800" : c.signalCount ? "text-amber-800" : "text-emerald-700"}`}>{c.headline}</div>
          </button>
        </li>
      ))}
    </ul>
  );
}

function CaseDetail({ api, id, ask }) {
  const [c, setC] = useState(null);
  const [tab, setTab] = useState("summary");
  const [msg, setMsg] = useState("");
  useEffect(() => { setC(null); setTab("summary"); api.caseDetail(id).then(setC); }, [api, id]);
  if (!c) return <p className="p-6 text-slate-500">Ачаалж байна…</p>;

  const confirmMatch = async (decision) => {
    const ok = await ask(decision === "confirm" ? "Мэдээллийн тохирлыг батлах уу?" : "Мэдээллийн тохирлоос татгалзах уу?",
      decision === "confirm" ? "Батлагдсаны дараа илэрсэн зүйлс энэ нэр дэвшигчид хамаарна. Энэ үйлдэл хандалтын бүртгэлд үлдэнэ."
                             : "Татгалзвал илэрсэн зүйлсийг энэ нэр дэвшигчид хамааруулахгүй.",
      decision === "confirm" ? "Батлах" : "Татгалзах");
    if (!ok) return;
    const r = await api.confirmMatch(c.id, { decision });
    setC({ ...c, workflow: { ...c.workflow, matchConfirmation: r } });
    setMsg("Шийдвэр бүртгэгдлээ");
  };
  const decide = async (s, decision) => {
    if (!(await ask("Шийдвэр бүртгэх үү?", `«${s.title}»: ${decision}. Бүртгэсэн шийдвэр хандалтын бүртгэлд үлдэнэ.`, "Бүртгэх"))) return;
    const r = await api.decide(c.id, { signalKey: s.key, decision, note: "" });
    setC({ ...c, workflow: { ...c.workflow, decisions: [...c.workflow.decisions, r] } });
    setMsg("Шийдвэр бүртгэгдлээ");
  };

  const conf = c.workflow?.matchConfirmation;
  const tabs = [["summary", "Хураангуй"], ["found", `Илэрсэн зүйлс (${c.signalCount})`], ["history", "Эзэмшлийн түүх"]];
  return (
    <div>
      <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900">Энэ нь буруутгал биш. Эцсийн шийдвэрийг эрх бүхий албан тушаалтан гаргана.</p>
      <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">{c.label} — <span className="font-mono text-lg">{c.masked.surname} {c.masked.name} · {c.masked.register}</span></h1>
      <p className="text-sm text-slate-500">{c.organization} · {c.positionName}</p>
      <div className="mt-4 flex gap-1 overflow-x-auto border-b border-slate-200" role="tablist">
        {tabs.map(([k, l]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-semibold ${tab === k ? "border-[#1d5f7a] text-[#1d5f7a]" : "border-transparent text-slate-500 hover:text-slate-700"}`}>{l}</button>
        ))}
      </div>
      {msg && <p className="mt-3 text-sm font-medium text-emerald-700" role="status">{msg}</p>}

      {tab === "summary" && (
        <div className="mt-5 space-y-5">
          <Card>
            <div className={`text-xl font-bold ${c.signalCount ? "text-red-800" : "text-emerald-700"}`}>{c.headline}</div>
            {c.signals.length > 0 && (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-[16px] leading-relaxed">
                {c.signals.map((s) => <li key={s.key} className={isCheck(s) ? "font-semibold text-red-800" : "text-slate-700"}>{s.title}</li>)}
              </ul>
            )}
            <h3 className="mt-4 font-semibold text-slate-800">Гол дүгнэлт</h3>
            <ul className="mt-1 list-disc space-y-1 pl-5 text-slate-700">{c.summary.map((t, i) => <li key={i}>{t}</li>)}</ul>
          </Card>
          <Card>
            <h2 className="font-semibold text-slate-900">Мэдээллийн тохирол</h2>
            <div className="mt-2 flex flex-wrap gap-2">
              <Tag tone={c.match.status === "linked" ? "ok" : c.match.status === "review" ? "warn" : "muted"}>{c.match.statusText}</Tag>
              {c.match.pseudonymId && <Tag>Нууц нэр: {c.match.pseudonymId}</Tag>}
              {conf ? <Tag tone={conf.decision === "confirm" ? "ok" : "check"}>{conf.decision === "confirm" ? "Тохирол батлагдсан" : "Тохирол татгалзсан"}</Tag>
                    : <Tag tone="hint">Тохирол хараахан батлагдаагүй</Tag>}
            </div>
            <ul className="mt-3 list-disc pl-5 text-sm text-slate-600">{(c.match.criteria || []).map((t) => <li key={t}>{t}</li>)}</ul>
            {!conf && (c.match.status === "linked" || c.match.status === "review") && (
              <div className="mt-4 flex flex-wrap gap-2">
                <button className="rounded-lg bg-[#1d5f7a] px-4 py-2 font-semibold text-white hover:bg-[#174d63]" onClick={() => confirmMatch("confirm")}>Тохирлыг батлах</button>
                <button className="rounded-lg border border-red-300 px-4 py-2 font-medium text-red-800 hover:bg-red-50" onClick={() => confirmMatch("reject")}>Татгалзах</button>
              </div>
            )}
          </Card>
        </div>
      )}

      {tab === "found" && (
        <div className="mt-5 space-y-4">
          {c.signals.length === 0 && <Card><p className="text-emerald-700">{c.headline}</p></Card>}
          {c.signals.map((s) => {
            const last = [...c.workflow.decisions].reverse().find((d) => d.signalKey === s.key);
            return (
              <Card key={s.key} className={`border-l-4 ${isCheck(s) ? "border-l-red-700" : "border-l-amber-600"}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="mr-auto text-lg font-semibold text-slate-900">{s.title}</h2>
                  <Tag tone={isCheck(s) ? "check" : "warn"}>{s.severity}</Tag>
                </div>
                <p className="mt-1 text-sm text-slate-500">{s.basis === "Бүртгэлээр нотлогдсон" ? "● " : "○ "}{s.basis} · {s.question}</p>
                <ul className="mt-3 list-disc space-y-1 pl-5 leading-relaxed text-slate-800">
                  {s.items.map((it, i) => <li key={i} className={it.hint ? "text-violet-800" : ""}>{it.text}{it.hint ? " (нотлогдоогүй)" : ""}</li>)}
                </ul>
                {last && <p className="mt-3 text-sm"><Tag tone={last.decision === "Зөрчил нотлогдсон" ? "check" : "ok"}>Шийдвэр: {last.decision}</Tag></p>}
                <DecisionForm onSave={(d) => decide(s, d)} />
              </Card>
            );
          })}
        </div>
      )}

      {tab === "history" && (
        <div className="mt-5 space-y-4">
          {c.companies.length === 0 && <Card><p className="text-slate-500">Холбогдох компани олдсонгүй.</p></Card>}
          {c.companies.map((co) => (
            <Card key={co.id}>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="mr-auto text-lg font-semibold">{co.name}</h2>
                <Tag tone={co.sector === "Шууд давхцалтай" ? "check" : "muted"}>{co.sector}</Tag>
                <Tag tone={co.declared ? "ok" : "check"}>{co.declared ? "Мэдүүлэгт тусгагдсан" : "Мэдүүлэгт байхгүй"}</Tag>
              </div>
              <ol className="mt-4 space-y-3 border-l-2 border-slate-200 pl-5">
                {co.events.map((e, i) => (
                  <li key={i} className="relative">
                    <span className={`absolute -left-[27px] top-1.5 h-3 w-3 rounded-full ${e.flag ? "bg-amber-600" : "bg-slate-300"}`} />
                    <div className="font-mono text-xs text-slate-500">{e.date}{e.flag ? ` · ${e.flag}` : ""}</div>
                    <div className="text-slate-800">{e.text}</div>
                  </li>
                ))}
              </ol>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function DecisionForm({ onSave }) {
  const [d, setD] = useState(DECISIONS[0]);
  return (
    <div className="mt-4 flex flex-wrap items-center gap-2">
      <select value={d} onChange={(e) => setD(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
        {DECISIONS.map((x) => <option key={x}>{x}</option>)}
      </select>
      <button className="rounded-lg border border-[#1d5f7a] px-4 py-2 text-sm font-semibold text-[#1d5f7a] hover:bg-[#e7f1f5]" onClick={() => onSave(d)}>Шийдвэр бүртгэх</button>
    </div>
  );
}

/* ----------------------------------------------------------------- апп */
export default function App({ apiBase = "" }) {
  const api = useApi(apiBase);
  const [view, setView] = useState("public");
  const [cases, setCases] = useState([]);
  const [current, setCurrent] = useState(null);
  const [ask, dialog] = useConfirm();
  useEffect(() => {
    if (view === "cases") api.cases().then((r) => { setCases(r.cases); setCurrent((x) => x || r.cases[0]?.id); });
  }, [api, view]);

  return (
    <div className="min-h-screen bg-[#F7F8FA] font-sans text-[16px] leading-relaxed text-slate-900">
      <div className="bg-[#0b2f3d] text-sm text-[#bcd6de]">
        <div className="mx-auto flex h-9 max-w-7xl items-center gap-4 px-4 sm:px-6">
          <span>Томилгооны өмнөх ашиг сонирхлын урьдчилсан хяналт</span>
          {api.mock && <span className="ml-auto rounded bg-white/10 px-2 py-0.5 text-xs">Туршилтын өгөгдөл (SYN)</span>}
        </div>
      </div>
      <Header view={view} setView={setView} />
      {view === "public" ? <PublicView api={api} /> : (
        <div className="mx-auto grid max-w-7xl gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[340px_1fr]">
          <aside><CaseList cases={cases} current={current} onOpen={setCurrent} /></aside>
          <main>{current ? <CaseDetail api={api} id={current} ask={ask} /> : <p className="text-slate-500">Зүүн талаас хэрэг сонгоно уу.</p>}</main>
        </div>
      )}
      {dialog}
    </div>
  );
}
