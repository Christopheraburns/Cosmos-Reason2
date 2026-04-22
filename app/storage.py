from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


class RunStorage:
    def __init__(self, log_dir: Path, upload_dir: Path) -> None:
        self.log_dir = log_dir
        self.upload_dir = upload_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.log_file = self.log_dir / "runs.jsonl"

    def save_upload(self, filename: str, content: bytes) -> tuple[Path, str]:
        safe_name = Path(filename).name or "upload.bin"
        upload_path = self.upload_dir / f"{uuid4().hex}_{safe_name}"
        upload_path.write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        return upload_path, digest

    def append_run(self, payload: dict) -> str:
        run_id = uuid4().hex
        item = {
            "run_id": run_id,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        with self.log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(item, ensure_ascii=True) + "\n")
        return run_id
