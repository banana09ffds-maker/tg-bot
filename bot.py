import os
import sqlite3
import asyncio
import threading
from datetime import datetime, timedelta
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton,
)

TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN = 1103932791

bot = Bot(token=TOKEN)
dp = Dispatcher()
conn = sqlite3.connect("bot.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, name TEXT, username TEXT, balance INTEGER DEFAULT 0, hidden INTEGER DEFAULT 0)")
cur.execute("CREATE TABLE IF NOT EXISTS apps (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, data TEXT, status TEXT DEFAULT 'new', created TEXT, photo TEXT DEFAULT '')")
cur.execute("CREATE TABLE IF NOT EXISTS offers (id INTEGER PRIMARY KEY AUTOINCREMENT, cat TEXT, title TEXT, price TEXT, info TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS wallets (user_id INTEGER PRIMARY KEY, address TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS withdrawals (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, address TEXT, status TEXT DEFAULT 'new', created TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, comment TEXT, created TEXT)")
conn.commit()

if cur.execute("SELECT COUNT(*) FROM offers").fetchone()[0] == 0:
    cur.executemany("INSERT INTO offers (cat,title,price,info) VALUES (?,?,?,?)", [
        ("Основное", "Альфа-Банк · 60$", "60$", "Пришлите номер +7 и фото"),
        ("Основное", "ВТБ · 45$", "45$", "Пришлите номер +7 и фото"),
        ("Премиум", "Т-Банк · 80$", "80$", "Пришлите номер +7 и селфи"),
    ])
    conn.commit()

IMG = {
    "home": "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",
    "cats": "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "offer": "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=800&q=80",
    "apps": "https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80",
    "prof": "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "sup": "https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80",
    "wallet": "https://images.unsplash.com/photo-1621416894569-0f39ed31d247?w=800&q=80",
}


def now():
    return (datetime.utcnow() + timedelta(hours=3)).strftime("%d.%m.%Y %H:%M")


async def photo(msg, url, caption, kb=None):
    try:
        await msg.answer_photo(url, caption=caption, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await msg.answer(caption, reply_markup=kb, parse_mode="HTML")


def bottom():
    return ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="📲 Подключить"), KeyboardButton(text="📋 Заявки"), KeyboardButton(text="👤 Профиль")],
        [KeyboardButton(text="💬 Поддержка"), KeyboardButton(text="🏠 Главная")],
    ], resize_keyboard=True)


def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📲 Подключить", callback_data="offers"), InlineKeyboardButton(text="📋 Заявки", callback_data="apps")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile")],
        [InlineKeyboardButton(text="💬 Поддержка", callback_data="support")],
    ])


@dp.message(CommandStart())
async def start(m: Message):
    cur.execute("INSERT OR IGNORE INTO users (user_id,name,username) VALUES (?,?,?)", (m.from_user.id, m.from_user.full_name, m.from_user.username or ""))
    conn.commit()
    await photo(m, IMG["home"], "🏠 <b>Главная</b>\n\nДобро пожаловать! Меню снизу 👇", bottom())


@dp.message(F.text == "🏠 Главная")
async def h(m: Message):
    await photo(m, IMG["home"], "🏠 <b>Главная</b>", main_kb())


@dp.message(F.text == "👤 Профиль")
async def p(m: Message):
    cur.execute("SELECT balance,hidden FROM users WHERE user_id=?", (m.from_user.id,))
    r = cur.fetchone() or (0, 0)
    b = "***" if r[1] else f"{r[0]}$"
    cur.execute("SELECT address FROM wallets WHERE user_id=?", (m.from_user.id,))
    w = cur.fetchone()
    wb = f"💳 {w[0][:6]}...{w[0][-4:]}" if w else "💳 Привязать кошелёк"
    k = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=wb, callback_data="bind")],
        [InlineKeyboardButton(text="↗️ Вывести · TRC20", callback_data="wd")],
        [InlineKeyboardButton(text="👁 Скрыть/Показать", callback_data="hide")],
        [InlineKeyboardButton(text="📜 История", callback_data="hist"), InlineKeyboardButton(text="❓ Вопросы", callback_data="faq")],
    ])
    await photo(m, IMG["prof"], f"👤 <b>Профиль</b>\n\nДоступно: <b>{b}</b>", k)


@dp.message(F.text == "📲 Подключить")
async def o(m: Message):
    cur.execute("SELECT DISTINCT cat FROM offers")
    cats = [r[0] for r in cur.fetchall()]
    k = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=c, callback_data=f"cat:{c}")] for c in cats])
    await photo(m, IMG["cats"], "📂 <b>Категории</b>", k)


