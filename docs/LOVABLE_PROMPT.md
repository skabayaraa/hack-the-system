# Lovable-д зориулсан UI prompt

Доорх хайрцаг доторх текстийг бүхлээр нь хуулж Lovable-д оруулна. Prompt англиар, дэлгэцийн бүх бичиг монголоор байна (Lovable англи заавар илүү сайн ойлгодог).

````text
Build a polished, production-quality web app called "Ил Тод Эзэмшил" (Transparent Ownership) — a pre-appointment
conflict-of-interest screening tool for Mongolian civil-service nominees. ALL user-facing text must be in Mongolian
Cyrillic exactly as written below. Tech: React + TypeScript + Tailwind + shadcn/ui + lucide-react + recharts.
No Supabase, no auth provider — use the REST API described below, with a built-in MOCK MODE (toggle via
VITE_API_BASE empty = mock) so every screen works with the sample data in this prompt.

## Design language
- Calm, trustworthy, government-grade. Think Linear × GOV.UK: lots of whitespace, clear hierarchy, no clutter.
- Font: Inter (supports Cyrillic). Base 16px, line-height 1.55. Headings semibold.
- Colors: navy header #14213D; primary #1F5FBF; background #F5F6F8; cards white, 1px border #E4E7EC, radius 12px,
  subtle shadow. Status colors — "Шалгах шаардлагатай": red #B4361E on #FBEAE6; "Анхаарах": amber #9A5B00 on #FFF4DC;
  ok: green #2C7A4B on #E5F4EA; "Баталгаажаагүй шинж": purple #6B4FB3 on #EFEAFA with DASHED border; zero/muted: gray.
- Never show percentages or scores as risk. Never show a big red "risk %". Signals are counts + evidence.
- Fully responsive (mobile 375px → desktop 1440px). Keyboard accessible, visible focus rings, aria labels,
  WCAG AA contrast. Light and dark mode.
- Microcopy: short. Max ~8 words per label.

## Global ethics banner (on every staff page, dismissible per session, small)
"Энэ нь буруутгал биш. Эцсийн шийдвэрийг эрх бүхий албан тушаалтан гаргана."

## Pages

### Hero style for /public and /login (Mongolian e-government look, but NO government logos, emblems or agency names)
- Thin top strip #232766 with breadcrumb "Ил Тод Эзэмшил › Томилгооны өмнөх шалгалт" (active item white bold).
- Header 96px on deep night gradient (#1A1F4E → #2A2470): left a white circular mark with "◎" + "ИЛ ТОД ЭЗЭМШИЛ"
  bold uppercase and small caps subtitle "Ашиг сонирхлын нээлттэй мэдээлэл"; right "ⓘ Заавар" link and a white
  button "Ажилтан нэвтрэх".
- Large soft violet orb (radial gradient, ~760px circle) centered behind the hero text.
- Centered 2-line headline 34px extra-bold with gradient text: "Томилгооны өмнөх" cyan→light-blue,
  "шалгалтын нээлттэй мэдээлэл" periwinkle→violet. Below: "2 албан тушаал · 6 нэр дэвшигч шалгагдсан".
- White rounded search panel (radius 16, big shadow) with 4 fields + button in one row:
  🏛 Байгууллага (select) · 📄 Албан тушаал (select) · ⚑ Бүх дохио/Дохиотой/Дохиогүй (select) ·
  ⌕ "Дурын үгээр хайх" (input) · navy button "Хайх". Fields 54px tall, light gray fill. Wraps to 2 cols / 1 col on mobile.
- Fixed right-edge quick rail (white, rounded left corners): ⇦ Нэвтрэх, ⓘ Заавар, ↑ Дээш. Hidden on mobile.
- Below hero on light gray: info status bar, position cards (2 per row desktop), then "Хэрхэн ажилладаг вэ?"
  4 numbered steps: Тулгах, Дохио, Тайлбар, Шийдвэр.

### 1. /public — Нийтийн мэдээлэл (no login)
- Title "Томилгооны өмнөх шалгалт". Info status bar: "Хувь хүний мэдээлэл биш. Дохио нь буруутгал биш."
- For each position: card header (position name bold, organization muted, "Шинэчилсэн: YYYY-MM-DD" right).
- 5 stat tiles in a grid (5 cols desktop, 3 tablet, 2 mobile): Нэр дэвшигч, Шалгасан, Дохиотой, Тайлбар өгсөн,
  Хаагдсан. Big bold number. "Дохиотой" tile amber when > 0.
- "Дохионы төрөл": 6 rows, label left, pill right. pill amber if >0, gray if 0. If hidden=true show "<3".
- Footer: "«<3» — 1 эсвэл 2 хүн тул нууцалсан." Top-right button "Ажилтан нэвтрэх".

### 2. /login
- Centered card, token input (password type) + "Нэвтрэх". Under it 5 demo chips: Шинжээч (уул уурхай),
  Шинжээч (боловсрол), Ахлах шинжээч, Аудитор, Нэр дэвшигч 5. Error text on 401/429
  ("Токен буруу", "Олон удаа буруу оролдсон тул 5 минут түгжигдлээ"). Link "Нийтийн мэдээлэл →".

### 3. App shell (after login)
- Top bar: logo, "Хандах зорилго" select (required before opening a case; values from /api/config purposes),
  role chip "Ахлах шинжээч", green dot "Хандалт бүртгэгдэж байна", "Гарах".
- Left sidebar: tabs "Хэргүүд" | "Аюулгүй байдал" (only if permission). Case list grouped by position.
  Each case row: "Нэр дэвшигч 4", masked line in monospace "Цэ** ГА******* · жш****4444",
  headline chip ("Шалгах шаардлагатай: 5 дохио" red / "Онцгой дохио илрээгүй" green),
  priority chip "Дараалал: Өндөр/Дунд/Бага", match chip ("Тулгалт баталгаажаагүй" purple dashed /
  "Тулгалт батлагдсан" green). Search + filter by priority.
- If no purpose selected and user opens a case → empty state: "Хандах зорилгоо сонгоно уу".

### 4. Case detail — 4 tabs
Header: "Нэр дэвшигч 4 — Цэ** ГА******* · жш****4444", sub "organization · positionName".
a) Хураангуй: large headline; chips of signal titles; "Гол дүгнэлт" 1–2 bullets; two cards side by side:
   "Тулгалт" (statusText chip, pseudonymId chip, criteria list; supervisor sees "Тулгалтыг батлах" / "Татгалзах")
   and "Мэдээллийн бүрэн байдал" (missingData list, declaration date+conclusion, counts).
   Table "Хамаарал бүхий хүмүүс (нууц нэрээр)".
