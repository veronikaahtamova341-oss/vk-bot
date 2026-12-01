import os
import time
import re
import logging
logging.basicConfig(level=logging.INFO)
from vk_api import VkApi
from vk_api.longpoll import VkLongPoll, VkEventType
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")
    def log_message(self, *args):
        pass

def run_health_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), HealthHandler).serve_forever()

threading.Thread(target=run_health_server, daemon=True).start()


# --- НАСТРОЙКИ ---
TOKEN = os.getenv("VK_TOKEN")
if not TOKEN:
    raise ValueError("Не найден VK_TOKEN в переменных окружения!")

MENU = (
    "🧘 Что хочешь сделать?\n"
    "1. «земля» — заземление (5-4-3-2-1)\n"
    "2. «дыхание» — техника 4-4-6\n"
    "3. «выгорание» — быстрая самопроверка\n"
    "4. «дневник» — записать состояние\n"
    "5. «поговорить» — просто выговориться"
)

CRISIS_WORDS = ["помогите", "не могу", "хочу умереть", "всё плохо", "сдаюсь"]

SUPPORT_WORDS = ["плохо", "грустно", "тяжело", "устала", "устал", "больно",
    "тоскливо", "одиноко", "страшно", "тревожно", "нет сил", "плачу"]


# --- ИНИЦИАЛИЗАЦИЯ ---
vk_session = VkApi(token=TOKEN)
vk = vk_session.get_api()
longpoll = VkLongPoll(vk_session)

user_states = {}

def send(user_id, message):
    try:
        vk.messages.send(
            user_id=user_id,
            message=message,
            random_id=int(time.time() * 1000)
        )
    except Exception as e:
        logging.error(f"Ошибка отправки сообщения: {e}")

# --- ОСНОВНОЙ ЦИКЛ ---
logging.info("Бот запущен...")

while True:
    try:
        for event in longpoll.listen():
            if event.type == VkEventType.MESSAGE_NEW and event.to_me:
                user_id = event.user_id
                text = (event.text or "").lower().strip()

                # Земля: пользователь ответил что угодно — техника завершена
                if user_states.get(user_id) == "техника":
                    user_states.pop(user_id, None)
                    send(user_id, (
                        "Спасибо, что назвал(а). Ты молодец, что вернулся(ась) "
                        "в «здесь и сейчас».\n\nЕсли хочешь ещё что-то — вот меню:\n\n" + MENU
                    ))
                    continue

                # Дыхание: ждём «да»
                if user_states.get(user_id) == "breathing":
                    if text in ("да", "готов", "давай", "ок"):
                        user_states.pop(user_id, None)
                        send(user_id, (
                            "Отлично. Начинаем:\n"
                            "Вдох на 4 секунды...\n"
                            "Задержка на 4 секунды...\n"
                            "Выдох на 6 секунд...\n\n"
                            "Повтори цикл 3 раза. Когда закончишь — напиши «меню»."
                        ))
                    else:
                        send(user_id, "Напиши «да», если готов начать, или «меню», если передумал.")
                    continue

                # Дневник, шаг 2: ждём слово
                if isinstance(user_states.get(user_id), dict) and user_states[user_id].get("mode") == "diary_step2":
                    energy = user_states[user_id]["energy"]
                    user_states.pop(user_id, None)
                    send(user_id, (
                        f"Энергия: {energy}, нагрузка: «{text}». Спасибо, что зафиксировал(а).\n\n"
                        "Напиши «меню», если хочешь технику."
                    ))
                    continue

                # Кризисные слова
                if any(w in text for w in CRISIS_WORDS):
                    send(user_id, (
                        "Мне очень жаль, что тебе сейчас тяжело. Пожалуйста, "
                        "позвони на бесплатную линию психологической поддержки: "
                        "8-800-2000-122. Там точно помогут."
                    ))
                    continue

                # Слова поддержки
                if any(w in text for w in SUPPORT_WORDS):
                    send(user_id, (
                        "Я понимаю тебя. Спасибо, что сказал(а) об этом.\n\n"
                        "Если хочешь, можем немного прийти в себя:\n\n" + MENU
                    ))
                    continue

                # Меню
                if text == "меню":
                    send(user_id, MENU)
                    continue

                # Числа: дневник и тест на выгорание
                try:
                    score = float(text.replace(',', '.'))
                    if 1 <= score <= 10:
                        if user_states.get(user_id) == "diary":
                            user_states[user_id] = {"mode": "diary_step2", "energy": int(score)}
                            send(user_id, f"Энергия: {int(score)}. А теперь одним словом — что вымотало больше всего?")
                            continue

                        state = user_states.get(user_id)
                        if not (isinstance(state, dict) and state.get("mode") == "burnout_test"):
                            user_states[user_id] = {"mode": "burnout_test", "answers": []}

                        user_states[user_id]["answers"].append(score)
                        count = len(user_states[user_id]["answers"])

                        if count < 3:
                            send(user_id, f"Принял: {score}. Осталось ответов: {3 - count}. Пиши следующее число или «меню».")
                        else:
                            total = sum(user_states[user_id]["answers"])
                            user_states.pop(user_id, None)
                            if total >= 12:
                                send(user_id, f"Сумма: {total}. Сигнал отнестись к себе внимательнее — это не диагноз, а повод для отдыха и разговора со специалистом. Напиши «меню».")
                            else:
                                send(user_id, f"Сумма: {total}. Нагрузка пока в норме, но отдых важен. Напиши «меню», если хочешь технику.")
                        continue
                except ValueError:
                    pass

                # Приветствия
                if text in ("начать", "привет", "здравствуй", "здравствуйте", "хай") or text == "":
                    send(user_id, (
                        "Привет! Я — тихий уголок, где можно передохнуть.\n\n"
                        f"{MENU}"
                    ))
                    continue

                if text == "дыхание":
                    user_states[user_id] = "breathing"
                    send(user_id, (
                        "Давай замедлимся. 4 секунды вдох — задержка на 4 — "
                        "выдох на 6.\n\nНачнём? Напиши «да», если готов."
                    ))

                elif text == "земля":
                    user_states[user_id] = "техника"
                    send(user_id, (
                        "Назови про себя:\n"
                        "5 предметов, которые видишь\n"
                        "4 звука, которые слышишь\n"
                        "3 ощущения в теле\n"
                        "2 запаха\n"
                        "1 вещь, за которую ты благодарен себе сегодня."
                    ))

                elif text == "выгорание":
                    send(user_id, (
                        "Ответь числом от 1 до 5 на три вопроса:\n\n"
                        "1. Насколько часто у тебя чувство опустошённости к вечеру?\n"
                        "2. Насколько часто работа/учёба отнимает силы?\n"
                        "3. Как часто ты не интересуешься тем, что раньше радовало?\n\n"
                        "Сумма 12 и выше — сигнал отнестись к себе внимательнее. "
                        "Это не диагноз, а повод для отдыха и разговора со специалистом."
                    ))

                elif text == "дневник":
                    user_states[user_id] = "diary"
                    send(user_id, (
                        "Как энергия сейчас — от 1 до 10? Напиши число."
                    ))

                elif text == "поговорить":
                    send(user_id, "Я рядом и слушаю. Расскажи, что происходит, — своими словами.")

                else:
                    send(user_id, (
                        "Я рядом и слушаю. Расскажи, что происходит, — "
                        "своими словами. Если захочешь вернуться к техникам — напиши «меню»."
                    ))

    except Exception as e:
        logging.exception(f"Loop crashed: {e} - restart in 10 sec")
        time.sleep(10)
