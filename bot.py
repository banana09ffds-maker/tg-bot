import os
import asyncio
import sqlite3
import html
import logging
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,
    ReplyKeyboardMarkup, KeyboardButton, BufferedInputFile
)
from aiogram.fsm.storage.memory import MemoryStorage

# ================= CONFIG =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "9297937976:AAHC6DAn3vh1dvkF_JdQpfVLuIqsX1r6taM").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "1103932791"))
DB_PATH = os.getenv("DB_PATH", "milkis.db")

if not BOT_TOKEN:
    raise RuntimeError("Set BOT_TOKEN environment variable.")
if not ADMIN_ID:
    raise RuntimeError("Set ADMIN_ID environment variable.")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("milkis")

bot = Bot(BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ================= DATABASE =================
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.row_factory = sqlite3.Row
db.execute("PRAGMA journal_mode=WAL")
db.execute("PRAGMA foreign_keys=ON")

db.executescript("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    full_name TEXT NOT NULL DEFAULT '',
    username TEXT NOT NULL DEFAULT '',
    balance_cents INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL DEFAULT 'Основное',
    title TEXT NOT NULL,
    reward_cents INTEGER NOT NULL,
    hold_text TEXT NOT NULL DEFAULT 'После проверки',
    description TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    offer_id INTEGER NOT NULL,
    details TEXT NOT NULL,
    proof_file_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new',
    reward_cents INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    reviewed_at TEXT NOT NULL DEFAULT '',
    FOREIGN KEY(user_id) REFERENCES users(user_id),
    FOREIGN KEY(offer_id) REFERENCES offers(id)
);
CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL,
    note TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payouts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    created_at TEXT NOT NULL,
    reviewed_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS support_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
""")
db.commit()

def now():
    return datetime.now(timezone.utc).astimezone().strftime("%d.%m.%Y %H:%M")

def money(cents: int) -> str:
    return f"${cents / 100:.2f}"

def cents_from_text(value: str) -> int:
    return int(round(float(value.replace(",", ".")) * 100))

def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

def ensure_user(user):
    db.execute(
        """INSERT INTO users(user_id, full_name, username, created_at)
           VALUES(?,?,?,?)
           ON CONFLICT(user_id) DO UPDATE SET
             full_name=excluded.full_name, username=excluded.username""",
        (user.id, user.full_name or "", user.username or "", now())
    )
    db.commit()

def user_balance(user_id: int) -> int:
    row = db.execute("SELECT balance_cents FROM users WHERE user_id=?", (user_id,)).fetchone()
    return int(row["balance_cents"]) if row else 0

def credit(user_id: int, amount_cents: int, note: str):
    if amount_cents <= 0:
        raise ValueError("Amount must be positive")
    with db:
        db.execute("UPDATE users SET balance_cents=balance_cents+? WHERE user_id=?",
                   (amount_cents, user_id))
        db.execute("INSERT INTO ledger(user_id,amount_cents,note,created_at) VALUES(?,?,?,?)",
                   (user_id, amount_cents, note, now()))

# ================= UI =================
def bottom_menu():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📲 Предложения"), KeyboardButton(text="📋 Заявки")],
            [KeyboardButton(text="👤 Профиль"), KeyboardButton(text="💬 Поддержка")],
            [KeyboardButton(text="🏠 Главная")]
        ], resize_keyboard=True
    )

def kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=label, callback_data=data) for label, data in row]
        for row in rows
    ])

def main_kb():
    return kb([
        [("📲 Предложения", "offers"), ("📋 Мои заявки", "myapps")],
        [("👤 Профиль", "profile"), ("💬 Поддержка", "support")],
    ])

def admin_kb():
    return kb([
        [("📥 Новые заявки", "adm_apps"), ("💸 Выплаты", "adm_payouts")],
        [("📦 Предложения", "adm_offers"), ("📊 Статистика", "adm_stats")],
        [("👥 Пользователи", "adm_users"), ("📤 Экспорт CSV", "adm_export")],
    ])

async def send_home(target):
    text = (
        "👑 <b>Приемка Милкиса</b>\n\n"
        "Здесь можно ознакомиться с предложениями по законной передаче eSIM, "
        "подать заявку и отслеживать её проверку.\n\n"
        "Передача должна быть разрешена оператором. Не отправляйте QR-коды, "
        "коды активации, SMS/OTP, пароли или доступы к личным кабинетам."
    )
    if isinstance(target, Message):
        await target.answer(text, reply_markup=main_kb(), parse_mode="HTML")
    else:
        await target.message.answer(text, reply_markup=main_kb(), parse_mode="HTML")

async def show_offers(message: Message):
    rows = db.execute("SELECT id,category,title,reward_cents,hold_text FROM offers WHERE active=1 ORDER BY category,id").fetchall()
    if not rows:
        await message.answer("📦 Пока нет активных предложений. Загляните позже.")
        return
    by_cat = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)
    for category, offers in by_cat.items():
        lines = [f"📂 <b>{html.escape(category)}</b>"]
        buttons = []
        for offer in offers:
            lines.append(f"• {html.escape(offer['title'])} — <b>{money(offer['reward_cents'])}</b>\n  ⏱ {html.escape(offer['hold_text'])}")
            buttons.append([(f"Выбрать · {offer['title']}", f"offer:{offer['id']}")])
        await message.answer("\n".join(lines), reply_markup=kb(buttons), parse_mode="HTML")

async def show_profile(message: Message, user_id: int):
    balance = user_balance(user_id)
    await message.answer(
        f"👤 <b>Профиль</b>\n\nДоступно к выплате: <b>{money(balance)}</b>",
        reply_markup=kb([
            [("💸 Запросить выплату", "payout")],
            [("📜 История", "history"), ("🏠 Главная", "home")]
        ]), parse_mode="HTML"
    )

async def show_apps(message: Message, user_id: int):
    rows = db.execute(
        "SELECT a.id,a.status,a.details,o.title FROM applications a "
        "JOIN offers o ON o.id=a.offer_id WHERE a.user_id=? ORDER BY a.id DESC LIMIT 15",
        (user_id,)
    ).fetchall()
    if not rows:
        await message.answer("📋 Заявок пока нет.", reply_markup=main_kb())
        return
    status_names = {"new":"🕓 На проверке", "approved":"✅ Одобрена", "rejected":"❌ Отклонена"}
    text = ["📋 <b>Мои заявки</b>"]
    for r in rows:
        text.append(
            f"\n<b>#{r['id']} · {html.escape(r['title'])}</b>\n"
            f"{status_names.get(r['status'], r['status'])}\n"
            f"{html.escape(r['details'][:180])}"
        )
    await message.answer("\n".join(text), parse_mode="HTML", reply_markup=main_kb())

# ================= USER FLOW / FSM =================
# MemoryStorage is intentionally used only for temporary form steps.
# All submitted applications, balances and payouts are stored in SQLite.
# If you need form-step recovery after restarts, configure RedisStorage.

@dp.message(CommandStart())
async def start(m: Message):
    ensure_user(m.from_user)
    await send_home(m)
    await m.answer("Меню:", reply_markup=bottom_menu())

@dp.message(Command("admin"))
async def admin_command(m: Message):
    if not is_admin(m.from_user.id):
        return
    await m.answer("👑 <b>Админ-панель</b>", reply_markup=admin_kb(), parse_mode="HTML")

@dp.message(F.text == "🏠 Главная")
async def home_text(m: Message):
    ensure_user(m.from_user)
    await send_home(m)

@dp.message(F.text == "📲 Предложения")
async def offers_text(m: Message):
    ensure_user(m.from_user)
    await show_offers(m)

@dp.message(F.text == "📋 Заявки")
async def apps_text(m: Message):
    ensure_user(m.from_user)
    await show_apps(m, m.from_user.id)

@dp.message(F.text == "👤 Профиль")
async def profile_text(m: Message):
    ensure_user(m.from_user)
    await show_profile(m, m.from_user.id)

@dp.message(F.text == "💬 Поддержка")
async def support_text(m: Message):
    ensure_user(m.from_user)
    await dp.storage.set_data(bot=bot, chat=m.chat.id, user=m.from_user.id, data={"mode":"support"})
    await m.answer("💬 Напишите сообщение для поддержки. Не отправляйте секретные коды или данные доступа.")

@dp.callback_query(F.data == "home")
async def home_cb(c: CallbackQuery):
    await send_home(c)
    await c.answer()

@dp.callback_query(F.data == "offers")
async def offers_cb(c: CallbackQuery):
    await show_offers(c.message)
    await c.answer()

@dp.callback_query(F.data.startswith("offer:"))
async def choose_offer(c: CallbackQuery):
    try:
        offer_id = int(c.data.split(":")[1])
    except ValueError:
        await c.answer("Некорректное предложение", show_alert=True)
        return
    offer = db.execute("SELECT * FROM offers WHERE id=? AND active=1", (offer_id,)).fetchone()
    if not offer:
        await c.answer("Предложение уже недоступно", show_alert=True)
        return
    await dp.storage.set_data(bot=bot, chat=c.message.chat.id, user=c.from_user.id,
                              data={"mode":"application_details","offer_id":offer_id})
    await c.message.answer(
        f"Вы выбрали: <b>{html.escape(offer['title'])}</b>\n"
        f"Вознаграждение после проверки: <b>{money(offer['reward_cents'])}</b>\n\n"
        "Опишите только безопасные сведения: оператор, страна и подтверждение, "
        "что оператор разрешает передачу eSIM. Не присылайте QR, activation code, "
        "SMS/OTP, пароли, данные банков или доступ в кабинет.",
        parse_mode="HTML"
    )
    await c.answer()

@dp.callback_query(F.data == "myapps")
async def apps_cb(c: CallbackQuery):
    await show_apps(c.message, c.from_user.id)
    await c.answer()

@dp.callback_query(F.data == "profile")
async def profile_cb(c: CallbackQuery):
    await show_profile(c.message, c.from_user.id)
    await c.answer()

@dp.callback_query(F.data == "history")
async def history_cb(c: CallbackQuery):
    rows = db.execute("SELECT amount_cents,note,created_at FROM ledger WHERE user_id=? ORDER BY id DESC LIMIT 20",
                      (c.from_user.id,)).fetchall()
    if not rows:
        await c.message.answer("📜 История пока пуста.")
    else:
        lines = ["📜 <b>История начислений</b>"]
        for r in rows:
            lines.append(f"{html.escape(r['created_at'])} · {money(r['amount_cents'])} · {html.escape(r['note'])}")
        await c.message.answer("\n".join(lines), parse_mode="HTML")
    await c.answer()

@dp.callback_query(F.data == "payout")
async def payout_start(c: CallbackQuery):
    balance = user_balance(c.from_user.id)
    if balance <= 0:
        await c.answer("Пока нет доступного баланса", show_alert=True)
        return
    with db:
        # Keep funds reserved by subtracting them immediately; rejected requests are refunded.
        db.execute("UPDATE users SET balance_cents=balance_cents-? WHERE user_id=?",
                   (balance, c.from_user.id))
        cur = db.execute("INSERT INTO payouts(user_id,amount_cents,created_at) VALUES(?,?,?)",
                         (c.from_user.id, balance, now()))
        payout_id = cur.lastrowid
        db.execute("INSERT INTO ledger(user_id,amount_cents,note,created_at) VALUES(?,?,?,?)",
                   (c.from_user.id, -balance, f"Резерв выплаты #{payout_id}", now()))
    await c.message.answer(
        f"✅ Запрос на выплату #{payout_id} создан на сумму {money(balance)}.\n"
        "Администратор свяжется с вами для согласования законного способа выплаты. "
        "Не отправляйте платёжные пароли или коды."
    )
    await bot.send_message(ADMIN_ID,
        f"💸 <b>Новый запрос выплаты #{payout_id}</b>\n"
        f"Пользователь: <code>{c.from_user.id}</code>\nСумма: {money(balance)}",
        reply_markup=kb([[("✅ Выплачено",f"payok:{payout_id}"),("↩️ Вернуть",f"payno:{payout_id}")]]),
        parse_mode="HTML")
    await c.answer()

# ================= ADMIN CALLBACKS =================
@dp.callback_query(F.data.startswith("adm_"))
async def admin_sections(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True)
        return
    action = c.data
    if action == "adm_apps":
        rows = db.execute(
            "SELECT a.id,a.user_id,a.details,a.reward_cents,o.title FROM applications a "
            "JOIN offers o ON o.id=a.offer_id WHERE a.status='new' ORDER BY a.id LIMIT 20"
        ).fetchall()
        if not rows:
            await c.message.answer("Новых заявок нет.")
        for r in rows:
            await c.message.answer(
                f"📥 <b>Заявка #{r['id']}</b>\nПользователь: <code>{r['user_id']}</code>\n"
                f"Предложение: {html.escape(r['title'])}\nСумма: {money(r['reward_cents'])}\n"
                f"Описание: {html.escape(r['details'][:1000])}",
                reply_markup=kb([[("✅ Одобрить",f"appok:{r['id']}"),("❌ Отклонить",f"appno:{r['id']}")]]),
                parse_mode="HTML")
    elif action == "adm_payouts":
        rows = db.execute("SELECT id,user_id,amount_cents FROM payouts WHERE status='new' ORDER BY id LIMIT 20").fetchall()
        if not rows:
            await c.message.answer("Новых запросов на выплату нет.")
        for r in rows:
            await c.message.answer(
                f"💸 Выплата #{r['id']} · пользователь <code>{r['user_id']}</code> · {money(r['amount_cents'])}",
                reply_markup=kb([[("✅ Выплачено",f"payok:{r['id']}"),("↩️ Вернуть",f"payno:{r['id']}")]]),
                parse_mode="HTML")
    elif action == "adm_offers":
        rows = db.execute("SELECT id,category,title,reward_cents,active FROM offers ORDER BY id DESC LIMIT 30").fetchall()
        text = ["📦 <b>Предложения</b>"]
        for r in rows:
            text.append(f"#{r['id']} · {html.escape(r['category'])} · {html.escape(r['title'])} · {money(r['reward_cents'])} · {'вкл' if r['active'] else 'выкл'}")
        text.append("\nДобавить: /add_offer Категория | Название | ЦенаUSD | Холд | Описание")
        text.append("Выключить: /disable_offer ID")
        await c.message.answer("\n".join(text), parse_mode="HTML")
    elif action == "adm_stats":
        users = db.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        apps = db.execute("SELECT COUNT(*) n FROM applications").fetchone()["n"]
        pending = db.execute("SELECT COUNT(*) n FROM applications WHERE status='new'").fetchone()["n"]
        paid = db.execute("SELECT COUNT(*) n FROM payouts WHERE status='paid'").fetchone()["n"]
        total = db.execute("SELECT COALESCE(SUM(balance_cents),0) n FROM users").fetchone()["n"]
        await c.message.answer(
            f"📊 <b>Статистика</b>\nПользователей: {users}\nЗаявок: {apps}\nНа проверке: {pending}\n"
            f"Выплат завершено: {paid}\nБаланс пользователей: {money(total)}", parse_mode="HTML")
    elif action == "adm_users":
        rows = db.execute("SELECT user_id,full_name,balance_cents FROM users ORDER BY created_at DESC LIMIT 30").fetchall()
        lines = ["👥 <b>Последние пользователи</b>"]
        for r in rows:
            lines.append(f"<code>{r['user_id']}</code> · {html.escape(r['full_name'])} · {money(r['balance_cents'])}")
        await c.message.answer("\n".join(lines), parse_mode="HTML")
    elif action == "adm_export":
        rows = db.execute("SELECT user_id,full_name,username,balance_cents,created_at FROM users").fetchall()
        import csv, io
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["user_id","full_name","username","balance_usd","created_at"])
        for r in rows:
            writer.writerow([r["user_id"],r["full_name"],r["username"],r["balance_cents"]/100,r["created_at"]])
        file = BufferedInputFile(out.getvalue().encode("utf-8-sig"), filename="milkis_users.csv")
        await c.message.answer_document(file, caption="Экспорт пользователей")
    await c.answer()

@dp.callback_query(F.data.startswith("appok:"))
async def approve_app(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True); return
    app_id = int(c.data.split(":")[1])
    with db:
        row = db.execute("SELECT user_id,reward_cents,status FROM applications WHERE id=?", (app_id,)).fetchone()
        if not row or row["status"] != "new":
            await c.answer("Заявка уже обработана", show_alert=True); return
        db.execute("UPDATE applications SET status='approved',reviewed_at=? WHERE id=?", (now(),app_id))
        db.execute("UPDATE users SET balance_cents=balance_cents+? WHERE user_id=?", (row["reward_cents"],row["user_id"]))
        db.execute("INSERT INTO ledger(user_id,amount_cents,note,created_at) VALUES(?,?,?,?)",
                   (row["user_id"],row["reward_cents"],f"Заявка #{app_id} одобрена",now()))
    await bot.send_message(row["user_id"], f"✅ Заявка #{app_id} одобрена. Начислено {money(row['reward_cents'])}.")
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Одобрено")

@dp.callback_query(F.data.startswith("appno:"))
async def reject_app(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True); return
    app_id = int(c.data.split(":")[1])
    with db:
        row = db.execute("SELECT user_id,status FROM applications WHERE id=?", (app_id,)).fetchone()
        if not row or row["status"] != "new":
            await c.answer("Заявка уже обработана", show_alert=True); return
        db.execute("UPDATE applications SET status='rejected',reviewed_at=? WHERE id=?", (now(),app_id))
    await bot.send_message(row["user_id"], f"❌ Заявка #{app_id} отклонена.")
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Отклонено")

@dp.callback_query(F.data.startswith("payok:"))
async def payout_paid(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True); return
    payout_id = int(c.data.split(":")[1])
    with db:
        row = db.execute("SELECT user_id,amount_cents,status FROM payouts WHERE id=?", (payout_id,)).fetchone()
        if not row or row["status"] != "new":
            await c.answer("Запрос уже обработан", show_alert=True); return
        db.execute("UPDATE payouts SET status='paid',reviewed_at=? WHERE id=?", (now(),payout_id))
    await bot.send_message(row["user_id"], f"✅ Выплата #{payout_id} на {money(row['amount_cents'])} отмечена администратором как выполненная.")
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Готово")

@dp.callback_query(F.data.startswith("payno:"))
async def payout_refund(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True); return
    payout_id = int(c.data.split(":")[1])
    with db:
        row = db.execute("SELECT user_id,amount_cents,status FROM payouts WHERE id=?", (payout_id,)).fetchone()
        if not row or row["status"] != "new":
            await c.answer("Запрос уже обработан", show_alert=True); return
        db.execute("UPDATE payouts SET status='rejected',reviewed_at=? WHERE id=?", (now(),payout_id))
        db.execute("UPDATE users SET balance_cents=balance_cents+? WHERE user_id=?", (row["amount_cents"],row["user_id"]))
        db.execute("INSERT INTO ledger(user_id,amount_cents,note,created_at) VALUES(?,?,?,?)",
                   (row["user_id"],row["amount_cents"],f"Возврат выплаты #{payout_id}",now()))
    await bot.send_message(row["user_id"], f"↩️ Запрос выплаты #{payout_id} отклонён. Средства возвращены на баланс.")
    await c.message.edit_reply_markup(reply_markup=None)
    await c.answer("Возвращено")

# ================= ADMIN COMMANDS =================
@dp.message(Command("add_offer"))
async def add_offer(m: Message):
    if not is_admin(m.from_user.id): return
    parts = m.text.split(maxsplit=1)
    if len(parts) < 2:
        await m.answer("Формат: /add_offer Категория | Название | ЦенаUSD | Холд | Описание")
        return
    fields = [x.strip() for x in parts[1].split("|")]
    if len(fields) < 3:
        await m.answer("Нужно минимум 3 поля: категория | название | цена USD")
        return
    try:
        reward = cents_from_text(fields[2])
        if reward <= 0: raise ValueError
    except ValueError:
        await m.answer("Цена должна быть положительным числом, например 25 или 12.50.")
        return
    category, title = fields[0], fields[1]
    hold = fields[3] if len(fields)>3 else "После проверки"
    desc = fields[4] if len(fields)>4 else ""
    with db:
        db.execute("INSERT INTO offers(category,title,reward_cents,hold_text,description) VALUES(?,?,?,?,?)",
                   (category,title,reward,hold,desc))
    await m.answer(f"✅ Предложение «{html.escape(title)}» добавлено.", parse_mode="HTML")

@dp.message(Command("disable_offer"))
async def disable_offer(m: Message):
    if not is_admin(m.from_user.id): return
    try: offer_id = int(m.text.split(maxsplit=1)[1])
    except (IndexError, ValueError):
        await m.answer("Формат: /disable_offer ID"); return
    with db: db.execute("UPDATE offers SET active=0 WHERE id=?", (offer_id,))
    await m.answer("Готово.")

@dp.message(Command("credit"))
async def admin_credit(m: Message):
    if not is_admin(m.from_user.id): return
    parts = m.text.split(maxsplit=3)
    if len(parts) < 3:
        await m.answer("Формат: /credit USER_ID СУММА комментарий"); return
    try:
        uid = int(parts[1]); amount = cents_from_text(parts[2])
        if amount <= 0: raise ValueError
    except ValueError:
        await m.answer("Проверь ID и положительную сумму."); return
    note = parts[3] if len(parts)>3 else "Корректировка администратором"
    with db:
        db.execute("INSERT OR IGNORE INTO users(user_id,created_at) VALUES(?,?)", (uid,now()))
    credit(uid, amount, note)
    await m.answer(f"Начислено {money(amount)} пользователю {uid}.")
    try: await bot.send_message(uid, f"💰 Начислено {money(amount)}.\n{html.escape(note)}", parse_mode="HTML")
    except Exception: pass

@dp.message(Command("stats"))
async def stats_command(m: Message):
    if not is_admin(m.from_user.id): return
    users = db.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
    apps = db.execute("SELECT COUNT(*) n FROM applications").fetchone()["n"]
    pending = db.execute("SELECT COUNT(*) n FROM applications WHERE status='new'").fetchone()["n"]
    await m.answer(f"Пользователей: {users}\nЗаявок: {apps}\nНовых заявок: {pending}")

# ================= MESSAGE ROUTER FOR FORM INPUT =================
@dp.message(F.photo | F.text)
async def receive_user_input(m: Message):
    if m.text and m.text.startswith("/"):
        return
    ensure_user(m.from_user)
    data = await dp.storage.get_data(bot=bot, chat=m.chat.id, user=m.from_user.id)
    mode = data.get("mode")
    text = (m.text or m.caption or "").strip()

    if mode == "admin_reply" and is_admin(m.from_user.id):
        target = data.get("target")
        await dp.storage.set_data(bot=bot, chat=m.chat.id, user=m.from_user.id, data={})
        try:
            await bot.send_message(target, f"💬 <b>Ответ поддержки:</b>\\n{html.escape(text)}", parse_mode="HTML")
            await m.answer("✅ Ответ отправлен.")
        except Exception:
            await m.answer("Не удалось отправить ответ.")
        return

    if mode == "application_details":
        offer_id = data.get("offer_id")
        offer = db.execute("SELECT id,reward_cents FROM offers WHERE id=? AND active=1", (offer_id,)).fetchone()
        if not offer:
            await dp.storage.set_data(bot=bot, chat=m.chat.id, user=m.from_user.id, data={})
            await m.answer("Это предложение больше недоступно.")
            return
        if not text or len(text) < 10:
            await m.answer("Добавьте короткое описание (не менее 10 символов). Не отправляйте секретные данные.")
            return
        proof_id = m.photo[-1].file_id if m.photo else ""
        with db:
            cur = db.execute(
                "INSERT INTO applications(user_id,offer_id,details,proof_file_id,reward_cents,created_at) VALUES(?,?,?,?,?,?)",
                (m.from_user.id, offer_id, text, proof_id, offer["reward_cents"], now())
            )
            app_id = cur.lastrowid
        await dp.storage.set_data(bot=bot, chat=m.chat.id, user=m.from_user.id, data={})
        await m.answer(f"✅ Заявка #{app_id} отправлена на проверку.")
        admin_text = (
            f"📥 <b>Новая заявка #{app_id}</b>\nПользователь: <code>{m.from_user.id}</code>\n"
            f"Предложение ID: {offer_id}\nСумма: {money(offer['reward_cents'])}\n"
            f"Описание: {html.escape(text[:2500])}"
        )
        markup = kb([[("✅ Одобрить",f"appok:{app_id}"),("❌ Отклонить",f"appno:{app_id}")]])
        try:
            if proof_id:
                await bot.send_photo(ADMIN_ID, proof_id, caption=admin_text, reply_markup=markup, parse_mode="HTML")
            else:
                await bot.send_message(ADMIN_ID, admin_text, reply_markup=markup, parse_mode="HTML")
        except Exception:
            log.exception("Failed to notify admin")
        return

    if mode == "support":
        if not text:
            await m.answer("Напишите текстовый вопрос.")
            return
        with db:
            db.execute("INSERT INTO support_messages(user_id,message,created_at) VALUES(?,?,?)",
                       (m.from_user.id,text,now()))
        await dp.storage.set_data(bot=bot, chat=m.chat.id, user=m.from_user.id, data={})
        await m.answer("✅ Сообщение передано поддержке.")
        await bot.send_message(ADMIN_ID,
            f"💬 <b>Поддержка</b>\nОт: <code>{m.from_user.id}</code>\n{html.escape(text[:3000])}",
            reply_markup=kb([[("Ответить пользователю",f"supportreply:{m.from_user.id}")]]),
            parse_mode="HTML")
        return

@dp.callback_query(F.data.startswith("supportreply:"))
async def support_reply_start(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("Нет доступа", show_alert=True); return
    uid = int(c.data.split(":")[1])
    await dp.storage.set_data(bot=bot, chat=c.message.chat.id, user=c.from_user.id,
                              data={"mode":"admin_reply","target":uid})
    await c.message.answer(f"Напишите ответ пользователю {uid}.")
    await c.answer()

async def main():
    log.info("Starting Приемка Милкиса")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
