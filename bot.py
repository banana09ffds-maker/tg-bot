import os
import sqlite3
import threading
import asyncio
import time
import requests
from datetime import datetime, timedelta
from flask import Flask
from aiogram import Bot, Dispatcher, executor, types

BOT_TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN_ID = 1103932791

bot = Bot(token=BOT_TOKEN, parse_mode=types.ParseMode.HTML)
dp = Dispatcher(bot)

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

for alter in [
    "ALTER TABLE offers ADD COLUMN image_url TEXT DEFAULT ''",
    "ALTER TABLE offers ADD COLUMN category TEXT DEFAULT 'Основное'",
    "ALTER TABLE applications ADD COLUMN photo_id TEXT DEFAULT ''",
]:
    try:
        cur.execute(alter)
        conn.commit()
    except Exception:
        pass

# ===== КАРТИНКИ (ТЕМАТИКА: ЗАРАБОТОК, КРИПТА, ДЕНЬГИ) =====
CATEGORY_IMAGES = {
    "Основное": "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "Премиум":  "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "Крипта":   "https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80",
}
DEFAULT_IMG = "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80"

IMG = {
    "home":    "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",  # финансы/заработок
    "cats":    "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",  # крипта/кошелёк
    "offers":  "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=800&q=80",  # связь/номер
    "apps":    "https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80",  # документы/заявки
    "profile": "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",  # крипта/профиль
    "history": "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80",  # деньги/история
    "faq":     "https://images.unsplash.com/photo-1516321318423-f06f85e504b3?w=800&q=80",  # вопросы
    "support": "https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80",  # поддержка
    "wallet":  "https://images.unsplash.com/photo-1621416894569-0f39ed31d247?w=800&q=80",  # кошелёк
    "withdraw":"https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80",  # вывод/крипта
}

cur.execute("SELECT COUNT(*) FROM offers")
if cur.fetchone()[0] == 0:
    demo = [
        ("Основное", "Альфа-Банк · 60$", "60$", "3–4 ч",
         "Пришлите номер +7 и фото", CATEGORY_IMAGES["Основное"]),
        ("Основное", "Газпромбанк · 40$", "40$", "2–3 ч",
         "Пришлите номер +7 и фото", CATEGORY_IMAGES["Основное"]),
        ("Основное", "ВТБ · 45$", "45$", "2–3 ч",
         "Пришлите номер +7 и фото", CATEGORY_IMAGES["Основное"]),
        ("Премиум", "Т-Банк · 80$", "80$", "4–5 ч",
         "Пришлите номер +7 и селфи", CATEGORY_IMAGES["Премиум"]),
        ("Крипта", "P2P Обмен · 100$", "100$", "1–2 ч",
         "Пришлите кошелёк и скрин", CATEGORY_IMAGES["Крипта"]),
    ]
    cur.executemany(
        "INSERT INTO offers (category, title, price, hold, instruction, image_url) VALUES (?,?,?,?,?,?)",
        demo
    )
    conn.commit()


# ===== УТИЛИТЫ =====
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


async def send_photo_safe(message: types.Message, url: str, caption: str, reply_markup=None):
    if url:
        try:
            await message.answer_photo(url, caption=caption, reply_markup=reply_markup)
            return
        except Exception as e:
            print("photo error:", e)
    await message.answer(caption, reply_markup=reply_markup)


# ===== НИЖНЕЕ МЕНЮ =====
def bottom_menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    kb.row(
        types.KeyboardButton("📲 Подключить"),
        types.KeyboardButton("📋 Заявки"),
        types.KeyboardButton("👤 Профиль"),
    )
    kb.row(
        types.KeyboardButton("💬 Поддержка"),
        types.KeyboardButton("🏠 Главная"),
    )
    return kb


# ===== INLINE-КЛАВИАТУРЫ =====
def main_kb():
    k = types.InlineKeyboardMarkup()
    k.add(
        types.InlineKeyboardButton("📲 Подключить", callback_data="offers"),
        types.InlineKeyboardButton("📋 Заявки", callback_data="apps"),
    )
    k.add(types.InlineKeyboardButton("👤 Профиль", callback_data="profile"))
    k.add(types.InlineKeyboardButton("💬 Поддержка", callback_data="support"))
    return k


