-- Camada bruta no Postgres: o mesmo documento gravado no MongoDB (coleção carteira_raw),
-- com a resposta da B3 numa coluna JSONB. Executado pela coleta a cada execução.

CREATE TABLE IF NOT EXISTS carteira_raw (
    id                BIGSERIAL   PRIMARY KEY,
    collected_at      TIMESTAMPTZ NOT NULL,   -- primeira vez que este conteúdo foi coletado
    last_seen_at      TIMESTAMPTZ NOT NULL,   -- última vez que este mesmo conteúdo foi visto
    source_url        TEXT        NOT NULL,
    request_params    JSONB       NOT NULL,   -- o que foi pedido à B3
    content_hash      TEXT        NOT NULL,
    payloads          JSONB       NOT NULL,   -- resposta da B3, uma por página
    processed_at      TIMESTAMPTZ,            -- preenchido pela etapa de carga
    processing_error  JSONB,                  -- motivo, se a carga não conseguir tratar
    CONSTRAINT uniq_content_hash UNIQUE (content_hash)
);

-- Equivalente ao índice request_index_collected_at do MongoDB.
CREATE INDEX IF NOT EXISTS request_index_collected_at
    ON carteira_raw ((request_params ->> 'index'), collected_at);
