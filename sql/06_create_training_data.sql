-- Final table for model training: one row per hour with the label and 22 features
-- (3 calendar, 4 past power, 15 weather forecast).
CREATE OR REPLACE VIEW training_data AS

-- Weather has 5 rows per hour (one per city). Pivot it to one row per hour,
-- so the join doesn't create 5 copies of each label.
WITH weather AS (
    SELECT
        hour_start,

        MAX(temperature_c) FILTER (WHERE city = 'Toronto') AS toronto_temp,
        MAX(wind_speed_kmh) FILTER (WHERE city = 'Toronto') AS toronto_wind,
        MAX(solar_radiation) FILTER (WHERE city = 'Toronto') AS toronto_solar,

        MAX(temperature_c) FILTER (WHERE city = 'Ottawa') AS ottawa_temp,
        MAX(wind_speed_kmh) FILTER (WHERE city = 'Ottawa') AS ottawa_wind,
        MAX(solar_radiation) FILTER (WHERE city = 'Ottawa') AS ottawa_solar,

        MAX(temperature_c) FILTER (WHERE city = 'Chatham') AS chatham_temp,
        MAX(wind_speed_kmh) FILTER (WHERE city = 'Chatham') AS chatham_wind,
        MAX(solar_radiation) FILTER (WHERE city = 'Chatham') AS chatham_solar,

        MAX(temperature_c) FILTER (WHERE city = 'Goderich') AS goderich_temp,
        MAX(wind_speed_kmh) FILTER (WHERE city = 'Goderich') AS goderich_wind,
        MAX(solar_radiation) FILTER (WHERE city = 'Goderich') AS goderich_solar,

        MAX(temperature_c) FILTER (WHERE city = 'Kingston') AS kingston_temp,
        MAX(wind_speed_kmh) FILTER (WHERE city = 'Kingston') AS kingston_wind,
        MAX(solar_radiation) FILTER (WHERE city = 'Kingston') AS kingston_solar
    FROM weather_hourly
    GROUP BY hour_start
)

SELECT
    hour_start,
    is_green,  -- the label

    -- Calendar features use local time, because people's routines follow the clock.
    EXTRACT(HOUR FROM hour_start AT TIME ZONE 'America/Toronto')::int AS hour_of_day,
    EXTRACT(ISODOW FROM hour_start AT TIME ZONE 'America/Toronto')::int AS day_of_week,  -- 1 = Monday
    EXTRACT(MONTH FROM hour_start AT TIME ZONE 'America/Toronto')::int AS month,

    -- Past power features.
    gas_share_48h_ago,
    gas_share_7d_ago,
    avg_gas_share_24h,
    avg_gas_share_30d,

    -- Weather forecasts made 48 hours ahead.
    toronto_temp, toronto_wind, toronto_solar,
    ottawa_temp, ottawa_wind, ottawa_solar,
    chatham_temp, chatham_wind, chatham_solar,
    goderich_temp, goderich_wind, goderich_solar,
    kingston_temp, kingston_wind, kingston_solar

-- gas_share and green_cutoff are left out because they reveal the label.
FROM green_hours
JOIN power_features USING (hour_start)
JOIN weather USING (hour_start);