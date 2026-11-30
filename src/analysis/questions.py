"""Perguntas respondidas nos dois bancos, com os contornos que cada consulta precisou.

As consultas ficam em queries/mongo/<slug>.json (aggregation pipeline sobre a coleção
carteira_raw) e queries/sql/<slug>.sql (SQL sobre a tabela carteira_raw). Todas usam só
a coleta mais recente, então funcionam com um único registro em cada banco.
"""

from dataclasses import dataclass, field

from src.config import ROOT_DIR

QUERIES_DIR = ROOT_DIR / "queries"

NUMERO_MONGO = "número vem como texto (\"7,535\"): $replaceAll duas vezes + $toDecimal"
NUMERO_SQL = "número vem como texto (\"7,535\"): replace duas vezes + ::numeric"
ORDEM_SQL = (
    'COLLATE "C" para ordenar texto byte a byte como o MongoDB; '
    "a ordenação padrão do banco (en_US.utf8) é linguística e pode dar outra ordem"
)


@dataclass(frozen=True)
class Question:
    slug: str
    text: str
    columns: tuple[str, ...]
    notes_mongo: list[str] = field(default_factory=list)
    notes_sql: list[str] = field(default_factory=list)


QUESTIONS = [
    Question(
        "01_ativo_na_carteira",
        "A PETR4 está na carteira? Com que participação?",
        ("ticker", "nome", "participacao"),
        notes_mongo=["dois $unwind para abrir payloads[] e results[]", NUMERO_MONGO],
        notes_sql=["dois jsonb_array_elements para abrir payloads[] e results[]", NUMERO_SQL],
    ),
    Question(
        "02_maiores_pesos",
        "Quais são os 10 maiores pesos da carteira?",
        ("ticker", "nome", "participacao"),
        notes_mongo=[NUMERO_MONGO],
        notes_sql=[NUMERO_SQL],
    ),
    Question(
        "03_peso_por_setor",
        "Qual o peso de cada setor?",
        ("setor", "ativos", "peso"),
        notes_mongo=[NUMERO_MONGO],
        notes_sql=[NUMERO_SQL, ORDEM_SQL],
    ),
    Question(
        "04_maior_ativo_por_setor",
        "Qual o maior ativo de cada setor?",
        ("setor", "ticker", "participacao"),
        notes_mongo=[NUMERO_MONGO, "$top dentro do $group escolhe o primeiro de cada grupo (MongoDB 5.2+)"],
        notes_sql=[
            NUMERO_SQL,
            "DISTINCT ON escolhe o primeiro de cada grupo (recurso só do Postgres)",
            ORDEM_SQL,
            'aqui faz diferença: sem COLLATE "C", "Bens Indls / Máqs" vem antes de '
            '"Bens Indls / Mat", e a ordem deixa de bater com a do MongoDB',
        ],
    ),
    Question(
        "05_acima_de_2_por_cento",
        "Quais ativos têm mais de 2% de participação?",
        ("ticker", "nome", "participacao"),
        notes_mongo=[NUMERO_MONGO, "o filtro compara Decimal128 com o número 2 sem conversão"],
        notes_sql=[NUMERO_SQL, "a conversão aparece duas vezes: no SELECT e no WHERE"],
    ),
    Question(
        "06_especie_e_governanca",
        "Quantos ativos há de cada espécie (ON, PN, UNT) e nível de governança (NM, N1, N2)?",
        ("especie", "governanca", "ativos"),
        notes_mongo=[
            '$split por " " gera partes vazias quando há vários espaços ("ON      NM"): '
            "foi preciso um $filter para removê-las",
            "três $set seguidos, porque um estágio não enxerga campos criados nele mesmo",
        ],
        notes_sql=[
            "regexp_split_to_array com \\s+ separa por qualquer quantidade de espaços",
            ORDEM_SQL,
        ],
    ),
    Question(
        "07_data_de_vigencia",
        "Qual a data de vigência da carteira, como data?",
        ("data_texto", "data_referencia"),
        notes_mongo=[
            '$dateFromString não aceita ano com 2 dígitos (%y): o ano foi montado com '
            '$substrCP + $concat ("30/11/26" -> "30/11/2026")',
        ],
        notes_sql=["to_date com 'DD/MM/YY' converte direto"],
    ),
    Question(
        "08_schema_dos_ativos",
        "Quais chaves e tipos existem nos ativos? Algum campo está vazio?",
        ("chave", "ativos", "tipos", "vazios"),
        notes_mongo=["$objectToArray transforma o objeto em pares chave/valor; $type dá o tipo"],
        notes_sql=["jsonb_each transforma o objeto em pares chave/valor; jsonb_typeof dá o tipo", ORDEM_SQL],
    ),
    Question(
        "09_qualidade_dos_dados",
        "A soma das participações dá 100%? As quantidades batem com o total do header? Há tickers repetidos?",
        ("ativos", "soma_participacao", "soma_qtd_ativos", "qtd_teorica_header", "qtd_bate", "tickers_repetidos"),
        notes_mongo=[NUMERO_MONGO, "$group com _id: null para somar tudo num só resultado"],
        notes_sql=[NUMERO_SQL, "o header e os ativos são lidos juntos no mesmo jsonb_array_elements"],
    ),
]
