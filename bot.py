import os
import sqlite3
import asyncio
import time
import csv
import io
import threading
import requests
from datetime import datetime, timedelta
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton,
    BufferedInputFile,
)

BOT_TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN_ID = 1103932791

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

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

CATEGORY_IMAGES = {
    "Основное": "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "Премиум":  "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "Крипта":   "https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80",
}

DEFAULT_IMG = "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80"

IMG = {
    "home":     "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",
    "cats":     "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "offers":   "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=800&q=80",
    "apps":     "https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80",
    "profile":  "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "history":  "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80",
    "faq":      "https://images.unsplash.com/photo-1516321318423-f06f85e504b3?w=800&q=80",
    "support":  "https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80",
    "wallet":   "https://images.unsplash.com/photo-1621416894569-0f39ed31d247?w=800&q=80",
    "withdraw": "https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80",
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


async def send_photo_safe(message, url, caption, reply_markup=None):
    if url:
        try:
            await message.answer_photo(
                url, caption=caption,
                reply_markup=reply_markup,
                parse_mode="HTML"
            )
            return
        except Exception as e:
            print("photo error:", e)
    await message.answer(caption, reply_markup=reply_markup, parse_mode="HTML")
 def bottom_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📲 Подключить"), KeyboardButton(text="📋 Заявки"), KeyboardButton(text="👤 Профиль")],
            [KeyboardButton(text="💬 Поддержка"), KeyboardButton(text="🏠 Главная")],
        ],
        resize_keyboard=True,
    )


def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📲 Подключить", callback_data="offers"),
         InlineKeyboardButton(text="📋 Заявки", callback_data="apps")],
        [InlineKeyboardButton(text="👤 Профиль", callback_data="profile")],
        [InlineKeyboardButton(text="💬 Поддержка", callback_data="support")],
    ])


def categories_kb():
    cur.execute("SELECT DISTINCT category FROM offers")
    cats = [r[0] for r in cur.fetchall()]
    rows = [[InlineKeyboardButton(text=f"📂 {cat}", callback_data=f"cat:{cat}")] for cat in cats]
    rows.append([InlineKeyboardButton(text="🏠 Главная", callback_data="home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def offers_by_cat_kb(cat):
    cur.execute("SELECT id, title FROM offers WHERE category=?", (cat,))
    rows = cur.fetchall()
    kb = [[InlineKeyboardButton(text=title, callback_data=f"offer:{oid}")] for oid, title in rows]
    kb.append([
        InlineKeyboardButton(text="⬅️ Категории", callback_data="offers"),
        InlineKeyboardButton(text="🏠 Главная", callback_data="home"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def offer_kb(oid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📲 Подключить", callback_data=f"connect:{oid}")],
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="offers"),
         InlineKeyboardButton(text="🏠 Главная", callback_data="home")],
    ])


def profile_kb(uid):
    cur.execute("SELECT hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    hidden = row[0] if row else 0
    wallet = get_wallet(uid)
    wallet_btn = f"💳 {wallet[:6]}...{wallet[-4:]}" if wallet else "💳 Привязать кошелёк"
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=wallet_btn, callback_data="bind_wallet")],
        [InlineKeyboardButton(text="↗️ Вывести · TRC20", callback_data="withdraw")],
        [InlineKeyboardButton(text="📜 История", callback_data="history"),
         InlineKeyboardButton(text="🔔 Уведомления", callback_data="notify")],
        [InlineKeyboardButton(
            text="👁 Показать сумму" if hidden else "👁 Скрыть сумму",
            callback_data="toggle_hide"
        ),
         InlineKeyboardButton(text="💬 Вопросы", callback_data="faq")],
        [InlineKeyboardButton(text="🏠 Главная", callback_data="home")],
    ])


def admin_app_kb(app_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve:{app_id}"),
         InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject:{app_id}")],
    ])


def admin_support_kb(user_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="↩️ Ответить", callback_data=f"reply:{user_id}")],
    ])


def admin_withdraw_kb(wid):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Выплачено", callback_data=f"w_approve:{wid}"),
         InlineKeyboardButton(text="❌ Отклонить", callback_data=f"w_reject:{wid}")],
    ])


