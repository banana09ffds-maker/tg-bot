import os
import asyncio
import threading
import requests
from flask import Flask
from handlers import bot, dp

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
        threading.Event().wait(300)


def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)


async def main():
    print("Бот запущен...")
    threading.Thread(target=run_flask, daemon=True).start()
    threading.Thread(target=self_ping, daemon=True).start()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
