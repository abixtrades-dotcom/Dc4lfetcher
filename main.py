import os, random, string, threading, time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
THREADS = int(os.environ.get("THREADS", "3"))
DELAY = float(os.environ.get("DELAY", "0.5"))
LENGTH = 4
CHARSET = string.ascii_lowercase + string.digits + "_"
DEV_TAG = "@OrcusBotDev"

URL = "https://discord.com/api/v9/unique-username/username-attempt-unauthed"
HEAD = {"Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Linux; Android 13) Chrome/120.0 Mobile Safari/537.36"}
TG = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

# premium emoji ids come from Render environment variables
ICON = {k: os.environ.get(f"ICON_{k}", "") for k in
        ("CROWN", "DIAMOND", "TICK", "LENGTH", "CLOCK", "FIRE", "DEV", "COPY")}
# plain fallbacks (also the placeholder characters the premium emoji replace)
PLAIN = {"CROWN": "👑", "DIAMOND": "💎", "TICK": "✅", "LENGTH": "📏",
         "CLOCK": "🕒", "FIRE": "🔥", "DEV": "💻"}

IST = timezone(timedelta(hours=5, minutes=30))
local = threading.local()
lock = threading.Lock()
seen = set()
pause_until = 0.0
count = 0
found = 0


class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"checked {count}, found {found}".encode())

    def log_message(self, *a):
        pass


def serve():
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Ping).serve_forever()


def sess():
    if not hasattr(local, "s"):
        local.s = requests.Session()
        local.s.headers.update(HEAD)
    return local.s


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def build(name, custom):
    """Build message text + entities. Username is monospace = tap to copy."""
    now = datetime.now(IST).strftime("%I:%M:%S %p IST")
    text, ents = "", []

    def add(piece, kind=None):
        nonlocal text
        if kind:
            off = u16(text)
            if kind == "code":
                ents.append({"type": "code", "offset": off, "length": u16(piece)})
            elif custom and ICON.get(kind):
                ents.append({"type": "custom_emoji", "offset": off,
                             "length": u16(piece), "custom_emoji_id": ICON[kind]})
        text += piece

    add(PLAIN["CROWN"], "CROWN"); add(" NEW USERNAME FOUND "); add(PLAIN["CROWN"], "CROWN")
    add("\n\n")
    add(PLAIN["DIAMOND"], "DIAMOND"); add(" "); add(name, "code")
    add("\n\n")
    add(PLAIN["TICK"], "TICK"); add(" Available on Discord\n")
    add(PLAIN["LENGTH"], "LENGTH"); add(f" {len(name)} characters\n")
    add(PLAIN["CLOCK"], "CLOCK"); add(f" Found {now}\n\n")
    add(PLAIN["FIRE"], "FIRE"); add(" "); add(PLAIN["DEV"], "DEV")
    add(f" Dev: {DEV_TAG}")
    return text, ents


def tg(name):
    # try the fanciest version first, then fall back step by step
    ladder = [(True, True, True), (True, False, True), (False, False, True), (False, False, False)]
    for custom, icon_btn, button in ladder:
        text, ents = build(name, custom)
        payload = {"chat_id": CHAT_ID, "text": text, "entities": ents}
        if button:
            btn = {"text": "Copy username", "copy_text": {"text": name}}
            if icon_btn and ICON["COPY"]:
                btn["icon_custom_emoji_id"] = ICON["COPY"]
            payload["reply_markup"] = {"inline_keyboard": [[btn]]}
        while True:
            try:
                r = sess().post(TG, json=payload, timeout=15)
            except requests.RequestException as e:
                print("[telegram network error]", e, flush=True)
                time.sleep(3)
                continue
            if r.status_code == 429:
                wait = r.json().get("parameters", {}).get("retry_after", 5)
                time.sleep(wait + 1)
                continue
            break
        if r.status_code == 200:
            return
        print(f"[telegram {r.status_code}] custom={custom} icon={icon_btn} "
              f"button={button}: {r.text[:150]}", flush=True)


def next_name():
    while True:
        name = "".join(random.choices(CHARSET, k=LENGTH))
        with lock:
            if name in seen:
                continue
            if len(seen) > 300000:
                seen.clear()
            seen.add(name)
        return name


def check(name):
    global pause_until
    while True:
        wait = pause_until - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            r = sess().post(URL, json={"username": name}, timeout=15)
        except requests.RequestException as e:
            print("[network error]", e, flush=True)
            time.sleep(3)
            continue
        if r.status_code == 429:
            try:
                ra = float(r.json().get("retry_after", 5))
            except Exception:
                ra = 5
            with lock:
                if time.time() + ra > pause_until:
                    pause_until = time.time() + ra
                    print(f"[rate limited] waiting {ra:.0f}s", flush=True)
            continue
        if r.status_code != 200:
            print(f"[discord refused {r.status_code}] {r.text[:100]}", flush=True)
            time.sleep(5)
            continue
        try:
            return not r.json()["taken"]
        except Exception:
            time.sleep(3)


def worker():
    global count, found
    while True:
        name = next_name()
        valid = check(name)
        with lock:
            count += 1
            n = count
        if valid:
            with lock:
                found += 1
            print(f"[{n}] {name}  VALID", flush=True)
            tg(name)
        else:
            print(f"[{n}] {name}  taken", flush=True)
        if DELAY:
            time.sleep(DELAY)


def startup_alert():
    """Message the bot chat once when the program starts."""
    now = datetime.now(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
    for custom in (True, False):
        text, ents = "", []

        # build manually so offsets are exact
        parts = [
            ("CROWN", PLAIN["CROWN"]), (None, " "), ("TICK", PLAIN["TICK"]),
            (None, " CONNECTED - CHECKER STARTED "), ("TICK", PLAIN["TICK"]),
            (None, " "), ("CROWN", PLAIN["CROWN"]),
            (None, "\n\n"),
            ("DIAMOND", PLAIN["DIAMOND"]), (None, f" Threads: {THREADS}\n"),
            ("LENGTH", PLAIN["LENGTH"]), (None, f" Name length: {LENGTH} (letters, numbers, _)\n"),
            ("CLOCK", PLAIN["CLOCK"]), (None, f" Started: {now}\n\n"),
            ("FIRE", PLAIN["FIRE"]), (None, " "), ("DEV", PLAIN["DEV"]),
            (None, f" Dev: {DEV_TAG}"),
        ]
        for kind, piece in parts:
            if kind and custom and ICON.get(kind):
                ents.append({"type": "custom_emoji", "offset": u16(text),
                             "length": u16(piece), "custom_emoji_id": ICON[kind]})
            text += piece
        try:
            r = sess().post(TG, json={"chat_id": CHAT_ID, "text": text, "entities": ents}, timeout=15)
        except requests.RequestException as e:
            print("[startup alert network error]", e, flush=True)
            return
        if r.status_code == 200:
            print("[startup alert sent]", flush=True)
            return
        print(f"[startup alert {r.status_code}] custom={custom}: {r.text[:150]}", flush=True)


if __name__ == "__main__":
    threading.Thread(target=serve, daemon=True).start()
    print("Started. Checking names...", flush=True)
    startup_alert()
    ts = [threading.Thread(target=worker) for _ in range(THREADS)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