@dp.message(CommandStart())
async def start(m: Message):
    get_user(m.from_user.id, m.from_user.username or "", m.from_user.full_name)
    await send_photo_safe(
        m, IMG["home"],
        "🏠 <b>Главная</b>\n\nДобро пожаловать! Меню снизу 👇",
        bottom_menu()
    )


@dp.message(F.text == "🏠 Главная")
async def btn_home(m: Message):
    await send_photo_safe(m, IMG["home"], "🏠 <b>Главная</b>\n\nВыберите действие ниже 👇", main_kb())


@dp.message(F.text == "📲 Подключить")
async def btn_offers(m: Message):
    await send_photo_safe(m, IMG["cats"], "📂 <b>Категории</b>\n\nВыберите категорию:", categories_kb())


@dp.message(F.text == "📋 Заявки")
async def btn_apps(m: Message):
    uid = m.from_user.id
    cur.execute("SELECT id, status, data FROM applications WHERE user_id=? ORDER BY id DESC", (uid,))
    rows = cur.fetchall()
    if not rows:
        text = "📋 <b>Мои заявки</b>\n\nЗаявок ещё нет."
    else:
        text = "📋 <b>Мои заявки</b>\n\n"
        for aid, status, data in rows[:10]:
            emoji = {"new": "🕓", "approved": "✅", "rejected": "❌"}.get(status, "🕓")
            text += f"#{aid} {emoji} <i>{status}</i>\n{data[:40]}\n\n"
    k = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🏠 Главная", callback_data="home")]
    ])
    await send_photo_safe(m, IMG["apps"], text, k)


@dp.message(F.text == "👤 Профиль")
async def btn_profile(m: Message):
    uid = m.from_user.id
    cur.execute("SELECT balance, hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    bal = row[0] if row else 0
    hidden = row[1] if row else 0
    shown = "***" if hidden else str(bal) + "$"
    await send_photo_safe(
        m, IMG["profile"],
        f"👤 <b>Профиль</b>\n\nДоступно <b>{shown}</b>\nЗдесь появятся начисления",
        profile_kb(uid)
    )


@dp.message(F.text == "💬 Поддержка")
async def btn_support(m: Message):
    if not hasattr(dp, "support_mode"):
        dp.support_mode = {}
    dp.support_mode[m.from_user.id] = True
    await send_photo_safe(
        m, IMG["support"],
        "💬 <b>Поддержка</b>\n\nНапишите ваш вопрос одним сообщением — админ ответит."
    )
@dp.callback_query(F.data == "home")
async def cb_home(cb: CallbackQuery):
    await send_photo_safe(cb.message, IMG["home"], "🏠 <b>Главная</b>\n\nВыберите действие ниже 👇", main_kb())
    await cb.answer()


@dp.callback_query(F.data == "offers")
async def cb_offers(cb: CallbackQuery):
    await send_photo_safe(cb.message, IMG["cats"], "📂 <b>Категории</b>\n\nВыберите категорию:", categories_kb())
    await cb.answer()


@dp.callback_query(F.data.startswith("cat:"))
async def cb_cat(cb: CallbackQuery):
    cat = cb.data.split(":", 1)[1]
    await send_photo_safe(
        cb.message,
        CATEGORY_IMAGES.get(cat, DEFAULT_IMG),
        f"📂 <b>{cat}</b>\n\nВыберите оффер:",
        offers_by_cat_kb(cat)
    )
    await cb.answer()


@dp.callback_query(F.data.startswith("offer:"))
async def cb_offer(cb: CallbackQuery):
    oid = int(cb.data.split(":")[1])
    cur.execute("SELECT title, price, hold, instruction, image_url FROM offers WHERE id=?", (oid,))
    row = cur.fetchone()
    if not row:
        await cb.answer("Оффер не найден", show_alert=True)
        return
    title, price, hold, instr, image_url = row
    await send_photo_safe(
        cb.message,
        image_url or IMG["offers"],
        f"<b>{title}</b>\n💰 {price}\n⏱ Холд · {hold}\n{instr}",
        offer_kb(oid)
    )
    await cb.answer()


@dp.callback_query(F.data.startswith("connect:"))
async def cb_connect(cb: CallbackQuery):
    oid = int(cb.data.split(":")[1])
    if not hasattr(dp, "pending"):
        dp.pending = {}
    dp.pending[cb.from_user.id] = oid
    await cb.message.answer("📝 Отправьте данные заявки одним сообщением (текст или фото с подписью).")
    await cb.answer()


@dp.callback_query(F.data == "apps")
async def cb_apps(cb: CallbackQuery):
    uid = cb.from_user.id
    cur.execute("SELECT id, status, data FROM applications WHERE user_id=? ORDER BY id DESC", (uid,))
    rows = cur.fetchall()
    if not rows:
        text = "📋 <b>Мои заявки</b>\n\nЗаявок ещё нет."
    else:
        text = "📋 <b>Мои заявки</b>\n\n"
        for aid, status, data in rows[:10]:
            emoji = {"new": "🕓", "approved": "✅", "rejected": "❌"}.get(status, "🕓")
            text += f"#{aid} {emoji} <i>{status}</i>\n{data[:40]}\n\n"
    k = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📲 Новая заявка", callback_data="offers")],
        [InlineKeyboardButton(text="🏠 Главная", callback_data="home")],
    ])
    await send_photo_safe(cb.message, IMG["apps"], text, k)
    await cb.answer()


