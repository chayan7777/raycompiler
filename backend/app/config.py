"""Runtime configuration loaded from environment variables."""

from dataclasses import dataclass
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env.local")


@dataclass(frozen=True)
class Settings:
    """Application settings for Ray Compiler backend."""

    execution_mode: str
    colab_bridge_url: str
    colab_bridge_secret: str
    execution_timeout_seconds: int
    max_output_chars: int
    database_path: Path
    database_url: str = ""
    b2_key_id: str = ""
    b2_application_key: str = ""
    b2_bucket_name: str = ""
    b2_object_name: str = "ray_compiler_snapshot.db.zlib"
    public_frontend_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        """Load configuration from environment variables with safe defaults."""
        raw_mode = os.getenv("EXECUTION_MODE", "hybrid").strip().lower()
        mode = raw_mode if raw_mode in {"hybrid", "colab", "local"} else "hybrid"

        db_raw = os.getenv("DATABASE_PATH", "ray_compiler.db").strip()
        db_path = Path(db_raw)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path

        db_url = os.getenv("DATABASE_URL", "").strip()
        if db_url.startswith("postgres://"):
            db_url = "postgresql://" + db_url[len("postgres://") :]

        timeout = int(os.getenv("EXECUTION_TIMEOUT_SECONDS", "30"))
        max_chars = int(os.getenv("MAX_OUTPUT_CHARS", "65536"))
        smtp_port = int(os.getenv("SMTP_PORT", "587"))

        return cls(
            execution_mode=mode,
            colab_bridge_url=os.getenv("COLAB_BRIDGE_URL", "").strip().rstrip("/"),
            colab_bridge_secret=os.getenv("COLAB_BRIDGE_SECRET", "").strip(),
            execution_timeout_seconds=max(1, min(timeout, 120)),
            max_output_chars=max(1024, min(max_chars, 262144)),
            database_path=db_path,
            database_url=db_url,
            b2_key_id=os.getenv("B2_KEY_ID", "").strip(),
            b2_application_key=os.getenv("B2_APPLICATION_KEY", "").strip(),
            b2_bucket_name=os.getenv("B2_BUCKET_NAME", "").strip(),
            b2_object_name=os.getenv("B2_OBJECT_NAME", "ray_compiler_snapshot.db.zlib").strip()
            or "ray_compiler_snapshot.db.zlib",
            public_frontend_url=os.getenv("PUBLIC_FRONTEND_URL", "").strip(),
            smtp_host=os.getenv("SMTP_HOST", "").strip(),
            smtp_port=smtp_port,
            smtp_user=os.getenv("SMTP_USER", "").strip(),
            smtp_password=os.getenv("SMTP_PASSWORD", "").strip(),
            smtp_from=os.getenv("SMTP_FROM", "").strip(),
        )


settings = Settings.from_env()
