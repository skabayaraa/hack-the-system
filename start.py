"""
Ил Тод Эзэмшил — нэг товчоор асаах.

  python start.py            # бэлтгээд асаана, хөтөч нээнэ
  python start.py --rebuild  # өгөгдлийг шинээр бэлтгэнэ
  python start.py --tls      # HTTPS-ээр

1. Шаардлагатай файл (out/results.json, users.json) байхгүй бол туршилтын өгөгдлийг бэлтгэнэ.
2. 8780-аас эхлэн чөлөөтэй портыг олно.
3. Серверийг асааж, нийтийн хуудсыг хөтөчид нээнэ.
"""
import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = [
    ("Туршилтын өгөгдөл", ["make_data.py"]),
    ("Өгөгдөл хэвшүүлэх", ["loader.py", "data/raw"]),
    ("Үнэлгээ гаргах", ["engine.py"]),
    ("Нарийвчлал хэмжих", ["eval.py"]),
    ("Туршилтын хэрэглэгчид", ["governance.py", "init-demo"]),
]


def prepare(force):
    need = force or not all(os.path.exists(os.path.join(HERE, f)) for f in ("out/results.json", "users.json"))
    if not need:
        return
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    for title, cmd in STEPS:
        print(f"  · {title}…", flush=True)
        r = subprocess.run([sys.executable, *cmd], cwd=HERE, env=env, capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise SystemExit(f"Алхам амжилтгүй: {title}")


def free_port(start=8780):
    for p in range(start, start + 50):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("Чөлөөтэй порт олдсонгүй")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--tls", action="store_true")
    ap.add_argument("--port", type=int)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    print("Ил Тод Эзэмшил — бэлтгэж байна")
    prepare(a.rebuild)
    sys.path.insert(0, HERE)
    import server
    port = a.port or free_port()
    srv = server.make_server(os.path.join(HERE, "out", "results.json"), port)
    scheme = "http"
    if a.tls:
        server.enable_tls(srv, *server.self_signed(os.path.join(HERE, "var")))
        scheme = "https"
    url = f"{scheme}://127.0.0.1:{port}"
    print(f"\n  Нийтийн хуудас : {url}/public\n  Хэргүүд        : {url}/\n  Зогсоох        : Ctrl+C\n")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url + "/public")).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Зогслоо.")


if __name__ == "__main__":
    main()