@dp.callback_query(F.data == "profile")
async def cb_profile(cb: CallbackQuery):
    uid = cb.from_user.id
    cur.execute("SELECT balance, hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    bal = row[0] if row else 0
    hidden = row[1] if row else 0
    shown = "***" if hidden else str(bal) + "$"
    await send_photo_safe(
        cb.message, IMG["profile"],
        f"👤 <b>Профиль</b>\n\nДоступно <b>{shown}</b>\nЗдесь появятся начисления",
        profile_kb(uid)
    )
    await cb.answer()


@dp.callback_query(F.data == "toggle_hide")
async def cb_hide(cb: CallbackQuery):
    uid = cb.from_user.id
    cur.execute("SELECT hidden FROM users WHERE user_id=?", (uid,))
    row = cur.fetchone()
    hidden = row[0] if row else 0
    cur.execute("UPDATE users SET hidden=? WHERE user_id=?", (0 if hidden else 1, uid))
    conn.commit()
    await cb.answer("Готово 👁")
    await cb_profile(cb)


@dp.callback_query(F.data == "bind_wallet")
async def cb_bind_wallet(cb: CallbackQuery):
    wallet = get_wallet(cb.from_user.id)
    if wallet:
        await cb.answer(f"Кошелёк уже привязан: {wallet[:8]}...{wallet[-6:]}", show_alert=True)
        return
    if not hasattr(dp, "wallet_mode"):
        dp.wallet_mode = {}
    dp.wallet_mode[cb.from_user.id] = True
    await send_photo_safe(
        cb.message, IMG["wallet"],
        "💳 <b>Привязка кошелька</b>\n\nОтправьте ваш <b>TRC20</b> адрес USDT (начинается на <code>T</code>, 34 символа)."
    )
    await cb.answer()


@dp.callback_query(F.data == "withdraw")
async def cb_withdraw(cb: CallbackQuery):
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
        f"↗️ <b>Вывод на TRC20</b>\n\nДоступно: <b>{bal}$</b>\nКошелёк: <code>{wallet}</code>\n\nОтправьте сумму для вывода (число):"
    )
    await cb.answer()
 @dp.callback_query(F.data == "history")
async def cb_history(cb: CallbackQuery):
    cur.execute("SELECT amount, comment, created FROM history WHERE user_id=? ORDER BY id DESC", (cb.from_user.id,))
    rows = cur.fetchall()
    text = "📜 <b>История</b>\n\n"
    if not rows:
        text += "Пока пусто."
    else:
        for amount, comment, created in rows:
            text += f"{created} — {amount}$ — {comment}\n"
    await send_photo_safe(cb.message, IMG["history"], text)
    await cb.answer()


@dp.callback_query(F.data == "notify")
async def cb_notify(cb: CallbackQuery):
    await cb.answer("Уведомления включены 🔔", show_alert=True)


