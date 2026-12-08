import os
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit


def default_database_url() -> str:
    if os.getenv("APP_ENV", "development").lower() == "production" and os.getenv("POSTGRES_PASSWORD"):
        password = quote(os.environ["POSTGRES_PASSWORD"], safe="")
        return f"postgresql+psycopg://knowledge:{password}@db:5432/knowledge"
    return "postgresql+psycopg://knowledge:knowledge@localhost:5432/knowledge"


def local_ollama_url() -> str:
    value = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    parsed = urlsplit(value)
    allowed_hosts = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(
            "OLLAMA_BASE_URL은 로컬 Ollama 주소만 사용할 수 있습니다 "
            "(localhost, 127.0.0.1, ::1, host.docker.internal)."
        )
    return value


class Settings:
    app_env = os.getenv("APP_ENV", "development").lower()
    database_url = os.getenv("DATABASE_URL") or default_database_url()
    ollama_base_url = local_ollama_url()
    chat_model = os.getenv("OLLAMA_CHAT_MODEL", "qwen3:4b-instruct")
    embedding_model = os.getenv("OLLAMA_EMBEDDING_MODEL", "embeddinggemma")
    ollama_keep_alive = os.getenv("OLLAMA_KEEP_ALIVE", "30m")
    storage_dir = Path(os.getenv("STORAGE_DIR", "./data/uploads"))
    max_upload_bytes = 20 * 1024 * 1024
    chunk_chars = int(os.getenv("CHUNK_CHARS", "1000"))
    chunk_overlap = int(os.getenv("CHUNK_OVERLAP", "150"))
    max_cosine_distance = float(os.getenv("MAX_COSINE_DISTANCE", "0.68"))
    auth_cookie_secure = os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true"
    app_origin = os.getenv("APP_ORIGIN", "http://localhost:5173").rstrip("/")
    kakao_client_id = os.getenv("KAKAO_CLIENT_ID", "")
    kakao_client_secret = os.getenv("KAKAO_CLIENT_SECRET", "")
    kakao_redirect_uri = os.getenv("KAKAO_REDIRECT_URI") or f"{app_origin}/api/auth/kakao/callback"
    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    smtp_from = os.getenv("SMTP_FROM", "")

    def __init__(self) -> None:
        if self.chunk_chars <= 0 or self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_chars:
            raise ValueError("CHUNK_CHARS must be positive and CHUNK_OVERLAP must be smaller.")
        if not 0 <= self.max_cosine_distance <= 2:
            raise ValueError("MAX_COSINE_DISTANCE must be between 0 and 2.")
        if self.app_env not in {"development", "production"}:
            raise ValueError("APP_ENV must be development or production.")
        if self.app_env != "production":
            return
        origin = urlsplit(self.app_origin)
        if (
            origin.scheme != "https" or not origin.hostname or origin.username or origin.password
            or origin.path or origin.query or origin.fragment
        ):
            raise ValueError("Production APP_ORIGIN must be an HTTPS origin without a path.")
        if not self.auth_cookie_secure:
            raise ValueError("Production requires AUTH_COOKIE_SECURE=true.")
        database = urlsplit(self.database_url)
        if (
            database.scheme != "postgresql+psycopg" or not database.hostname
            or not database.password or len(unquote(database.password)) < 20
            or unquote(database.password) in {
                "knowledge", "local-dev-only", "replace-with-a-long-random-password",
                "replace-with-32-random-url-safe-characters",
                "replace-with-unique-long-random-password",
            }
        ):
            raise ValueError("Production requires PostgreSQL with a unique password of at least 20 characters.")
        if not self.storage_dir.is_absolute():
            raise ValueError("Production STORAGE_DIR must be an absolute path.")


settings = Settings()
