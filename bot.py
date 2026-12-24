import os
import sqlite3
import threading
import asyncio
import time
import csv
import io
import requests
from datetime import datetime, timedelta
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton

BOT_TOKEN = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
ADMIN_ID = 1103932791

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

conn = sqlite3.connect("bot.db", check_same_thread=False)
cur = conn.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT, balance INTEGER DEFAULT 0, hidden INTEGER DEFAULT 0)")
cur.execute("CREATE TABLE IF NOT EXISTS offers (id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT DEFAULT 'Основное', title TEXT, price TEXT, hold TEXT, instruction TEXT, image_url TEXT DEFAULT '')")
cur.execute("CREATE TABLE IF NOT EXISTS applications (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, offer_id INTEGER, data TEXT, status TEXT DEFAULT 'new', created TEXT, photo_id TEXT DEFAULT '')")
cur.execute("CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, comment TEXT, created TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS wallets (user_id INTEGER PRIMARY KEY, address TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS withdrawals (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amount INTEGER, address TEXT, status TEXT DEFAULT 'new', created TEXT)")
conn.commit()

for a in ["ALTER TABLE offers ADD COLUMN image_url TEXT DEFAULT ''","ALTER TABLE offers ADD COLUMN category TEXT DEFAULT 'Основное'","ALTER TABLE applications ADD COLUMN photo_id TEXT DEFAULT ''"]:
    try: cur.execute(a); conn.commit()
    except: pass

CATEGORY_IMAGES = {"Основное":"https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80","Премиум":"https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80","Крипта":"https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80"}
DEFAULT_IMG = "https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80"
IMG = {"home":"https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80","cats":"https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80","offers":"https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=800&q=80","apps":"https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80","profile":"https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80","history":"https://images.unsplash.com/photo-1554224154-26032ffc0d07?w=800&q=80","faq":"https://images.unsplash.com/photo-1516321318423-f06f85e504b3?w=800&q=80","support":"https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80","wallet":"https://images.unsplash.com/photo-1621416894569-0f39ed31d247?w=800&q=80","withdraw":"https://images.unsplash.com/photo-1518546305927-5a555bb7020d?w=800&q=80"}

cur.execute("SELECT COUNT(*) FROM offers")
if cur.fetchone()[0] == 0:
    cur.executemany("INSERT INTO offers (category,title,price,hold,instruction,image_url) VALUES (?,?,?,?,?,?)", [
        ("Основное","Альфа-Банк · 60$","60$","3–4 ч","Пришлите номер +7 и фото",CATEGORY_IMAGES["Основное"]),
        ("Основное","Газпромбанк · 40$","40$","2–3 ч","Пришлите номер +7 и фото",CATEGORY_IMAGES["Основное"]),
        ("Основное","ВТБ · 45$","45$","2–3 ч","Пришлите номер +7 и фото",CATEGORY_IMAGES["Основное"]),
        ("Премиум","Т-Банк · 80$","80$","4–5 ч","Пришлите номер +7 и селфи",CATEGORY_IMAGES["Премиум"]),
        ("Крипта","P2P Обмен · 100$","100$","1–2 ч","Пришлите кошелёк и скрин",CATEGORY_IMAGES["Крипта"]),
    ]); conn.commit()

def now(): return (datetime.utcnow()+timedelta(hours=3)).strftime("%d.%m.%Y %H:%M")
def get_user(uid,u="",f=""):
    cur.execute("SELECT user_id FROM users WHERE user_id=?",(uid,))
    if not cur.fetchone(): cur.execute("INSERT INTO users (user_id,username,full_name) VALUES (?,?,?)",(uid,u,f)); conn.commit()
def get_wallet(uid):
    cur.execute("SELECT address FROM wallets WHERE user_id=?",(uid,)); r=cur.fetchone(); return r[0] if r else ""

async def send_photo_safe(message,url,caption,reply_markup=None):
    if url:
        try: await message.answer_photo(url,caption=caption,reply_markup=reply_markup,parse_mode="HTML"); return
        except Exception as e: print("photo error:",e)
    await message.answer(caption,reply_markup=reply_markup,parse_mode="HTML")

