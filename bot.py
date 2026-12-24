import os, sqlite3, asyncio, threading, csv, io
from datetime import datetime
from flask import Flask
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup as IK, InlineKeyboardButton as IB, ReplyKeyboardMarkup as RK, KeyboardButton as KB, BufferedInputFile

T = "9297937976:AAHijJrbnwZunHLFNH4IB8kNpk3sst9Xkj4"
A = 1103932791
bot = Bot(T)
dp = Dispatcher()
c = sqlite3.connect("bot.db", check_same_thread=False)
q = c.cursor()

q.executescript("""
CREATE TABLE IF NOT EXISTS u(user_id INTEGER PRIMARY KEY,name TEXT,username TEXT,balance INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS o(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,price TEXT,info TEXT);
CREATE TABLE IF NOT EXISTS a(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,data TEXT,status TEXT DEFAULT 'new',created TEXT,photo TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS w(user_id INTEGER PRIMARY KEY,address TEXT);
CREATE TABLE IF NOT EXISTS wd(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,amount INTEGER,address TEXT,status TEXT DEFAULT 'new',created TEXT);
CREATE TABLE IF NOT EXISTS s(k TEXT PRIMARY KEY,v TEXT);
""")
c.commit()

if q.execute("SELECT COUNT(*) FROM o").fetchone()[0] == 0:
    q.executemany("INSERT INTO o(title,price,info) VALUES(?,?,?)", [
        ("Альфа-Банк · 60$", "60$", "Номер +7 и фото"),
        ("ВТБ · 45$", "45$", "Номер +7 и фото"),
        ("Т-Банк · 80$", "80$", "Номер +7 и селфи"),
    ])
    c.commit()

D = {
    "home": "https://images.unsplash.com/photo-1554224155-8d04cb21cd6c?w=800&q=80",
    "offers": "https://images.unsplash.com/photo-1621761191319-c6fb62004040?w=800&q=80",
    "apps": "https://images.unsplash.com/photo-1450101499163-c8848c66ca85?w=800&q=80",
    "profile": "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?w=800&q=80",
    "support": "https://images.unsplash.com/photo-1521737604893-d14cc237f11d?w=800&q=80",
    "wallet": "https://images.unsplash.com/photo-1621416894569-0f39ed31d247?w=800&q=80",
}

def gi(k):
    r = q.execute("SELECT v FROM s WHERE k=?", (k,)).fetchone()
    return r[0] if r else D.get(k, D["home"])

def now(): return datetime.utcnow().strftime("%d.%m %H:%M")

async def ph(m, key, cap, k=None):
    try: await m.answer_photo(gi(key), caption=cap, reply_markup=k, parse_mode="HTML")
    except: await m.answer(cap, reply_markup=k, parse_mode="HTML")

def bt(): return RK(keyboard=[[KB(text="📲 Подключить"), KB(text="📋 Заявки"), KB(text="👤 Профиль")], [KB(text="💬 Поддержка"), KB(text="🏠 Главная")]], resize_keyboard=True)
def mk(): return IK(inline_keyboard=[[IB(text="📲 Подключить", callback_data="o"), IB(text="📋 Заявки", callback_data="a")], [IB(text="👤 Профиль", callback_data="p")], [IB(text="💬 Поддержка", callback_data="s")]])
def okb(i): return IK(inline_keyboard=[[IB(text="✅", callback_data="ok:"+str(i)), IB(text="❌", callback_data="no:"+str(i))]])
def wkb(i): return IK(inline_keyboard=[[IB(text="✅ Выплачено", callback_data="wok:"+str(i)), IB(text="❌", callback_data="wno:"+str(i))]])
def skb(u): return IK(inline_keyboard=[[IB(text="↩️ Ответить", callback_data="r:"+str(u))]])

@dp.message(CommandStart())
async def st(m):
    q.execute("INSERT OR IGNORE INTO u(user_id,name,username) VALUES(?,?,?)", (m.from_user.id, m.from_user.full_name, m.from_user.username or ""))
    c.commit()
    await ph(m, "home", "🏠 <b>Главная</b>\n\nДобро пожаловать!", bt())
    await m.answer("Выберите действие 👇", reply_markup=mk())

@dp.message(F.text == "🏠 Главная")
async def hm(m): await ph(m, "home", "🏠 <b>Главная</b>", mk())

@dp.message(F.text == "👤 Профиль")
async def pr(m): await prof(m.from_user.id, m)