b) Дохио (N): one card per signal, left color bar by severity, title, severity chip, basis chip
   ("Бүртгэлээр батлагдсан" green / "Баталгаажаагүй шинж" purple dashed / "Холимог"), gray question line,
   evidence bullets (hint=true items in purple with "· баталгаажаагүй"). Staff: decision select
   (decisions from /api/config) + note + "Шийдвэр бүртгэх". Everyone: "Хянуулах хүсэлт".
   Candidate: primary "Тайлбар / нотлох баримт өгөх".
c) Эзэмшлийн цагийн шугам: per company card (name, activity, sector chip "Шууд давхцалтай"/"Ойролцоо салбар"/
   "Давхцалгүй", declared chip). Show a horizontal Gantt-style ownership chart (recharts or custom SVG): one lane
   per owner, bars from start to end, color by level (self=primary, close=red, kin_hint=purple dashed, none=gray),
   a vertical dashed line at nomination date. Highlight cycles with a red bracket labeled
   "↺ Шилжүүлээд буцааж авсан (276 хоног)" and pass-through with "⏱ Богино хугацааны эзэмшигч".
   Below the chart, a vertical event timeline (date mono, text, flag "Нэр дэвшихээс 4 сарын өмнө").
d) Нэр дэвшигчийн тайлбар: 4-step explainer (ordered list), thread of explanations / review requests / decisions
   (different left border colors), candidate upload form (PDF/PNG/JPEG ≤2MB, drag-and-drop), review request form.

### 5. Аюулгүй байдал (supervisor, auditor)
- KPI row: "Гинж бүрэн (18 бичлэг)" green check or red "Гинж тасарсан", "Бэхэлгээ таарч байна",
  "Хавсралт шифрлэгдсэн / шифрлэгдээгүй".
- "Хамгаалалтын арга хэмжээ" checklist card. "Загварын нарийвчлал" table (FP, FN, Precision, Recall).
- "Сэрэмжлүүлэг" and "Сүүлийн хандалтууд" tables (seq, time, user, action, case, purpose, result chip),
  sticky header, pagination. Auditor sidebar text: "Аудитор хувь хүний дохиог харахгүй."

### 6. Candidate portal (role=candidate)
- Only their own case, no priority. Friendly intro: "Таны мэдээлэлтэй танилцаж, тайлбар өгөх боломжтой."

## API (all JSON; Authorization: Bearer <session>; case GET also needs header X-Purpose: encodeURIComponent(purpose))
- POST /api/login {token} → {session, idleMinutes}; POST /api/logout
- GET /api/config → {purposes: string[], decisions: string[], ethics: string}
- GET /api/me → {user, role: "analyst"|"supervisor"|"auditor"|"candidate", roleName, displayName, permissions[], candidateId}
- GET /api/public → {updated, note, positions:[{position, organization,
    stats:{"Нэр дэвшигч":{value,hidden}, "Шалгасан":…, "Дохиотой":…, "Тайлбар өгсөн":…, "Хаагдсан":…},
    signals:[{title, value, hidden}]}]}
