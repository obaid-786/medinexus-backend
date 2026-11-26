"""Central configuration. Everything is env-overridable with safe dev defaults."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    PROJECT_NAME: str = "MediCare AI v3"

    # --- Infrastructure -------------------------------------------------
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://medicare:medicare@localhost:5432/medicare",
    )
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Fernet key used by sqlalchemy-utils EncryptedType (dev default).
    ENCRYPTION_KEY: str = os.getenv(
        "ENCRYPTION_KEY", "ZmDfcTF7_60GrrY167zsiPd67pEvs0ouEkuFwGm2gR0="
    )

    # --- AI -------------------------------------------------------------
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    USE_MEM0: bool = os.getenv("USE_MEM0", "false").lower() == "true"

    # --- Vector store ---------------------------------------------------
    CHROMA_HOST: str = os.getenv("CHROMA_HOST", "")
    CHROMA_PORT: int = int(os.getenv("CHROMA_PORT", "8000"))
    CHROMA_PATH: str = os.getenv("CHROMA_PATH", str(BASE_DIR / "chroma_db"))

    # --- Files ----------------------------------------------------------
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))

    ALLOWED_ORIGINS = ["*"]


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)