@dp.message(F.text == "📋 Заявки")
async def a(m: Message):
    cur.execute("SELECT id,status,data FROM apps WHERE user_id=? ORDER BY id DESC LIMIT 10", (m.from_user.id,))
    r = cur.fetchall()
    t = "📋 <b>Мои заявки</b>\n\n" + ("\n".join(f"#{i} — {s}\n{d[:40]}" for i, s, d in r) if r else "Пока нет.")
    await photo(m, IMG["apps"], t)


@dp.message(F.text == "💬 Поддержка")
async def s(m: Message):
    dp.support = getattr(dp, "support", {})
    dp.support[m.from_user.id] = True
    await photo(m, IMG["sup"], "💬 <b>Поддержка</b>\n\nНапишите вопрос одним сообщением.")


@dp.callback_query(F.data.startswith("cat:"))
async def c_cat(c: CallbackQuery):
    cat = c.data.split(":", 1)[1]
    cur.execute("SELECT id,title,price FROM offers WHERE cat=?", (cat,))
    r = cur.fetchall()
    k = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"{t} — {p}", callback_data=f"off:{i}")] for i, t, p in r])
    await photo(c.message, IMG["cats"], f"📂 <b>{cat}</b>", k)
    await c.answer()


@dp.callback_query(F.data.startswith("off:"))
async def c_off(c: CallbackQuery):
    oid = int(c.data.split(":")[1])
    cur.execute("SELECT title,price,info FROM offers WHERE id=?", (oid,))
    t, p, i = cur.fetchone()
    k = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📲 Подключить", callback_data=f"go:{oid}")]])
    await photo(c.message, IMG["offer"], f"<b>{t}</b>\n💰 {p}\n📝 {i}", k)
    await c.answer()


@dp.callback_query(F.data.startswith("go:"))
async def c_go(c: CallbackQuery):
    dp.pending = getattr(dp, "pending", {})
    dp.pending[c.from_user.id] = True
    await c.message.answer("📝 Отправьте данные заявки одним сообщением.")
    await c.answer()


@dp.callback_query(F.data == "hide")
async def c_hide(c: CallbackQuery):
    cur.execute("SELECT hidden FROM users WHERE user_id=?", (c.from_user.id,))
    h = cur.fetchone()
    h = h[0] if h else 0
    cur.execute("UPDATE users SET hidden=? WHERE user_id=?", (0 if h else 1, c.from_user.id))
    conn.commit()
    await c.answer("Готово 👁")


@dp.callback_query(F.data == "hist")
async def c_hist(c: CallbackQuery):
    cur.execute("SELECT amount,comment,created FROM history WHERE user_id=? ORDER BY id DESC LIMIT 10", (c.from_user.id,))
    r = cur.fetchall()
    t = "📜 <b>История</b>\n\n" + ("\n".join(f"{cr} — {a}$ — {cm}" for a, cm, cr in r) if r else "Пусто.")
    await c.message.answer(t, parse_mode="HTML")
    await c.answer()


@dp.callback_query(F.data == "faq")
async def c_faq(c: CallbackQuery):
    await c.message.answer("❓ <b>Вопросы</b>\n\nВсе операции должны соответствовать законодательству.", parse_mode="HTML")
    await c.answer()


@dp.callback_query(F.data == "bind")
async def c_bind(c: CallbackQuery):
    dp.wmode = getattr(dp, "wmode", {})
    dp.wmode[c.from_user.id] = True
    await c.message.answer("💳 Отправьте ваш TRC20 адрес USDT (T..., 34 символа).")
    await c.answer()


@dp.callback_query(F.data == "wd")
async def c_wd(c: CallbackQuery):
    cur.execute("SELECT address FROM wallets WHERE user_id=?", (c.from_user.id,))
    w = cur.fetchone()
    if not w:
        await c.answer("Сначала привяжите кошелёк!", show_alert=True)
        return
    cur.execute("SELECT balance FROM users WHERE user_id=?", (c.from_user.id,))
    b = cur.fetchone()
    b = b[0] if b else 0
    if b <= 0:
        await c.answer("Нет средств", show_alert=True)
        return
    dp.dmode = getattr(dp, "dmode", {})
    dp.dmode[c.from_user.id] = True
    await c.message.answer(f"↗️ Доступно: {b}$\nОтправьте сумму вывода числом:")
    await c.answer()


