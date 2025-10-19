# main.py — стабильный Streamlit фронтенд для Aman
import time
import hashlib
import requests
import streamlit as st
from streamlit_mic_recorder import mic_recorder

# ===================== БАЗОВЫЕ НАСТРОЙКИ =====================
st.set_page_config(page_title="Aman Assistant", page_icon="🤖", layout="wide")

BACKEND_BASE_URL = "http://127.0.0.1:8000"
USER_ID = "streamlit_user"
HTTP_TIMEOUT = 60            # таймаут HTTP-запросов
AUDIO_COOLDOWN_SEC = 2.0     # кулдаун для одинаковых записей (сек)

# ===================== СТИЛИ (фиксированный футер микрофона) =====================
st.markdown("""
<style>
/* Больше места снизу, чтобы контент не прятался за футер */
.stApp { padding-bottom: 180px; }

/* Фиксированный контейнер футера: сам div прозрачный и НЕ перехватывает клики */
#voice-footer {
  position: fixed;
  left: 0; right: 0;
  bottom: 76px;            /* ~высота chat_input; подстрой при необходимости */
  pointer-events: none;    /* футер не блокирует клики по чату */
  z-index: 10;             /* ниже системных всплывающих элементов Streamlit */
}

/* Внутренняя «коробочка» футера: кликабельная, ограниченная по ширине */
#voice-footer .vf-inner {
  pointer-events: auto;    /* клики включены только внутри этой коробки */
  max-width: 900px;
  margin: 0 auto;
  background: rgba(255,255,255,0.98);
  border: 1px solid #eaeaea;
  border-radius: 12px;
  padding: 8px 12px;
  box-shadow: 0 -2px 10px rgba(0,0,0,0.03);
}

/* Центрированный заголовок над кнопкой */
#voice-footer .vf-title {
  text-align: center;
  margin: 0 0 6px 0;
  font-size: 0.95rem;
  color: #333;
}

/* На маленьких экранах поднимаем футер чуть выше */
@media (max-width: 640px){
  #voice-footer { bottom: 84px; }
}
</style>
""", unsafe_allow_html=True)

# ===================== УТИЛИТЫ =====================
def backend_ok() -> bool:
    try:
        r = requests.get(f"{BACKEND_BASE_URL}/health", timeout=10)
        return r.ok
    except requests.RequestException:
        return False

def make_fingerprint(b: bytes) -> str:
    head = b[:65536]
    return f"{len(b)}:{hashlib.sha1(head).hexdigest()}"

def scroll_to_bottom():
    # несколько попыток доскроллить вниз после каждого рендера
    st.markdown(
        """
        <script>
        function _scrollBottom() { window.scrollTo(0, document.body.scrollHeight); }
        window.addEventListener('load', _scrollBottom);
        setTimeout(_scrollBottom, 50);
        setTimeout(_scrollBottom, 300);
        setTimeout(_scrollBottom, 600);
        </script>
        """,
        unsafe_allow_html=True
    )

# ===================== ИНИЦИАЛИЗАЦИЯ СОСТОЯНИЯ =====================
st.session_state.setdefault("messages", [{
    "role": "assistant",
    "content": "Ассаляму алейкум! Я Aman. Спросите меня что-нибудь или используйте голосовой ввод."
}])

st.session_state.setdefault("goal_name", "Квартира в Алматы")
st.session_state.setdefault("goal_total", 6_000_000)
st.session_state.setdefault("goal_saved", 150_000)

# служебные поля
st.session_state.setdefault("is_processing", False)            # чтобы не слать параллельно
st.session_state.setdefault("last_audio_fingerprint", None)    # отпечаток прошлой записи
st.session_state.setdefault("last_audio_ts", 0.0)              # когда последний раз обрабатывали
st.session_state.setdefault("recorder_key", 0)                 # ключ для «перемонтирования» микрофона

# ===================== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ =====================
def push_assistant(text: str):
    st.session_state.messages.append({"role": "assistant", "content": text})

def push_user(text: str):
    st.session_state.messages.append({"role": "user", "content": text})

def process_user_input(prompt_text: str):
    """Единая функция: показать сообщение, сходить в /chat, добавить ответ."""
    if not prompt_text:
        return
    if st.session_state.is_processing:
        return
    st.session_state.is_processing = True

    # показать сообщение пользователя
    with st.chat_message("user"):
        st.markdown(prompt_text)
    push_user(prompt_text)

    # placeholder для ассистента
    with st.chat_message("assistant"):
        placeholder = st.empty()
        placeholder.markdown("_Думаю…_")

        payload = {
            "user_id": USER_ID,
            "message": prompt_text,
            "user_context": {
                "name": "Клиент",
                "goals": [{
                    "name": st.session_state.goal_name,
                    "total_sum": st.session_state.goal_total,
                    "saved_sum": st.session_state.goal_saved
                }]
            }
        }

        try:
            resp = requests.post(
                f"{BACKEND_BASE_URL}/chat",
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=HTTP_TIMEOUT
            )
            resp.raise_for_status()
            reply = resp.json().get("response", "Извините, произошла ошибка.")
        except requests.RequestException as e:
            reply = f"**Ошибка:** не удалось подключиться к бэкенду. Детали: {e}"

        placeholder.markdown(reply)
        push_assistant(reply)
        st.session_state.is_processing = False

