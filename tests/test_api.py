from contextlib import contextmanager
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError
import pytest

from app.config import Settings
from app.main import app, get_openai_client, get_runtime_settings


class _FakeCompletions:
    def __init__(self, handler):
        self._handler = handler

    async def create(self, **kwargs):
        return self._handler(**kwargs)


class _FakeClient:
    def __init__(self, handler):
        self.chat = SimpleNamespace(completions=_FakeCompletions(handler))


def _test_settings() -> Settings:
    return Settings(
        api_key="test-key",
        base_url="http://localhost:8000/v1",
        model="qwen-test",
    )


@pytest.fixture(autouse=True)
def _clear_overrides(monkeypatch):
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()


def test_health():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_ask_success():
    captured = {}

    def fake_create(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Потому что в листьях есть хлорофилл."))]
        )

    app.dependency_overrides[get_runtime_settings] = _test_settings
    app.dependency_overrides[get_openai_client] = lambda: _FakeClient(fake_create)

    client = TestClient(app)
    resp = client.post("/ask", json={"query": "почему трава зелёная"})

    assert resp.status_code == 200
    assert resp.json() == {"answer": "Потому что в листьях есть хлорофилл."}
    assert captured["model"] == "qwen-test"
    assert captured["messages"] == [{"role": "user", "content": "почему трава зелёная"}]


def test_ask_rejects_empty_query():
    app.dependency_overrides[get_runtime_settings] = _test_settings
    client = TestClient(app)

    resp = client.post("/ask", json={"query": "   "})
    assert resp.status_code == 422


def test_ask_missing_env_returns_500(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for var in ("API_KEY", "BASE_URL", "MODEL"):
        monkeypatch.delenv(var, raising=False)

    client = TestClient(app)
    resp = client.post("/ask", json={"query": "привет"})
    assert resp.status_code == 500
    assert "API_KEY" in resp.json()["detail"]


def test_ask_timeout_returns_504():
    req = httpx.Request("POST", "http://localhost:8000/v1/chat/completions")

    def fake_create(**kwargs):
        raise APITimeoutError(request=req)

    app.dependency_overrides[get_runtime_settings] = _test_settings
    app.dependency_overrides[get_openai_client] = lambda: _FakeClient(fake_create)

    client = TestClient(app)
    resp = client.post("/ask", json={"query": "тест"})
    assert resp.status_code == 504


def test_ask_connection_error_returns_502():
    req = httpx.Request("POST", "http://localhost:8000/v1/chat/completions")

    def fake_create(**kwargs):
        raise APIConnectionError(request=req)

    app.dependency_overrides[get_runtime_settings] = _test_settings
    app.dependency_overrides[get_openai_client] = lambda: _FakeClient(fake_create)

    client = TestClient(app)
    resp = client.post("/ask", json={"query": "тест"})
    assert resp.status_code == 502


def test_ask_upstream_status_error_returns_502():
    req = httpx.Request("POST", "http://localhost:8000/v1/chat/completions")
    upstream_resp = httpx.Response(status_code=401, request=req)

    def fake_create(**kwargs):
        raise APIStatusError("unauthorized", response=upstream_resp, body={"error": "bad key"})

    app.dependency_overrides[get_runtime_settings] = _test_settings
    app.dependency_overrides[get_openai_client] = lambda: _FakeClient(fake_create)

    client = TestClient(app)
    resp = client.post("/ask", json={"query": "тест"})
    assert resp.status_code == 502
    assert "401" in resp.json()["detail"]


@contextmanager
def _mock_openai_server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            body = json.loads(raw)
            user_text = body["messages"][0]["content"]
            model = body["model"]

            reply = {
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": f"[{model}] Ответ на: {user_text}",
                        },
                        "finish_reason": "stop",
                    }
                ],
            }
            payload = json.dumps(reply, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def test_end_to_end_with_mock_openai_http_server(monkeypatch):
    with _mock_openai_server() as port:
        monkeypatch.setenv("API_KEY", "dummy-key")
        monkeypatch.setenv("BASE_URL", f"http://127.0.0.1:{port}/v1")
        monkeypatch.setenv("MODEL", "qwen-local")

        client = TestClient(app)
        resp = client.post("/ask", json={"query": "почему трава зелёная"})

        assert resp.status_code == 200
        assert resp.json() == {"answer": "[qwen-local] Ответ на: почему трава зелёная"}
