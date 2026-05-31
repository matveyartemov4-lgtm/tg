import telebot
from telebot import types
import random
import string
import requests
import threading
import time
import sqlite3

# --- 1. НАСТРОЙКИ ---
TOKEN = '8932397702:AAFUOGZpBMh2HQ6BvmmNsPIUCzzQYiNHEfs'
bot = telebot.TeleBot(TOKEN)

PROXIES = []# Сюда можно добавить прокси, если понадобится

user_data = {}

# --- БАЗА ДАННЫХ ДЛЯ ИСТОРИИ ---
conn = sqlite3.connect('usernames_history.db', check_same_thread=False)
cursor = conn.cursor()
cursor.execute('''
    CREATE TABLE IF NOT EXISTS history (
        chat_id INTEGER,
        username TEXT
    )
''')
conn.commit()

def save_to_history(chat_id, username):
    cursor.execute('INSERT INTO history (chat_id, username) VALUES (?, ?)', (chat_id, username))
    conn.commit()

def get_history(chat_id):
    cursor.execute('SELECT username FROM history WHERE chat_id = ?', (chat_id,))
    rows = cursor.fetchall()
    return [row[0] for row in rows]

# --- ЛОГИКА ПРОВЕРКИ И ГЕНЕРАЦИИ ---
def get_random_proxy():
    if not PROXIES:
        return None
    proxy = random.choice(PROXIES)
    return {"http": proxy, "https": proxy}

def check_username(username):
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
    proxies = get_random_proxy()
    
    url_tme = f"https://t.me/{username}"
    try:
        res_tme = requests.get(url_tme, headers=headers, proxies=proxies, timeout=5)
        if '<div class="tgme_page_title"' in res_tme.text or '<div class="tgme_page_extra"' in res_tme.text:
            return False 
    except Exception:
        return False

    url_frag = f"https://fragment.com/username/{username}"
    try:
        res_frag = requests.get(url_frag, headers=headers, proxies=proxies, timeout=5)
        html = res_frag.text
        fragment_keywords = ['tm-status-avail', 'tm-status-active', 'tm-status-taken', 'Put up for auction']
        if any(keyword in html for keyword in fragment_keywords):
            return False 
    except Exception:
        return False

    return True

def generate_random(length, use_digits):
    chars = string.ascii_lowercase + (string.digits if use_digits else '')
    first_char = random.choice(string.ascii_lowercase)
    return first_char + ''.join(random.choice(chars) for _ in range(length - 1))

def generate_readable(length):
    vowels = "aeiou"
    consonants = "bcdfghjklmnpqrstvwxyz"
    word = ""
    start_with_consonant = random.choice([True, False])
    for i in range(length):
        if (i % 2 == 0 and start_with_consonant) or (i % 2 != 0 and not start_with_consonant):
            word += random.choice(consonants)
        else:
            word += random.choice(vowels)
    return word

def generate_by_mask(mask):
    extra_len = random.randint(1, 3)
    chars = string.ascii_lowercase + string.digits
    extra = ''.join(random.choice(chars) for _ in range(extra_len))
    if random.choice([True, False]) and mask[0].isalpha():
        return extra + mask
    return mask + extra