def categories_kb():
    cur.execute("SELECT DISTINCT category FROM offers")
    cats = [r[0] for r in cur.fetchall()]
    k = types.InlineKeyboardMarkup()
    for cat in cats:
        k.add(types.InlineKeyboardButton(f"📂 {cat}", callback_data=f"cat:{cat}"))
    k.add(types.InlineKeyboardButton("🏠 Главная", callback_data="home"))
    return k


def offers_by_cat_kb(cat):
    cur.execute("SELECT id, title FROM offers WHERE category=?", (cat,))
    rows = cur.fetchall()
    k = types.InlineKeyboardMarkup()
    for oid, title in rows:
        k.add(types.InlineKeyboardButton(title, callback_data=f"offer:{oid}"))
    k.add(
        types.InlineKeyboardButton("⬅️ Категории", callback_data="offers"),
        types.InlineKeyboardButton("🏠 Главная", callback_data="home"),
    )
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
    row = cur.fetchone()
    hidden = row[0] if row else 0
    wallet = get_wallet(uid)
    wallet_btn = (
        f"💳 {wallet[:6]}...{wallet[-4:]}" if wallet else "💳 Привязать кошелёк"
    )
    k = types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton(wallet_btn, callback_data="bind_wallet"))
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


def admin_app_kb(app_id):
    k = types.InlineKeyboardMarkup()
    k.add(
        types.InlineKeyboardButton("✅ Одобрить", callback_data=f"approve:{app_id}"),
        types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject:{app_id}"),
    )
    return k


def admin_support_kb(user_id):
    k = types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton("↩️ Ответить", callback_data=f"reply:{user_id}"))
    return k


def admin_withdraw_kb(wid):
    k = types.InlineKeyboardMarkup()
    k.add(
        types.InlineKeyboardButton("✅ Выплачено", callback_data=f"w_approve:{wid}"),
        types.InlineKeyboardButton("❌ Отклонить", callback_data=f"w_reject:{wid}"),
    )
    return k


# ===== /start =====
@dp.message_handler(commands=["start"])
async def start(m: types.Message):
    get_user(m.from_user.id, m.from_user.username or "", m.from_user.full_name)
    await m.answer(
        "🏠 <b>Главная</b>\n\nДобро пожаловать! Меню снизу 👇",
        reply_markup=bottom_menu()
    )
    await send_photo_safe(
        m, IMG["home"],
        "Выберите действие ниже 👇",
        main_kb()
    )


# ===== НИЖНИЕ КНОПКИ =====
@dp.message_handler(lambda m: m.text == "🏠 Главная")
async def btn_home(m: types.Message):
    await m.answer(
        "🏠 <b>Главная</b>\n\nВыберите действие ниже 👇",
        reply_markup=main_kb()
    )


@dp.message_handler(lambda m: m.text == "📲 Подключить")
async def btn_offers(m: types.Message):
    await send_photo_safe(
        m, IMG["cats"],
        "📂 <b>Категории</b>\n\nВыберите категорию:",
        categories_kb()
    )


@dp.message_handler(lambda m: m.text == "📋 Заявки")
async def btn_apps(m: types.Message):
    uid = m.from_user.id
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
            emoji = {"new": "🕓", "approved": "✅", "rejected": "❌"}.get(status, "🕓")
            text += f"#{aid} {emoji} <i>{status}</i>\n{data[:40]}\n\n"
    k = types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton("🏠 Главная", callback_data="home"))
    await send_photo_safe(m, IMG["apps"], text, k)


