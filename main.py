import os, random, string, threading, time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests

# Works on Render (environment variables) and on Pydroid (asks you at launch)
BOT_TOKEN = os.environ.get("BOT_TOKEN") or input("Bot token: ").strip()
CHAT_ID = os.environ.get("CHAT_ID") or input("Chat ID: ").strip()
DELAY = float(os.environ.get("DELAY", "1.5"))     # seconds between messages
LENGTH = int(os.environ.get("LENGTH", "4"))
CHARSET = string.ascii_lowercase + string.digits + "_"   # letters, numbers, underscore
DEV_TAG = "@OrcusBotDev"

TG = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
IST = timezone(timedelta(hours=5, minutes=30))

ICON = {k: os.environ.get(f"ICON_{k}", "") for k in
        ("CROWN", "DIAMOND", "TICK", "LENGTH", "CLOCK", "FIRE", "DEV", "COPY")}
PLAIN = {"CROWN": "👑", "DIAMOND": "💎", "TICK": "✅", "LENGTH": "📏",
         "CLOCK": "🕒", "FIRE": "🔥", "DEV": "💻"}

sess = requests.Session()
seen = set()
sent = 0


class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"sent {sent}".encode())

    def log_message(self, *a):
        pass


def serve():
    port = int(os.environ.get("PORT", "10000"))
    HTTPServer(("0.0.0.0", port), Ping).serve_forever()


def u16(s):
    return len(s.encode("utf-16-le")) // 2


def compose(parts, custom):
    """parts = [(icon_kind or 'code' or None, text)] -> (text, entities)"""
    text, ents = "", []
    for kind, piece in parts:
        if kind == "code":
            ents.append({"type": "code", "offset": u16(text), "length": u16(piece)})
        elif kind and custom and ICON.get(kind):
            ents.append({"type": "custom_emoji", "offset": u16(text),
                         "length": u16(piece), "custom_emoji_id": ICON[kind]})
        text += piece
    return text, ents


def post(payload):
    while True:
        try:
            r = sess.post(TG, json=payload, timeout=15)
        except requests.RequestException as e:
            print("[network error]", e, flush=True)
            time.sleep(3)
            continue
        if r.status_code == 429:
            wait = r.json().get("parameters", {}).get("retry_after", 5)
            print(f"[telegram limit] waiting {wait}s", flush=True)
            time.sleep(wait + 1)
            continue
        return r


def startup_alert():
    now = datetime.now(IST).strftime("%d %b %Y, %I:%M:%S %p IST")
    P = PLAIN
    parts = [
        ("CROWN", P["CROWN"]), (None, " "), ("TICK", P["TICK"]),
        (None, " CONNECTED - GENERATOR STARTED "), ("TICK", P["TICK"]),
        (None, " "), ("CROWN", P["CROWN"]), (None, "\n\n"),
        ("DIAMOND", P["DIAMOND"]), (None, f" Delay: {DELAY}s between names\n"),
        ("LENGTH", P["LENGTH"]), (None, f" Name length: {LENGTH} (letters, numbers, _)\n"),
        ("CLOCK", P["CLOCK"]), (None, f" Started: {now}\n\n"),
        ("FIRE", P["FIRE"]), (None, " "), ("DEV", P["DEV"]),
        (None, f" Dev: {DEV_TAG}"),
    ]
    for custom in (True, False):
        text, ents = compose(parts, custom)
        r = post({"chat_id": CHAT_ID, "text": text, "entities": ents})
        if r.status_code == 200:
            print("[startup alert sent]", flush=True)
            return
        print(f"[startup alert {r.status_code}] custom={custom}: {r.text[:150]}", flush=True)


def send_name(name):
    now = datetime.now(IST).strftime("%I:%M:%S %p IST")
    P = PLAIN
    parts = [
        ("CROWN", P["CROWN"]), (None, " NEW USERNAME "), ("CROWN", P["CROWN"]),
        (None, "\n\n"),
        ("DIAMOND", P["DIAMOND"]), (None, " "), ("code", name), (None, "\n\n"),
        ("TICK", P["TICK"]), (None, " Random name (not checked)\n"),
        ("LENGTH", P["LENGTH"]), (None, f" {len(name)} characters\n"),
        ("CLOCK", P["CLOCK"]), (None, f" {now}\n\n"),
        ("FIRE", P["FIRE"]), (None, " "), ("DEV", P["DEV"]),
        (None, f" Dev: {DEV_TAG}"),
    ]
    # fanciest first, then step down if Telegram refuses
    for custom, icon_btn, button in [(True, True, True), (True, False, True),
                                     (False, False, True), (False, False, False)]:
        text, ents = compose(parts, custom)
        payload = {"chat_id": CHAT_ID, "text": text, "entities": ents}
        if button:
            btn = {"text": "Copy username", "copy_text": {"text": name}}
            if icon_btn and ICON["COPY"]:
                btn["icon_custom_emoji_id"] = ICON["COPY"]
            payload["reply_markup"] = {"inline_keyboard": [[btn]]}
        r = post(payload)
        if r.status_code == 200:
            return True
        print(f"[telegram {r.status_code}] custom={custom} icon={icon_btn} "
              f"button={button}: {r.text[:150]}", flush=True)
    return False


def next_name():
    while True:
        name = "".join(random.choices(CHARSET, k=LENGTH))
        if name not in seen:
            if len(seen) > 300000:
                seen.clear()
            seen.add(name)
            return name


if __name__ == "__main__":
    threading.Thread(target=serve, daemon=True).start()
    print("Started.", flush=True)
    startup_alert()
    while True:
        name = next_name()
        if send_name(name):
            sent += 1
            print(f"[{sent}] {name}", flush=True)
        time.sleep(random.uniform(20, 30))
