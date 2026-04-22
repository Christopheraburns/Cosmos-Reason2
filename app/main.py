from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.nim_client import NimClient, NimConfig
from app.schemas import HealthResult, InferResult, TtsRequest, TtsVoicesResult
from app.storage import RunStorage
from app.tts_client import TtsClient, TtsConfig

ALLOWED_MIME = {"video/mp4", "video/webm", "video/quicktime", "video/x-matroska"}

app = FastAPI(title="NIM Cosmos-Reason2 Explorer", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"
app.mount("/web", StaticFiles(directory=str(WEB_DIR)), name="web")
converted_dir = Path("converted")
converted_dir.mkdir(parents=True, exist_ok=True)
tts_output_dir = Path("tts_audio")
tts_output_dir.mkdir(parents=True, exist_ok=True)

max_upload_mb = int(os.getenv("APP_MAX_UPLOAD_MB", "200"))
storage = RunStorage(
    log_dir=Path(os.getenv("APP_LOG_DIR", "data")),
    upload_dir=Path(os.getenv("APP_UPLOAD_DIR", "uploads")),
)
nim_client = NimClient(
    NimConfig(
        base_url=os.getenv("NIM_BASE_URL", "http://localhost:8000"),
        api_key=os.getenv("NIM_API_KEY") or None,
        model=os.getenv("NIM_MODEL", "nvidia/cosmos-reason2-2b"),
        timeout_seconds=float(os.getenv("NIM_TIMEOUT_SECONDS", "180")),
        max_retries=int(os.getenv("NIM_MAX_RETRIES", "2")),
        video_part_type=os.getenv("NIM_VIDEO_PART_TYPE", "video_url"),
    )
)
tts_client = TtsClient(
    TtsConfig(
        engine=os.getenv("TTS_ENGINE", "piper"),
        voice_dir=Path(os.getenv("TTS_VOICE_DIR", "voices")),
        default_voice=os.getenv("TTS_DEFAULT_VOICE", ""),
        max_chars=int(os.getenv("TTS_MAX_CHARS", "3000")),
        timeout_seconds=int(os.getenv("TTS_TIMEOUT_SECONDS", "30")),
        output_dir=Path(os.getenv("TTS_OUTPUT_DIR", "tts_audio")),
    )
)


@app.get("/", include_in_schema=False)
async def root() -> FileResponse:
    return FileResponse(str(WEB_DIR / "index.html"))


@app.get("/convert", include_in_schema=False)
async def convert_page() -> FileResponse:
    return FileResponse(str(WEB_DIR / "convert.html"))


@app.get("/health", response_model=HealthResult)
async def health() -> HealthResult:
    ok, detail = await nim_client.healthcheck()
    tts_ok, tts_detail = tts_client.readiness()
    return HealthResult(
        status="ok" if ok and tts_ok else "degraded",
        nim_reachable=ok,
        detail=f"{detail} | TTS: {tts_detail}",
    )


@app.post("/infer", response_model=InferResult)
async def infer(
    prompt: str = Form(...),
    video: UploadFile | None = File(default=None),
    temperature: float = Form(default=0.2),
    top_p: float = Form(default=0.9),
    max_tokens: int = Form(default=512),
) -> InferResult:
    if not prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt is required.")
    if temperature < 0 or temperature > 2:
        raise HTTPException(status_code=400, detail="temperature must be in [0, 2].")
    if top_p <= 0 or top_p > 1:
        raise HTTPException(status_code=400, detail="top_p must be in (0, 1].")
    if max_tokens <= 0:
        raise HTTPException(status_code=400, detail="max_tokens must be > 0.")

    video_bytes: bytes | None = None
    video_hash: str | None = None
    video_name: str | None = None
    video_mime: str | None = None

    if video is not None and video.filename:
        video_name = video.filename
        video_mime = video.content_type or "application/octet-stream"
        if video_mime not in ALLOWED_MIME:
            raise HTTPException(status_code=400, detail=f"Unsupported video MIME type: {video_mime}")

        video_bytes = await video.read()
        if not video_bytes:
            raise HTTPException(status_code=400, detail="Uploaded video is empty.")
        if len(video_bytes) > max_upload_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"Video too large. Limit is {max_upload_mb} MB.")
        _, video_hash = storage.save_upload(video_name, video_bytes)

    try:
        raw_response, latency_ms = await nim_client.infer_with_video(
            video_bytes=video_bytes,
            video_mime=video_mime,
            prompt=prompt,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    output_text = nim_client.extract_output_text(raw_response)
    request_id = raw_response.get("id")

    run_id = storage.append_run(
        {
            "prompt": prompt,
            "video_filename": video_name,
            "video_sha256": video_hash,
            "params": {
                "temperature": temperature,
                "top_p": top_p,
                "max_tokens": max_tokens,
                "model": os.getenv("NIM_MODEL", "nvidia/cosmos-reason2-2b"),
            },
            "latency_ms": latency_ms,
            "request_id": request_id,
            "output_text": output_text,
            "raw_response": raw_response,
        }
    )

    return InferResult(
        output_text=output_text,
        latency_ms=latency_ms,
        request_id=request_id,
        raw_response=raw_response,
        run_id=run_id,
    )


@app.get("/tts/voices", response_model=TtsVoicesResult)
async def tts_voices() -> TtsVoicesResult:
    voices = tts_client.list_voices()
    return TtsVoicesResult(
        voices=voices,
        default_voice=tts_client.default_voice(),
    )


@app.post("/tts")
async def tts_synthesize(payload: TtsRequest) -> FileResponse:
    ready, detail = tts_client.readiness()
    if not ready:
        raise HTTPException(status_code=503, detail=detail)
    try:
        output_path, used_voice = tts_client.synthesize(
            text=payload.text,
            voice=payload.voice,
            speed=payload.speed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=504, detail="TTS synthesis timed out.") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return FileResponse(
        path=str(output_path),
        media_type="audio/wav",
        filename=f"{used_voice}.wav",
        background=None,
    )


@app.post("/convert-mov")
async def convert_mov(video: UploadFile = File(...)) -> FileResponse:
    if shutil.which("ffmpeg") is None:
        raise HTTPException(status_code=500, detail="ffmpeg is not installed or not in PATH.")
    if not video.filename:
        raise HTTPException(status_code=400, detail="Video filename is required.")
    suffix = Path(video.filename).suffix.lower()
    if suffix != ".mov":
        raise HTTPException(status_code=400, detail="Only .mov files are supported.")

    content = await video.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded video is empty.")
    if len(content) > max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"Video too large. Limit is {max_upload_mb} MB.")

    input_path = converted_dir / f"{uuid4().hex}.mov"
    output_path = converted_dir / f"{input_path.stem}.mp4"
    input_path.write_bytes(content)

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise HTTPException(status_code=500, detail=f"ffmpeg conversion failed: {proc.stderr[-1000:]}")
    finally:
        input_path.unlink(missing_ok=True)

    target_name = f"{Path(video.filename).stem}.mp4"
    return FileResponse(
        path=str(output_path),
        media_type="video/mp4",
        filename=target_name,
        background=None,
    )