# --- ФОНОВЫЙ ПОТОК ПОИСКА ---
def search_process(chat_id, mode):
    bot.send_message(chat_id, "🔍 Поиск запущен! Я сообщу, когда найду свободный юзернейм.")
    
    failed_attempts = 0 # Счетчик попыток сгенерировать уникальное имя
    
    while user_data.get(chat_id, {}).get('searching', False):
        # Генерация в зависимости от режима
        if mode == 'random':
            length = user_data[chat_id]['length']
            use_digits = user_data[chat_id]['use_digits']
            username = generate_random(length, use_digits)
        elif mode == 'readable':
            length = user_data[chat_id]['length']
            username = generate_readable(length)
        elif mode == 'mask':
            mask = user_data[chat_id]['mask']
            username = generate_by_mask(mask)
            
        # Проверка на повторы (если юзернейм уже проверялся)
        if username in user_data[chat_id]['checked']:
            failed_attempts += 1
            # Защита от бесконечного цикла, если варианты исчерпаны
            if failed_attempts > 100:
                bot.send_message(chat_id, "⚠️ **Внимание:** Все возможные комбинации для этих настроек проверены. Поиск остановлен.", parse_mode='Markdown')
                user_data[chat_id]['searching'] = False
                break
            continue # Пропускаем и генерируем новый, не делая паузу
            
        # Сбрасываем счетчик неудач и добавляем юзернейм в память
        failed_attempts = 0
        user_data[chat_id]['checked'].add(username)
        
        is_free = check_username(username)
        
        if is_free:
            markup = types.InlineKeyboardMarkup(row_width=1)
            btn_save = types.InlineKeyboardButton("💾 Сохранить в находки", callback_data=f"save_{username}")
            btn_stop = types.InlineKeyboardButton("🛑 Остановить поиск", callback_data="stop_search")
            markup.add(btn_save, btn_stop)
            
            success_text = f"🔑 **НАЙДЕН СВОБОДНЫЙ ЮЗЕРНЕЙМ!** 🎯\n\n👉 @{username}\n\n*Успей занять, пока он свободен!*"
            
            bot.send_message(chat_id, success_text, parse_mode='Markdown', reply_markup=markup)
            time.sleep(2) 
            
        time.sleep(0.5)

# --- ОБРАБОТЧИК СОХРАНЕНИЯ В НАХОДКИ ---
@bot.callback_query_handler(func=lambda call: call.data.startswith('save_'))
def save_found_username(call):
    chat_id = call.message.chat.id
    username = call.data.split('_')[1]
    
    history = get_history(chat_id)
    if username not in history:
        save_to_history(chat_id, username)
        bot.answer_callback_query(call.id, "✅ Успешно сохранено в находки!")
        
        markup = types.InlineKeyboardMarkup(row_width=1)
        btn_stop = types.InlineKeyboardButton("🛑 Остановить поиск", callback_data="stop_search")
        markup.add(btn_stop)
        bot.edit_message_reply_markup(chat_id=chat_id, message_id=call.message.message_id, reply_markup=markup)
    else:
        bot.answer_callback_query(call.id, "⚠️ Этот юзернейм уже есть в твоих находках!")

