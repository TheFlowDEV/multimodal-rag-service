# Multimodal RAG Service (Litestar + Temporal + Qdrant)

Высоконадежный асинхронный мультимодальный RAG-сервис (текст + изображения из PDF/документов), построенный на распределённой архитектуре с разделением API, фоновой оркестрации и ML-инференса.

---

## Архитектура и ключевые особенности

* **Отказоустойчивый Ingestion и удаление (Temporal):**
  * Разделение на две очереди (**Bulkhead**): лёгкий воркер (воркфлоу, статусы в PostgreSQL, каскадные удаления `DeleteDocumentWorkflow` / `DeleteChatWorkflow` с терминацией активного ingestion) и тяжёлый воркер (`PyMuPDF` + `Pillow` + `RecursiveCharacterTextSplitter`).
  * Передача данных между шагами через **S3-манифест** и **Claim Check** (в Temporal History и HTTP-запросах гуляют только UUID и ключи MinIO, без сырых байтов).
  * Индексация батчами с `activity.heartbeat` и возобновлением с последнего батча при сбое + идемпотентные ID точек (`uuid5`).
  * Кастомный `MsgspecPayloadConverter` — единые `msgspec.Struct` контракты по всему проекту (API, S3-манифесты, Temporal).
* **Выделенный ML-сервис (`ml_service`):**
  * Отдельный Litestar-сервис (и контейнер в `docker-compose.yml` с volume под кэш ONNX-весов) для мультиязычных текстовых эмбеддингов, CLIP-эмбеддингов картинок (читает напрямую из MinIO по S3-ключам) и реранкинга.
  * API и воркеры не грузят ML-веса в память и общаются с `ml_service` через тонкий `MLClient` (`httpx.AsyncClient`).
* **Мультимодальный поиск и опциональный реранкер (Qdrant + Cross-Encoder):**
  * **Named Vectors** (`text` 384d + `image` 512d) с мультитенантным индексом `is_tenant=True` по `chat_id` и нативным слиянием **Prefetch + RRF** (`Fusion.RRF`).
  * **Cross-Encoder Reranker** (`jinaai/jina-reranker-v2-base-multilingual` на ONNX) за фича-флагом: включается глобально через `RERANKER_ENABLED=true` или на конкретный запрос (`use_reranker: true`), сохраняя визуальные чанки без текстовых подписей.
* **Стриминг ответов (Litestar + SSE + VLM):**
  * OpenAI-совместимый `LLMClient` (`AsyncOpenAI`) с поддержкой OpenRouter / Ollama / vLLM / DeepSeek / OpenAI и передачей найденных изображений в VLM.
  * Валидация и проверка прав (`JOIN` в один запрос) выполняются до старта стрима; SSE отдаёт последовательность событий `sources` → `delta` → `done` (или `error`).

---

## Бенчмарк retrieval (CPU, без GPU)

Замер на 15 вопросах по реальному 5-страничному PDF (`top_k=5`, `candidates_limit=20`, локальный CPU):

| Режим | Hit@1 | Recall@5 | MRR@5 | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Multimodal RRF** | 86.67% | 100.00% | 0.933 | 87.2 | 131.6 |
| **RRF + Cross-Encoder** | **100.00%** | 100.00% | **1.000** | 2344.6 | 3064.1 |

> На CPU 278M cross-encoder даёт +13.3 п.п. к Hit@1 (MRR@5 `0.933 → 1.000`), но добавляет ~2.2 с к p50 — именно поэтому реранкер вынесен за фича-флаг (`RERANKER_ENABLED` / `use_reranker`) и изолирован в отдельном `ml_service` (который в проде переезжает на GPU).

---

## Стек технологий

| Компонент | Технология | Назначение |
| :--- | :--- | :--- |
| **Backend API** | [Litestar](https://litestar.dev/), `msgspec` | Асинхронный ASGI API, JWT (`argon2`), SSE-стриминг, OpenAPI BearerAuth |
| **Orchestration** | [Temporal](https://temporal.io/) | Ingestion & Deletion workflows, ретраи, heartbeat, изоляция очередей |
| **Vector Database** | [Qdrant](https://qdrant.tech/) | Named Vectors (`text` + `image`), `is_tenant=True`, `Prefetch + RRF` |
| **ML Inference** | `fastembed` (ONNX), `ml_service` | `paraphrase-multilingual-MiniLM-L12-v2`, `CLIP ViT-B-32`, `jina-reranker-v2-base-multilingual` |
| **Parsing & Chunking** | `PyMuPDF`, `Pillow`, `langchain-text-splitters` | Постраничный разбор PDF, извлечение картинок, рекурсивный чанкинг |
| **Storage & DB** | PostgreSQL 16 (`SQLAlchemy`, `Alembic`), MinIO (S3) | Метаданные чатов/документов/сообщений, исходники файлов, картинки и манифесты |
| **LLM / VLM** | `openai` (`AsyncOpenAI`) | Стриминг ответов через любой OpenAI-совместимый провайдер |

---

## Локальный запуск

1. Поднять инфраструктуру (PostgreSQL, Temporal, Qdrant, MinIO, опционально `ml-service`):
   ```bash
   docker compose up -d
   ```
2. Настроить `.env` по шаблону `.env.example` и применить миграции:
   ```bash
   uv sync --all-extras --dev
   uv run alembic upgrade head
   ```
3. Запустить сервисы (если `ml-service` не запущен в Docker):
   ```bash
   uv run litestar --app src.ml_service.app:app run --port 8001
   uv run python -m src.temporal_worker
   uv run python -m src.heavy_temporal_worker
   uv run litestar --app src.api.app:app run --reload
   ```
4. Swagger UI доступен на `http://localhost:8000/schema/swagger`, Temporal UI — на `http://localhost:8080`.
