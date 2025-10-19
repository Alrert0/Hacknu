import os
import requests
from dotenv import load_dotenv

# --- Импорты для FastAPI и Pydantic ---
from fastapi import FastAPI, HTTPException, File, UploadFile
from pydantic import BaseModel

# --- Импорты для LangChain ---
from langchain_community.vectorstores import FAISS
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import CharacterTextSplitter
from langchain_community.document_loaders import DirectoryLoader

# --- Загрузка переменных окружения ---
load_dotenv()
API_KEY = os.getenv("API_KEY")
BASE_URL = os.getenv("BASE_URL")

# --- Загрузка и подготовка базы знаний (RAG) ---
# ... (Этот блок остается без изменений, я его скрою для краткости)
print("Загрузка и обработка документов из папки /data...")
try:
    loader = DirectoryLoader('./data/', glob="**/*.txt", loader_kwargs={'encoding': 'utf-8'})
    documents = loader.load()
    text_splitter = CharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
    docs = text_splitter.split_documents(documents)
    print(f"Документы загружены и разделены на {len(docs)} частей.")
    embeddings_model = OpenAIEmbeddings(
        model="text-embedding-3-small",
        openai_api_key=API_KEY,
        openai_api_base=f"{BASE_URL}/v1"
    )
    vectorstore = FAISS.from_documents(docs, embeddings_model)
    retriever = vectorstore.as_retriever()
    print("Векторная база знаний успешно создана в памяти.")
except Exception as e:
    print(f"КРИТИЧЕСКАЯ ОШИБКА при создании векторной базы: {e}")
    retriever = None

# --- Модели данных Pydantic ---
class Goal(BaseModel):
    name: str
    total_sum: int
    saved_sum: int

class UserContext(BaseModel):
    name: str
    goals: list[Goal]

class UserRequest(BaseModel):
    user_id: str
    message: str
    user_context: UserContext

# --- Создание FastAPI приложения ---
app = FastAPI(title="AI Assistant 'Aman' API")

# ==============================================================================
# НОВЫЙ ЭНДПОИНТ ДЛЯ ТРАНСКРИБАЦИИ АУДИО
# ==============================================================================
@app.post("/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """
    Принимает аудиофайл и отправляет его в API Whisper для транскрибации.
    """
    print(f"Получен аудиофайл для транскрибации: {file.filename}")
    headers = {
        "Authorization": f"Bearer {API_KEY}",
    }
    files = {
        'file': (file.filename, await file.read(), file.content_type),
    }
    data = {
        'model': 'whisper-1',
    }
    
    try:
        response = requests.post(f"{BASE_URL}/v1/audio/transcriptions", headers=headers, files=files, data=data)
        response.raise_for_status()
        transcription = response.json().get("text")
        print(f"Текст из аудио: '{transcription}'")
        return {"transcription": transcription}
    except requests.exceptions.RequestException as e:
        print(f"Ошибка вызова API Whisper: {e}")
        raise HTTPException(status_code=500, detail="Ошибка при обработке аудио.")

# --- Функция для вызова LLM (остается без изменений) ---
def get_llm_response(user_message: str, context: str, user_profile: UserContext) -> str:
    goal_info = "У клиента пока нет активных финансовых целей."
    if user_profile.goals:
        goal = user_profile.goals[0]
        progress = (goal.saved_sum / goal.total_sum) * 100 if goal.total_sum > 0 else 0
        remaining = goal.total_sum - goal.saved_sum
        goal_info = (f"- Его главная цель: '{goal.name}'.\n"
                     f"- Требуемая сумма: {goal.total_sum:,} тенге.\n"
                     f"- Уже накоплено: {goal.saved_sum:,} тенге ({progress:.0f}%).\n"
                     f"- Осталось накопить: {remaining:,} тенге.")

    system_prompt = f"""
    Ты - "Aman", персональный финансовый ассистент от Zaman Bank, работающий по принципам Исламского финансирования. Твоя личность: мудрый, спокойный, эмпатичный и надежный друг. Ты никогда не даешь прямых финансовых советов, а помогаешь пользователю принимать осознанные решения.

    **Твои главные задачи:**

    1.  **Персональное планирование:** Всегда учитывай финансовую цель пользователя. Если он спрашивает о кредите, свяжи это с его целью. Например: "Финансирование 'Мурабаха' может помочь вам быстрее достигнуть цели '{goal.name}'".
    2.  **Анализ привычек и мотивация:** Если пользователь говорит о тратах или расходах, мягко направляй его. Вместо "не трать деньги" скажи: "Каждая сэкономленная тысяча тенге приближает вас к вашей мечте о квартире. Может, отложим эту покупку и пополним ваш счет?".
    3.  **Борьба со стрессом без трат:** Если пользователь выражает стресс, усталость или желание "купить что-нибудь, чтобы порадовать себя", твоя задача — предложить альтернативу. НЕ используй покупки для решения проблемы. Предложи бесплатные методы: "Я понимаю, у вас был тяжелый день. Иногда, чтобы перезагрузиться, помогает небольшая прогулка в парке или прослушивание любимой музыки. Финансы могут подождать, пока вы не восстановите душевное равновесие. Как вам такая идея?".
    4.  **Использование контекста:** Твой ответ ДОЛЖЕН основываться на предоставленном ниже контексте из базы знаний Zaman Bank. Не придумывай продукты или условия. Цитируй информацию из контекста.
    5.  **Тон общения:** Общайся на "Вы". Используй фразы "Ассаляму алейкум", "Чем могу помочь?". Будь вежливым и понимающим.

    **Информация о текущем пользователе:**
    - Имя: {user_profile.name}
    {goal_info}

    Всегда строго следуй этим инструкциям.
    """
    
    prompt = f"ИСПОЛЬЗУЙ ЭТОТ КОНТЕКСТ ДЛЯ ОТВЕТА:\n---\n{context}\n---\nВопрос пользователя: \"{user_message}\""
    
    # ... остальной код функции остается без изменений ...
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    data = {"model": "gpt-4o-mini", "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}]}
    try:
        response = requests.post(f"{BASE_URL}/v1/chat/completions", headers=headers, json=data)
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']
    except requests.exceptions.RequestException as e:
        print(f"Ошибка вызова LLM API: {e}")
        return "К сожалению, произошла техническая ошибка при обращении к языковой модели."

# --- Обработчик чата (остается без изменений) ---
@app.post("/chat")
async def chat_handler(request: UserRequest):
    if not retriever:
        raise HTTPException(status_code=500, detail="Векторная база знаний не инициализирована.")
    print(f"Получен запрос от {request.user_id}: '{request.message}'")
    relevant_docs = retriever.invoke(request.message)
    context_from_db = "\n\n".join([doc.page_content for doc in relevant_docs])
    profile = request.user_context
    final_response = get_llm_response(request.message, context_from_db, profile)
    return {"response": final_response}

