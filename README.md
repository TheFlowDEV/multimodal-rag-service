# ⚡ Multimodal RAG with Gemma 4, Temporal & Litestar (WIP)

Высоконадежный асинхронный мультимодальный RAG-пайплайн (Retrieval-Augmented Generation), построенный на надежной распределенной архитектуре. 

Вместо монолитных «черных ящиков» (LangChain), система использует оркестрацию распределенных задач на **Temporal**, векторный поиск в **Qdrant**, асинхронный бэкенд на **Litestar** и нативную мультимодальную модель **Gemma 4** для одновременного анализа текста, графиков и диаграмм.

---

## 🎯 Ключевые особенности

* **Отказоустойчивый Ingestion (Temporal):** Парсинг PDF, нарезка на чанки, извлечение графики и сохранение векторов обернуты в воркфлоу Temporal с автоматическими ретраями, контролем таймаутов и сохранением состояния при сбоях.
* **Нативный мультимодал (Gemma 4):** Понимание графиков, скриншотов и таблиц «из коробки» без внешних тяжелых OCR-систем.
* **Векторный поиск (Qdrant):** Хранение семантических векторов и богатого пейлоада (метаданные документов, привязка изображений к чанкам).
* **Стриминг ответов (Litestar + SSE):** Генерация ответа токен-за-токеном в реальном времени через Server-Sent Events (SSE).
* **Инженерный подход:** Прямая работа с нативными SDK (`qdrant-client`, `litellm`), чистая архитектура и полный контроль над чанкингом и контекстным окном.

---

## 🏗 Архитектура системы

```mermaid
graph TD
    subgraph 1. Ingestion Pipeline [Temporal Workflow]
        A[Клиент: Upload PDF] -->|POST /upload| B(Litestar API)
        B -->|Start Workflow| C{Temporal Workflow}
        C --> D[Activity: Extract Text & Images]
        D --> E[Activity: Semantic Chunking]
        E --> F[Activity: Batch Embeddings]
        F --> G[Activity: Upsert to Qdrant & S3/Storage]
    end

    subgraph 2. Retrieval & Generation [Real-time Async]
        H[Пользователь] -->|POST /chat/stream| I(Litestar SSE Endpoint)
        I -->|Vector Search| J[(Qdrant Vector DB)]
        J -->|Top-K Chunks + Image Refs| I
        I -->|Prompt + Context + Images| K[Gemma 4 VLM]
        K -->|Token Stream| I
        I -->|SSE Stream| H
    end
```

---

## 🛠 Стек технологий

| Компонент | Технология | Назначение |
| :--- | :--- | :--- |
| **Backend API** | [Litestar](https://litestar.dev/) | Быстрый асинхронный ASGI-фреймворк, SSE-стриминг, строгая типизация |
| **Orchestration** | [Temporal](https://temporal.io/) | Управление распределенными шагами инжестинга документов и ретраи |
| **Vector Database** | [Qdrant](https://qdrant.tech/) | Векторный индекс, поиск по сходству и фильтрация по метаданным |
| **Multimodal LLM** | **Gemma 4** | Мультимодальный синтез ответов (рассуждения по тексту и изображениям) |
| **Embedding Engine**| `fastembed` | Генерация плотных векторных представлений |

---

## 🚀 Быстрый старт

### 1. Клонирование и настройка окружения
```bash
git clone https://github.com/your-username/multimodal-rag.git
cd multimodal-rag

python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Запуск инфраструктуры (Docker)
Запуск Qdrant и локального сервера Temporal:
```bash
docker-compose up -d
```
* **Qdrant Web UI:** `http://localhost:6333/dashboard`
* **Temporal Web UI:** `http://localhost:8233`

### 3. Настройка переменных окружения
Создайте файл `.env`:
```env
TEMPORAL_HOST=localhost:7233
QDRANT_HOST=localhost:6334
STORAGE_PATH=./storage

# Модель и провайдер (Local vLLM / Ollama или Cloud API)
LLM_MODEL=gemma-4-12b
OPENAI_API_BASE=http://localhost:11434/v1
OPENAI_API_KEY=none
```

### 4. Запуск компонентов

**Терминал 1: Запуск Temporal Worker**
```bash
python -m src.worker
```

**Терминал 2: Запуск Litestar API**
```bash
litestar --app src.api.app:app run --port 8000 --reload
```

---

## 📡 API Reference

### 1. Загрузка документа
```http
POST /api/v1/documents/upload
Content-Type: multipart/form-data
```
**Response:**
```json
{
  "workflow_id": "doc-ingest-a8f3b2",
  "status": "PROCESSING",
  "file_name": "quarterly_report.pdf"
}
```

### 2. Проверка статуса обработки
```http
GET /api/v1/documents/status/{workflow_id}
```
**Response:**
```json
{
  "workflow_id": "doc-ingest-a8f3b2",
  "status": "COMPLETED"
}
```

### 3. Чат с документом (SSE Stream)
```http
POST /api/v1/chat/stream
Content-Type: application/json

{
  "document_id": "quarterly_report",
  "query": "Какой прогноз по выручке показан на графике страницы 3?"
}
```
**Response (Server-Sent Events):**
```text
event: message
data: {"token": "На "}

event: message
data: {"token": "графике "}

event: message
data: {"token": "выручки..."}
```