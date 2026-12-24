import os, sqlite3, asyncio, threading, requests
from datetime import datetime
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN = 1103932791

bot = Bot(token=TOKEN)
dp = Dispatcher()
conn = sqlite3.connect("bot.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, name TEXT, username TEXT, balance INTEGER DEFAULT 0)")
cur.execute("CREATE TABLE IF NOT EXISTS apps (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, data TEXT, status TEXT DEFAULT 'new', created TEXT, photo TEXT DEFAULT '')")
cur.execute("CREATE TABLE IF NOT EXISTS offers (id INTEGER PRIMARY KEY AUTOINCREMENT, cat TEXT, title TEXT, price TEXT, info TEXT)")
conn.commit()

if cur.execute("SELECT COUNT(*) FROM offers").fetchone()[0] == 0:
    cur.executemany("INSERT INTO offers (cat,title,price,info) VALUES (?,?,?,?)", [
        ("Основное", "Альфа-Банк · 60$", "60$", "Пришлите номер +7 и фото"),
        ("Основное", "ВТБ · 45$", "45$", "Пришлите номер +7 и фото"),
        ("Премиум", "Т-Банк · 80$", "80$", "Пришлите номер +7 и селфи"),
    ])
    conn.commit()


def now():
    return datetime.utcnow().strftime("%d.%m %H:%M")


def kb_bottom():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="📲 Подключить"), KeyboardButton(text="📋 Заявки"), KeyboardButton(text="👤 Профиль")],
        [KeyboardButton(text="💬 Поддержка"), KeyboardButton(text="🏠 Главная")],
    ], resize_keyboard=True)


def kb_main():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📲 Подключить", callback_data="offers"), InlineKeyboardButton(text="📋 Заявки", callback_data="apps")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile")],
    ])


@dp.message(CommandStart())
async def start(m: Message):
    cur.execute("INSERT OR IGNORE INTO users (user_id,name,username) VALUES (?,?,?)", (m.from_user.id, m.from_user.full_name, m.from_user.username or ""))
    conn.commit()
    await m.answer("🏠 <b>Главная</b>\n\nВыберите действие 👇", reply_markup=kb_bottom(), parse_mode="HTML")


@dp.message(F.text == "🏠 Главная")
async def home(m: Message):
    await m.answer("🏠 <b>Главная</b>", reply_markup=kb_main(), parse_mode="HTML")


@dp.message(F.text == "👤 Профиль")
async def prof(m: Message):
    cur.execute("SELECT balance FROM users WHERE user_id=?", (m.from_user.id,))
    b = cur.fetchone()
    b = b[0] if b else 0
    await m.answer(f"👤 <b>Профиль</b>\n\nДоступно: <b>{b}$</b>", parse_mode="HTML")


@dp.message(F.text == "📲 Подключить")
async def offers(m: Message):
    cur.execute("SELECT DISTINCT cat FROM offers")
    cats = [r[0] for r in cur.fetchall()]
    k = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=c, callback_data=f"cat:{c}")] for c in cats])
    await m.answer("📂 Выберите категорию:", reply_markup=k)


@dp.message(F.text == "📋 Заявки")
async def apps(m: Message):
    cur.execute("SELECT id,status,data FROM apps WHERE user_id=? ORDER BY id DESC LIMIT 10", (m.from_user.id,))
    r = cur.fetchall()
    t = "📋 <b>Ваши заявки</b>\n\n" + ("\n".join(f"#{a} — {s}\n{d[:40]}" for a, s, d in r) if r else "Пока нет.")
    await m.answer(t, parse_mode="HTML")


@dp.message(F.text == "💬 Поддержка")
async def supp(m: Message):
    dp.support = getattr(dp, "support", {})
    dp.support[m.from_user.id] = True
    await m.answer("💬 Напишите ваш вопрос одним сообщением.")


@dp.callback_query(F.data.startswith("cat:"))
async def cb_cat(c: CallbackQuery):
    cat = c.data.split(":", 1)[1]
    cur.execute("SELECT id,title,price FROM offers WHERE cat=?", (cat,))
    r = cur.fetchall()
    k = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"{t} — {p}", callback_data=f"offer:{i}")] for i, t, p in r])
    await c.message.answer(f"📂 <b>{cat}</b>", reply_markup=k, parse_mode="HTML")
    await c.answer()


@dp.callback_query(F.data.startswith("offer:"))
async def cb_offer(c: CallbackQuery):
    oid = int(c.data.split(":")[1])
    cur.execute("SELECT title,price,info FROM offers WHERE id=?", (oid,))
    t, p, i = cur.fetchone()
    k = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📲 Подключить", callback_data=f"go:{oid}")]])
    await c.message.answer(f"<b>{t}</b>\n💰 {p}\n📝 {i}", reply_markup=k, parse_mode="HTML")
    await c.answer()


