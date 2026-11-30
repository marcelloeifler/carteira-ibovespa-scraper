"""Acesso ao Postgres."""

import psycopg
from psycopg.types.json import Jsonb

from src.config import ROOT_DIR, PostgresSettings

RAW_TABLE = "carteira_raw"
RAW_SCHEMA_FILE = ROOT_DIR / "sql" / "carteira_raw.sql"


def connect(settings: PostgresSettings) -> psycopg.Connection:
    return psycopg.connect(
        host=settings.host,
        port=settings.port,
        user=settings.user,
        password=settings.password,
        dbname=settings.database,
        connect_timeout=5,
    )


def ensure_raw_schema(conn: psycopg.Connection) -> None:
    """Cria a tabela e os índices da camada bruta, se ainda não existirem."""
    conn.execute(RAW_SCHEMA_FILE.read_text(encoding="utf-8"))


def save_raw(conn: psycopg.Connection, document: dict) -> bool:
    """Grava o documento; se o mesmo conteúdo já existir, só atualiza last_seen_at.

    Mesmo comportamento do upsert do MongoDB (save_raw em storage/mongo.py).
    Retorna True quando uma linha nova foi inserida.
    """
    row = conn.execute(
        """
        INSERT INTO carteira_raw (
            collected_at, last_seen_at, source_url, request_params,
            content_hash, payloads, processed_at, processing_error
        )
        VALUES (%(collected_at)s, %(collected_at)s, %(source_url)s, %(request_params)s,
                %(content_hash)s, %(payloads)s, NULL, NULL)
        ON CONFLICT (content_hash) DO UPDATE
            SET last_seen_at = EXCLUDED.last_seen_at
        RETURNING (xmax = 0) AS inserted
        """,
        {
            "collected_at": document["collected_at"],
            "source_url": document["source_url"],
            "request_params": Jsonb(document["request_params"]),
            "content_hash": document["content_hash"],
            "payloads": Jsonb(document["payloads"]),
        },
    ).fetchone()
    # xmax = 0 só vale para a linha recém-inserida; numa atualização ele é diferente de 0.
    return row[0]