def bottom_menu():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📲 Подключить"),KeyboardButton(text="📋 Заявки"),KeyboardButton(text="👤 Профиль")],[KeyboardButton(text="💬 Поддержка"),KeyboardButton(text="🏠 Главная")]],resize_keyboard=True)
def main_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📲 Подключить",callback_data="offers"),InlineKeyboardButton(text="📋 Заявки",callback_data="apps")],[InlineKeyboardButton(text="👤 Профиль",callback_data="profile")],[InlineKeyboardButton(text="💬 Поддержка",callback_data="support")]])
def categories_kb():
    cur.execute("SELECT DISTINCT category FROM offers"); cats=[r[0] for r in cur.fetchall()]
    rows=[[InlineKeyboardButton(text=f"📂 {c}",callback_data=f"cat:{c}")] for c in cats]; rows.append([InlineKeyboardButton(text="🏠 Главная",callback_data="home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
def offers_by_cat_kb(cat):
    cur.execute("SELECT id,title FROM offers WHERE category=?",(cat,)); rows=cur.fetchall()
    kb=[[InlineKeyboardButton(text=t,callback_data=f"offer:{i}")] for i,t in rows]; kb.append([InlineKeyboardButton(text="⬅️ Категории",callback_data="offers"),InlineKeyboardButton(text="🏠 Главная",callback_data="home")])
    return InlineKeyboardMarkup(inline_keyboard=kb)
def offer_kb(oid): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📲 Подключить",callback_data=f"connect:{oid}")],[InlineKeyboardButton(text="⬅️ Назад",callback_data="offers"),InlineKeyboardButton(text="🏠 Главная",callback_data="home")]])
def profile_kb(uid):
    cur.execute("SELECT hidden FROM users WHERE user_id=?",(uid,)); r=cur.fetchone(); h=r[0] if r else 0
    w=get_wallet(uid); wb=f"💳 {w[:6]}...{w[-4:]}" if w else "💳 Привязать кошелёк"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=wb,callback_data="bind_wallet")],[InlineKeyboardButton(text="↗️ Вывести · TRC20",callback_data="withdraw")],[InlineKeyboardButton(text="📜 История",callback_data="history"),InlineKeyboardButton(text="🔔 Уведомления",callback_data="notify")],[InlineKeyboardButton(text="👁 Показать сумму" if h else "👁 Скрыть сумму",callback_data="toggle_hide"),InlineKeyboardButton(text="💬 Вопросы",callback_data="faq")],[InlineKeyboardButton(text="🏠 Главная",callback_data="home")]])
def admin_app_kb(i): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Одобрить",callback_data=f"approve:{i}"),InlineKeyboardButton(text="❌ Отклонить",callback_data=f"reject:{i}")]])
def admin_support_kb(u): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="↩️ Ответить",callback_data=f"reply:{u}")]])
def admin_withdraw_kb(i): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Выплачено",callback_data=f"w_approve:{i}"),InlineKeyboardButton(text="❌ Отклонить",callback_data=f"w_reject:{i}")]])

@dp.message(CommandStart())
async def start(m:Message):
    get_user(m.from_user.id,m.from_user.username or "",m.from_user.full_name)
    await send_photo_safe(m,IMG["home"],"🏠 <b>Главная</b>\n\nДобро пожаловать! Меню снизу 👇",bottom_menu())
    await m.answer("Выберите действие 👇",reply_markup=main_kb())