@dp.message_handler(lambda m: m.text == "👤 Профиль")
async def btn_profile(m: types.Message):
    uid = m.from_user.id
    cur.execute("SELECT balance, hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    bal = row[0] if row else 0
    hidden = row[1] if row else 0
    shown = "***" if hidden else f"{bal}$"
    await send_photo_safe(
        m, IMG["profile"],
        f"👤 <b>Профиль</b>\n\nДоступно <b>{shown}</b>\nЗдесь появятся начисления",
        profile_kb(uid)
    )


@dp.message_handler(lambda m: m.text == "💬 Поддержка")
async def btn_support(m: types.Message):
    if not hasattr(dp, "support_mode"):
        dp.support_mode = {}
    dp.support_mode[m.from_user.id] = True
    await send_photo_safe(
        m, IMG["support"],
        "💬 <b>Поддержка</b>\n\nНапишите ваш вопрос одним сообщением — админ ответит."
    )


# ===== INLINE-ХЭНДЛЕРЫ =====
@dp.callback_query_handler(lambda c: c.data == "home")
async def cb_home(cb: types.CallbackQuery):
    await cb.message.answer(
        "🏠 <b>Главная</b>\n\nВыберите действие ниже 👇",
        reply_markup=main_kb()
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "offers")
async def cb_offers(cb: types.CallbackQuery):
    await send_photo_safe(
        cb.message, IMG["cats"],
        "📂 <b>Категории</b>\n\nВыберите категорию:",
        categories_kb()
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data.startswith("cat:"))
async def cb_cat(cb: types.CallbackQuery):
    cat = cb.data.split(":", 1)[1]
    img = CATEGORY_IMAGES.get(cat, DEFAULT_IMG)
    await send_photo_safe(
        cb.message, img,
        f"📂 <b>{cat}</b>\n\nВыберите оффер:",
        offers_by_cat_kb(cat)
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data.startswith("offer:"))
async def cb_offer(cb: types.CallbackQuery):
    oid = int(cb.data.split(":")[1])
    cur.execute("SELECT title, price, hold, instruction, image_url FROM offers WHERE id=?", (oid,))
    row = cur.fetchone()
    if not row:
        await cb.answer("Оффер не найден", show_alert=True)
        return
    title, price, hold, instr, image_url = row
    await send_photo_safe(
        cb.message, image_url or IMG["offers"],
        f"<b>{title}</b>\n💰 {price}\n⏱ Холд · {hold}\n{instr}",
        offer_kb(oid)
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data.startswith("connect:"))
async def cb_connect(cb: types.CallbackQuery):
    oid = int(cb.data.split(":")[1])
    if not hasattr(dp, "pending"):
        dp.pending = {}
    dp.pending[cb.from_user.id] = oid
    await cb.message.answer(
        "📝 Отправьте данные заявки одним сообщением (текст или фото с подписью)."
    )
    await cb.answer()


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
            emoji = {"new": "🕓", "approved": "✅", "rejected": "❌"}.get(status, "🕓")
            text += f"#{aid} {emoji} <i>{status}</i>\n{data[:40]}\n\n"
    k = types.InlineKeyboardMarkup()
    k.add(types.InlineKeyboardButton("📲 Новая заявка", callback_data="offers"))
    k.add(types.InlineKeyboardButton("🏠 Главная", callback_data="home"))
    await send_photo_safe(cb.message, IMG["apps"], text, k)
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "profile")
async def cb_profile(cb: types.CallbackQuery):
    uid = cb.from_user.id
    cur.execute("SELECT balance, hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    bal = row[0] if row else 0
    hidden = row[1] if row else 0
    shown = "***" if hidden else f"{bal}$"
    await send_photo_safe(
        cb.message, IMG["profile"],
        f"👤 <b>Профиль</b>\n\nДоступно <b>{shown}</b>\nЗдесь появятся начисления",
        profile_kb(uid)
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
    await cb_profile(cb)


# ===== ПРИВЯЗКА КОШЕЛЬКА =====
@dp.callback_query_handler(lambda c: c.data == "bind_wallet")
async def cb_bind_wallet(cb: types.CallbackQuery):
    wallet = get_wallet(cb.from_user.id)
    if wallet:
        await cb.answer(f"Кошелёк уже привязан: {wallet[:8]}...{wallet[-6:]}", show_alert=True)
        return
    if not hasattr(dp, "wallet_mode"):
        dp.wallet_mode = {}
    dp.wallet_mode[cb.from_user.id] = True
    await send_photo_safe(
        cb.message, IMG["wallet"],
        "💳 <b>Привязка кошелька</b>\n\n"
        "Отправьте ваш <b>TRC20</b> адрес USDT (начинается на <code>T</code>, 34 символа)."
    )
    await cb.answer()


# ===== ВЫВОД =====
@dp.callback_query_handler(lambda c: c.data == "withdraw")
async def cb_withdraw(cb: types.CallbackQuery):
    uid = cb.from_user.id
    wallet = get_wallet(uid)
    if not wallet:
        await cb.answer("Сначала привяжите кошелёк!", show_alert=True)
        return
    cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    bal = row[0] if row else 0
    if bal <= 0:
        await cb.answer("Недостаточно средств для вывода", show_alert=True)
        return
    if not hasattr(dp, "withdraw_mode"):
        dp.withdraw_mode = {}
    dp.withdraw_mode[uid] = True
    await send_photo_safe(
        cb.message, IMG["withdraw"],
        f"↗️ <b>Вывод на TRC20</b>\n\n"
        f"Доступно: <b>{bal}$</b>\n"
        f"Кошелёк: <code>{wallet}</code>\n\n"
        f"Отправьте сумму для вывода (число):"
    )
    await cb.answer()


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
    await send_photo_safe(cb.message, IMG["history"], text)
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "notify")
async def cb_notify(cb: types.CallbackQuery):
    await cb.answer("Уведомления включены 🔔", show_alert=True)


@dp.callback_query_handler(lambda c: c.data == "faq")
async def cb_faq(cb: types.CallbackQuery):
    await send_photo_safe(
        cb.message, IMG["faq"],
        "❓ <b>Частые вопросы</b>\n\nЭто демо-сервис заявок.\n"
        "Все операции должны соответствовать законодательству."
    )
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "support")
async def cb_support(cb: types.CallbackQuery):
    if not hasattr(dp, "support_mode"):
        dp.support_mode = {}
    dp.support_mode[cb.from_user.id] = True
    await send_photo_safe(
        cb.message, IMG["support"],
        "💬 <b>Поддержка</b>\n\nНапишите ваш вопрос одним сообщением — админ ответит."
    )
    await cb.answer()


