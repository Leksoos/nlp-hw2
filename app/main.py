import logging

from fastapi import Depends, FastAPI, HTTPException, status
from openai import APIConnectionError, APIStatusError, APITimeoutError, AsyncOpenAI
from pydantic import BaseModel, Field, field_validator

from app.config import Settings, get_settings

logger = logging.getLogger("llm_proxy")

app = FastAPI(title="LLM Proxy Service", version="1.0.0")


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Текст запроса пользователя")

    @field_validator("query")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Поле query не должно быть пустым.")
        return cleaned


class AskResponse(BaseModel):
    answer: str


def get_runtime_settings() -> Settings:
    try:
        return get_settings()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


def get_openai_client(settings: Settings = Depends(get_runtime_settings)) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=settings.timeout_seconds,
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
async def ask(
    payload: AskRequest,
    settings: Settings = Depends(get_runtime_settings),
    client: AsyncOpenAI = Depends(get_openai_client),
) -> AskResponse:
    """Проксирует пользовательский запрос в OpenAI-совместимый chat completions."""
    try:
        completion = await client.chat.completions.create(
            model=settings.model,
            messages=[{"role": "user", "content": payload.query}],
        )
    except APITimeoutError as exc:
        logger.warning("Таймаут запроса к LLM (%s)", settings.base_url)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Превышено время ожидания ответа от LLM.",
        ) from exc
    except APIConnectionError as exc:
        logger.warning("Ошибка соединения с LLM (%s)", settings.base_url)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Не удалось подключиться к серверу LLM.",
        ) from exc
    except APIStatusError as exc:
        logger.warning("Сервер LLM вернул статус %s", exc.status_code)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Сервер LLM вернул ошибку (код {exc.status_code}).",
        ) from exc

    if not completion.choices:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Модель вернула пустой список вариантов ответа.",
        )

    content = completion.choices[0].message.content
    if not content:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Модель вернула пустой текст ответа.",
        )

    return AskResponse(answer=content)
