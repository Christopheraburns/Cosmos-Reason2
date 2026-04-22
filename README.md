# NIM Cosmos-Reason2:2b Web Explorer

Minimal FastAPI + HTML app for testing text+video prompts against an NVIDIA NIM container.

## Features
- `/health` endpoint for backend/NIM reachability.
- `/infer` endpoint for prompt + optional video upload.
- `/convert` page and `/convert-mov` endpoint for `.mov` to `.mp4`.
- Hybrid offline TTS: browser speech first, backend `/tts` fallback.
- Retry/timeout handling for NIM calls.
- Local run history in `data/runs.jsonl`.
- Minimal browser UI at `/`.

## Quick start
1. Copy env defaults:
   - `cp .env.example .env`
2. Create and activate a virtual env:
   - `python3 -m venv .venv`
   - `source .venv/bin/activate`
3. Install dependencies:
   - `pip install -r requirements.txt`
4. Run the app:
   - `uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload`
5. Open:
   - `http://localhost:8080`

## Environment variables
- `NIM_BASE_URL` (default `http://localhost:8000`)
- `NIM_API_KEY` (optional bearer token)
- `NIM_MODEL` (default `nvidia/cosmos-reason2-2b`)
- `NIM_TIMEOUT_SECONDS` (default `180`)
- `NIM_MAX_RETRIES` (default `2`)
- `NIM_VIDEO_PART_TYPE` (default `video_url`)
- `TTS_ENGINE` (default `piper`)
- `TTS_VOICE_DIR` (default `voices`)
- `TTS_DEFAULT_VOICE` (default empty, set this in `.env`)
- `TTS_MAX_CHARS` (default `3000`)
- `TTS_TIMEOUT_SECONDS` (default `30`)
- `TTS_OUTPUT_DIR` (default `tts_audio`)
- `APP_MAX_UPLOAD_MB` (default `200`)
- `APP_LOG_DIR` (default `data`)
- `APP_UPLOAD_DIR` (default `uploads`)

## Notes
- Accepted video MIME types: `video/mp4`, `video/webm`, `video/quicktime`, `video/x-matroska`.
- The backend sends OpenAI-compatible chat payloads to `NIM_BASE_URL/v1/chat/completions`.
- MOV conversion requires `ffmpeg` to be installed and available on your `PATH`.
- For backend TTS fallback, install `piper` and place at least one `.onnx` voice model in `voices/`.

## TTS setup
1. Install `piper` and confirm `piper --help` works.
2. Download a voice model (`*.onnx`) into `voices/`.
3. Set `TTS_DEFAULT_VOICE` to the filename stem (without `.onnx`).
4. Restart the app and use the TTS controls under model output.