- GET /api/cases → {cases:[{id,label,positionId,positionName,organization,masked:{surname,name,register},
    headline,signalCount,checkRequiredCount,priority,match:{status,statusText,confidence,pseudonymId},
    matchConfirmation:null|{decision:"confirm"|"reject",at}}], positions:[{positionId,positionName,organization,nominationDate}]}
- GET /api/cases/:id → case + {summary[], signals:[{key,title,question,severity,basis,items:[{text,company,hint}]}],
    companies:[{id,name,type,activity,sector,founded,declared,ownersNow:[{label,level,share,since}],
    events:[{date,kind,text,flag?,to?,cycle?}], cycles:[{out,back,days,sameParty,from,via,to,hint}],
    passThrough:[{party,start,end,days}]}], people:[{label,level,levelKey,pseudonymId}], missingData[], notes[],
    declaration:{date,conclusion}|null, workflow:{explanations[],reviewRequests[],decisions[],matchConfirmation}}
- POST /api/cases/:id/explanations {signalKey,text,attachments:[{name,data(base64)}]}
- POST /api/cases/:id/review-requests {signalKey,reason}
- POST /api/cases/:id/decisions {signalKey,decision,note}
- POST /api/cases/:id/confirm-match {decision:"confirm"|"reject",note}
- GET /api/security, GET /api/audit
Errors: 401 → back to login with toast "Сешн дууссан"; 403 → "Энэ хэрэгт хандах эрх байхгүй";
428 → prompt to choose purpose; 429 → "Түр хаагдлаа".

## Mock data (use for MOCK MODE; all names synthetic "SYN")
Position A: "Уул уурхайн бодлогын хэрэгжилтийг зохицуулах хэлтсийн дарга", "Аж үйлдвэр, эрдэс баялгийн яам",
nomination 2026-10-15. Position B: "Сургалтын байгууллагын тусгай зөвшөөрлийн хэлтсийн дарга", "Боловсролын яам",
2026-11-01. Cases:
1 "Ал*** ДО** · жш****1111" — 4 signals, Өндөр. Company "SYN Алтан Хүдэр Майнинг ХХК" (B07.29): 2014 founder 70%
  self → 2026-06-20 transferred 40% to Эхнэр/нөхөр and 30% to "SYN Шинэ Эрин Холдинг ХХК — эхнэр/нөхрийн
  ах/эгч/дүүгийн хүүхдийн компани". Not declared.
2 "Мө***** СА******* · жш****2222" — 2 signals (Анхаарах), Дунд. Geology company, 15% to business partner 14 months before.
3 "Да******* НЯ****** · жш****3333" — "Онцгой дохио илрээгүй", match "Дунд итгэлтэй таарц".
4 "Цэ** ГА******* · жш****4444" — 5 signals. "SYN Хар Нүүрс ХХК": self 2017→2025-12-01, unrelated person
  140 days, then "Ах/эгч/дүү байж болзошгүй хүн (баталгаажаагүй)" from 2026-04-20.
5 "Ня***** ОЮ******* · жш****5555" (Position B) — round trip: 2024-05-01 to "SYN Бэлэн Консалтинг ХХК"
  (same address, unconfirmed), back 2025-02-01 (276 days), 2026-08-01 to spouse.
6 "Ба**** ТӨ****** · жш****6666" — "Үнэлгээ хийгээгүй": name-only match not enough.

## Hard rules
- Never display full names, full register numbers, or risk percentages.
- Public page shows only aggregates; values 1–2 shown as "<3".
- Render all text safely (no dangerouslySetInnerHTML).
- Every destructive or decisive action (confirm match, decision) needs a confirm dialog.
````

## Тэмдэглэл
- **Холбох:** Lovable-д хийсэн апп өөр домэйн дээр ажиллана. Манай серверт холбохын тулд build хийсэн файлуудаа (`dist/`) `web/` хавтас руу хуулах хэрэгтэй (нэг домэйн, CORS шаардлагагүй). Эсвэл серверт CORS нэмэх ёстой. Эхлээд MOCK горимоор дизайнаа бэлдээрэй.
- **Цагийн шугамын график** (Gantt) нь демонд хамгийн их нөлөөтэй хэсэг. Хэрэв эхний хувилбарт сул гарвал Lovable-д тусад нь "Improve the ownership Gantt chart" гэж нэмж хүс.
