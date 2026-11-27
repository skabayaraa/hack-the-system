# Ил Тод Эзэмшил v2

Төрийн албанд нэр дэвшигчдийн ашиг сонирхлын зөрчлийн **урьдчилсан дохио**. Зөвхөн эрх бүхий байгууллагад (ТАЗ/АТГ) зориулсан.
Зөвхөн Python 3.10+ стандарт сан ашигласан, гадны сан шаардлагагүй.

## Ажиллуулах

**Нэг товчоор:** `python start.py` (эсвэл VS Code-д F5 → «▶ Эхлүүлэх»). Шаардлагатай бол өгөгдлийг бэлтгээд, чөлөөтэй порт олж, хөтөч нээнэ.

Алхам алхмаар:

```powershell
python make_data.py                 # туршилтын (SYN) өгөгдөл → data/raw
python loader.py data/raw           # түүхий → data/normalized (+ шалгалтын тайлан)
python engine.py                    # → out/results.json
python eval.py                      # FP/FN → out/eval.json
python governance.py init-demo      # туршилтын хэрэглэгчид (users.json)
python server.py                    # http://127.0.0.1:8765
python -m unittest discover -s tests -t .
```

**Том OpenData файлууд (800MB+, олон файл):** [docs/LINKAGE.md](docs/LINKAGE.md)

```powershell
python biglink.py inspect <opendata_хавтас>          # багана, утгын хэлбэр (өгөгдөл харуулахгүй)
python biglink.py index <opendata_хавтас> --db idx.sqlite
python biglink.py link <opendata_хавтас> --db idx.sqlite --extra data/raw --out data/linked
python engine.py --data data/linked
```

**Жижиг, нэг файлтай бодит өгөгдлөөр:** экспорт файлуудаа (CSV/TSV/BODS JSON) нэг хавтсанд хийгээд `python loader.py <хавтас>` гэж ажиллуулна.
Баганын нэр танигдахгүй бол тайлан нь аль багана дутуу байгааг заана. Ийм үед `loader_mapping.json`-д
`{"persons": {"givenName": "ӨӨР_НЭРТЭЙ_БАГАНА"}}` гэж зааж өгөөд `--mapping loader_mapping.json` нэмж ажиллуулна.
Нэр дэвшигчдийн жагсаалт: `python engine.py --candidates <se.csc.gov.mn-ийн CSV>`.

## Туршилтын токенууд (зөвхөн локал демо)

| Токен | Дүр |
|---|---|
| `demo-analyst-min` | Шинжээч — уул уурхайн албан тушаал |
| `demo-analyst-edu` | Шинжээч — боловсролын албан тушаал |
| `demo-supervisor` | Ахлах шинжээч |
| `demo-auditor` | Дотоод аудитор |
| `demo-candidate-1`, `demo-candidate-5` | Нэр дэвшигч |

Токеныг зөвхөн нэвтрэхэд ашиглана; дараа нь богино настай сешн үүснэ (идэвхгүй 30 мин). 5 буруу оролдлогод 5 минут түгжинэ. Үйлдвэрлэлд байгууллагын SSO-оор солино.

Хавсралтыг шифрлэх: `pip install cryptography` (суулгавал автоматаар AES-256-GCM). Audit бэхэлгээ: `python governance.py anchor`.

## Бүтэц

| Файл | Үүрэг |
|---|---|
| `config.json` | Бүх жин, босго, үндэслэлтэй нь |
| `loader.py` | Бодит өгөгдөл уншигч, хэвшүүлэгч, өгөгдөл багасгах, шалгалтын тайлан |
| `matching.py` | Далдалсан жагсаалт ↔ OpenData магадлалт тулгалт |
| `biglink.py` | Том, олон файлтай OpenData: streaming blocking, нотолгооны зангилаа, өмчлөлийн өргөтгөл, SQLite индекс |
| `translit.py` | Кирилл / латин галиг / монгол бичгийн нэрийн хэвшүүлэлт, маскын түлхүүр |
| `make_bigdata.py` | Олон файлтай синтетик өгөгдөл (хурдны хэмжилтэд) |
| `engine.py` | Хамаарал, цагийн шугам, round-trip, 6 төрлийн дохио |
| `governance.py` | RBAC, гинжин хэштэй audit log, тайлбар/хүсэлт/шийдвэрийн сан |
| `server.py` | API + UI сервер |
| `web/` | UI: хураангуй, дохио, цагийн шугам, тайлбар, аюулгүй байдал |
| `eval.py` | FP/FN хэмжилт, босгын калибровк |
| `tests/` | 48 unit/integration тест |
| `docs/` | Засаглал, заналын загвар, калибровк, холболтын зангилаа, **бодит өгөгдлийн шалгалт** (REAL_DATA.md), танилцуулга |
| `realcheck.py` | Бодит OpenData дээр нэгтгэсэн шалгалт (хувь хүний мэдээлэл гаргахгүй) |
| `web/public.*` | Олон нийтийн хуудас `/public` — зөвхөн нэгтгэсэн тоо |
| `legacy_v1/` | Өмнөх хувилбар (лавлагаанд) |