@dp.callback_query(F.data == "faq")
async def cb_faq(cb: CallbackQuery):
    await send_photo_safe(
        cb.message, IMG["faq"],
        "❓ <b>Частые вопросы</b>\n\nЭто демо-сервис заявок.\nВсе операции должны соответствовать законодательству."
    )
    await cb.answer()


@dp.callback_query(F.data == "support")
async def cb_support(cb: CallbackQuery):
    if not hasattr(dp, "support_mode"):
        dp.support_mode = {}
    dp.support_mode[cb.from_user.id] = True
    await send_photo_safe(cb.message, IMG["support"], "💬 <b>Поддержка</b>\n\nНапишите ваш вопрос одним сообщением — админ ответит.")
    await cb.answer()


@dp.callback_query(F.data.startswith("reply:"))
async def cb_reply(cb: CallbackQuery):
    if cb.from_user.id != ADMIN_ID:
        await cb.answer("Нет доступа", show_alert=True)
        return
    user_id = int(cb.data.split(":")[1])
    if not hasattr(dp, "admin_reply_to"):
        dp.admin_reply_to = {}
    dp.admin_reply_to[ADMIN_ID] = user_id
    await cb.message.answer(f"✏️ Напишите ответ для пользователя {user_id}:")
    await cb.answer()


@dp.callback_query(F.data.startswith("approve:"))
async def cb_approve(cb: CallbackQuery):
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


@dp.callback_query(F.data.startswith("reject:"))
async def cb_reject(cb: CallbackQuery):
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


@dp.callback_query(F.data.startswith("w_approve:"))
async def cb_w_approve(cb: CallbackQuery):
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
            f"✅ <b>Вывод #{wid} одобрен!</b>\n\n💸 Сумма: {amount}$\n💳 Кошелёк: <code>{address}</code>",
            parse_mode="HTML"
        )
    except Exception:
        pass
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("Выплачено ✅")


@dp.callback_query(F.data.startswith("w_reject:"))
async def cb_w_reject(cb: CallbackQuery):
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
            f"❌ <b>Вывод #{wid} отклонён.</b>\n\nСумма {amount}$ возвращена на баланс.",
            parse_mode="HTML"
        )
    except Exception:
        pass
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer("Отклонено ❌")
@dp.message(Command("orders"))
async def cmd_orders(m: Message):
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
    await m.answer(text, parse_mode="HTML")


@dp.message(Command("withdrawals"))
async def cmd_withdrawals(m: Message):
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
        text += f"#{wid} — {name or '—'} — {amount}$ — <i>{status}</i>\n{created}\n<code>{address}</code>\n\n"
    await m.answer(text, parse_mode="HTML")


