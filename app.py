# main.py — Финальный, стабильный фронтенд для Aman
import time
import hashlib
import requests
import streamlit as st
from streamlit_mic_recorder import mic_recorder

# ===================== БАЗОВЫЕ НАСТРОЙКИ =====================
st.set_page_config(page_title="Aman Assistant", page_icon="🤖", layout="wide")

BACKEND_BASE_URL = "http://127.0.0.1:8000"
USER_ID = "streamlit_user"
HTTP_TIMEOUT = 60
AUDIO_COOLDOWN_SEC = 2.0

# ===================== СТИЛИ ДЛЯ КАСТОМНОГО ФУТЕРА =====================
st.markdown("""
<style>
/* Даем больше места снизу, чтобы футер не перекрывал последнее сообщение */
.stApp { padding-bottom: 10rem; }

/* Фиксированный контейнер для нашего кастомного поля ввода */
#custom-footer {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  width: 100%;
  background: white;
  border-top: 1px solid #e6e6e6;
  padding: 10px 0;
  z-index: 100;
}

/* Внутренний контейнер, который центрирует и ограничивает ширину */
#custom-footer .inner-container {
  max-width: 900px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 1rem;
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
st.session_state.setdefault("messages", [{"role": "assistant", "content": "Ассаляму алейкум! Я Aman. Спросите меня что-нибудь или используйте голосовой ввод."}])
st.session_state.setdefault("goal_name", "Квартира в Алматы")
st.session_state.setdefault("goal_total", 6_000_000)
st.session_state.setdefault("goal_saved", 150_000)

st.session_state.setdefault("last_audio_fingerprint", None)
st.session_state.setdefault("last_audio_ts", 0.0)
st.session_state.setdefault("recorder_key", 0)

# ===================== "ЧИСТЫЕ" ФУНКЦИИ (ТОЛЬКО ОБНОВЛЕНИЕ ДАННЫХ) =====================
def update_chat_history(prompt_text: str):
    """
    "Чистая" функция: добавляет сообщение пользователя и ответ бота в st.session_state.
    ОНА НИЧЕГО НЕ РИСУЕТ НА ЭКРАНЕ.
    """
    if not prompt_text: return

    st.session_state.messages.append({"role": "user", "content": prompt_text})
    
    payload = {"user_id": USER_ID, "message": prompt_text, "user_context": {"name": "Клиент", "goals": [{"name": st.session_state.goal_name, "total_sum": st.session_state.goal_total, "saved_sum": st.session_state.goal_saved}]}}
    try:
        resp = requests.post(f"{BACKEND_BASE_URL}/chat", json=payload, headers={"Content-Type": "application/json"}, timeout=HTTP_TIMEOUT)
        resp.raise_for_status()
        reply = resp.json().get("response", "Извините, произошла ошибка.")
    except requests.RequestException as e:
        reply = f"**Ошибка:** не удалось подключиться к бэкенду. Детали: {e}"
    
    st.session_state.messages.append({"role": "assistant", "content": reply})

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
    if st.button("🎙 Сброс микрофона", use_container_width=True):
        reset_microphone()
        st.success("Микрофон сброшен.")

# ===================== ЗАГОЛОВОК И САЙДБАР =====================
st.title("Aman — Ваш персональный финансовый ассистент")
st.caption("Прототип для HackNU/25 на базе Zaman Bank")

with st.sidebar:
    st.header("🎯 Ваша финансовая цель")
    st.session_state.goal_name = st.text_input("Название цели", st.session_state.goal_name)
    st.session_state.goal_total = st.number_input("Сколько нужно накопить (₸)", min_value=0, value=st.session_state.goal_total, step=50_000)
    st.session_state.goal_saved = st.number_input("Уже накоплено (₸)", min_value=0, value=st.session_state.goal_saved, step=10_000)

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

# ===================== ЕДИНСТВЕННОЕ МЕСТО, ГДЕ РИСУЕТСЯ ЧАТ =====================
# Этот цикл просто отрисовывает актуальное состояние st.session_state.messages
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

# ===================== КАСТОМНЫЙ ФУТЕР (ТЕПЕРЬ С ФОРМОЙ) =====================
st.markdown('<div id="custom-footer"><div class="inner-container">', unsafe_allow_html=True)

# Используем st.form для надежной отправки текста
with st.form(key="text_input_form", clear_on_submit=True):
    text_col, button_col, voice_col = st.columns([1, 0.2, 0.2])
    with text_col:
        prompt = st.text_input(
            "Сообщение",
            placeholder="Спросите меня о чем-нибудь…",
            label_visibility="collapsed"
        )
    with button_col:
        submitted = st.form_submit_button("Отправить")

    # Логика отправки формы
    if submitted and prompt:
        update_chat_history(prompt)
        # rerun здесь не нужен, форма сама вызывает полный перезапуск

# Размещаем микрофон рядом с формой, но вне ее
with voice_col:
    audio = mic_recorder(
        start_prompt="🎙",
        stop_prompt="⏹️",
        just_once=True,
        key=f"recorder_{st.session_state.recorder_key}"
    )

st.markdown('</div></div>', unsafe_allow_html=True)


# ===================== ЛОГИКА ОБРАБОТКИ АУДИО =====================
if audio and audio.get("bytes"):
    audio_bytes = audio["bytes"]
    fp = make_fingerprint(audio_bytes)
    now = time.time()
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
                update_chat_history(text.strip())
                reset_microphone() # Сбрасываем ключ микрофона
                st.rerun() # И перезапускаем, чтобы показать результат и новый микрофон
            else:
                st.warning("Не удалось распознать речь.")
        except requests.RequestException as e:
            st.error(f"Ошибка при обработке аудио: {e}")
    else:
        st.info("Подождите пару секунд перед повторной записью.")
        reset_microphone() # Сбрасываем микрофон даже если была ошибка кулдауна
        st.rerun()

# ===================== АВТОСКРОЛЛ ВНИЗ =====================
scroll_to_bottom()
