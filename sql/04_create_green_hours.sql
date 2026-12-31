-- Label for the model: is_green is 1 when an hour's gas share is in the
-- lowest 25% of the previous 30 days, otherwise 0.
CREATE OR REPLACE VIEW green_hours AS

-- Calculate each valid hour's gas share.
WITH shares AS (
    SELECT
        hour_start,
        gas / (nuclear + gas + hydro + wind + solar + biofuel + other) AS gas_share
    FROM power_clean
    WHERE is_valid
      AND hour_start >= '2023-12-15'  -- extra history for the first 30-day windows
),

-- Collect the previous 30 days of gas shares, excluding the current hour.
recent AS (
    SELECT
        hour_start,
        gas_share,
        ARRAY_AGG(gas_share) OVER (
            ORDER BY hour_start
            RANGE BETWEEN INTERVAL '30 days' PRECEDING AND INTERVAL '1 hour' PRECEDING
        ) AS last_30_days
    FROM shares
),

-- Find the 1st quartile (25% point) of each hour's list.
cutoffs AS (
    SELECT
        hour_start,
        gas_share,
        (SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY past_gas_share)
         FROM UNNEST(last_30_days) AS past_gas_share) AS green_cutoff
    FROM recent
    WHERE hour_start >= '2024-01-21'  -- first full day of weather data
)

SELECT
    hour_start,
    gas_share,
    green_cutoff,
    (gas_share <= green_cutoff)::int AS is_green  -- ::int turns true/false into 1/0
FROM cutoffs;