# ===== ОТВЕТ АДМИНА НА ПОДДЕРЖКУ =====
@dp.callback_query_handler(lambda c: c.data.startswith("reply:"))
async def cb_reply(cb: types.CallbackQuery):
    if cb.from_user.id != ADMIN_ID:
        await cb.answer("Нет доступа", show_alert=True)
        return
    user_id = int(cb.data.split(":")[1])
    if not hasattr(dp, "admin_reply_to"):
        dp.admin_reply_to = {}
    dp.admin_reply_to[ADMIN_ID] = user_id
    await cb.message.answer(f"✏️ Напишите ответ для пользователя {user_id}:")
    await cb.answer()


# ===== ОДОБРЕНИЕ / ОТКЛОНЕНИЕ ЗАЯВОК =====
@dp.callback_query_handler(lambda c: c.data.startswith("approve:"))
async def cb_approve(cb: types.CallbackQuery):
    if cb.from_user.id != ADMIN_ID:
        await cb.answer("Нет доступа", show_alert=True)
        return
    app_id = int(cb.data.split(":")[1])
    cur.execute("UPDATE applications SET status='approved' WHERE id=?", (app_id,))
    cur.execute("SELECT user_id FROM applications WHERE id=?", (app_id,))
    row = cur.fetchone()
    conn.commit()
    if row:
        try:
            await bot.send_message(row[0], f"✅ Ваша заявка #{app_id} одобрена!")
        except Exception:
            pass
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("Одобрено ✅")


@dp.callback_query_handler(lambda c: c.data.startswith("reject:"))
async def cb_reject(cb: types.CallbackQuery):
    if cb.from_user.id != ADMIN_ID:
        await cb.answer("Нет доступа", show_alert=True)
        return
    app_id = int(cb.data.split(":")[1])
    cur.execute("UPDATE applications SET status='rejected' WHERE id=?", (app_id,))
    cur.execute("SELECT user_id FROM applications WHERE id=?", (app_id,))
    row = cur.fetchone()
    conn.commit()
    if row:
        try:
            await bot.send_message(row[0], f"❌ Ваша заявка #{app_id} отклонена.")
        except Exception:
            pass
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("Отклонено ❌")


# ===== ОДОБРЕНИЕ / ОТКЛОНЕНИЕ ВЫВОДА =====
@dp.callback_query_handler(lambda c: c.data.startswith("w_approve:"))
async def cb_w_approve(cb: types.CallbackQuery):
    if cb.from_user.id != ADMIN_ID:
        await cb.answer("Нет доступа", show_alert=True)
        return
    wid = int(cb.data.split(":")[1])
    cur.execute("SELECT user_id, amount, address, status FROM withdrawals WHERE id=?", (wid,))
    row = cur.fetchone()
    if not row or row[3] != "new":
        await cb.answer("Заявка уже обработана", show_alert=True)
        return
    user_id, amount, address, _ = row
    cur.execute("UPDATE withdrawals SET status='paid' WHERE id=?", (wid,))
    cur.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (amount, user_id))
    cur.execute(
        "INSERT INTO history (user_id, amount, comment, created) VALUES (?,?,?,?)",
        (user_id, -amount, f"Вывод на TRC20 {address[:8]}...", now())
    )
    conn.commit()
    try:
        await bot.send_message(
            user_id,
            f"✅ <b>Вывод #{wid} одобрен!</b>\n\n"
            f"💸 Сумма: {amount}$\n"
            f"💳 Кошелёк: <code>{address}</code>"
        )
    except Exception:
        pass
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("Выплачено ✅")


