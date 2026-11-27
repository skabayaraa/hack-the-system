"""out/results.json-ийг web_template.html-д суулгаж web/index.html үүсгэнэ."""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "out", "results.json"), encoding="utf-8") as f:
    data = json.load(f)
with open(os.path.join(HERE, "web_template.html"), encoding="utf-8") as f:
    html = f.read()
html = html.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
os.makedirs(os.path.join(HERE, "web"), exist_ok=True)
with open(os.path.join(HERE, "web", "index.html"), "w", encoding="utf-8") as f:
    f.write(html)
print("web/index.html written")
