WITH ultima AS (
    SELECT payloads
    FROM carteira_raw
    WHERE request_params ->> 'index' = 'IBOV'
    ORDER BY collected_at DESC
    LIMIT 1
)
SELECT payloads -> 0 -> 'header' ->> 'date'                       AS data_texto,
       to_date(payloads -> 0 -> 'header' ->> 'date', 'DD/MM/YY') AS data_referencia
FROM ultima;
