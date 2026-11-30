import os
import time
import sqlite3
import threading
from datetime import datetime, timezone, timedelta
import requests
import telebot
from telebot import types
from bs4 import BeautifulSoup
from flask import Flask

# === НАСТРОЙКИ ВТОРОГО БОТА (НОВОСТИ И ЗАКОНОДАТЕЛЬСТВО) ===
BOT_TOKEN = "9253007211:AAFa5kxWAC6S9bQeSR2vSZD2GfccyROnFtM"
ADMIN_CHAT_IDS = [197787561]

KEYWORDS = [
    "тамож", "божхона", "bojxona", "пошлин", "ставка", "льгот", "имтиёз",
    "декларац", "вэд", "импорт", "экспорт", "груз", "транзит",
    "тариф", "сертификац", "лиценз", "постановлен", "указ", "қарор", "фармон"
]

CHECK_INTERVAL = 7200  # Проверка каждые 2 часа
MORNING_DIGEST_HOUR = 9  # Утренний дайджест в 09:30 по Ташкенту
UZ_TZ = timezone(timedelta(hours=5))

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

@app.route('/')
def home():
    return "Бот новостей таможенного законодательства Узбекистана работает 24/7!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

# === БАЗА ДАННЫХ ===
def init_db():
    conn = sqlite3.connect("customs_news.db")
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS sent_news (unique_id TEXT PRIMARY KEY)")
    cursor.execute("CREATE TABLE IF NOT EXISTS subscribers (chat_id INTEGER PRIMARY KEY)")
    for admin_id in ADMIN_CHAT_IDS:
        cursor.execute("INSERT OR IGNORE INTO subscribers (chat_id) VALUES (?)", (admin_id,))
    conn.commit()
    conn.close()

def add_subscriber(chat_id):
    conn = sqlite3.connect("customs_news.db")
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO subscribers (chat_id) VALUES (?)", (chat_id,))
    conn.commit()
    conn.close()

def get_subscribers():
    conn = sqlite3.connect("customs_news.db")
    cursor = conn.cursor()
    cursor.execute("SELECT chat_id FROM subscribers")
    users = set([row[0] for row in cursor.fetchall()])
    users.update(ADMIN_CHAT_IDS)
    conn.close()
    return list(users)

def is_sent(unique_id):
    conn = sqlite3.connect("customs_news.db")
    cursor = conn.cursor()
    cursor.execute("SELECT 1 FROM sent_news WHERE unique_id = ?", (str(unique_id),))
    res = cursor.fetchone()
    conn.close()
    return res is not None

def mark_sent(unique_id):
    conn = sqlite3.connect("customs_news.db")
    cursor = conn.cursor()
    cursor.execute("INSERT INTO sent_news (unique_id) VALUES (?)", (str(unique_id),))
    conn.commit()
    conn.close()

def send_news_alert(source, title, link):
    users = get_subscribers()
    if not users:
        return

    clean_title = (title[:350] + '...') if len(title) > 350 else title
    msg = (
        f"📰 <b>Обновление [{source}]</b>\n\n"
        f"📌 {clean_title}\n\n"
        f"🔗 <a href='{link}'>Читать полностью на сайте</a>"
    )
    for chat_id in users:
        try:
            bot.send_message(chat_id, msg, parse_mode="HTML", disable_web_page_preview=True)
            time.sleep(0.5)
        except Exception as e:
            print(f"Ошибка отправки {chat_id}: {e}")

def matches_keywords(text):
    if not text:
        return False
    text_lower = text.lower()
    return any(kw in text_lower for kw in KEYWORDS)

# === ПАРСЕРЫ НОВОСТЕЙ И ЗАКОНОДАТЕЛЬСТВА ===
NEWS_SOURCES = [
    {"name": "ГТК РУз (customs.uz - RU)", "url": "https://customs.uz", "base": "https://customs.uz", "strict": False},
    {"name": "Божхона қўмитаси (customs.uz - UZ)", "url": "https://customs.uz", "base": "https://customs.uz", "strict": False},
    {"name": "Нормативные акты ГТК", "url": "https://customs.uz", "base": "https://customs.uz", "strict": False},
    {"name": "Lex.uz (Новые документы)", "url": "https://lex.uz", "base": "https://lex.uz", "strict": True},
    {"name": "Norma.uz (ВЭД и таможня)", "url": "https://norma.uz", "base": "https://norma.uz", "strict": True}
]