@dp.message(F.text=="🏠 Главная")
async def btn_home(m:Message): await send_photo_safe(m,IMG["home"],"🏠 <b>Главная</b>\n\nВыберите действие ниже 👇",main_kb())
@dp.message(F.text=="📲 Подключить")
async def btn_offers(m:Message): await send_photo_safe(m,IMG["cats"],"📂 <b>Категории</b>\n\nВыберите категорию:",categories_kb())
@dp.message(F.text=="📋 Заявки")
async def btn_apps(m:Message):
    cur.execute("SELECT id,status,data FROM applications WHERE user_id=? ORDER BY id DESC",(m.from_user.id,)); rows=cur.fetchall()
    t="📋 <b>Мои заявки</b>\n\nЗаявок ещё нет." if not rows else "📋 <b>Мои заявки</b>\n\n"+"".join(f"#{a} {{'new':'🕓','approved':'✅','rejected':'❌'}.get(s,'🕓')} <i>{s}</i>\n{d[:40]}\n\n" for a,s,d in rows[:10])
    await send_photo_safe(m,IMG["apps"],t,InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🏠 Главная",callback_data="home")]]))
@dp.message(F.text=="👤 Профиль")
async def btn_profile(m:Message):
    cur.execute("SELECT balance,hidden FROM users WHERE user_id=?",(m.from_user.id,)); r=cur.fetchone(); b=r[0] if r else 0; h=r[1] if r else 0
    await send_photo_safe(m,IMG["profile"],f"👤 <b>Профиль</b>\n\nДоступно <b>{'***' if h else f'{b}$'}</b>\nЗдесь появятся начисления",profile_kb(m.from_user.id))
@dp.message(F.text=="💬 Поддержка")
async def btn_support(m:Message):
    if not hasattr(dp,"support_mode"): dp.support_mode={}
    dp.support_mode[m.from_user.id]=True
    await send_photo_safe(m,IMG["support"],"💬 <b>Поддержка</b>\n\nНапишите ваш вопрос одним сообщением — админ ответит.")

@dp.callback_query(F.data=="home")
async def cb_home(c:CallbackQuery): await send_photo_safe(c.message,IMG["home"],"🏠 <b>Главная</b>\n\nВыберите действие ниже 👇",main_kb()); await c.answer()
@dp.callback_query(F.data=="offers")
async def cb_offers(c:CallbackQuery): await send_photo_safe(c.message,IMG["cats"],"📂 <b>Категории</b>\n\nВыберите категорию:",categories_kb()); await c.answer()
@dp.callback_query(F.data.startswith("cat:"))
async def cb_cat(c:CallbackQuery): cat=c.data.split(":",1)[1]; await send_photo_safe(c.message,CATEGORY_IMAGES.get(cat,DEFAULT_IMG),f"📂 <b>{cat}</b>\n\nВыберите оффер:",offers_by_cat_kb(cat)); await c.answer()
@dp.callback_query(F.data.startswith("offer:"))
async def cb_offer(c:CallbackQuery):
    oid=int(c.data.split(":")[1]); cur.execute("SELECT title,price,hold,instruction,image_url FROM offers WHERE id=?",(oid,)); r=cur.fetchone()
    if not r: await c.answer("Оффер не найден",show_alert=True); return
    t,p,h,ins,img=r; await send_photo_safe(c.message,img or IMG["offers"],f"<b>{t}</b>\n💰 {p}\n⏱ Холд · {h}\n{ins}",offer_kb(oid)); await c.answer()
@dp.callback_query(F.data.startswith("connect:"))
async def cb_connect(c:CallbackQuery):
    oid=int(c.data.split(":")[1])
    if not hasattr(dp,"pending"): dp.pending={}
    dp.pending[c.from_user.id]=oid; await c.message.answer("📝 Отправьте данные заявки одним сообщением (текст или фото с подписью)."); await c.answer()
@dp.callback_query(F.data=="apps")
async def cb_apps(c:CallbackQuery):
    cur.execute("SELECT id,status,data FROM applications WHERE user_id=? ORDER BY id DESC",(c.from_user.id,)); rows=cur.fetchall()
    t="📋 <b>Мои заявки</b>\n\nЗаявок ещё нет." if not rows else "📋 <b>Мои заявки</b>\n\n"+"".join(f"#{a} {{'new':'🕓','approved':'✅','rejected':'❌'}.get(s,'🕓')} <i>{s}</i>\n{d[:40]}\n\n" for a,s,d in rows[:10])
    await send_photo_safe(c.message,IMG["apps"],t,InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📲 Новая заявка",callback_data="offers")],[InlineKeyboardButton(text="🏠 Главная",callback_data="home")]])); await c.answer()
@dp.callback_query(F.data=="profile")
async def cb_profile(c:CallbackQuery):
    cur.execute("SELECT balance,hidden FROM users WHERE user_id=?",(c.from_user.id,)); r=cur.fetchone(); b=r[0] if r else 0; h=r[1] if r else 0
    await send_photo_safe(c.message,IMG["profile"],f"👤 <b>Профиль</b>\n\nДоступно <b>{'***' if h else f'{b}$'}</b>\nЗдесь появятся начисления",profile_kb(c.from_user.id)); await c.answer()
@dp.callback_query(F.data=="toggle_hide")
async def cb_hide(c:CallbackQuery):
    cur.execute("SELECT hidden FROM users WHERE user_id=?",(c.from_user.id,)); r=cur.fetchone(); h=r[0] if r else 0
    cur.execute("UPDATE users SET hidden=? WHERE user_id=?",(0 if h else 1,c.from_user.id)); conn.commit(); await c.answer("Готово 👁"); await cb_profile(c)
@dp.callback_query(F.data=="bind_wallet")
async def cb_bind_wallet(c:CallbackQuery):
    w=get_wallet(c.from_user.id)
    if w: await c.answer(f"Кошелёк уже привязан: {w[:8]}...{w[-6:]}",show_alert=True); return
    if not hasattr(dp,"wallet_mode"): dp.wallet_mode={}
    dp.wallet_mode[c.from_user.id]=True
    await send_photo_safe(c.message,IMG["wallet"],"💳 <b>Привязка кошелька</b>\n\nОтправьте ваш <b>TRC20</b> адрес USDT (начинается на <code>T</code>, 34 символа)."); await c.answer()
@dp.callback_query(F.data=="withdraw")
async def cb_withdraw(c:CallbackQuery):
    w=get_wallet(c.from_user.id)
    if not w: await c.answer("Сначала привяжите кошелёк!",show_alert=True); return
    cur.execute("SELECT balance FROM users WHERE user_id=?",(c.from_user.id,)); r=cur.fetchone(); b=r[0] if r else 0
    if b<=0: await c.answer("Недостаточно средств для вывода",show_alert=True); return
    if not hasattr(dp,"withdraw_mode"): dp.withdraw_mode={}
    dp.withdraw_mode[c.from_user.id]=True
    await send_photo_safe(c.message,IMG["withdraw"],f"↗️ <b>Вывод на TRC20</b>\n\nДоступно: <b>{b}$</b>\nКошелёк: <code>{w}</code>\n\nОтправьте сумму для вывода (число):"); await c.answer()
@dp.callback_query(F.data=="history")
async def cb_history(c:CallbackQuery):
    cur.execute("SELECT amount,comment,created FROM history WHERE user_id=? ORDER BY id DESC",(c.from_user.id,)); rows=cur.fetchall()
    t="📜 <b>История</b>\n\n" + ("Пока пусто." if not rows else "".join(f"{cr} — {a}$ — {cm}\n" for a,cm,cr in rows))
    await send_photo_safe(c.message,IMG["history"],t); await c.answer()
@dp.callback_query(F.data=="notify")
async def cb_notify(c:CallbackQuery): await c.answer("Уведомления включены 🔔",show_alert=True)
@dp.callback_query(F.data=="faq")
async def cb_faq(c:CallbackQuery): await send_photo_safe(c.message,IMG["faq"],"❓ <b>Частые вопросы</b>\n\nЭто демо-сервис заявок.\nВсе операции должны соответствовать законодательству."); await c.answer()
@dp.callback_query(F.data=="support")
async def cb_support(c:CallbackQuery):
    if not hasattr(dp,"support_mode"): dp.support_mode={}
    dp.support_mode[c.from_user.id]=True
    await send_photo_safe(c.message,IMG["support"],"💬 <b>Поддержка</b>\n\nНапишите ваш вопрос одним сообщением — админ ответит."); await c.answer()
@dp.callback_query(F.data.startswith("reply:"))
async def cb_reply(c:CallbackQuery):
    if c.from_user.id!=ADMIN_ID: await c.answer("Нет доступа",show_alert=True); return
    u=int(c.data.split(":")[1])
    if not hasattr(dp,"admin_reply_to"): dp.admin_reply_to={}
    dp.admin_reply_to[ADMIN_ID]=u; await c.message.answer(f"✏️ Напишите ответ для пользователя {u}:"); await c.answer()
@dp.callback_query(F.data.startswith("approve:"))
async def cb_approve(c:CallbackQuery):
    if c.from_user.id!=ADMIN_ID: await c.answer("Нет доступа",show_alert=True); return
    i=int(c.data.split(":")[1]); cur.execute("UPDATE applications SET status='approved' WHERE id=?",(i,)); cur.execute("SELECT user_id FROM applications WHERE id=?",(i,)); r=cur.fetchone(); conn.commit()
    if r:
        try: await bot.send_message(r[0],f"✅ Ваша заявка #{i} одобрена!")
        except: pass
    await c.message.edit_reply_markup(reply_markup=None); await c.answer("Одобрено ✅")
@dp.callback_query(F.data.startswith("reject:"))
async def cb_reject(c:CallbackQuery):
    if c.from_user.id!=ADMIN_ID: await c.answer("Нет доступа",show_alert=True); return
    i=int(c.data.split(":")[1]); cur.execute("UPDATE applications SET status='rejected' WHERE id=?",(i,)); cur.execute("SELECT user_id FROM applications WHERE id=?",(i,)); r=cur.fetchone(); conn.commit()
    if r:
        try: await bot.send_message(r[0],f"❌ Ваша заявка #{i} отклонена.")
        except: pass
    await c.message.edit_reply_markup(reply_markup=None); await c.answer("Отклонено ❌")
@dp.callback_query(F.data.startswith("w_approve:"))
async def cb_w_approve(c:CallbackQuery):
    if c.from_user.id!=ADMIN_ID: await c.answer("Нет доступа",show_alert=True); return
    i=int(c.data.split(":")[1]); cur.execute("SELECT user_id,amount,address,status FROM withdrawals WHERE id=?",(i,)); r=cur.fetchone()
    if not r or r[3]!="new": await c.answer("Заявка уже обработана",show_alert=True); return
    u,a,ad,_=r; cur.execute("UPDATE withdrawals SET status='paid' WHERE id=?",(i,)); cur.execute("UPDATE users SET balance=balance-? WHERE user_id=?",(a,u)); cur.execute("INSERT INTO history (user_id,amount,comment,created) VALUES (?,?,?,?)",(u,-a,f"Вывод на TRC20 {ad[:8]}...",now())); conn.commit()
    try: await bot.send_message(u,f"✅ <b>Вывод #{i} одобрен!</b>\n\n💸 Сумма: {a}$\n💳 Кошелёк: <code>{ad}</code>",parse_mode="HTML")
    except: pass
    await c.message.edit_reply_markup(reply_markup=None); await c.answer("Выплачено ✅")
@dp.callback_query(F.data.startswith("w_reject:"))
async def cb_w_reject(c:CallbackQuery):
    if c.from_user.id!=ADMIN_ID: await c.answer("Нет доступа",show_alert=True); return
    i=int(c.data.split(":")[1]); cur.execute("SELECT user_id,amount,status FROM withdrawals WHERE id=?",(i,)); r=cur.fetchone()
    if not r or r[2]!="new": await c.answer("Заявка уже обработана",show_alert=True); return
    u,a,_=r; cur.execute("UPDATE withdrawals SET status='rejected' WHERE id=?",(i,)); conn.commit()
    try: await bot.send_message(u,f"❌ <b>Вывод #{i} отклонён.</b>\n\nСумма {a}$ возвращена на баланс.",parse_mode="HTML")
    except: pass
    await c.message.edit_reply_markup(reply_markup=None); await c.answer("Отклонено ❌")

@dp.message(Command("orders"))
async def cmd_orders(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    cur.execute("SELECT a.id,u.full_name,a.status,a.data,a.created FROM applications a LEFT JOIN users u ON u.user_id=a.user_id ORDER BY a.id DESC LIMIT 15"); rows=cur.fetchall()
    if not rows: await m.answer("Заявок нет."); return
    t="📦 <b>Последние заявки</b>\n\n"+"".join(f"#{a} — {n or '—'} — <i>{s}</i>\n{cr}\n{d[:50]}\n\n" for a,n,s,d,cr in rows)
    await m.answer(t,parse_mode="HTML")
@dp.message(Command("withdrawals"))
async def cmd_withdrawals(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    cur.execute("SELECT w.id,u.full_name,w.amount,w.address,w.status,w.created FROM withdrawals w LEFT JOIN users u ON u.user_id=w.user_id ORDER BY w.id DESC LIMIT 15"); rows=cur.fetchall()
    if not rows: await m.answer("Заявок на вывод нет."); return
    t="💸 <b>Заявки на вывод</b>\n\n"+"".join(f"#{i} — {n or '—'} — {a}$ — <i>{s}</i>\n{cr}\n<code>{ad}</code>\n\n" for i,n,a,ad,s,cr in rows)
    await m.answer(t,parse_mode="HTML")
@dp.message(Command("add_offer"))
async def cmd_add_offer(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    p=m.text.split(maxsplit=1)
    if len(p)<2 or "|" not in p[1]: await m.answer("Формат: <code>/add_offer Категория | Название | Цена | Холд | Инструкция | Картинка(URL)</code>",parse_mode="HTML"); return
    f=[x.strip() for x in p[1].split("|")]
    if len(f)<2: await m.answer("Мало аргументов."); return
    c,t=f[0],f[1]; pr=f[2] if len(f)>2 else "0$"; h=f[3] if len(f)>3 else "—"; ins=f[4] if len(f)>4 else ""; img=f[5] if len(f)>5 else ""
    cur.execute("INSERT INTO offers (category,title,price,hold,instruction,image_url) VALUES (?,?,?,?,?,?)",(c,t,pr,h,ins,img)); conn.commit()
    await m.answer(f"✅ Оффер «{t}» добавлен в категорию «{c}».")
@dp.message(Command("add_balance"))
async def cmd_add_balance(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    p=m.text.split(maxsplit=3)
    if len(p)<3: await m.answer("Формат: <code>/add_balance user_id сумма комментарий</code>",parse_mode="HTML"); return
    try: u=int(p[1]); a=int(p[2])
    except: await m.answer("user_id и сумма должны быть числами."); return
    cm=p[3] if len(p)>3 else "Начисление"
    cur.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)",(u,)); cur.execute("UPDATE users SET balance=balance+? WHERE user_id=?",(a,u)); cur.execute("INSERT INTO history (user_id,amount,comment,created) VALUES (?,?,?,?)",(u,a,cm,now())); conn.commit()
    await m.answer(f"✅ Начислено {a}$ пользователю {u}")
    try: await bot.send_message(u,f"💰 Вам начислено {a}$\n{cm}")
    except: pass
@dp.message(Command("ping"))
async def cmd_ping(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    await m.answer("🏓 Понг! Бот работает.")
@dp.message(Command("stats"))
async def cmd_stats(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    q=lambda s: cur.execute(s).fetchone()[0]
    t=("📊 <b>Статистика бота</b>\n\n"
       f"👥 Пользователей: <b>{q('SELECT COUNT(*) FROM users')}</b>\n"
       f"💳 Привязано кошельков: <b>{q('SELECT COUNT(*) FROM wallets')}</b>\n\n"
       f"📋 Заявок всего: <b>{q('SELECT COUNT(*) FROM applications')}</b>\n"
       f"  • новых: {q(\"SELECT COUNT(*) FROM applications WHERE status='new'\")}\n"
       f"  • одобрено: {q(\"SELECT COUNT(*) FROM applications WHERE status='approved'\")}\n\n"
       f"💸 Выводов всего: <b>{q('SELECT COUNT(*) FROM withdrawals')}</b>\n"
       f"  • новых: {q(\"SELECT COUNT(*) FROM withdrawals WHERE status='new'\")}\n"
       f"  • выплачено: {q(\"SELECT COUNT(*) FROM withdrawals WHERE status='paid'\")}\n\n"
       f"💰 Общий баланс пользователей: <b>{q('SELECT COALESCE(SUM(balance),0) FROM users')}$</b>")
    await m.answer(t,parse_mode="HTML")
@dp.message(Command("users"))
async def cmd_users(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    cur.execute("SELECT user_id,full_name,username,balance FROM users ORDER BY user_id DESC LIMIT 30"); rows=cur.fetchall()
    if not rows: await m.answer("Пользователей нет."); return
    t="👥 <b>Последние пользователи</b>\n\n"+"".join(f"<code>{u}</code> — {n or '—'}\n  @{un or '—'} · {b}$\n\n" for u,n,un,b in rows)
    await m.answer(t,parse_mode="HTML")
@dp.message(Command("export"))
async def cmd_export(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    out=io.StringIO(); w=csv.writer(out)
    cur.execute("SELECT user_id,full_name,username,balance FROM users"); w.writerow(["=== USERS ==="]); w.writerow(["user_id","full_name","username","balance"]); [w.writerow(r) for r in cur.fetchall()]
    cur.execute("SELECT id,user_id,status,data,created FROM applications"); w.writerow([]); w.writerow(["=== APPLICATIONS ==="]); w.writerow(["id","user_id","status","data","created"]); [w.writerow(r) for r in cur.fetchall()]
    cur.execute("SELECT id,user_id,amount,address,status,created FROM withdrawals"); w.writerow([]); w.writerow(["=== WITHDRAWALS ==="]); w.writerow(["id","user_id","amount","address","status","created"]); [w.writerow(r) for r in cur.fetchall()]
    out.seek(0); file=BufferedInputFile(out.getvalue().encode("utf-8"),filename="bot_export.csv")
    await m.answer_document(file,caption="📦 Экспорт базы")

@dp.message(Command("broadcast_photo"))
async def cmd_broadcast_photo(m:Message):
    if m.from_user.id!=ADMIN_ID: return
    if not hasattr(dp,"broadcast_photo_mode"): dp.broadcast_photo_mode={}
    dp.broadcast_photo_mode[ADMIN_ID]=True
    await m.answer("🖼 Отправьте фото с подписью для рассылки всем пользователям.")

@dp.message(F.photo | F.text)
async def save_app(m:Message):
    uid=m.from_user.id; text=(m.text or m.caption or "")
    if text.startswith("/"): return
    if uid==ADMIN_ID and getattr(dp,"broadcast_photo_mode",{}).get(ADMIN_ID):
        dp.broadcast_photo_mode.pop(ADMIN_ID,None)
        pid=m.photo[-1].file_id if m.photo else ""
        if not pid: await m.answer("❌ Нужно отправить фото."); return
        cap=m.caption or ""; cur.execute("SELECT user_id FROM users"); us=[r[0] for r in cur.fetchall()]
        s=f=0
        for u in us:
            try: await bot.send_photo(u,pid,caption=cap,parse_mode="HTML"); s+=1; await asyncio.sleep(0.05)
            except: f+=1
        await m.answer(f"✅ Рассылка фото завершена\nДоставлено: {s}\nНе доставлено: {f}"); return
    if getattr(dp,"wallet_mode",{}).get(uid):
        dp.wallet_mode.pop(uid,None)
        if len(text)==34 and text.startswith("T"): cur.execute("INSERT OR REPLACE INTO wallets (user_id,address) VALUES (?,?)",(uid,text)); conn.commit(); await send_photo_safe(m,IMG["wallet"],f"✅ <b>Кошелёк привязан!</b>\n\n<code>{text}</code>")
        else: await m.answer("❌ Неверный адрес. TRC20 должен начинаться с T и быть 34 символа.")
        return
    if getattr(dp,"withdraw_mode",{}).get(uid):
        dp.withdraw_mode.pop(uid,None)
        try: am=int(text)
        except: await m.answer("❌ Введите число."); return
        w=get_wallet(uid); cur.execute("SELECT balance FROM users WHERE user_id=?",(uid,)); r=cur.fetchone(); b=r[0] if r else 0
        if am<=0 or am>b: await m.answer(f"❌ Недостаточно средств. Доступно: {b}$"); return
        cur.execute("INSERT INTO withdrawals (user_id,amount,address,created) VALUES (?,?,?,?)",(uid,am,w,now())); wid=cur.lastrowid; conn.commit()
        await m.answer(f"✅ <b>Заявка на вывод #{wid} создана!</b>\nОжидайте подтверждения.",parse_mode="HTML")
        try: await bot.send_message(ADMIN_ID,f"💸 <b>Заявка на вывод #{wid}</b>\n👤 {m.from_user.full_name} (ID: {uid})\n💵 Сумма: {am}$\n💳 Кошелёк: <code>{w}</code>",
