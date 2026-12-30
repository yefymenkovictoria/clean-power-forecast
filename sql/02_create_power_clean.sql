-- Cleaned version of power_hourly. The raw table (taken from the IESO) is never changed.
CREATE OR REPLACE VIEW power_clean AS
WITH checked AS (
    SELECT
        hour_start, nuclear, gas, hydro, wind, solar, biofuel,

        -- "other" wasn't reported before April 2025, so NULL becomes 0.
        COALESCE(other, 0) AS other,

        -- Count how many hours share the exact same readings.
        COUNT(*) OVER (PARTITION BY gas, hydro, nuclear, wind, solar) AS times_seen
    FROM power_hourly
)
SELECT
    hour_start, nuclear, gas, hydro, wind, solar, biofuel, other,

    -- An hour is valid if solar was recorded and its readings aren't repeated.
    (solar IS NOT NULL AND times_seen = 1) AS is_valid
FROM checked;