@dp.callback_query_handler(lambda c: c.data.startswith("w_reject:"))
async def cb_w_reject(cb: types.CallbackQuery):
    if cb.from_user.id != ADMIN_ID:
        await cb.answer("Нет доступа", show_alert=True)
        return
    wid = int(cb.data.split(":")[1])
    cur.execute("SELECT user_id, amount, status FROM withdrawals WHERE id=?", (wid,))
    row = cur.fetchone()
    if not row or row[2] != "new":
        await cb.answer("Заявка уже обработана", show_alert=True)
        return
    user_id, amount, _ = row
    cur.execute("UPDATE withdrawals SET status='rejected' WHERE id=?", (wid,))
    conn.commit()
    try:
        await bot.send_message(
            user_id,
            f"❌ <b>Вывод #{wid} отклонён.</b>\n\n"
            f"Сумма {amount}$ возвращена на баланс."
        )
    except Exception:
        pass
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("Отклонено ❌")


# ===== АДМИН-КОМАНДЫ =====
@dp.message_handler(commands=["orders"])
async def cmd_orders(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    cur.execute("""
        SELECT a.id, u.full_name, a.status, a.data, a.created
        FROM applications a LEFT JOIN users u ON u.user_id = a.user_id
        ORDER BY a.id DESC LIMIT 15
    """)
    rows = cur.fetchall()
    if not rows:
        await m.answer("Заявок нет.")
        return
    text = "📦 <b>Последние заявки</b>\n\n"
    for aid, name, status, data, created in rows:
        text += f"#{aid} — {name or '—'} — <i>{status}</i>\n{created}\n{data[:50]}\n\n"
    await m.answer(text)


@dp.message_handler(commands=["withdrawals"])
async def cmd_withdrawals(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    cur.execute("""
        SELECT w.id, u.full_name, w.amount, w.address, w.status, w.created
        FROM withdrawals w LEFT JOIN users u ON u.user_id = w.user_id
        ORDER BY w.id DESC LIMIT 15
    """)
    rows = cur.fetchall()
    if not rows:
        await m.answer("Заявок на вывод нет.")
        return
    text = "💸 <b>Заявки на вывод</b>\n\n"
    for wid, name, amount, address, status, created in rows:
        text += (
            f"#{wid} — {name or '—'} — {amount}$ — <i>{status}</i>\n"
            f"{created}\n<code>{address}</code>\n\n"
        )
    await m.answer(text)


@dp.message_handler(commands=["add_offer"])
async def cmd_add_offer(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2 or "|" not in parts[1]:
        await m.answer(
            "Формат: <code>/add_offer Категория | Название | Цена | Холд | Инструкция | Картинка(URL)</code>"
        )
        return
    f = [x.strip() for x in parts[1].split("|")]
    if len(f) < 2:
        await m.answer("Мало аргументов.")
        return
    category = f[0]
    title = f[1]
    price = f[2] if len(f) > 2 else "0$"
    hold = f[3] if len(f) > 3 else "—"
    instr = f[4] if len(f) > 4 else ""
    img = f[5] if len(f) > 5 else ""
    cur.execute(
        "INSERT INTO offers (category, title, price, hold, instruction, image_url) VALUES (?,?,?,?,?,?)",
        (category, title, price, hold, instr, img)
    )
    conn.commit()
    await m.answer(f"✅ Оффер «{title}» добавлен в категорию «{category}».")


@dp.message_handler(commands=["add_balance"])
async def cmd_add_balance(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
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
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (uid,))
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


@dp.message_handler(commands=["ping"])
async def cmd_ping(m: types.Message):
    if m.from_user.id != ADMIN_ID:
        return
    await m.answer("🏓 Понг! Бот работает.")


# ===== ОБЩИЙ ХЭНДЛЕР =====
@dp.message_handler(
    lambda m: not (m.text or "").startswith("/")
    and (m.text or "") not in [
        "📲 Подключить", "📋 Заявки", "👤 Профиль",
        "💬 Поддержка", "🏠 Главная"
    ]
)
async def save_app(m: types.Message):
    uid = m.from_user.id
    text = (m.text or m.caption or "").
