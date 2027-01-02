-- Model features built from past power output. Every value is at least
-- 48 hours old, so it is known when tomorrow's prediction is made.
CREATE OR REPLACE VIEW power_features AS

-- Invalid hours become NULL instead of being removed, because LAG and ROWS
-- count rows, not hours.
WITH hourly AS (
    SELECT
        hour_start,
        CASE WHEN is_valid THEN nuclear END AS nuclear,
        CASE WHEN is_valid THEN
            nuclear + gas + hydro + wind + solar + biofuel + other
        END AS total_output,
        CASE WHEN is_valid THEN
            gas / (nuclear + gas + hydro + wind + solar + biofuel + other)
        END AS gas_share
    FROM power_clean
)

SELECT
    hour_start,

    -- Same hour of the day, 2 days ago and 7 days ago (24 * 7 = 168 hours).
    LAG(gas_share, 48) OVER (ORDER BY hour_start) AS gas_share_48h_ago,
    LAG(gas_share, 168) OVER (ORDER BY hour_start) AS gas_share_7d_ago,

    -- Average over the most recent 24 hours and 30 days (720 hours) available.
    AVG(gas_share) OVER (
        ORDER BY hour_start ROWS BETWEEN 71 PRECEDING AND 48 PRECEDING
    ) AS avg_gas_share_24h,
    AVG(gas_share) OVER (
        ORDER BY hour_start ROWS BETWEEN 767 PRECEDING AND 48 PRECEDING
    ) AS avg_gas_share_30d,

    -- Low nuclear output can mean a reactor is off, which gas often replaces.
    -- Total output shows roughly how much power Ontario is using.
    LAG(nuclear, 48) OVER (ORDER BY hour_start) AS nuclear_48h_ago,
    LAG(total_output, 48) OVER (ORDER BY hour_start) AS total_output_48h_ago
FROM hourly;