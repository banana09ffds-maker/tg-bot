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

# ===== ТЕМАТИЧЕСКИЕ КАРТИНКИ =====
CATEGORY_IMAGES = {
    "Основное": "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",
    "Премиум":  "https://images.unsplash.com/photo-1610375461246-83df859d849d?w=800&q=80",
}
DEFAULT_IMG = "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80"

IMG = {
    "home":    "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",
    "cats":    "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80",
    "offers":  "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=800&q=80",
    "apps":    "https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80",
    "profile": "https://images.unsplash.com/photo-1535713875002-d1d0cf377fde?w=800&q=80",
    "history": "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80",
    "faq":     "https://images.unsplash.com/photo-1516321318423-f06f85e504b3?w=800&q=80",
    "support": "https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80",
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


# ===== ОДОБРЕНИЕ / ОТКЛОНЕНИЕ =====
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


# ===== ОБЩИЙ ХЭНДЛЕР (ПОСЛЕДНИМ) =====
@dp.message_handler(
    lambda m: not (m.text or "").startswith("/")
    and (m.text or "") not in [
        "📲 Подключить", "📋 Заявки", "👤 Профиль",
        "💬 Поддержка", "🏠 Главная"
    ]
)
async def save_app(m: types.Message):
    uid = m.from_user.id
    text = m.text or m.caption or ""

    # ответ админа на поддержку
    admin_reply_to = getattr(dp, "admin_reply_to", {})
    if uid == ADMIN_ID and uid in admin_reply_to:
        target = admin_reply_to.pop(uid)
        try:
            await bot.send_message(target, f"💬 <b>Ответ поддержки:</b>\n{text}")
            await m.answer("✅ Ответ отправлен.")
        except Exception as e:
            await m.answer(f"❌ Не удалось отправить: {e}")
        return

    # пользователь в режиме поддержки
    support_mode = getattr(dp, "support_mode", {})
    if uid not in (ADMIN_ID,) and support_mode.get(uid):
        support_mode.pop(uid, None)
        await m.answer("✅ Сообщение отправлено в поддержку.")
        try:
            await bot.send_message(
                ADMIN_ID,
                f"💬 <b>Поддержка</b>\n"
                f"👤 {m.from_user.full_name} (ID: {uid})\n"
                f"📝 {text}",
                reply_markup=admin_support_kb(uid)
            )
        except Exception as e:
            print("support send error:", e)
        return

    # обычная заявка
    pending = getattr(dp, "pending", {})
    oid = pending.get(uid)
    photo_id = ""
    if m.photo:
        photo_id = m.photo[-1].file_id

    cur.execute(
        "INSERT INTO applications (user_id, offer_id, data, created, photo_id) VALUES (?,?,?,?,?)",
        (uid, oid, text, now(), photo_id)
    )
    app_id = cur.lastrowid
    conn.commit()

    await m.answer(f"✅ <b>Заявка #{app_id} принята!</b>\nОжидайте ответа администратора.")

    try:
        if photo_id:
            await bot.send_photo(
                ADMIN_ID,
                photo_id,
                caption=(
                    f"🔔 Новая заявка #{app_id}\n"
                    f"👤 {m.from_user.full_name} (ID: {uid})\n"
                    f"📝 {text}"
                ),
                reply_markup=admin_app_kb(app_id)
            )
        else:
            await bot.send_message(
                ADMIN_ID,
                f"🔔 Новая заявка #{app_id}\n"
                f"👤 {m.from_user.full_name} (ID: {uid})\n"
                f"📝 {text}",
                reply_markup=admin_app_kb(app_id)
            )
    except Exception as e:
        print("Админ не уведомлён:", e)


# ===== ВЕБ-ЗАГЛУШКА + АВТОПИНГ =====
app = Flask(__name__)


@app.route("/")
def health():
    return "Bot is running"


def self_ping():
    url = os.environ.get("SELF_URL", "https://tg-bot-govu.onrender.com")
    while True:
        try:
            requests.get(url, timeout=10)
            print("Ping ok")
        except Exception as e:
            print("Ping error:", e)
        time.sleep(300)


def run_bot():
    print("Бот запущен...")
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    executor.start_polling(dp, skip_updates=True, loop=loop)


if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    threading.Thread(target=self_ping, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
