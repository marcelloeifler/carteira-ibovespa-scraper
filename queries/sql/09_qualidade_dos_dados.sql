WITH ultima AS (
    SELECT payloads
    FROM carteira_raw
    WHERE request_params ->> 'index' = 'IBOV'
    ORDER BY collected_at DESC
    LIMIT 1
),
ativos AS (
    SELECT pagina -> 'header' AS header, item
    FROM ultima,
         jsonb_array_elements(ultima.payloads) AS pagina,
         jsonb_array_elements(pagina -> 'results') AS item
),
totais AS (
    SELECT count(*) AS ativos,
           count(DISTINCT item ->> 'cod') AS tickers,
           sum(replace(replace(item ->> 'part', '.', ''), ',', '.')::numeric) AS soma_participacao,
           sum(replace(replace(item ->> 'theoricalQty', '.', ''), ',', '.')::numeric) AS soma_qtd_ativos,
           replace(replace(min(header ->> 'theoricalQty'), '.', ''), ',', '.')::numeric AS qtd_teorica_header
    FROM ativos
)
SELECT ativos,
       soma_participacao,
       soma_qtd_ativos,
       qtd_teorica_header,
       soma_qtd_ativos = qtd_teorica_header AS qtd_bate,
       ativos - tickers AS tickers_repetidos
FROM totais;
