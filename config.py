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