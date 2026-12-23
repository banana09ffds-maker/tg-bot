import os
import sqlite3
import threading
from flask import Flask
from aiogram import Bot, Dispatcher, executor, types

# ===== ЗАМЕНИ ЭТИ ДВЕ СТРОКИ =====
BOT_TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN_ID = 1103932791
# =================================

bot = Bot(token=BOT_TOKEN, parse_mode=types.ParseMode.HTML)
dp = Dispatcher(bot)

conn = sqlite3.connect("bot.db")
cur = conn.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS apps (id INTEGER PRIMARY KEY, user_id INTEGER, data TEXT)")
conn.commit()


def kb():
    k = types.InlineKeyboardMarkup()
    k.add(
        types.InlineKeyboardButton("📲 Подключить", callback_data="c"),
        types.InlineKeyboardButton("📋 Заявки", callback_data="a"),
    )
    k.add(types.InlineKeyboardButton("👤 Профиль", callback_data="p"))
    return k


@dp.message_handler(commands=["start"])
async def start(m: types.Message):
    await m.answer("🏠 <b>Главная</b>\n\nВыбери действие:", reply_markup=kb())


@dp.callback_query_handler(lambda c: c.data == "c")
async def connect(cb: types.CallbackQuery):
    await cb.message.answer("📝 Напиши свои данные одним сообщением:")
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "a")
async def apps(cb: types.CallbackQuery):
    cur.execute("SELECT data FROM apps WHERE user_id=?", (cb.from_user.id,))
    rows = cur.fetchall()
    text = "📋 <b>Твои заявки:</b>\n\n" + ("\n".join(r[0] for r in rows) if rows else "Пока нет")
    await cb.message.answer(text)
    await cb.answer()


@dp.callback_query_handler(lambda c: c.data == "p")
async def profile(cb: types.CallbackQuery):
    await cb.message.answer("👤 <b>Профиль</b>\n\nДоступно: 0$", reply_markup=kb())
    await cb.answer()


@dp.message_handler()
async def save_app(m: types.Message):
    cur.execute("INSERT INTO apps (user_id, data) VALUES (?,?)", (m.from_user.id, m.text))
    conn.commit()
    await m.answer("✅ Заявка принята!")
    try:
        await bot.send_message(ADMIN_ID, f"🔔 Новая заявка от {m.from_user.full_name}:\n{m.text}")
    except Exception as e:
        print("Админ не уведомлён:", e)


# ===== ВЕБ-ЗАГЛУШКА ДЛЯ RENDER =====
app = Flask(__name__)


@app.route("/")
def health():
    return "Bot is running"


def run_bot():
    print("Бот запущен...")
    executor.start_polling(dp, skip_updates=True)


if __name__ == "__main__":
    threading.Thread(target=run_bot, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
