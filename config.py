"""Настройки приложения (читаются из переменных окружения)."""
import os

DB_CONFIG = dict(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", "5432")),
    dbname=os.getenv("DB_NAME", "trades"),
    user=os.getenv("DB_USER", "trader"),
    password=os.getenv("DB_PASSWORD", "trader"),
)

SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret")

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/app/uploads")
MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(5 * 1024 * 1024)))  # 5 МБ
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}