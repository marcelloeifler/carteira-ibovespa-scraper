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
SELECT campo.key COLLATE "C" AS chave,
       count(*) AS ativos,
       array_agg(DISTINCT jsonb_typeof(campo.value) ORDER BY jsonb_typeof(campo.value)) AS tipos,
       count(*) FILTER (WHERE campo.value IN ('null'::jsonb, '""'::jsonb)) AS vazios
FROM ativos,
     jsonb_each(item) AS campo
GROUP BY 1
ORDER BY chave;
