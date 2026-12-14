Создать файл .env на основе .env.example:
API_KEY=...
BASE_URL=...
MODEL=...

Сборка образа:
docker build -t llm-proxy .

Запуск контейнера:
docker run --rm --name llm-proxy -p 5555:5555 --env-file .env llm-proxy

Проверка запроса:
curl -X POST http://localhost:5555/ask -H 'Content-Type: application/json' -d '{"query": "почему трава зелёная"}'
