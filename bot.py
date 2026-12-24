import os, sqlite3, asyncio, threading, csv, io
from datetime import datetime
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message as M, CallbackQuery as C, InlineKeyboardMarkup as IK, InlineKeyboardButton as IB, ReplyKeyboardMarkup as RK, KeyboardButton as KB, BufferedInputFile as BF

T = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
A = 1103932791
b = Bot(T)
d = Dispatcher()
cn = sqlite3.connect("bot.db", check_same_thread=False)
q = cn.cursor()

q.executescript("""
CREATE TABLE IF NOT EXISTS u(user_id INTEGER PRIMARY KEY,name TEXT,username TEXT,balance INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS o(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,price TEXT,info TEXT);
CREATE TABLE IF NOT EXISTS a(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,data TEXT,status TEXT DEFAULT 'new',created TEXT,photo TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS w(user_id INTEGER PRIMARY KEY,address TEXT);
CREATE TABLE IF NOT EXISTS wd(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,amount INTEGER,address TEXT,status TEXT DEFAULT 'new',created TEXT);
CREATE TABLE IF NOT EXISTS s(k TEXT PRIMARY KEY,v TEXT);
""")
cn.commit()

if q.execute("SELECT COUNT(*) FROM o").fetchone()[0] == 0:
    q.executemany("INSERT INTO o(title,price,info) VALUES(?,?,?)", [
        ("Альфа-Банк · 60$", "60$", "Пришлите номер +7 и фото"),
        ("ВТБ · 45$", "45$", "Пришлите номер +7 и фото"),
        ("Т-Банк · 80$", "80$", "Пришлите номер +7 и селфи"),
    ])
    cn.commit()

D = {
    "h": "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",
    "o": "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "a": "https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80",
    "p": "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "s": "https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80",
    "w": "https://images.unsplash.com/photo-1621416894569-0f39ed31d247?w=800&q=80",
}

def gi(k):
    r = q.execute("SELECT v FROM s WHERE k=?", (k,)).fetchone()
    return r[0] if r else D.get(k, D["h"])

def nw(): return datetime.utcnow().strftime("%d.%m %H:%M")

def reg(m: M):
    q.execute("INSERT OR IGNORE INTO u(user_id,name,username) VALUES(?,?,?)", (m.from_user.id, m.from_user.full_name, m.from_user.username or ""))
    cn.commit()

async def ph(m, k, cap, kb=None):
    try: await m.answer_photo(gi(k), caption=cap, reply_markup=kb, parse_mode="HTML")
    except: await m.answer(cap, reply_markup=kb, parse_mode="HTML")

WELCOME = "👋 <b>Добро пожаловать в приемку Милкиса!</b>\n\nЗдесь вы можете оформить заявку, следить за балансом и выводить средства.\n\nВыберите действие ниже 👇"

def bt():
    return RK(keyboard=[
        [KB(text="📲 Подключить"), KB(text="📋 Заявки"), KB(text="👤 Профиль")],
        [KB(text="💬 Поддержка"), KB(text="🏠 Главная")],
    ], resize_keyboard=True)

def mk():
    return IK(inline_keyboard=[
        [IB(text="📲 Подключить", callback_data="o"), IB(text="📋 Заявки", callback_data="a")],
        [IB(text="👤 Профиль", callback_data="p")],
        [IB(text="💬 Поддержка", callback_data="s")],
    ])

def okb(i): return IK(inline_keyboard=[[IB(text="✅ Одобрить", callback_data=f"ok:{i}"), IB(text="❌ Отклонить", callback_data=f"no:{i}")]])
def wkb(i): return IK(inline_keyboard=[[IB(text="✅ Выплачено", callback_data=f"wok:{i}"), IB(text="❌ Отклонить", callback_data=f"wno:{i}")]])
def skb(u): return IK(inline_keyboard=[[IB(text="↩️ Ответить", callback_data=f"r:{u}")]])

@d.message(CommandStart())
async def st(m: M):
    reg(m)
    await ph(m, "h", WELCOME, bt())
    await m.answer("Главное меню:", reply_markup=mk())

@d.message(F.text == "🏠 Главная")
async def hm(m: M):
    reg(m)
    await ph(m, "h", WELCOME, mk())

@d.message(F.text == "📲 Подключить")
async def of(m: M): await offers(m)

async def offers(m: M):
    r = q.execute("SELECT id,title,price FROM o").fetchall()
    k = IK(inline_keyboard=[[IB(text=f"{t} — {p}", callback_data=f"off:{i}")] for i, t, p in r])
    await ph(m, "o", "📂 <b>Доступные предложения</b>", k)

@d.message(F.text == "📋 Заявки")
async def ap(m: M): await apps(m.from_user.id, m)

