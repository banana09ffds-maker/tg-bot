import sqlite3
from datetime import datetime, timedelta

BOT_TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN_ID = 1103932791

conn = sqlite3.connect("bot.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    full_name TEXT,
    balance INTEGER DEFAULT 0,
    hidden INTEGER DEFAULT 0
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT DEFAULT 'Основное',
    title TEXT,
    price TEXT,
    hold TEXT,
    instruction TEXT,
    image_url TEXT DEFAULT ''
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    offer_id INTEGER,
    data TEXT,
    status TEXT DEFAULT 'new',
    created TEXT,
    photo_id TEXT DEFAULT ''
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    comment TEXT,
    created TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS wallets (
    user_id INTEGER PRIMARY KEY,
    address TEXT
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS withdrawals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    amount INTEGER,
    address TEXT,
    status TEXT DEFAULT 'new',
    created TEXT
)
""")

conn.commit()

CATEGORY_IMAGES = {
    "Основное": "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "Премиум": "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "Крипта": "https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80",
}

DEFAULT_IMG = "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80"

IMG = {
    "home": "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",
    "cats": "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "offers": "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=800&q=80",
    "apps": "https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80",
    "profile": "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "history": "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80",
    "faq": "https://images.unsplash.com/photo-1516321318423-f06f85e504b3?w=800&q=80",
    "support": "https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80",
    "wallet": "https://images.unsplash.com/photo-1621416894569-0f39ed31d247?w=800&q=80",
    "withdraw": "https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80",
}

cur.execute("SELECT COUNT(*) FROM offers")
if cur.fetchone()[0] == 0:
    demo = [
        ("Основное", "Альфа-Банк · 60$", "60$", "3–4 ч", "Пришлите номер +7 и фото", CATEGORY_IMAGES["Основное"]),
        ("Основное", "Газпромбанк · 40$", "40$", "2–3 ч", "Пришлите номер +7 и фото", CATEGORY_IMAGES["Основное"]),
        ("Основное", "ВТБ · 45$", "45$", "2–3 ч", "Пришлите номер +7 и фото", CATEGORY_IMAGES["Основное"]),
        ("Премиум", "Т-Банк · 80$", "80$", "4–5 ч", "Пришлите номер +7 и селфи", CATEGORY_IMAGES["Премиум"]),
        ("Крипта", "P2P Обмен · 100$", "100$", "1–2 ч", "Пришлите кошелёк и скрин", CATEGORY_IMAGES["Крипта"]),
    ]
    cur.executemany(
        "INSERT INTO offers (category, title, price, hold, instruction, image_url) VALUES (?,?,?,?,?,?)",
        demo
    )
    conn.commit()


def now():
    return (datetime.utcnow() + timedelta(hours=3)).strftime("%d.%m.%Y %H:%M")


def get_user(uid, username="", full_name=""):
    cur.execute("SELECT user_id FROM users WHERE user_id=?", (uid,))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (user_id, username, full_name) VALUES (?,?,?)",
            (uid, username, full_name)
        )
        conn.commit()


def get_wallet(uid):
    cur.execute("SELECT address FROM wallets WHERE user_id=?", (uid,))
    row = cur.fetchone()
    return row[0] if row else ""