@dp.message(F.photo | F.text)
async def all_m(m: Message):
    if (m.text or "").startswith("/"):
        return
    uid = m.from_user.id
    txt = m.text or m.caption or ""

    if getattr(dp, "wmode", {}).get(uid):
        dp.wmode.pop(uid, None)
        if len(txt) == 34 and txt.startswith("T"):
            cur.execute("INSERT OR REPLACE INTO wallets (user_id,address) VALUES (?,?)", (uid, txt))
            conn.commit()
            await m.answer(f"✅ Кошелёк привязан:\n<code>{txt}</code>", parse_mode="HTML")
        else:
            await m.answer("❌ Неверный адрес. Нужно T..., 34 символа.")
        return

    if getattr(dp, "dmode", {}).get(uid):
        dp.dmode.pop(uid, None)
        try:
            amt = int(txt)
        except ValueError:
            await m.answer("❌ Введите число.")
            return
        cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
        b = cur.fetchone()
        b = b[0] if b else 0
        if amt <= 0 or amt > b:
            await m.answer(f"❌ Недостаточно. Доступно: {b}$")
            return
        cur.execute("SELECT address FROM wallets WHERE user_id=?", (uid,))
        w = cur.fetchone()[0]
        cur.execute("INSERT INTO withdrawals (user_id,amount,address,created) VALUES (?,?,?,?)", (uid, amt, w, now()))
        wid = cur.lastrowid
        cur.execute("UPDATE users SET balance=balance-? WHERE user_id=?", (amt, uid))
        cur.execute("INSERT INTO history (user_id,amount,comment,created) VALUES (?,?,?,?)", (uid, -amt, f"Вывод TRC20", now()))
        conn.commit()
        await m.answer(f"✅ Заявка на вывод #{wid} создана!")
        k = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Выплачено", callback_data=f"wok:{wid}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"wno:{wid}"),
        ]])
        await bot.send_message(ADMIN, f"💸 Вывод #{wid}\n{uid}\nСумма: {amt}$\nКошелёк: <code>{w}</code>", reply_markup=k, parse_mode="HTML")
        return

    if uid != ADMIN and getattr(dp, "support", {}).get(uid):
        dp.support.pop(uid, None)
        await m.answer("✅ Отправлено в поддержку.")
        await bot.send_message(ADMIN, f"💬 Поддержка от {m.from_user.full_name} (ID {uid}):\n{txt}")
        return

    ph = m.photo[-1].file_id if m.photo else ""
    cur.execute("INSERT INTO apps (user_id,data,created,photo) VALUES (?,?,?,?)", (uid, txt, now(), ph))
    aid = cur.lastrowid
    conn.commit()
    await m.answer(f"✅ Заявка #{aid} принята!")
    k = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Одобрить", callback_data=f"ok:{aid}"),
        InlineKeyboardButton(text="❌ Отклонить", callback_data=f"no:{aid}"),
    ]])
    if ph:
        await bot.send_photo(ADMIN, ph, caption=f"🔔 Заявка #{aid}\n{m.from_user.full_name} (ID {uid})\n📝 {txt}", reply_markup=k)
    else:
        await bot.send_message(ADMIN, f"🔔 Заявка #{aid}\n{m.from_user.full_name} (ID {uid})\n📝 {txt}", reply_markup=k)


@dp.callback_query(F.data.startswith("ok:"))
async def c_ok(c: CallbackQuery):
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
    await c.answer("✅")


@dp.callback_query(F.data.startswith("no:"))
async def c_no(c: CallbackQuery):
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
    await c.answer("❌")


@dp.callback_query(F.data.startswith("wok:"))
async def c_wok(c: CallbackQuery):
    wid = int(c.data.split(":")[1])
    cur.execute("SELECT user_id,amount FROM withdrawals WHERE id=?", (wid,))
    r = cur.fetchone()
    if r:
        cur.execute("UPDATE withdrawals SET status='paid' WHERE id=?", (wid,))
        conn.commit()
        try:
            await bot.send_message(r[0], f"✅ Вывод #{wid} на {r[1]}$ одобрен!")
        except Exception:
            pass
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("✅")


@dp.callback_query(F.data.startswith("wno:"))
async def c_wno(c: CallbackQuery):
    wid = int(c.data.split(":")[1])
    cur.execute("SELECT user_id,amount FROM withdrawals WHERE id=?", (wid,))
    r = cur.fetchone()
    if r:
        cur.execute("UPDATE withdrawals SET status='rejected' WHERE id=?", (wid,))
        cur.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (r[1], r[0]))
        conn.commit()
        try:
            await bot.send_message(r[0], f"❌ Вывод #{wid} отклонён. {r[1]}$ возвращены на баланс.")
        except Exception:
            pass
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("❌")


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
    cur.execute("UPDATE users SET balance=balance+? WHERE user_id=?", (s, u))
    cur.execute("INSERT INTO history (user_id,amount,comment,created) VALUES (?,?,?,?)", (u, s, "Начисление", now()))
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
    w = cur.execute("SELECT COUNT(*) FROM withdrawals").fetchone()[0]
    b = cur.execute("SELECT COALESCE(SUM(balance),0) FROM users").fetchone()[0]
    await m.answer(f"📊 Пользователей: {u}\n📋 Заявок: {a}\n💸 Выводов: {w}\n💰 Баланс: {b}$")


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
