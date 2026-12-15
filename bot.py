"""JAMSROOO / WIRE : poste automatiquement les news crypto et bourse dans un groupe Telegram.

Tourne toutes les 10 minutes via GitHub Actions. Seul secret requis : TELEGRAM_TOKEN.
Le groupe est detecte automatiquement (le bot doit y etre admin) ou fixe via TELEGRAM_CHAT_ID.
"""
import html
import json
import os
import sys
import time
import urllib.parse
import urllib.request

import feedparser

FEEDS = {
    "🪙 Cointelegraph": "https://fr.cointelegraph.com/rss",
    "🪙 Journal du Coin": "https://journalducoin.com/feed/",
    "🪙 CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "📈 Boursorama": "https://www.boursorama.com/rss/actualites/",
    "📈 Investing.com": "https://fr.investing.com/rss/news.rss",
}
STATE_FILE = "state.json"
MAX_PER_RUN = 15          # limite anti-spam par passage
FIRST_RUN_POSTS = 3       # au tout premier lancement, on ne poste que les 3 plus recentes
UA = "Mozilla/5.0 (compatible; WireNewsBot/1.0)"

TOKEN = os.environ["TELEGRAM_TOKEN"].strip()
API = f"https://api.telegram.org/bot{TOKEN}"


def tg(method, **params):
    data = urllib.parse.urlencode(params).encode()
    with urllib.request.urlopen(urllib.request.Request(f"{API}/{method}", data=data), timeout=30) as r:
        return json.load(r)


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"seen": [], "chat_id": None}


def find_chat_id(state):
    if os.environ.get("TELEGRAM_CHAT_ID"):
        return os.environ["TELEGRAM_CHAT_ID"].strip()
    if state.get("chat_id"):
        return state["chat_id"]
    for upd in reversed(tg("getUpdates").get("result", [])):
        for key in ("my_chat_member", "message", "channel_post"):
            chat = (upd.get(key) or {}).get("chat")
            if chat and chat.get("type") in ("group", "supergroup", "channel"):
                print(f"Groupe detecte : {chat.get('title')} ({chat['id']})")
                return chat["id"]
    sys.exit("Aucun groupe trouve. Envoyez un message dans le groupe (bot admin), puis relancez.")


def fetch_all():
    items = []
    for source, url in FEEDS.items():
        try:
            feed = feedparser.parse(url, agent=UA)
        except Exception as e:  # une source en panne ne bloque pas les autres
            print(f"[skip] {source}: {e}")
            continue
        for e in feed.entries[:20]:
            link = e.get("link")
            if not link:
                continue
            ts = e.get("published_parsed") or e.get("updated_parsed")
            items.append({
                "id": e.get("id") or link,
                "title": html.unescape(e.get("title", "")).strip(),
                "link": link,
                "source": source,
                "ts": time.mktime(ts) if ts else 0,
            })
        print(f"{source}: {len(feed.entries)} articles")
    return sorted(items, key=lambda i: i["ts"])


def main():
    state = load_state()
    first_run = not state["seen"]
    chat_id = find_chat_id(state)
    state["chat_id"] = chat_id
    seen = set(state["seen"])

    new = [i for i in fetch_all() if i["id"] not in seen]
    to_post = new[-FIRST_RUN_POSTS:] if first_run else new[-MAX_PER_RUN:]

    for item in to_post:
        text = (f"<b>{html.escape(item['source'])}</b>\n"
                f"{html.escape(item['title'])}\n"
                f"<a href=\"{html.escape(item['link'], quote=True)}\">Lire l'article</a>")
        try:
            tg("sendMessage", chat_id=chat_id, text=text, parse_mode="HTML")
        except Exception as e:
            print(f"[erreur envoi] {item['title']}: {e}")
        time.sleep(3)  # rester sous la limite Telegram (20 msg/min par groupe)

    state["seen"] = (state["seen"] + [i["id"] for i in new])[-3000:]
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)
    print(f"{len(to_post)} news postees, {len(new)} nouvelles vues.")


if __name__ == "__main__":
    main()
