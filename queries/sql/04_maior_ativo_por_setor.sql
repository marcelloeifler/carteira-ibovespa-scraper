WITH ultima AS (
    SELECT payloads
    FROM carteira_raw
    WHERE request_params ->> 'index' = 'IBOV'
    ORDER BY collected_at DESC
    LIMIT 1
),
ativos AS (
    SELECT item
    FROM ultima,
         jsonb_array_elements(ultima.payloads) AS pagina,
         jsonb_array_elements(pagina -> 'results') AS item
)
SELECT DISTINCT ON (setor)
       (item ->> 'segment') COLLATE "C" AS setor,
       item ->> 'cod' AS ticker,
       replace(replace(item ->> 'part', '.', ''), ',', '.')::numeric AS participacao
FROM ativos
ORDER BY setor, participacao DESC, ticker;