def reset_microphone():
    """Перемонтировать компонент микрофона (новый key) и сбросить фильтры."""
    st.session_state.recorder_key += 1
    st.session_state.last_audio_fingerprint = None
    st.session_state.last_audio_ts = 0.0

# ===================== ВЕРХНЯЯ ПАНЕЛЬ =====================
c1, c2, c3, c4 = st.columns([1, 1, 2, 6])
with c1:
    if st.button("🧹 Очистить чат", use_container_width=True):
        st.session_state.messages = st.session_state.messages[:1]
with c2:
    if st.button("🎙️ Сброс микрофона", use_container_width=True):
        reset_microphone()
        st.success("Микрофон сброшен.")
with c3:
    st.markdown(f"**{'🟢 Backend' if backend_ok() else '🔴 Backend'}**")

# ===================== ЗАГОЛОВОК =====================
st.title("Aman — Ваш персональный финансовый ассистент")
st.caption("Прототип для HackNU/25 на базе Zaman Bank")

# ===================== САЙДБАР: ЦЕЛИ =====================
with st.sidebar:
    st.header("🎯 Ваша финансовая цель")
    st.session_state.goal_name = st.text_input("Название цели", st.session_state.goal_name)
    st.session_state.goal_total = st.number_input("Сколько нужно накопить (₸)", min_value=0,
                                                  value=st.session_state.goal_total, step=50_000)
    st.session_state.goal_saved = st.number_input("Уже накоплено (₸)", min_value=0,
                                                  value=st.session_state.goal_saved, step=10_000)

# ===================== ПРОГРЕСС ПО ЦЕЛИ =====================
goal_total_val = st.session_state.goal_total
goal_saved_val = st.session_state.goal_saved
if goal_total_val > 0:
    progress = min(goal_saved_val / goal_total_val, 1.0)
    a, b, c = st.columns(3)
    a.metric("Цель", st.session_state.goal_name)
    b.metric("Накоплено", f"{goal_saved_val:,.0f} ₸".replace(",", " "))
    c.metric("Осталось", f"{(goal_total_val - goal_saved_val):,.0f} ₸".replace(",", " "))
    st.progress(progress, text=f"{progress:.0%} накоплено")
st.markdown("---")

# ===================== ИСТОРИЯ ЧАТА =====================
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

# ===================== ТЕКСТОВЫЙ ВВОД =====================
prompt = st.chat_input("Спросите меня о продуктах банка, целях, исламском финансировании…")
if prompt:
    process_user_input(prompt)

# ===================== ГОЛОСОВОЙ ВВОД (фиксированный футер, не перекрывает чат) =====================
st.markdown('<div id="voice-footer"><div class="vf-inner">', unsafe_allow_html=True)
st.markdown('<div class="vf-title">Или используйте голосовой ввод:</div>', unsafe_allow_html=True)

audio = mic_recorder(
    start_prompt="🔴 Начать запись",
    stop_prompt="⏹️ Остановить запись",
    just_once=True,                                 # один клип — один запрос
    key=f"recorder_{st.session_state.recorder_key}" # перемонтируем после каждой записи
)

if audio and audio.get("bytes"):
    audio_bytes = audio["bytes"]
    fp = make_fingerprint(audio_bytes)
    now = time.time()

    # Обрабатываем, если новый отпечаток ИЛИ прошёл кулдаун
    if (st.session_state.last_audio_fingerprint != fp) or (now - st.session_state.last_audio_ts >= AUDIO_COOLDOWN_SEC):
        st.session_state.last_audio_fingerprint = fp
        st.session_state.last_audio_ts = now
        try:
            files = {'file': ('audio.wav', audio_bytes, 'audio/wav')}
            with st.spinner("Распознаю речь…"):
                tr = requests.post(f"{BACKEND_BASE_URL}/transcribe", files=files, timeout=HTTP_TIMEOUT)
                tr.raise_for_status()
                text = tr.json().get("transcription")

            if text and text.strip():
                process_user_input(text.strip())
            else:
                st.warning("Не удалось распознать речь. Скажите чуть дольше/громче и попробуйте снова.")
        except requests.RequestException as e:
            st.error(f"Ошибка при обработке аудио: {e}")
    else:
        st.info("Подождите пару секунд перед повторной записью.")

    # после любого цикла — перемонтируем микрофон для следующей записи
    reset_microphone()

st.markdown('</div></div>', unsafe_allow_html=True)

# ===================== АВТОСКРОЛЛ ВНИЗ =====================
scroll_to_bottom()
