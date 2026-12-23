import os
import sqlite3
import threading
from datetime import datetime
from flask import Flask
from aiogram import Bot, Dispatcher, executor, types

# ===== ЗАМЕНИ =====
BOT_TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN_ID = 1103932791
# =================

bot = Bot(token=BOT_TOKEN, parse_mode=types.ParseMode.HTML)
dp = Dispatcher(bot)

# ===== КАРТИНКИ (замени на свои URL) =====
IMG_HOME = "https://placehold.co/800x400/1a1a1a/ff8c00?text=Zaym+Esim"
IMG_OFFERS = "https://placehold.co/800x400/1a1a1a/ff8c00?text=Offers"
IMG_APPS = "https://placehold.co/800x400/1a1a1a/ff8c00?text=Apps"
IMG_PROFILE = "https://placehold.co/800x400/1a1a1a/ff8c00?text=Profile"
IMG_FAQ = "https://placehold.co/800x400/1a1a1a/ff8c00?text=FAQ"

# ===== БАЗА =====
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
    title TEXT,
    price TEXT,
    hold TEXT,
    instruction TEXT
)
""")
cur.execute("""
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    offer_id INTEGER,
    data TEXT,
    status TEXT DEFAULT 'new',
    created TEXT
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
conn.commit()

# демо-офферы
cur.execute("SELECT COUNT(*) FROM offers")
if cur.fetchone()[0] == 0:
    demo = [
        ("Альфа-Банк · 60$", "60$", "3–4 ч", "Пришлите номер +7 и фото"),
        ("Газпромбанк · 40$", "40$", "2–3 ч", "Пришлите номер +7 и фото"),
        ("ВТБ · 45$", "45$", "2–3 ч", "Пришлите номер +7 и фото"),
    ]
    cur.executemany(
        "INSERT INTO offers (title, price, hold, instruction) VALUES (?,?,?,?)",
        demo
    )
    conn.commit()


# ===== УТИЛИТЫ =====
def now():
    return datetime.now().strftime("%d.%m.%Y %H:%M")


def get_user(uid, username="", full_name=""):
    cur.execute("SELECT user_id FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    if not row:
        cur.execute(
            "INSERT INTO users (user_id, username, full_name) VALUES (?,?,?)",
            (uid, username, full_name)
        )
        conn.commit()


# ===== КЛАВИАТУРЫ =====
def main_kb():
    k = types.InlineKeyboardMarkup()
    k.add(
        types.InlineKeyboardButton("📲 Подключить", callback_data="offers"),
        types.InlineKeyboardButton("📋 Заявки", callback_data="apps"),
    )
    k.add(types.InlineKeyboardButton("👤 Профиль", callback_data="profile"))
    return k


def offers_kb():
    cur.execute("SELECT id, title FROM offers")
    rows = cur.fetchall()
    k = types.InlineKeyboardMarkup()
    for oid, title in rows:
        k.add(types.InlineKeyboardButton(title, callback_data=f"offer:{oid}"))
    k.add(types.InlineKeyboardButton("🏠 Главная", callback_data="home"))
    return k


def offer_kb(oid):
    k = types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton("📲 Подключить", callback_data=f"connect:{oid}"))
    k.add(
        types.InlineKeyboardButton("⬅️ Назад", callback_data="offers"),
        types.InlineKeyboardButton("🏠 Главная", callback_data="home"),
    )
    return k


def profile_kb(uid):
    cur.execute("SELECT hidden FROM users WHERE user_id=?", (uid,))
    hidden = cur.fetchone()[0] if cur.fetchone else 0
    k = types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton("↗️ Вывести · TRC20", callback_data="withdraw"))
    k.add(
        types.InlineKeyboardButton("📜 История", callback_data="history"),
        types.InlineKeyboardButton("🔔 Уведомления", callback_data="notify"),
    )
    k.add(
        types.InlineKeyboardButton(
            "👁 Показать сумму" if hidden else "👁 Скрыть сумму",
            callback_data="toggle_hide"
        ),
        types.InlineKeyboardButton("💬 Вопросы", callback_data="faq"),
    )
    k.add(types.InlineKeyboardButton("🏠 Главная", callback_data="home"))
    return k