@dp.callback_query(F.data.startswith("go:"))
async def cb_go(c: CallbackQuery):
    dp.pending = getattr(dp, "pending", {})
    dp.pending[c.from_user.id] = True
    await c.message.answer("📝 Отправьте данные заявки одним сообщением.")
    await c.answer()


@dp.message(F.photo | F.text)
async def all_msg(m: Message):
    if (m.text or "").startswith("/"):
        return
    uid = m.from_user.id
    txt = m.text or m.caption or ""

    if uid != ADMIN and getattr(dp, "support", {}).get(uid):
        dp.support.pop(uid, None)
        await m.answer("✅ Отправлено в поддержку.")
        await bot.send_message(ADMIN, f"💬 Поддержка от {m.from_user.full_name} (ID {uid}):\n{txt}")
        return

    photo = m.photo[-1].file_id if m.photo else ""
    cur.execute("INSERT INTO apps (user_id,data,created,photo) VALUES (?,?,?,?)", (uid, txt, now(), photo))
    aid = cur.lastrowid
    conn.commit()
    await m.answer(f"✅ Заявка #{aid} принята!")
    k = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Одобрить", callback_data=f"ok:{aid}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"no:{aid}"),
    ]])
    if photo:
        await bot.send_photo(ADMIN, photo, caption=f"🔔 Заявка #{aid}\n{m.from_user.full_name} (ID {uid})\n📝 {txt}", reply_markup=k)
    else:
        await bot.send_message(ADMIN, f"🔔 Заявка #{aid}\n{m.from_user.full_name} (ID {uid})\n📝 {txt}", reply_markup=k)


@dp.callback_query(F.data.startswith("ok:"))
async def cb_ok(c: CallbackQuery):
    aid = int(c.data.split(":")[1])
    cur.execute("UPDATE apps SET status='approved' WHERE id=?", (aid,))
    cur.execute("SELECT user_id FROM apps WHERE id=?", (aid,))
    r = cur.fetchone()
    conn.commit()
    if r:
        try:
            await bot.send_message(r[0], f"✅ Заявка #{aid} одобрена!")
        except Exception:
            pass
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Одобрено ✅")


@dp.callback_query(F.data.startswith("no:"))
async def cb_no(c: CallbackQuery):
    aid = int(c.data.split(":")[1])
    cur.execute("UPDATE apps SET status='rejected' WHERE id=?", (aid,))
    cur.execute("SELECT user_id FROM apps WHERE id=?", (aid,))
    r = cur.fetchone()
    conn.commit()
    if r:
        try:
            await bot.send_message(r[0], f"❌ Заявка #{aid} отклонена.")
        except Exception:
            pass
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Отклонено ❌")


@dp.message(Command("add_balance"))
async def add_bal(m: Message):
    if m.from_user.id != ADMIN:
        return
    p = m.text.split(maxsplit=2)
    if len(p) < 3:
        await m.answer("/add_balance user_id сумма")
        return
    try:
        u = int(p[1]); s = int(p[2])
    except ValueError:
        await m.answer("Числа!")
        return
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (u,))
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (s, u))
    conn.commit()
    await m.answer(f"✅ {s}$ → {u}")
    try:
        await bot.send_message(u, f"💰 Вам начислено {s}$")
    except Exception:
        pass


@dp.message(Command("stats"))
async def stats(m: Message):
    if m.from_user.id != ADMIN:
        return
    u = cur.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    a = cur.execute("SELECT COUNT(*) FROM apps").fetchone()[0]
    b = cur.execute("SELECT COALESCE(SUM(balance),0) FROM users").fetchone()[0]
    await m.answer(f"📊 Пользователей: {u}\n📋 Заявок: {a}\n💰 Баланс: {b}$")


@dp.message(Command("orders"))
async def orders(m: Message):
    if m.from_user.id != ADMIN:
        return
    cur.execute("SELECT id,data,status FROM apps ORDER BY id DESC LIMIT 15")
    r = cur.fetchall()
    t = "📦 <b>Заявки</b>\n\n" + ("\n".join(f"#{a} — {s}\n{d[:50]}" for a, d, s in r) if r else "Нет.")
    await m.answer(t, parse_mode="HTML")


app = Flask(__name__)


@app.route("/")
def health():
    return "ok"


def run_flask():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))


async def main():
    print("Бот запущен...")
    threading.Thread(target=run_flask, daemon=True).start()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
