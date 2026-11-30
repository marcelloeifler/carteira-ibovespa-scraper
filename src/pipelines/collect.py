"""Etapa 1: coleta a carteira do dia do Ibovespa na B3 e grava a resposta bruta
no MongoDB (coleção carteira_raw) e no Postgres (tabela carteira_raw, coluna JSONB).

Uso, na raiz do projeto:  python -m src.pipelines.collect
"""

import hashlib
import json
import logging
import time
from datetime import datetime, timezone

from src import config
from src.sources import b3
from src.storage import mongo, postgres

log = logging.getLogger(__name__)

INDEX = "IBOV"
SEGMENT = "2"  # "2" inclui o setor de cada ativo
PAGE_SIZE = 120


def content_hash(payloads: list[dict]) -> str:
    canonical = json.dumps(payloads, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_document(payloads: list[dict], params: dict, collected_at: datetime) -> dict:
    # O coletor não interpreta o JSON da B3: guarda a resposta intacta em "payloads" e só
    # acrescenta o que ele sabe com certeza (o que foi pedido, quando e o hash).
    # Data de vigência e validação ficam para a etapa 2 (src/transform/portfolio.py).
    return {
        "collected_at": collected_at,
        "source_url": b3.BASE_URL,
        "request_params": params,
        "content_hash": content_hash(payloads),
        "payloads": payloads,  # respostas da API sem alterações, uma por página
        # Controle da etapa de carga. Documentos antigos podem não ter processing_error;
        # no Mongo, {campo: null} também encontra campo ausente.
        "processed_at": None,
        "processing_error": None,
    }


def main() -> int:
    config.setup_logging()
    try:
        collected_at = datetime.now(timezone.utc)
        params = b3.request_params(INDEX, SEGMENT, PAGE_SIZE)
        payloads = b3.fetch_portfolio(params)
        document = build_document(payloads, params, collected_at)

        log.info(
            "Coleta de %s: %d página(s), hash %s",
            INDEX, len(payloads), document["content_hash"][:12],
        )

        if config.DRY_RUN:
            log.warning("DRY_RUN ativo: nada foi gravado no MongoDB nem no Postgres")
            return 0
    except Exception:
        log.exception("Falha na coleta")
        return 1

    # Os dois bancos são independentes: a falha de um não impede a gravação no outro.
    results = [save_to_mongo(document), save_to_postgres(document)]
    return 0 if all(results) else 1


def save_to_mongo(document: dict) -> bool:
    timer = _Timer()
    try:
        settings = config.mongo_settings()
        with mongo.get_client(settings) as client:
            # O MongoClient só conecta na primeira operação; o ping força a conexão aqui,
            # para que o tempo dela não se misture com o dos índices.
            client.admin.command("ping")
            timer.lap("conexão")
            collection = client[settings.database][mongo.RAW_COLLECTION]
            mongo.ensure_indexes(collection)
            timer.lap("índices")
            inserted = mongo.save_raw(collection, document)
            timer.lap("gravação")
    except Exception:
        log.exception("Falha ao gravar no MongoDB")
        return False
    _log_saved("MongoDB", f"{settings.database}.{mongo.RAW_COLLECTION}", inserted, timer)
    return True


def save_to_postgres(document: dict) -> bool:
    timer = _Timer()
    try:
        settings = config.postgres_settings()
        with postgres.connect(settings) as conn:
            timer.lap("conexão")
            postgres.ensure_raw_schema(conn)
            conn.commit()
            timer.lap("schema")
            inserted = postgres.save_raw(conn, document)
            conn.commit()  # o commit faz parte da gravação: só aí o dado está salvo
            timer.lap("gravação")
    except Exception:
        log.exception("Falha ao gravar no Postgres")
        return False
    _log_saved("Postgres", f"{settings.database}.{postgres.RAW_TABLE}", inserted, timer)
    return True


class _Timer:
    """Mede o tempo de cada etapa, em milissegundos, desde a etapa anterior."""

    def __init__(self) -> None:
        self.start = self.last = time.perf_counter()
        self.laps: list[tuple[str, float]] = []

    def lap(self, name: str) -> None:
        now = time.perf_counter()
        self.laps.append((name, (now - self.last) * 1000))
        self.last = now

    def summary(self) -> str:
        total = (self.last - self.start) * 1000
        steps = ", ".join(f"{name} {ms:.1f} ms" for name, ms in self.laps)
        return f"{total:.1f} ms ({steps})"


def _log_saved(database: str, target: str, inserted: bool, timer: _Timer) -> None:
    if inserted:
        log.info("%s: documento novo gravado em %s em %s", database, target, timer.summary())
    else:
        log.info(
            "%s: conteúdo já existia em %s; atualizado apenas last_seen_at em %s",
            database, target, timer.summary(),
        )


if __name__ == "__main__":
    raise SystemExit(main())