# ===== ХЭНДЛЕРЫ =====
@dp.message_handler(commands=["start"])
async def start(m: types.Message):
    get_user(m.from_user.id, m.from_user.username or "", m.from_user.full_name)
    await m.answer_photo(
        IMG_HOME,
        caption="🏠 <b>Главная</b>\n\nДобро пожаловать! Выберите действие ниже 👇",
        reply_markup=main_kb()
    )


@dp.callback_query_handler(lambda c: c.data == "home")
async def cb_home(cb: types.CallbackQuery):
    try:
        await cb.message.edit_caption(
            caption="🏠 <b>Главная</b>\n\nВыберите действие ниже 👇",
            reply_markup=main_kb()
        )
    except Exception:
        await cb.message.answer_photo(
            IMG_HOME,
            caption="🏠 <b>Главная</b>\n\nВыберите действие ниже 👇",
            reply_markup=main_kb()
        )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "offers")
async def cb_offers(cb: types.CallbackQuery):
    await cb.message.answer_photo(
        IMG_OFFERS,
        caption="Zaym\n<b>Предложения</b>\n\nВыберите оффер:",
        reply_markup=offers_kb()
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data.startswith("offer:"))
async def cb_offer(cb: types.CallbackQuery):
    oid = int(cb.data.split(":")[1])
    cur.execute("SELECT title, price, hold, instruction FROM offers WHERE id=?", (oid,))
    row = cur.fetchone()
    if not row:
        await cb.answer("Оффер не найден", show_alert=True)
        return
    title, price, hold, instr = row
    await cb.message.answer_photo(
        IMG_OFFERS,
        caption=(
            f"<b>{title}</b>\n"
            f"💰 {price}\n"
            f"⏱ Холд · {hold}\n"
            f"{instr}"
        ),
        reply_markup=offer_kb(oid)
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data.startswith("connect:"))
async def cb_connect(cb: types.CallbackQuery):
    oid = int(cb.data.split(":")[1])
    await cb.message.answer("📝 Отправьте данные заявки одним сообщением (например, номер +7 и фото).")
    await cb.answer()
    dp.data = {"offer_id": oid}  # простая передача через атрибут


@dp.message_handler()
async def save_app(m: types.Message):
    if m.text.startswith("/"):
        return
    uid = m.from_user.id
    oid = getattr(dp, "data", {}).get("offer_id", None)
    cur.execute(
        "INSERT INTO applications (user_id, offer_id, data, created) VALUES (?,?,?,?)",
        (uid, oid, m.text, now())
    )
    app_id = cur.lastrowid
    conn.commit()
    await m.answer(
        f"✅ <b>Заявка #{app_id} принята!</b>\nОжидайте ответа администратора."
    )
    try:
        await bot.send_message(
            ADMIN_ID,
            f"🔔 Новая заявка #{app_id}\n"
            f"👤 {m.from_user.full_name} (ID: {uid})\n"
            f"📝 {m.text}"
        )
    except Exception as e:
        print("Админ не уведомлён:", e)


