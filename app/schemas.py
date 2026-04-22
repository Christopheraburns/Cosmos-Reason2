from pydantic import BaseModel, Field


class InferResult(BaseModel):
    output_text: str
    latency_ms: int = Field(ge=0)
    request_id: str | None = None
    raw_response: dict
    run_id: str


class HealthResult(BaseModel):
    status: str
    nim_reachable: bool
    detail: str


class TtsVoicesResult(BaseModel):
    voices: list[str]
    default_voice: str | None = None


class TtsRequest(BaseModel):
    text: str
    voice: str | None = None
    speed: float = 1.0
