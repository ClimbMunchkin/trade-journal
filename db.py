"""Подключение к PostgreSQL и инициализация схемы."""
import time
import psycopg2

from config import DB_CONFIG


def get_conn():
    """Новое соединение с БД (вызывающий сам закрывает через with)."""
    return psycopg2.connect(**DB_CONFIG)


def wait_for_db(retries: int = 30, delay: int = 2) -> None:
    """Ждём, пока Postgres поднимется (важно при docker-compose up)."""
    for i in range(retries):
        try:
            with get_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
            return
        except psycopg2.OperationalError:
            if i == retries - 1:
                raise
            time.sleep(delay)


def init_db() -> None:
    """Создаём таблицу trades, если её ещё нет, и добираем новые колонки."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id           SERIAL PRIMARY KEY,
                    symbol       TEXT             NOT NULL,
                    direction    TEXT             NOT NULL
                                 CHECK (direction IN ('LONG','SHORT')),
                    entry_price  DOUBLE PRECISION NOT NULL,
                    exit_price   DOUBLE PRECISION NOT NULL,
                    quantity     DOUBLE PRECISION NOT NULL,
                    entry_date   TIMESTAMP        NOT NULL,
                    exit_date    TIMESTAMP        NOT NULL,
                    fees         DOUBLE PRECISION DEFAULT 0,
                    notes        TEXT             DEFAULT '',
                    screenshot   TEXT             DEFAULT NULL
                )
            """)
            # Миграция для существующих таблиц (созданных до появления скриншотов)
            cur.execute("""
                ALTER TABLE trades
                ADD COLUMN IF NOT EXISTS screenshot TEXT DEFAULT NULL
            """)