@dp.callback_query_handler(lambda c: c.data == "apps")
async def cb_apps(cb: types.CallbackQuery):
    uid = cb.from_user.id
    cur.execute(
        "SELECT id, status, data FROM applications WHERE user_id=? ORDER BY id DESC",
        (uid,)
    )
    rows = cur.fetchall()
    if not rows:
        text = "📋 <b>Мои заявки</b>\n\nЗаявок ещё нет."
    else:
        text = "📋 <b>Мои заявки</b>\n\n"
        for aid, status, data in rows[:10]:
            text += f"#{aid} — <i>{status}</i>\n{data[:40]}\n\n"
    k = types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton("📲 Новая заявка", callback_data="offers"))
    k.add(types.InlineKeyboardButton("🏠 Главная", callback_data="home"))
    await cb.message.answer_photo(IMG_APPS, caption=text, reply_markup=k)
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "profile")
async def cb_profile(cb: types.CallbackQuery):
    uid = cb.from_user.id
    cur.execute("SELECT balance, hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    bal = row[0] if row else 0
    hidden = row[1] if row else 0
    shown = "***" if hidden else f"{bal}$"
    await cb.message.answer_photo(
        IMG_PROFILE,
        caption=(
            "👤 <b>Профиль</b>\n\n"
            f"Доступно <b>{shown}</b>\n"
            "Здесь появятся начисления"
        ),
        reply_markup=profile_kb(uid)
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "toggle_hide")
async def cb_hide(cb: types.CallbackQuery):
    uid = cb.from_user.id
    cur.execute("SELECT hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    hidden = row[0] if row else 0
    cur.execute("UPDATE users SET hidden=? WHERE user_id=?", (0 if hidden else 1, uid))
    conn.commit()
    await cb.answer("Готово 👁")
    await cb.message.delete()
    await cb_profile(cb)


@dp.callback_query_handler(lambda c: c.data == "withdraw")
async def cb_withdraw(cb: types.CallbackQuery):
    await cb.answer("Вывод пока недоступен (демо)", show_alert=True)


@dp.callback_query_handler(lambda c: c.data == "history")
async def cb_history(cb: types.CallbackQuery):
    cur.execute(
        "SELECT amount, comment, created FROM history WHERE user_id=? ORDER BY id DESC",
        (cb.from_user.id,)
    )
    rows = cur.fetchall()
    text = "📜 <b>История</b>\n\n"
    if not rows:
        text += "Пока пусто."
    else:
        for amount, comment, created in rows:
            text += f"{created} — {amount}$ — {comment}\n"
    await cb.message.answer(text)
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "notify")
async def cb_notify(cb: types.CallbackQuery):
    await cb.answer("Уведомления включены 🔔", show_alert=True)


@dp.callback_query_handler(lambda c: c.data == "faq")
async def cb_faq(cb: types.CallbackQuery):
    await cb.message.answer_photo(
        IMG_FAQ,
        caption=(
            "❓ <b>Частые вопросы</b>\n\n"
            "Это демо-сервис заявок.\n"
            "Все операции должны соответствовать законодательству."
        )
    )
    await cb.answer()


# ===== АДМИН =====
@dp.message_handler(commands=["orders"])
async def cmd_orders(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    cur.execute("""
        SELECT a.id, u.full_name, a.status, a.data, a.created
        FROM applications a JOIN users u ON u.user_id = a.user_id
        ORDER BY a.id DESC LIMIT 15
    """)
    rows = cur.fetchall()
    if not rows:
        await m.answer("Заявок нет.")
        return
    text = "📦 <b>Последние заявки</b>\n\n"
    for aid, name, status, data, created in rows:
        text += f"#{aid} — {name} — <i>{status}</i>\n{created}\n{data[:50]}\n\n"
    await m.answer(text)


@dp.message_handler(commands=["add_offer"])
async def cmd_add_offer(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2 or "|" not in parts[1]:
        await m.answer("Формат: <code>/add_offer Название | Цена | Холд | Инструкция</code>")
        return
    f = [x.strip() for x in parts[1].split("|")]
    title = f[0]
    price = f[1] if len(f) > 1 else "0$"
    hold = f[2] if len(f) > 2 else "—"
    instr = f[3] if len(f) > 3 else ""
    cur.execute(
        "INSERT INTO offers (title, price, hold, instruction) VALUES (?,?,?,?)",
        (title, price, hold, instr)
    )
    conn.commit()
    await m.answer(f"✅ Оффер «{title}» добавлен.")


@dp.message_handler(commands=["add_balance"])
async def cmd_add_balance(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    # /add_balance user_id сумма комментарий
    parts = m.text.split(maxsplit=3)
    if len(parts) < 3:
        await m.answer("Формат: <code>/add_balance user_id сумма комментарий</code>")
        return
    try:
        uid = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        await m.answer("user_id и сумма должны быть числами.")
        return
    comment = parts[3] if len(parts) > 3 else "Начисление"
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, uid))
    cur.execute(
        "INSERT INTO history (user_id, amount, comment, created) VALUES (?,?,?,?)",
        (uid, amount, comment, now())
    )
    conn.commit()
    await m.answer(f"✅ Начислено {amount}$ пользователю {uid}")
    try:
        await bot.send_message(uid, f"💰 Вам начислено {amount}$\n{comment}")
    except Exception:
        pass


# ===== ВЕБ-ЗАГЛУШКА ДЛЯ RENDER =====
app = Flask(__name__)


@app.route("/")
def health():
    return "Bot is running"


import asyncio

def run_bot():
    print("Бот запущен...")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    executor.start_polling(dp, skip_updates=True, loop=loop)


if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
