# carteira-ibovespa-scraper

Coleta a carteira teórica do dia do Ibovespa na B3 e guarda a resposta bruta em dois bancos: num documento do MongoDB e numa coluna JSONB do Postgres. O objetivo é comparar os dois como armazenamento de JSON. Numa segunda etapa, os dados de cada origem são tratados e carregados em tabelas relacionais do Postgres.

```
                  ┌─> MongoDB: carteira_raw (documento) ────[2. load]──> Postgres: tabelas tratadas (origem Mongo)
B3 --[1. collect]─┤
                  └─> Postgres: carteira_raw (JSONB) ───────[2. load]──> Postgres: tabelas tratadas (origem Postgres)
```

| Etapa | Comando | O que faz | Situação |
|---|---|---|---|
| 1. Coleta | `python -m src.pipelines.collect` | Busca a carteira na B3 e grava a resposta da API, sem alterações, no MongoDB e no Postgres | pronta |
| 2. Carga | `python -m src.pipelines.load` | Lê os pendentes de cada camada bruta, trata e grava em tabelas separadas por origem | a fazer |
| Comparação | `python -m src.analysis.compare` | Responde as mesmas perguntas no JSON do MongoDB e do Postgres e compara as duas formas | pronta |

## Estrutura

```
src/
  config.py          # variáveis do .env e configuração do log
  pipelines/         # o que você roda, um arquivo por etapa
    collect.py       # etapa 1: B3 -> MongoDB e Postgres
  sources/           # de onde os dados vêm
    b3.py            # cliente da API da B3
  storage/           # para onde os dados vão
    mongo.py
    postgres.py
  transform/         # regras de tratamento (usadas só na etapa 2)
    portfolio.py
  analysis/          # comparação entre os dois bancos
    compare.py       # executável
    questions.py     # perguntas e contornos anotados de cada consulta
queries/
  mongo/             # uma aggregation pipeline por pergunta (cola no Compass)
  sql/               # o mesmo, em SQL sobre JSONB (cola no DBeaver)
sql/
  carteira_raw.sql   # tabela bruta do Postgres (criada pela coleta, se não existir)
docker-compose.yml   # MongoDB 8 e Postgres 17
logs.conf            # formato do log
```

A coleta não interpreta o JSON da B3: ela guarda a resposta intacta e só acrescenta metadados (o que foi pedido, quando e um hash do conteúdo). Assim, uma mudança no formato da API não faz perder nenhuma coleta, e o tratamento pode ser corrigido e refeito a partir do dado bruto.

Os dois bancos são gravados de forma independente: se um falhar, o outro é gravado mesmo assim, e o script termina com código de erro.

## Como rodar

Requisitos: [Docker Desktop](https://www.docker.com/products/docker-desktop/), Python 3.14 e [Poetry](https://python-poetry.org/) 2.

1. Crie o `.env` a partir do modelo e preencha usuários e senhas (use só letras e números):
   ```bash
   cp .env.example .env
   ```
   As senhas só são lidas na primeira vez que os bancos sobem. Para trocá-las depois, é preciso alterá-las também dentro dos bancos.

2. Suba os bancos (com o Docker Desktop aberto):
   ```bash
   docker compose up -d
   ```

3. Instale as dependências:
   ```bash
   poetry install
   ```

4. Rode a coleta, na raiz do projeto:
   ```bash
   poetry run python -m src.pipelines.collect
   ```

Com `DRY_RUN=True` no `.env`, as etapas rodam normalmente, mas nada é gravado em nenhum banco.

## Camada bruta

O mesmo conteúdo é gravado nos dois bancos, com os mesmos campos.

**MongoDB:** banco `carteira_ibovespa` (configurável em `MONGO_DB`), coleção `carteira_raw`:

```js
{
  collected_at: ISODate("..."),   // primeira vez que este conteúdo foi coletado
  last_seen_at: ISODate("..."),   // última vez que este mesmo conteúdo foi visto
  source_url: "https://sistemaswebb3-listados.b3.com.br/indexProxy/indexCall/GetPortfolioDay/",
  request_params: { language: "pt-br", pageSize: 120, index: "IBOV", segment: "2" },  // o que foi pedido à B3
  content_hash: "sha256...",      // índice único: o mesmo conteúdo nunca é gravado duas vezes
  payloads: [ { page: {...}, header: {...}, results: [...] } ],  // resposta da B3, uma por página
  processed_at: null,             // preenchido pela etapa 2
  processing_error: null          // motivo, se a etapa 2 não conseguir tratar o documento
}
```

**Postgres:** banco do `POSTGRES_DB`, tabela `carteira_raw`, definida em [sql/carteira_raw.sql](sql/carteira_raw.sql). As colunas são as mesmas do documento; `request_params`, `payloads` e `processing_error` são `JSONB`.

| | MongoDB | Postgres |
|---|---|---|
| Chave primária | `_id` (`ObjectId`) | `id` (`BIGSERIAL`) |
| Evita duplicatas | índice único `uniq_content_hash` | restrição `UNIQUE` `uniq_content_hash` |
| Upsert | `update_one` com `$setOnInsert` e `$set`, `upsert=True` | `INSERT ... ON CONFLICT (content_hash) DO UPDATE` |
| Índice de consulta | `(request_params.index, collected_at)` | `((request_params ->> 'index'), collected_at)` |

## Comparação das consultas

```bash
poetry run python -m src.analysis.compare              # todas as perguntas
poetry run python -m src.analysis.compare --consultas  # mostra também o texto das consultas
```

O script responde nove perguntas sobre a carteira mais recente nos dois bancos: um ativo específico, os maiores pesos, o peso por setor, o maior ativo de cada setor, um filtro numérico, a separação de espécie e governança, a data de vigência, o schema do JSON e a qualidade dos dados. Para cada pergunta, ele mostra:

- se as respostas dos dois bancos batem;
- o tamanho de cada consulta (estágios da pipeline e caracteres sem espaços);
- se a consulta consegue usar índice, pelo `explain` de cada banco;
- o tempo (mediana de 5 execuções);
- os contornos que cada consulta precisou, anotados em `src/analysis/questions.py`.

As consultas usam só a coleta mais recente, então funcionam com um único registro em cada banco. O script só lê os bancos.

## Visualizar os bancos

- **MongoDB:** [MongoDB Compass](https://www.mongodb.com/products/tools/compass), em `mongodb://localhost:27017`, com o usuário e a senha do `.env` (banco de autenticação `admin`).
- **Postgres:** [DBeaver Community](https://dbeaver.io/), em `localhost:5432`, com o banco, o usuário e a senha do `.env`.
