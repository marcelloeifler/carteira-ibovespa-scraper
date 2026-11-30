"""Responde as mesmas perguntas sobre o JSON bruto no MongoDB e no Postgres e compara.

Para cada pergunta mostra: se as respostas batem, o tamanho de cada consulta, se ela
consegue usar índice, o tempo (mediana de várias execuções) e os contornos anotados.
Só lê os bancos; não grava nada.

Uso, na raiz do projeto:
    python -m src.analysis.compare              # todas as perguntas
    python -m src.analysis.compare --consultas  # mostra também o texto das consultas
"""

import argparse
import json
import logging
import re
import statistics
import time
from datetime import date, datetime
from decimal import Decimal

from bson import json_util
from bson.decimal128 import Decimal128

from src import config
from src.analysis.questions import QUERIES_DIR, QUESTIONS, Question
from src.storage import mongo, postgres

log = logging.getLogger(__name__)

RUNS = 5
PREVIEW_ROWS = 5


def normalize(value):
    """Deixa os valores dos dois bancos comparáveis (Decimal128 x Decimal, datetime x date)."""
    if isinstance(value, Decimal128):
        value = value.to_decimal()
    if isinstance(value, Decimal):
        # normalize() tira zeros à direita ("100.000" e "100" ficam iguais), mas escreve
        # inteiros em notação científica ("1E+2"); quantize devolve a forma "100".
        value = value.normalize()
        return value.quantize(Decimal(1)) if value == value.to_integral() else value
    if isinstance(value, datetime) and value.time() == datetime.min.time():
        return value.date()
    if isinstance(value, list):
        return tuple(normalize(v) for v in value)
    return value


def timed(run) -> tuple[list, float]:
    """Executa RUNS vezes e devolve o último resultado e a mediana em ms."""
    times = []
    for _ in range(RUNS):
        start = time.perf_counter()
        rows = run()
        times.append((time.perf_counter() - start) * 1000)
    return rows, statistics.median(times)


def size(text: str) -> int:
    """Caracteres sem espaços nem quebras de linha: não depende da formatação."""
    return len(re.sub(r"\s", "", text))


def run_mongo(collection, question: Question, pipeline: list) -> tuple[list, float]:
    def run():
        return [
            tuple(normalize(doc.get(c)) for c in question.columns)
            for doc in collection.aggregate(pipeline)
        ]
    return timed(run)


def run_sql(conn, question: Question, sql: str) -> tuple[list, float]:
    def run():
        cur = conn.execute(sql)
        names = [d.name for d in cur.description]
        idx = [names.index(c) for c in question.columns]
        return [tuple(normalize(row[i]) for i in idx) for row in cur.fetchall()]
    return timed(run)


def explain_mongo(db, pipeline: list) -> str:
    plan = json_util.dumps(db.command("aggregate", mongo.RAW_COLLECTION, pipeline=pipeline, explain=True))
    indexes = sorted(set(re.findall(r'"indexName": "([^"]+)"', plan)))
    if indexes:
        return "usa índice " + ", ".join(indexes)
    return "lê a coleção inteira (COLLSCAN)" if "COLLSCAN" in plan else "sem informação de índice"


def explain_sql(conn, sql: str) -> str:
    # Com um único registro, o Postgres prefere ler a tabela toda mesmo podendo usar índice.
    # Desligar a leitura sequencial nesta transação mostra se a consulta CONSEGUE usar um.
    with conn.transaction():
        conn.execute("SET LOCAL enable_seqscan = off")
        plan = conn.execute("EXPLAIN (FORMAT JSON) " + sql).fetchone()[0]
    indexes = sorted(set(re.findall(r'"Index Name": "([^"]+)"', json.dumps(plan))))
    if indexes:
        return "usa índice " + ", ".join(indexes)
    return "lê a tabela inteira (Seq Scan)"


def preview(rows: list) -> list[str]:
    lines = [f"        {row}" for row in rows[:PREVIEW_ROWS]]
    if len(rows) > PREVIEW_ROWS:
        lines.append(f"        ... (+{len(rows) - PREVIEW_ROWS} linhas)")
    return lines or ["        (nenhuma linha)"]


def compare(question: Question, db, conn, show_queries: bool) -> bool:
    mongo_path = QUERIES_DIR / "mongo" / f"{question.slug}.json"
    sql_path = QUERIES_DIR / "sql" / f"{question.slug}.sql"
    mongo_text = mongo_path.read_text(encoding="utf-8")
    sql = sql_path.read_text(encoding="utf-8")
    pipeline = json.loads(mongo_text)

    mongo_rows, mongo_ms = run_mongo(db[mongo.RAW_COLLECTION], question, pipeline)
    conn.commit()
    sql_rows, sql_ms = run_sql(conn, question, sql)
    conn.commit()
    same = mongo_rows == sql_rows

    lines = [
        f"[{question.slug[:2]}] {question.text}",
        f"    Respostas iguais: {'sim' if same else 'NÃO'}",
    ]
    if same:
        lines += ["    Resultado:", *preview(mongo_rows)]
    else:
        lines += ["    Resultado no MongoDB:", *preview(mongo_rows),
                  "    Resultado no Postgres:", *preview(sql_rows)]
    lines += [
        f"    MongoDB : {len(pipeline)} estágios, {size(mongo_text)} caracteres | "
        f"{mongo_ms:.2f} ms | {explain_mongo(db, pipeline)}",
        f"    Postgres: {size(sql)} caracteres | {sql_ms:.2f} ms | {explain_sql(conn, sql)}",
    ]
    lines += [f"    Contorno no MongoDB : {n}" for n in question.notes_mongo]
    lines += [f"    Contorno no Postgres: {n}" for n in question.notes_sql]
    lines += [f"    Consultas: {mongo_path.relative_to(config.ROOT_DIR)} | {sql_path.relative_to(config.ROOT_DIR)}"]
    if show_queries:
        lines += ["    --- MongoDB ---", mongo_text.rstrip(), "    --- Postgres ---", sql.rstrip()]
    log.info("\n".join(lines))
    return same


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--consultas", action="store_true", help="mostra o texto das consultas")
    args = parser.parse_args()

    config.setup_logging()
    try:
        ms, ps = config.mongo_settings(), config.postgres_settings()
        with mongo.get_client(ms) as client, postgres.connect(ps) as conn:
            db = client[ms.database]
            results = [compare(q, db, conn, args.consultas) for q in QUESTIONS]
    except Exception:
        log.exception("Falha na comparação")
        return 1

    equal = sum(results)
    log.info("Perguntas com respostas iguais nos dois bancos: %d de %d", equal, len(results))
    return 0 if equal == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