async def prof(uid, m):
    r = q.execute("SELECT balance FROM u WHERE user_id=?", (uid,)).fetchone() or (0,)
    x = q.execute("SELECT address FROM w WHERE user_id=?", (uid,)).fetchone()
    wb = "💳 "+x[0][:6]+"..."+x[0][-4:] if x else "💳 Привязать кошелёк"
    k = IK(inline_keyboard=[[IB(text=wb, callback_data="b")], [IB(text="↗️ Вывести · TRC20", callback_data="wd")]])
    await ph(m, "profile", "👤 <b>Профиль</b>\n\nДоступно: <b>"+str(r[0])+"$</b>", k)

@dp.message(F.text == "📲 Подключить")
async def of(m): await offers(m)

async def offers(m):
    r = q.execute("SELECT id,title,price FROM o").fetchall()
    k = IK(inline_keyboard=[[IB(text=t+" — "+p, callback_data="off:"+str(i))] for i, t, p in r])
    await ph(m, "offers", "📂 <b>Предложения</b>", k)

@dp.message(F.text == "📋 Заявки")
async def ap(m): await apps(m.from_user.id, m)

async def apps(uid, m):
    r = q.execute("SELECT id,status,data FROM a WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()
    t = "📋 <b>Мои заявки</b>\n\n" + ("\n".join("#"+str(i)+" — "+s+"\n"+d[:40] for i, s, d in r) if r else "Пока нет.")
    await ph(m, "apps", t)

@dp.message(F.text == "💬 Поддержка")
async def su(m): await supp(m.from_user.id, m)

async def supp(uid, m):
    dp.sup = getattr(dp, "sup", {})
    dp.sup[uid] = True
    await ph(m, "support", "💬 <b>Поддержка</b>\n\nНапишите вопрос одним сообщением.")

@dp.callback_query(F.data == "o")
async def co(x): await offers(x.message); await x.answer()
@dp.callback_query(F.data == "p")
async def cp(x): await prof(x.from_user.id, x.message); await x.answer()
@dp.callback_query(F.data == "a")
async def ca(x): await apps(x.from_user.id, x.message); await x.answer()
@dp.callback_query(F.data == "s")
async def cs(x): await supp(x.from_user.id, x.message); await x.answer()

@dp.callback_query(F.data.startswith("off:"))
async def cof(x):
    oid = int(x.data.split(":")[1])
    t, p, i = q.execute("SELECT title,price,info FROM o WHERE id=?", (oid,)).fetchone()
    k = IK(inline_keyboard=[[IB(text="📲 Подключить", callback_data="go:"+str(oid))]])
    await ph(x.message, "offers", "<b>"+t+"</b>\n💰 "+p+"\n📝 "+i, k)
    await x.answer()

@dp.callback_query(F.data.startswith("go:"))
async def cg(x):
    dp.pen = getattr(dp, "pen", {})
    dp.pen[x.from_user.id] = True
    await x.message.answer("📝 Отправьте данные заявки одним сообщением.")
    await x.answer()

@dp.callback_query(F.data == "b")
async def cb(x):
    dp.wm = getattr(dp, "wm", {})
    dp.wm[x.from_user.id] = True
    await x.message.answer("💳 Отправьте TRC20 адрес USDT (T..., 34 символа).")
    await x.answer()

@dp.callback_query(F.data == "wd")
async def cw(x):
    uid = x.from_user.id
    if not q.execute("SELECT address FROM w WHERE user_id=?", (uid,)).fetchone():
        await x.answer("Сначала привяжите кошелёк!", show_alert=True); return
    bal = q.execute("SELECT balance FROM u WHERE user_id=?", (uid,)).fetchone()
    bal = bal[0] if bal else 0
    if bal <= 0: await x.answer("Нет средств", show_alert=True); return
    dp.dm = getattr(dp, "dm", {})
    dp.dm[uid] = True
    await x.message.answer("↗️ Доступно: "+str(bal)+"$\nОтправьте сумму числом:")
    await x.answer()

@dp.callback_query(F.data.startswith("ok:"))
async def cok(x):
    i = int(x.data.split(":")[1])
    q.execute("UPDATE a SET status='approved' WHERE id=?", (i,))
    r = q.execute("SELECT user_id FROM a WHERE id=?", (i,)).fetchone()
    c.commit()
    if r:
        try: await bot.send_message(r[0], "✅ Заявка #"+str(i)+" одобрена!")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("✅")

@dp.callback_query(F.data.startswith("no:"))
async def cno(x):
    i = int(x.data.split(":")[1])
    q.execute("UPDATE a SET status='rejected' WHERE id=?", (i,))
    r = q.execute("SELECT user_id FROM a WHERE id=?", (i,)).fetchone()
    c.commit()
    if r:
        try: await bot.send_message(r[0], "❌ Заявка #"+str(i)+" отклонена.")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("❌")

@dp.callback_query(F.data.startswith("wok:"))
async def cwok(x):
    i = int(x.data.split(":")[1])
    r = q.execute("SELECT user_id,amount FROM wd WHERE id=?", (i,)).fetchone()
    if r:
        q.execute("UPDATE wd SET status='paid' WHERE id=?", (i,)); c.commit()
        try: await bot.send_message(r[0], "✅ Вывод #"+str(i)+" на "+str(r[1])+"$ одобрен!")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("✅")

@dp.callback_query(F.data.startswith("wno:"))
async def cwno(x):
    i = int(x.data.split(":")[1])
    r = q.execute("SELECT user_id,amount FROM wd WHERE id=?", (i,)).fetchone()
    if r:
        q.execute("UPDATE wd SET status='rejected' WHERE id=?", (i,))
        q.execute("UPDATE u SET balance=balance+? WHERE user_id=?", (r[1], r[0])); c.commit()
        try: await bot.send_message(r[0], "❌ Вывод #"+str(i)+" отклонён. "+str(r[1])+"$ возвращены.")
        except: pass
    await x.message.edit_reply_markup(reply_markup=None); await x.answer("❌")

@dp.callback_query(F.data.startswith("r:"))
async def cr(x):
    u = int(x.data.split(":")[1])
    dp.rt = getattr(dp, "rt", {}); dp.rt[A] = u
    await x.message.answer("✏️ Ответ пользователю "+str(u)+":")
    await x.answer()

@dp.message(Command("add_balance"))
async def ab(m):
    if m.from_user.id != A: return
    p = m.text.split(maxsplit=2)
    if len(p) < 3: await m.answer("/add_balance id сумма"); return
    try: u = int(p[1]); s = int(p[2])
    except: await m.answer("Числа"); return
    q.execute("INSERT OR IGNORE INTO u(user_id) VALUES(?)", (u,))
    q.execute("UPDATE u SET balance=balance+? WHERE user_id=?", (s, u)); c.commit()
    await m.answer("✅ "+str(s)+"$ → "+str(u))
    try: await bot.send_message(u, "💰 Начислено "+str(s)+"$")
    except: pass

@dp.message(Command("stats"))
async def sts(m):
    if m.from_user.id != A: return
    u = q.execute("SELECT COUNT(*) FROM u").fetchone()[0]
    a = q.execute("SELECT COUNT(*) FROM a").fetchone()[0]
    w = q.execute("SELECT COUNT(*) FROM wd").fetchone()[0]
    bal = q.execute("SELECT COALESCE(SUM(balance),0) FROM u").fetchone()[0]
    await m.answer("📊 Пользователей: "+str(u)+"\n📋 Заявок: "+str(a)+"\n💸 Выводов: "+str(w)+"\n💰 Баланс: "+str(bal)+"$")

@dp.message(Command("orders"))
async def ors(m):
    if m.from_user.id != A: return
    r = q.execute("SELECT id,data,status FROM a ORDER BY id DESC LIMIT 15").fetchall()
    await m.answer("\n".join("#"+str(i)+" "+s+" "+d[:40] for i, d, s in r) or "Нет")

@dp.message(Command("users"))
async def us(m):
    if m.from_user.id != A: return
    r = q.execute("SELECT user_id,name,balance FROM u ORDER BY user_id DESC LIMIT 20").fetchall()
    await m.answer("\n".join(str(i)+" "+str(n)+" "+str(b)+"$" for i, n, b in r) or "Нет")

@dp.message(Command("export"))
async def exp(m):
    if m.from_user.id != A: return
    out = io.StringIO(); w = csv.writer(out)
    q.execute("SELECT user_id,name,username,balance FROM u")
    w.writerow(["USERS"]); w.writerow(["id","name","username","balance"])
    for r in q.fetchall(): w.writerow(r)
    q.execute("SELECT id,user_id,data,status,created FROM a")
    w.writerow([]); w.writerow(["APPS"]); w.writerow(["id","user_id","data","status","created"])
    for r in q.fetchall(): w.writerow(r)
    q.execute("SELECT id,user_id,amount,address,status,created FROM wd")
    w.writerow([]); w.writerow(["WITHDRAWALS"]); w.writerow(["id","user_id","amount","address","status","created"])
    for r in q.fetchall(): w.writerow(r)
    out.seek(0)
    await m.answer_document(BufferedInputFile(out.getvalue().encode(), filename="bot_export.csv"), caption="📦 Экспорт базы")

@dp.message(Command("broadcast_photo"))
async def bcp(m):
    if m.from_user.id != A: return
    dp.bc = True
    await m.answer("🖼 Отправьте фото с подписью для рассылки всем пользователям.")

@dp.message(Command("setphoto"))
async def sp(m):
    if m.from_user.id != A: return
    p = m.text.split(maxsplit=2)
    if len(p) < 3:
        await m.answer("Формат: <code>/setphoto key URL</code>\nКлючи: "+", ".join(D.keys()), parse_mode="HTML")
        return
    k, url = p[1], p[2]
    if k not in D: await m.answer("Неизвестный ключ. Доступно: "+", ".join(D.keys())); return
    q.execute("INSERT OR REPLACE INTO s(k,v) VALUES(?,?)", (k, url)); c.commit()
    await m.answer("✅ Фото «"+k+"» обновлено.")

@dp.message(F.photo | F.text)
async def am(m):
    if (m.text or "").startswith("/"): return
    uid = m.from_user.id
    t = m.text or m.caption or ""

    if uid == A and getattr(dp, "bc", False):
        dp.bc = False
        pid = m.photo[-1].file_id if m.photo else ""
        if not pid: await m.answer("❌ Нужно фото"); return
        cap = m.caption or ""
        q.execute("SELECT user_id FROM u"); us = [r[0] for r in q.fetchall()]
        ok = fail = 0
        for u in us:
            try:
                await bot.send_photo(u, pid, caption=cap, parse_mode="HTML")
                ok += 1; await asyncio.sleep(0.05)
            except: fail += 1
        await m.answer("✅ Рассылка: "+str(ok)+" доставлено, "+str(fail)+" ошибок")
        return

    rt = getattr(dp, "rt", {})
    if uid == A and uid in rt:
        tg = rt.pop(uid)
        try: await bot.send_message(tg, "💬 Ответ поддержки:\n"+t); await m.answer("✅ Отправлено")
        except Exception as e: await m.answer("❌ "+str(e))
        return

    if getattr(dp, "wm", {}).get(uid):
        dp.wm.pop(uid, None)
        if len(t) == 34 and t.startswith("T"):
            q.execute("INSERT OR REPLACE INTO w(user_id,address) VALUES(?,?)", (uid, t)); c.commit()
            await m.answer("✅ Кошелёк привязан:\n"+t)
        else: await m.answer("❌ Неверный адрес")
        return

    if getattr(dp, "dm", {}).get(uid):
        dp.dm.pop(uid, None)
        try: amt = int(t)
        except: await m.answer("❌ Число"); return
        bal = q.execute("SELECT balance FROM u WHERE user_id=?", (uid,)).fetchone()
        bal = bal[0] if bal else 0
        if amt <= 0 or amt > bal: await m.answer("❌ Недостаточно. Доступно: "+str(bal)+"$"); return
        w = q.execute("SELECT address FROM w WHERE user_id=?", (uid,)).fetchone()[0]
        q.execute("INSERT INTO wd(user_id,amount,address,created) VALUES(?,?,?,?)", (uid, amt, w, now()))
        wid = q.lastrowid
        q.execute("UPDATE u SET balance=balance-? WHERE user_id=?", (amt, uid)); c.commit()
        await m.answer("✅ Заявка на вывод #"+str(wid)+" создана!")
        await bot.send_message(A, "💸 Вывод #"+str(wid)+"\nID: "+str(uid)+"\nСумма: "+str(amt)+"$\nКошелёк: "+w, reply_markup=wkb(wid))
        return

    if uid != A and getattr(dp, "sup", {}).get(uid):
        dp.sup.pop(uid, None)
        await m.answer("✅ Отправлено в поддержку.")
        await bot.send_message(A, "💬 Поддержка от "+m.from_user.full_name+" (ID "+str(uid)+"):\n"+t, reply_markup=skb(uid))
        return

    pen = getattr(dp, "pen", {})
    if not pen.get(uid): return
    pen.pop(uid, None)
    p = m.photo[-1].file_id if m.photo else ""
    q.execute("INSERT INTO a(user_id,data,created,photo) VALUES(?,?,?,?)", (uid, t, now(), p))
    aid = q.lastrowid; c.commit()
    await m.answer("✅ Заявка #"+str(aid)+" принята!")
    if p: await bot.send_photo(A, p, caption="🔔 Заявка #"+str(aid)+"\n"+m.from_user.full_name+" (ID "+str(uid)+")\n📝 "+t, reply_markup=okb(aid))
    else: await bot.send_message(A, "🔔 Заявка #"+str(aid)+"\n"+m.from_user.full_name+" (ID "+str(uid)+")\n📝 "+t, reply_markup=okb(aid))

app = Flask(__name__)

@app.route("/")
def hl(): return "ok"

def rf(): app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))

async def mn():
    print("Бот запущен...")
    threading.Thread(target=rf, daemon=True).start()
    await dp.start_polling(bot)

if __name__ == "__main__": asyncio.run(mn())
