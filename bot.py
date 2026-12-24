
import os
import sqlite3
import asyncio
from datetime import datetime

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

if not TOKEN:
    raise RuntimeError("Не задан BOT_TOKEN в настройках Render")

bot = Bot(token=TOKEN)
dp = Dispatcher()

db = sqlite3.connect("milkis.db")
db.execute("""
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    details TEXT,
    status TEXT DEFAULT 'Новая',
    created TEXT
)
""")
db.commit()

waiting = {}

def menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="📱 Передать eSIM",
            callback_data="apply"
        )],
        [InlineKeyboardButton(
            text="📋 Мои заявки",
            callback_data="my"
        )],
        [InlineKeyboardButton(
            text="💬 Поддержка",
            callback_data="support"
        )]
    ])

def back():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="⬅️ В меню",
            callback_data="home"
        )]
    ])

@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "👑 ПРИЕМКА МИЛКИСА\n\n"
        "Добро пожаловать!\n"
        "Здесь можно оставить заявку "
        "на официальную передачу eSIM.\n\n"
        "Передача должна быть разрешена "
        "вашим оператором.",
        reply_markup=menu()
    )

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text(
        "👑 ПРИЕМКА МИЛКИСА\n\nВыберите действие:",
        reply_markup=menu()
    )
    await call.answer()

@dp.callback_query(F.data == "apply")
async def apply(call: CallbackQuery):
    waiting[call.from_user.id] = "application"
    await call.message.answer(
        "📱 Новая заявка\n\n"
        "Напишите страну и оператора eSIM.\n\n"
        "Не отправляйте номер телефона, QR-код, "
        "пароли или SMS-коды.",
        reply_markup=back()
    )
    await call.answer()

@dp.message(F.text)
async def receive_text(message: Message):
    user_id = message.from_user.id

    if user_id not in waiting:
        return

    mode = waiting.pop(user_id)

    if mode == "application":
        details = message.text.strip()

        if len(details) > 1000:
            await message.answer("Слишком длинное сообщение.")
            return

        cursor = db.execute(
            """INSERT INTO applications
            (user_id, username, details, created)
            VALUES (?, ?, ?, ?)""",
            (
                user_id,
                message.from_user.username or "",
                details,
                datetime.now().isoformat(timespec="minutes")
            )
        )
        db.commit()
        app_id = cursor.lastrowid

        await message.answer(
            f"✅ Заявка №{app_id} принята!\n"
            "Администратор рассмотрит её.",
            reply_markup=menu()
        )

        if ADMIN_ID:
            await bot.send_message(
                ADMIN_ID,
                f"📥 Заявка №{app_id}\n"
                f"Пользователь: {user_id}\n"
                f"@{message.from_user.username or 'без username'}\n"
                f"Информация: {details}",
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[
                        InlineKeyboardButton(
                            text="✅ Одобрить",
                            callback_data=f"approve_{app_id}"
                        ),
                        InlineKeyboardButton(
                            text="❌ Отклонить",
                            callback_data=f"reject_{app_id}"
                        )
                    ]]
                )
            )

    elif mode == "support":
        if ADMIN_ID:
            await bot.send_message(
                ADMIN_ID,
                f"💬 Поддержка от {user_id}:\n{message.text}"
            )
        await message.answer(
            "Сообщение отправлено администратору.",
            reply_markup=menu()
        )

@dp.callback_query(F.data == "my")
async def my_apps(call: CallbackQuery):
    rows = db.execute(
        """SELECT id, details, status FROM applications
        WHERE user_id = ? ORDER BY id DESC LIMIT 10""",
        (call.from_user.id,)
    ).fetchall()

    if not rows:
        text = "У вас пока нет заявок."
    else:
        text = "📋 Ваши заявки:\n\n"
        for row in rows:
            text += (
                f"№{row[0]} — {row[2]}\n"
                f"{row[1][:100]}\n\n"
            )

    await call.message.answer(text, reply_markup=back())
    await call.answer()

@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    waiting[call.from_user.id] = "support"
    await call.message.answer(
        "💬 Напишите сообщение администратору.",
        reply_markup=back()
    )
    await call.answer()

@dp.callback_query(F.data.startswith("approve_"))
async def approve(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Нет доступа", show_alert=True)
        return

    app_id = int(call.data.split("_")[1])
    db.execute(
        "UPDATE applications SET status = ? WHERE id = ?",
        ("Одобрена", app_id)
    )
    db.commit()

    row = db.execute(
        "SELECT user_id FROM applications WHERE id = ?",
        (app_id,)
    ).fetchone()

    if row:
        await bot.send_message(
            row[0], f"✅ Ваша заявка №{app_id} одобрена."
        )

    await call.message.edit_text(f"Заявка №{app_id} одобрена.")
    await call.answer()

@dp.callback_query(F.data.startswith("reject_"))
async def reject(call: CallbackQuery):
    if call.from_user.id != ADMIN_ID:
        await call.answer("Нет доступа", show_alert=True)
        return

    app_id = int(call.data.split("_")[1])
    db.execute(
        "UPDATE applications SET status = ? WHERE id = ?",
        ("Отклонена", app_id)
    )
    db.commit()

    row = db.execute(
        "SELECT user_id FROM applications WHERE id = ?",
        (app_id,)
    ).fetchone()

    if row:
        await bot.send_message(
            row[0], f"❌ Ваша заявка №{app_id} отклонена."
        )

    await call.message.edit_text(f"Заявка №{app_id} отклонена.")
    await call.answer()

@dp.message(Command("admin"))
async def admin(message: Message):
    if message.from_user.id != ADMIN_ID:
        return

    rows = db.execute(
        "SELECT id, user_id, details, status FROM applications "
        "ORDER BY id DESC LIMIT 20"
    ).fetchall()

    if not rows:
        await message.answer("Заявок пока нет.")
        return

    for row in rows:
        await message.answer(
            f"Заявка №{row[0]}\n"
            f"Пользователь: {row[1]}\n"
            f"Информация: {row[2]}\n"
            f"Статус: {row[3]}"
        )

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
