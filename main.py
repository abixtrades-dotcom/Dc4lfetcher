import itertools, os, random, string, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
THREADS = int(os.environ.get("THREADS", "20"))
LENGTH = 4
CHARSET = string.ascii_lowercase

URL = "https://discord.com/api/v9/unique-username/username-attempt-unauthed"
HEAD = {"Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Linux; Android 13) Chrome/120.0 Mobile Safari/537.36"}
TG = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

local = threading.local()
lock = threading.Lock()
pause_until = 0.0
count = 0


class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"checked {count}".encode())

    def log_message(self, *a):
        pass


def serve():
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Ping).serve_forever()


def sess():
    if not hasattr(local, "s"):
        local.s = requests.Session()
        local.s.headers.update(HEAD)
    return local.s


def tg(text):
    try:
        sess().post(TG, json={"chat_id": CHAT_ID, "text": text}, timeout=15)
    except requests.RequestException:
        pass


def check(name):
    global pause_until
    while True:
        wait = pause_until - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            r = sess().post(URL, json={"username": name}, timeout=15)
        except requests.RequestException:
            continue
        if r.status_code == 429:
            try:
                ra = float(r.json().get("retry_after", 5))
            except Exception:
                ra = 5
            pause_until = max(pause_until, time.time() + ra)
            continue
        if r.status_code != 200:
            time.sleep(2)
            continue
        try:
            return not r.json()["taken"]
        except Exception:
            continue


def work(name):
    global count
    if check(name) and check(name):
        print("[AVAILABLE]", name, flush=True)
        tg(f"Available: {name}")
    with lock:
        count += 1
        if count % 500 == 0:
            print("checked", count, flush=True)


def worker(it):
    for name in it:
        work(name)


if __name__ == "__main__":
    threading.Thread(target=serve, daemon=True).start()
    names = ["".join(p) for p in itertools.product(CHARSET, repeat=LENGTH)]
    random.shuffle(names)
    it = iter(names)
    ts = [threading.Thread(target=worker, args=(it,)) for _ in range(THREADS)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
