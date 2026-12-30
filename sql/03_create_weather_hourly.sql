-- Weather forecasts made 48 hours ahead, one row per hour per city.
-- Units: temperature in °C, wind speed in km/h, solar radiation in W/m².
CREATE TABLE IF NOT EXISTS weather_hourly (
    hour_start      TIMESTAMPTZ,
    city            TEXT,
    temperature_c   REAL,
    wind_speed_kmh  REAL,
    solar_radiation REAL,

    -- Primary key: uniquely identifies each row, so a city can't have
    -- the same hour twice. Upserts use it to find existing rows.
    PRIMARY KEY (hour_start, city)
);