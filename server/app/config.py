from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Config:
    db_path: Path
    pow_difficulty: int
    cors_origins: tuple[str, ...]
    host: str
    port: int
    qber_threshold: float = 0.11


def load_config() -> Config:
    raw_db = os.getenv("QEL_DB_PATH", str(ROOT_DIR / "server" / "data" / "qel_lab.db"))
    raw_origins = os.getenv(
        "QEL_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    )
    return Config(
        db_path=Path(raw_db),
        pow_difficulty=max(1, min(5, int(os.getenv("QEL_POW_DIFFICULTY", "2")))),
        cors_origins=tuple(o.strip() for o in raw_origins.split(",") if o.strip()),
        host=os.getenv("QEL_HOST", "0.0.0.0"),
        port=int(os.getenv("QEL_PORT", "8000")),
    )
