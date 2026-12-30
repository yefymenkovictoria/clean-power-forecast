-- One row per hour of Ontario electricity generation, in MWh.
CREATE TABLE IF NOT EXISTS power_hourly (
    hour_start TIMESTAMPTZ PRIMARY KEY,  -- when the hour begins (must be unique)
    nuclear    REAL,                     -- REAL means a decimal number
    gas        REAL,
    hydro      REAL,
    wind       REAL,
    solar      REAL,
    biofuel    REAL,
    other      REAL
);
