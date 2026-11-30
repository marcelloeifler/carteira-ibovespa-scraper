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
),
partes AS (
    SELECT regexp_split_to_array(trim(item ->> 'type'), '\s+') AS p
    FROM ativos
)
SELECT p[1] COLLATE "C" AS especie,
       CASE WHEN p[cardinality(p)] IN ('NM', 'N1', 'N2', 'MA', 'M2')
            THEN p[cardinality(p)]
            ELSE 'sem nível'
       END COLLATE "C" AS governanca,
       count(*) AS ativos
FROM partes
GROUP BY 1, 2
ORDER BY especie, governanca;