def check_all_news():
    found = 0
    for src in NEWS_SOURCES:
        try:
            resp = requests.get(src["url"], headers=HEADERS, timeout=15)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for a_tag in soup.find_all("a", href=True):
                    title = a_tag.get_text(" ", strip=True)
                    href = a_tag["href"]
                    if 25 < len(title) < 400 and ("/view/" in href or "/docs/" in href or "/novoe_v_zakonodatelstve/" in href):
                        if not src["strict"] or matches_keywords(title):
                            full_link = href if href.startswith("http") else src["base"] + href
                            news_id = f"news_{src['name']}_{hash(title[:70])}"
                            if not is_sent(news_id):
                                send_news_alert(src["name"], title, full_link)
                                mark_sent(news_id)
                                found += 1
                                if found >= 10:
                                    break
        except Exception as e:
            print(f"[{src['name']}] Ошибка: {e}")
    return found

# === КЛАВИАТУРА ===
def get_keyboard():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("📰 Свежие новости сейчас", "📚 Источники")
    markup.row("ℹ️ Статус")
    return markup

@bot.message_handler(commands=['start'])
def handle_start(message):
    add_subscriber(message.chat.id)
    bot.send_message(
        message.chat.id,
        "✅ <b>Таможенный вестник Узбекистана активирован!</b>\n\n"
        "Я отслеживаю новости и приказы ГТК (customs.uz), а также новые документы по ВЭД и пошлинам на Lex.uz и Norma.uz.\n"
        "• Автопроверка каждые 2 часа\n"
        "• Утренняя сводка в <b>09:30</b> по Ташкенту",
        parse_mode="HTML",
        reply_markup=get_keyboard()
    )

@bot.message_handler(func=lambda msg: msg.text in ["/check", "📰 Свежие новости сейчас"])
def handle_check(message):
    add_subscriber(message.chat.id)
    bot.send_message(message.chat.id, "🔍 Проверяю новости ГТК РУз, Lex.uz и Norma.uz, подождите 10–15 секунд...")
    found = check_all_news()
    if found == 0:
        bot.send_message(message.chat.id, "✅ Новых публикаций пока нет. Продолжаю следить в фоновом режиме.", reply_markup=get_keyboard())
    else:
        bot.send_message(message.chat.id, f"✅ Загружено свежих новостей/документов: <b>{found}</b>.", parse_mode="HTML", reply_markup=get_keyboard())

@bot.message_handler(func=lambda msg: msg.text == "📚 Источники")
def handle_sources(message):
    sources_text = "\n".join([f"• {s['name']}" for s in NEWS_SOURCES])
    bot.send_message(
        message.chat.id,
        f"📚 <b>Отслеживаемые официальные источники:</b>\n\n{sources_text}",
        parse_mode="HTML",
        reply_markup=get_keyboard()
    )

@bot.message_handler(func=lambda msg: msg.text == "ℹ️ Статус")
def handle_status(message):
    now_uz = datetime.now(UZ_TZ).strftime("%H:%M")
    bot.send_message(
        message.chat.id,
        f"🟢 <b>Таможенный вестник работает 24/7</b>\n"
        f"🕒 Время в Ташкенте: {now_uz}\n"
        f"☀️ Утренняя проверка: 09:30\n"
        f"⏱ Фоновая проверка: каждые 2 часа",
        parse_mode="HTML",
        reply_markup=get_keyboard()
    )

# === ФОНОВЫЙ МОНИТОРИНГ ===
def monitor_loop():
    last_morning_date = None
    while True:
        users = get_subscribers()
        if users:
            now_uz = datetime.now(UZ_TZ)
            today_str = now_uz.strftime("%Y-%m-%d")
            if now_uz.hour == MORNING_DIGEST_HOUR and last_morning_date != today_str:
                found = check_all_news()
                last_morning_date = today_str
                if found > 0:
                    for chat_id in users:
                        try:
                            bot.send_message(chat_id, f"☀️ <b>Утренний обзор законодательства завершен</b> (найдено материалов: {found}).", parse_mode="HTML")
                        except Exception:
                            pass
            else:
                check_all_news()
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    init_db()
    threading.Thread(target=run_web, daemon=True).start()
    threading.Thread(target=monitor_loop, daemon=True).start()
    print("Бот новостей таможни запущен!")
    bot.infinity_polling()