# --- ИНТЕРФЕЙС БОТА ---
@bot.message_handler(commands=['start'])
def send_welcome(message):
    chat_id = message.chat.id
    if chat_id in user_data:
        user_data[chat_id]['searching'] = False

    markup = types.InlineKeyboardMarkup(row_width=1)
    btn_rnd = types.InlineKeyboardButton("🎲 Случайные (настройка длины)", callback_data="menu_random")
    btn_read = types.InlineKeyboardButton("🔤 Читаемые (генератор слов)", callback_data="menu_readable")
    btn_mask = types.InlineKeyboardButton("🔍 Поиск по слову (Маска)", callback_data="menu_mask")
    btn_hist = types.InlineKeyboardButton("📂 Мои находки", callback_data="menu_history")
    markup.add(btn_rnd, btn_read, btn_mask, btn_hist)
    
    bot.send_message(chat_id, "Привет! Выбери режим поиска:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('menu_'))
def handle_menu(call):
    chat_id = call.message.chat.id
    action = call.data.split('_')[1]
    
    if action == "history":
        history = get_history(chat_id)
        if not history:
            bot.answer_callback_query(call.id, "Твоя история пока пуста.")
        else:
            bot.answer_callback_query(call.id, "Загружаю находки...")
            text = "📂 **Твои сохраненные юзернеймы:**\n\n" + "\n".join([f"@{u}" for u in history])
            bot.send_message(chat_id, text, parse_mode='Markdown')
        return

    if action == "mask":
        msg = bot.send_message(chat_id, "Введите слово (базу), к которому я буду добавлять символы (только англ. буквы, мин. 3 символа):")
        bot.register_next_step_handler(msg, process_mask_step)
        return

    # Подготавливаем базу данных пользователя для поиска
    user_data[chat_id] = {'mode': action, 'searching': False, 'checked': set()}
    
    markup = types.InlineKeyboardMarkup(row_width=3)
    markup.add(
        types.InlineKeyboardButton("5", callback_data="len_5"),
        types.InlineKeyboardButton("6", callback_data="len_6"),
        types.InlineKeyboardButton("7", callback_data="len_7")
    )
    bot.edit_message_text(chat_id=chat_id, message_id=call.message.message_id, text="Выбери длину юзернейма:", reply_markup=markup)

def process_mask_step(message):
    chat_id = message.chat.id
    mask = message.text.lower()
    
    if len(mask) < 3 or not mask.isalnum():
        bot.send_message(chat_id, "Некорректное слово. Нажмите /start и попробуйте снова.")
        return
        
    user_data[chat_id] = {'mode': 'mask', 'mask': mask, 'searching': True, 'checked': set()}
    start_search_thread(chat_id, call_msg=None, new_msg=True)

@bot.callback_query_handler(func=lambda call: call.data.startswith('len_'))
def choose_length(call):
    chat_id = call.message.chat.id
    length = int(call.data.split('_')[1])
    user_data[chat_id]['length'] = length
    
    mode = user_data[chat_id].get('mode')
    
    if mode == 'readable':
        user_data[chat_id]['searching'] = True
        start_search_thread(chat_id, call.message)
    else:
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("С цифрами", callback_data="dig_yes"),
            types.InlineKeyboardButton("Без цифр", callback_data="dig_no")
        )
        bot.edit_message_text(chat_id=chat_id, message_id=call.message.message_id, text="Использовать цифры?", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('dig_'))
def start_random_search(call):
    chat_id = call.message.chat.id
    if chat_id not in user_data:
        return
        
    user_data[chat_id]['use_digits'] = (call.data == "dig_yes")
    user_data[chat_id]['searching'] = True
    start_search_thread(chat_id, call.message)

def start_search_thread(chat_id, call_msg=None, new_msg=False):
    # Очищаем память перед новым запуском
    if 'checked' not in user_data[chat_id]:
        user_data[chat_id]['checked'] = set()
    else:
        user_data[chat_id]['checked'].clear()

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("🛑 Остановить поиск", callback_data="stop_search"))
    
    text = "Настройки сохранены. Запускаю поиск без повторов..."
    if new_msg:
        bot.send_message(chat_id, text, reply_markup=markup)
    else:
        bot.edit_message_text(chat_id=chat_id, message_id=call_msg.message_id, text=text, reply_markup=markup)
    
    mode = user_data[chat_id]['mode']
    thread = threading.Thread(target=search_process, args=(chat_id, mode))
    thread.start()

@bot.callback_query_handler(func=lambda call: call.data == "stop_search")
def stop_search(call):
    chat_id = call.message.chat.id
    if chat_id in user_data:
        user_data[chat_id]['searching'] = False
        if 'checked' in user_data[chat_id]:
            user_data[chat_id]['checked'].clear() # Очищаем память для экономии ОЗУ
    
    bot.answer_callback_query(call.id, "Останавливаю...")
    
    try:
        if call.message.text and "НАЙДЕН" in call.message.text.upper():
            bot.edit_message_reply_markup(chat_id=chat_id, message_id=call.message.message_id, reply_markup=None)
            bot.send_message(chat_id, "🛑 Поиск остановлен. Нажми /start, чтобы открыть меню.")
        else:
            bot.edit_message_text(chat_id=chat_id, message_id=call.message.message_id, text="🛑 Поиск остановлен. Нажми /start, чтобы открыть меню.")
    except Exception:
        pass

if __name__ == '__main__':
    print("Бот версии 4.0 (Защита от повторов) запущен!")
    bot.infinity_polling()