@dp.message(Command("add_offer"))
async def cmd_add_offer(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2 or "|" not in parts[1]:
        await m.answer("Формат: <code>/add_offer Категория | Название | Цена | Холд | Инструкция | Картинка(URL)</code>", parse_mode="HTML")
        return
    f = [x.strip() for x in parts[1].split("|")]
    if len(f) < 2:
        await m.answer("Мало аргументов.")
        return
    category, title = f[0], f[1]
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


@dp.message(Command("add_balance"))
async def cmd_add_balance(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    parts = m.text.split(maxsplit=3)
    if len(parts) < 3:
        await m.answer("Формат: <code>/add_balance user_id сумма комментарий</code>", parse_mode="HTML")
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


@dp.message(Command("ping"))
async def cmd_ping(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    await m.answer("🏓 Понг! Бот работает.")


@dp.message(Command("stats"))
async def cmd_stats(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    cur.execute("SELECT COUNT(*) FROM users")
    total_users = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM applications")
    total_apps = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM applications WHERE status='new'")
    new_apps = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM applications WHERE status='approved'")
    appr_apps = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM withdrawals")
    total_w = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM withdrawals WHERE status='new'")
    new_w = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM withdrawals WHERE status='paid'")
    paid_w = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(SUM(balance), 0) FROM users")
    total_balance = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM wallets")
    wallets = cur.fetchone()[0]
    text = (
        "📊 <b>Статистика бота</b>\n\n"
        f"👥 Пользователей: <b>{total_users}</b>\n"
        f"💳 Привязано кошельков: <b>{wallets}</b>\n\n"
        f"📋 Заявок всего: <b>{total_apps}</b>\n"
        f"  • новых: {new_apps}\n"
        f"  • одобрено: {appr_apps}\n\n"
        f"💸 Выводов всего: <b>{total_w}</b>\n"
        f"  • новых: {new_w}\n"
        f"  • выплачено: {paid_w}\n\n"
        f"💰 Общий баланс пользователей: <b>{total_balance}$</b>"
    )
    await m.answer(text, parse_mode="HTML")


@dp.message(Command("users"))
async def cmd_users(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    cur.execute("""
        SELECT user_id, full_name, username, balance
        FROM users ORDER BY user_id DESC LIMIT 30
    """)
    rows = cur.fetchall()
    if not rows:
        await m.answer("Пользователей нет.")
        return
    text = "👥 <b>Последние пользователи</b>\n\n"
    for uid, name, username, bal in rows:
        text += f"<code>{uid}</code> — {name or '—'}\n  @{username or '—'} · {bal}$\n\n"
    await m.answer(text, parse_mode="HTML")


@dp.message(Command("export"))
async def cmd_export(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    out = io.StringIO()
    w = csv.writer(out)

    cur.execute("SELECT user_id, full_name, username, balance FROM users")
    w.writerow(["=== USERS ==="])
    w.writerow(["user_id", "full_name", "username", "balance"])
    for r in cur.fetchall():
        w.writerow(r)

    cur.execute("SELECT id, user_id, status, data, created FROM applications")
    w.writerow([])
    w.writerow(["=== APPLICATIONS ==="])
    w.writerow(["id", "user_id", "status", "data", "created"])
    for r in cur.fetchall():
        w.writerow(r)

    cur.execute("SELECT id, user_id, amount, address, status, created FROM withdrawals")
    w.writerow([])
    w.writerow(["=== WITHDRAWALS ==="])
    w.writerow(["id", "user_id", "amount", "address", "status", "created"])
    for r in cur.fetchall():
        w.writerow(r)

    out.seek(0)
    file = BufferedInputFile(out.getvalue().encode("utf-8"), filename="bot_export.csv")
    await m.answer_document(file, caption="📦 Экспорт базы")


@dp.message(Command("broadcast_photo"))
async def cmd_broadcast_photo(m: Message):
    if m.from_user.id != ADMIN_ID:
        return
    if not hasattr(dp, "broadcast_photo_mode"):
        dp.broadcast_photo_mode = {}
    dp.broadcast_photo_mode[ADMIN_ID] = True
    await m.answer("🖼 Отправьте фото с подписью для рассылки всем пользователям.")


@dp.message(F.photo | F.text)
async def save_app(m: Message):
    uid = m.from_user.id
    text = m.text or m.caption or ""

    if text.startswith("/"):
        return

    # рассылка фото
    if uid == ADMIN_ID and getattr(dp, "broadcast_photo_mode", {}).get(ADMIN_ID):
        dp.broadcast_photo_mode.pop(ADMIN_ID, None)
        photo_id = m.photo[-1].file_id if m.photo else ""
        if not photo_id:
            await m.answer("❌ Нужно отправить фото.")
            return
        cap = m.caption or ""
        cur.execute("SELECT user_id FROM users")
        users = [r[0] for r in cur.fetchall()]
        success = failed = 0
        for u in users:
            try:
                await bot.send_photo(u, photo_id, caption=cap, parse_mode="HTML")
                success += 1
                await asyncio.sleep(0.05)
            except Exception:
                failed += 1
        await m.answer(f"✅ Рассылка завершена\nДоставлено: {success}\nНе доставлено: {failed}")
        return

    # привязка кошелька
    if getattr(dp, "wallet_mode", {}).get(uid):
        dp.wallet_mode.pop(uid, None)
        if len(text) == 34 and text.startswith("T"):
            cur.execute("INSERT OR REPLACE INTO wallets (user_id, address) VALUES (?,?)", (uid, text))
            conn.commit()
            await send_photo_safe(m, IMG["wallet"], f"✅ <b>Кошелёк привязан!</b>\n\n<code>{text}</code>")
        else:
            await m.answer("❌ Неверный адрес. TRC20 должен начинаться с T и быть 34 символа.")
        return

    # вывод
    if getattr(dp, "withdraw_mode", {}).get(uid):
        dp.withdraw_mode.pop(uid, None)
        try:
            amount = int(text)
        except ValueError:
            await m.answer("❌ Введите число.")
            return
        wallet = get_wallet(uid)
        cur.execute("SELECT balance FROM users WHERE user_id=?", (uid,))
        row = cur.fetchone()
        bal = row[0] if row else 0
        if amount <= 0 or amount > bal:
            await m.answer(f"❌ Недостаточно средств. Доступно: {bal}$")
            return
        cur.execute(
            "INSERT INTO withdrawals (user_id, amount, address, created) VALUES (?,?,?,?)",
            (uid, amount, wallet, now())
        )
        wid = cur.lastrowid
        conn.commit()
        await m.answer(f"✅ <b>Заявка на вывод #{wid} создана!</b>\nОжидайте подтверждения.", parse_mode="HTML")
        try:
            await bot.send_message(
                ADMIN_ID,
                f"💸 <b>Заявка на вывод #{wid}</b>\n👤 {m.from_user.full_name} (ID: {uid})\n💵 Сумма: {amount}$\n💳 Кошелёк: <code>{wallet}</code>",
                reply_markup=admin_withdraw_kb(wid),
                parse_mode="HTML"
            )
        except Exception as e:
            print("admin w error:", e)
        return

    # админ отвечает на поддержку
    admin_reply_to = getattr(dp, "admin_reply_to", {})
    if uid == ADMIN_ID and uid in admin_reply_to:
        target = admin_reply_to.pop(uid)
        try:
            await bot.send_message(target, f"💬 <b>Ответ поддержки:</b>\n{text}", parse_mode="HTML")
            await m.answer("✅ Ответ отправлен.")
        except Exception as e:
            await m.answer(f"❌ Не удалось отправить: {e}")
        return

    # пользователь пишет в поддержку
    if uid != ADMIN_ID and getattr(dp, "support_mode", {}).get(uid):
        dp.support_mode.pop(uid, None)
        await m.answer("✅ Сообщение отправлено в поддержку.")
        try:
            await bot.send_message(
                ADMIN_ID,
                f"💬 <b>Поддержка</b>\n👤 {m.from_user.full_name} (ID: {uid})\n📝 {text}",
                reply_markup=admin_support_kb(uid),
                parse_mode="HTML"
            )
        except Exception as e:
            print("support send error:", e)
        return

    # обычная заявка
    pending = getattr(dp, "pending", {})
    oid = pending.get(uid)
    photo_id = m.photo[-1].file_id if m.photo else ""
    cur.execute(
        "INSERT INTO applications (user_id, offer_id, data, created, photo_id) VALUES (?,?,?,?,?)",
        (uid, oid, text, now(), photo_id)
    )
    app_id = cur.lastrowid
    conn.commit()
    await m.answer(f"✅ <b>Заявка #{app_id} принята!</b>\nОжидайте ответа администратора.", parse_mode="HTML")
    try:
        if photo_id:
            await bot.send_photo(
                ADMIN_ID, photo_id,
                caption=f"🔔 Новая заявка #{app_id}\n👤 {m.from_user.full_name} (ID: {uid})\n📝 {text}",
                reply_markup=admin_app_kb(app_id),
                parse_mode="HTML"
            )
        else:
            await bot.send_message(
                ADMIN_ID,
                f"🔔 Новая заявка #{app_id}\n👤 {m.from_user.full_name} (ID: {uid})\n📝 {text}",
                reply_markup=admin_app_kb(app_id),
                parse_mode="HTML"
            )
    except Exception as e:
        print("admin app error:", e)


# ===== FLASK + ЗАПУСК =====
app = Flask(__name__)


@app.route("/")
def health():
    return "Bot is running"


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


async def main():
    print("Бот запущен...")
    threading.Thread(target=run_flask, daemon=True).start()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
