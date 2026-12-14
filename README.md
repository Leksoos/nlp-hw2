# Домашнее задание #02: Микросервис для запросов к LLM

Курс: Обработка естественного языка (РТК ИТ, МПУ, осень 2026)  
Задание: [lesson-02/homework.md](https://github.com/evgenydarkhanov/mpu_nlp_autumn_2026/blob/main/lesson-02/homework.md)

## Описание

Микросервис на FastAPI и официальном клиенте OpenAI Python SDK принимает POST-запросы на порту 5555 по эндпоинту `/ask` и отправляет их в любую LLM, совместимую с OpenAI Chat Completions API (OpenAI, OpenRouter, vLLM, Ollama, LM Studio).

Контракт API:
- `POST /ask` с телом `{"query": "текст запроса"}` возвращает `200 OK` с телом `{"answer": "текст ответа модели"}`;
- `GET /health` возвращает `200 OK` и `{"status": "ok"}`.

## Настройка окружения

Создайте `.env` на основе [.env.example](./.env.example):

```env
API_KEY=ваш_ключ
BASE_URL=https://api.openai.com/v1
MODEL=gpt-4o-mini
```

Если сервер модели запущен локально на той же машине (например, Ollama или vLLM на порту 8000), при запуске микросервиса в Docker на macOS или Windows используйте `http://host.docker.internal:8000/v1` вместо `localhost`.

## Запуск в Docker

Сборка образа из корня папки `ЛР_2`:

```bash
docker build -t llm-proxy .
```

Запуск контейнера на порту 5555 с передачей переменных из `.env`:

```bash
docker run --rm --name llm-proxy -p 5555:5555 --env-file .env llm-proxy
```

Проверка запроса:

```bash
curl -X POST http://localhost:5555/ask \
  -H 'Content-Type: application/json' \
  -d '{"query": "почему трава зелёная"}'
```

## Локальный запуск и тесты

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest
uvicorn app.main:app --host 0.0.0.0 --port 5555
```

Запуск тестов:

```bash
pytest -v
```
