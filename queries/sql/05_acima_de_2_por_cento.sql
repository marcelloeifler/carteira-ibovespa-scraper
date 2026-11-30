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
SELECT item ->> 'cod'   AS ticker,
       item ->> 'asset' AS nome,
       replace(replace(item ->> 'part', '.', ''), ',', '.')::numeric AS participacao
FROM ativos
WHERE replace(replace(item ->> 'part', '.', ''), ',', '.')::numeric > 2
ORDER BY participacao DESC, ticker;