async def apps(uid, m: M):
    r = q.execute("SELECT id,status,data FROM a WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()
    t = "📋 <b>Мои заявки</b>\n\n" + ("\n".join(f"#{i} — {s}\n{x[:40]}" for i, s, x in r) if r else "Пока пусто.")
    await ph(m, "a", t)

@d.message(F.text == "👤 Профиль")
async def pr(m: M): await prof(m.from_user.id, m)

async def prof(uid, m: M):
    r = q.execute("SELECT balance FROM u WHERE user_id=?", (uid,)).fetchone() or (0,)
    x = q.execute("SELECT address FROM w WHERE user_id=?", (uid,)).fetchone()
    wb = f"💳 {x[0][:6]}...{x[0][-4:]}" if x else "💳 Привязать кошелёк"
    k = IK(inline_keyboard=[[IB(text=wb, callback_data="b")], [IB(text="↗️ Вывести · TRC20", callback_data="wd")]])
    await ph(m, "p", f"👤 <b>Профиль</b>\n\nДоступно: <b>{r[0]}$</b>", k)

@d.message(F.text == "💬 Поддержка")
async def su(m: M): await supp(m.from_user.id, m)

async def supp(uid, m: M):
    d.sup = getattr(d, "sup", {})
    d.sup[uid] = True
    await ph(m, "s", "💬 <b>Поддержка</b>\n\nНапишите ваш вопрос одним сообщением.")

@d.callback_query(F.data == "o")
async def co(x: C): await offers(x.message); await x.answer()
@d.callback_query(F.data == "p")
async def cp(x: C): await prof(x.from_user.id, x.message); await x.answer()
@d.callback_query(F.data == "a")
async def ca(x: C): await apps(x.from_user.id, x.message); await x.answer()
@d.callback_query(F.data == "s")
async def cs(x: C): await supp(x.from_user.id, x.message); await x.answer()

@d.callback_query(F.data.startswith("off:"))
async def cof(x: C):
    oid = int(x.data.split(":")[1])
    t, p, i = q.execute("SELECT title,price,info FROM o WHERE id=?", (oid,)).fetchone()
    k = IK(inline_keyboard=[[IB(text="📲 Подключить", callback_data=f"go:{oid}")]])
    await ph(x.message, "o", f"<b>{t}</b>\n💰 {p}\n📝 {i}", k)
    await x.answer()

@d.callback_query(F.data.startswith("go:"))
async def cg(x: C):
    d.pen = getattr(d, "pen", {})
    d.pen[x.from_user.id] = True
    await x.message.answer("📝 Отправьте данные заявки одним сообщением:")
    await x.answer()

@d.callback_query(F.data == "b")
async def cb(x: C):
    d.wm = getattr(d, "wm", {})
    d.wm[x.from_user.id] = True
    await x.message.answer("💳 Отправьте TRC20 адрес USDT (T..., 34 символа):")
    await x.answer()

@d.callback_query(F.data == "wd")
async def cw(x: C):
    uid = x.from_user.id
    if not q.execute("SELECT address FROM w WHERE user_id=?", (uid,)).fetchone():
        await x.answer("Сначала привяжите кошелёк!", show_alert=True); return
    bal = q.execute("SELECT balance FROM u WHERE user_id=?", (uid,)).fetchone()
    bal = bal[0] if bal else 0
    if bal <= 0: await x.answer("Нет средств", show_alert=True); return
    d.dm = getattr(d, "dm", {})
    d.dm[uid] = True
    await x.message.answer(f"↗️ Доступно: {bal}$\nОтправьте сумму вывода числом:")
    await x.answer()

@d.callback_query(F.data.startswith("ok:"))
async def cok(x: C):
    i = int(x.data.split(":")[1])
    q.execute("UPDATE a SET status='approved' WHERE id=?", (i,))
    r = q.execute("SELECT user_id FROM a WHERE id=?", (i,)).fetchone()
    cn.commit()
    if r:
        try: await b.send_message(r[0], f"✅ Заявка #{i} одобрена!", parse_mode="HTML")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("✅")

@d.callback_query(F.data.startswith("no:"))
async def cno(x: C):
    i = int(x.data.split(":")[1])
    q.execute("UPDATE a SET status='rejected' WHERE id=?", (i,))
    r = q.execute("SELECT user_id FROM a WHERE id=?", (i,)).fetchone()
    cn.commit()
    if r:
        try: await b.send_message(r[0], f"❌ Заявка #{i} отклонена.", parse_mode="HTML")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("❌")

@d.callback_query(F.data.startswith("wok:"))
async def cwok(x: C):
    i = int(x.data.split(":")[1])
    r = q.execute("SELECT user_id,amount FROM wd WHERE id=?", (i,)).fetchone()
    if r:
        q.execute("UPDATE wd SET status='paid' WHERE id=?", (i,)); cn.commit()
        try: await b.send_message(r[0], f"✅ Вывод #{i} на {r[1]}$ одобрен!", parse_mode="HTML")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("✅")

@d.callback_query(F.data.startswith("wno:"))
async def cwno(x: C):
    i = int(x.data.split(":")[1])
    r = q.execute("SELECT user_id,amount FROM wd WHERE id=?", (i,)).fetchone()
    if r:
        q.execute("UPDATE wd SET status='rejected' WHERE id=?", (i,))
        q.execute("UPDATE u SET balance=balance+? WHERE user_id=?", (r[1], r[0])); cn.commit()
        try: await b.send_message(r[0], f"❌ Вывод #{i} отклонён. {r[1]}$ возвращены.", parse_mode="HTML")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("❌")

@d.callback_query(F.data.startswith("r:"))
async def cr(x: C):
    u = int(x.data.split(":")[1])
    d.rt = getattr(d, "rt", {}); d.rt[A] = u
    await x.message.answer(f"✏️ Напишите ответ пользователю {u}:")
    await x.answer()

@d.message(Command("add_balance"))
async def ab(m: M):
    if m.from_user.id != A: return
    p = m.text.split(maxsplit=2)
    if len(p) < 3: await m.answer("/add_balance id сумма"); return
    try: u = int(p[1]); s = int(p[2])
    except: await m.answer("Нужны числа"); return
    q.execute("INSERT OR IGNORE INTO u(user_id) VALUES(?)", (u,))
    q.execute("UPDATE u SET balance=balance+? WHERE user_id=?", (s, u)); cn.commit()
    await m.answer(f"✅ Начислено {s}$ → {u}")
    try: await b.send_message(u, f"💰 Вам начислено {s}$", parse_mode="HTML")
    except: pass

@d.message(Command("stats"))
async def sts(m: M):
    if m.from_user.id != A: return
    reg(m)
    u = q.execute("SELECT COUNT(*) FROM u").fetchone()[0]
    a = q.execute("SELECT COUNT(*) FROM a").fetchone()[0]
    w = q.execute("SELECT COUNT(*) FROM wd").fetchone()[0]
    bl = q.execute("SELECT COALESCE(SUM(balance),0) FROM u").fetchone()[0]
    await m.answer(f"📊 <b>Статистика приемки Милкиса</b>\n\n👥 Пользователей: {u}\n📋 Заявок: {a}\n💸 Выводов: {w}\n💰 Баланс: {bl}$", parse_mode="HTML")

@d.message(Command("orders"))
async def ors(m: M):
    if m.from_user.id != A: return
    r = q.execute("SELECT id,data,status FROM a ORDER BY id DESC LIMIT 15").fetchall()
    await m.answer("\n".join(f"#{i} {s} {x[:40]}" for i, x, s in r) or "Заявок нет")

@d.message(Command("users"))
async def us(m: M):
    if m.from_user.id != A: return
    r = q.execute("SELECT user_id,name,balance FROM u ORDER BY user_id DESC LIMIT 20").fetchall()
    await m.answer("\n".join(f"{i} {n} {bl}$" for i, n, bl in r) or "Пусто")

@d.message(Command("add_offer"))
async def aof(m: M):
    if m.from_user.id != A: return
    p = m.text.split(maxsplit=1)
    if len(p) < 2 or "|" not in p[1]: await m.answer("/add_offer Название | Цена | Инфо"); return
    f = [x.strip() for x in p[1].split("|")]
    q.execute("INSERT INTO o(title,price,info) VALUES(?,?,?)", (f[0], f[1] if len(f)>1 else "0$", f[2] if len(f)>2 else "")); cn.commit()
    await m.answer("✅ Оффер добавлен")

@d.message(Command("export"))
async def exp(m: M):
    if m.from_user.id != A: return
    out = io.StringIO(); w = csv.writer(out)
    q.execute("SELECT user_id,name,username,balance FROM u")
    w.writerow(["USERS"]); w.writerow(["id","name","username","balance"])
    for r in q.fetchall(): w.writerow(r)
    q.execute("SELECT id,user_id,data,status,created FROM a")
    w.writerow([]); w.writerow(["APPS"])
    for r in q.fetchall(): w.writerow(r)
    q.execute("SELECT id,user_id,amount,address,status,created FROM wd")
    w.writerow([]); w.writerow(["WITHDRAWALS"])
    for r in q.fetchall(): w.writerow(r)
    out.seek(0)
    await m.answer_document(BF(out.getvalue().encode(), filename="bot_export.csv"), caption="📦 База")

@d.message(Command("broadcast_photo"))
async def bcp(m: M):
    if m.from_user.id != A: return
    d.bc = True
    await m.answer("🖼 Пришлите фото с подписью для рассылки всем:")

@d.message(Command("setphoto"))
async def sp(m: M):
    if m.from_user.id != A: return
    p = m.text.split(maxsplit=2)
    if len(p) < 3: await m.answer("Формат: /setphoto key URL\nКлючи: " + ", ".join(D.keys())); return
    if p[1] not in D: await m.answer("Ключи: " + ", ".join(D.keys())); return
    q.execute("INSERT OR REPLACE INTO s(k,v) VALUES(?,?)", (p[1], p[2])); cn.commit()
    await m.answer(f"✅ Картинка «{p[1]}» обновлена")

@d.message(F.photo | F.text)
async def am(m: M):
    reg(m)
    if (m.text or "").startswith("/"): return
    uid = m.from_user.id
    t = m.text or m.caption or ""

    if uid == A and getattr(d, "bc", False):
        d.bc = False
        pid = m.photo[-1].file_id if m.photo else ""
        if not pid: await m.answer("❌ Нужно фото"); return
        cap = m.caption or ""
        q.execute("SELECT user_id FROM u"); us = [r[0] for r in q.fetchall()]
        ok = fail = 0
        for u in us:
            try: await b.send_photo(u, pid, caption=cap, parse_mode="HTML"); ok += 1; await asyncio.sleep(0.05)
            except: fail += 1
        await m.answer(f"✅ Доставлено: {ok}, ошибок: {fail}")
        return

    rt = getattr(d, "rt", {})
    if uid == A and uid in rt:
        tg = rt.pop(uid)
        try: await b.send_message(tg, f"💬 <b>Ответ поддержки:</b>\n{t}", parse_mode="HTML"); await m.answer("✅ Отправлено")
        except Exception as e: await m.answer(f"❌ {e}")
        return

    if getattr(d, "wm", {}).get(uid):
        d.wm.pop(uid, None)
        if len(t) == 34 and t.startswith("T"):
            q.execute("INSERT OR REPLACE INTO w(user_id,address) VALUES(?,?)", (uid, t)); cn.commit()
            await m.answer(f"✅ Кошелёк привязан:\n<code>{t}</code>", parse_mode="HTML")
        else: await m.answer("❌ Неверный адрес (нужно T..., 34 символа)")
        return

    if getattr(d, "dm", {}).get(uid):
        d.dm.pop(uid, None)
        try: amt = int(t)
        except: await m.answer("❌ Введите число"); return
        bal = q.execute("SELECT balance FROM u WHERE user_id=?", (uid,)).fetchone()
        bal = bal[0] if bal else 0
        if amt <= 0 or amt > bal: await m.answer(f"❌ Недостаточно. Доступно: {bal}$"); return
        w = q.execute("SELECT address FROM w WHERE user_id=?", (uid,)).fetchone()[0]
        q.execute("INSERT INTO wd(user_id,amount,address,created) VALUES(?,?,?,?)", (uid, amt, w, nw()))
        wid = q.lastrowid
        q.execute("UPDATE u SET balance=balance-? WHERE user_id=?", (amt, uid)); cn.commit()
        await m.answer(f"✅ Заявка на вывод #{wid} создана!")
        await b.send_message(A, f"💸 <b>Вывод #{wid}</b>\nID: {uid}\nСумма: {amt}$\nКошелёк: <code>{w}</code>", reply_markup=wkb(wid), parse_mode="HTML")
        return

    if uid != A and getattr(d, "sup", {}).get(uid):
        d.sup.pop(uid, None)
        await m.answer("✅ Отправлено в поддержку")
        await b.send_message(A, f"💬 <b>Поддержка</b>\n{m.from_user.full_name} (ID {uid}):\n{t}", reply_markup=skb(uid), parse_mode="HTML")
        return

    pen = getattr(d, "pen", {})
    if not pen.get(uid): return
    pen.pop(uid, None)
    p = m.photo[-1].file_id if m.photo else ""
    q.execute("INSERT INTO a(user_id,data,created,photo) VALUES(?,?,?,?)", (uid, t, nw(), p))
    aid = q.lastrowid; cn.commit()
    await m.answer(f"✅ Заявка #{aid} принята!")
    if p: await b.send_photo(A, p, caption=f"🔔 Заявка #{aid}\n{m.from_user.full_name} (ID {uid})\n📝 {t}", reply_markup=okb(aid), parse_mode="HTML")
    else: await b.send_message(A, f"🔔 Заявка #{aid}\n{m.from_user.full_name} (ID {uid})\n📝 {t}", reply_markup=okb(aid), parse_mode="HTML")

app = Flask(__name__)

@app.route("/")
def hl(): return "ok"

def rf(): app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

async def mn():
    print("Бот запущен...")
    threading.Thread(target=rf, daemon=True).start()
    await d.start_polling(b)

if __name__ == "__main__": asyncio.run(mn())
