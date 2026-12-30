"""Download day-ahead weather forecasts for Ontario and load them into PostgreSQL.

WHERE THIS FITS
    This is the second ingestion step of the Feature pipeline (the "F" in FTI).
    It only collects raw data. Joining it with the power data comes later.

DATA SOURCE
    Open-Meteo Previous Runs API. "_previous_day2" values were forecast 48 hours
    before each hour, so they are always available before a morning prediction.

Process:
    1. download_weather() requests the forecasts for all cities and returns JSON.
    2. parse_weather() converts the JSON into a list of tuples, one per city per hour.
    3. save() writes those tuples to the weather_hourly table.

The script is safe to run more than once: existing rows are updated, not duplicated.
"""

import time
from datetime import date, datetime, timezone

import psycopg  # connects Python to PostgreSQL and runs SQL
import requests  # sends HTTP requests to download data

# ---------------------------------------------------------------------------
# SETTINGS
# Constants used throughout the file.
# ---------------------------------------------------------------------------

BASE_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
DATABASE = "dbname=clean_power"  # which PostgreSQL database to connect to
FIRST_DATE = date(2024, 1, 21)  # first full day available in the archive

# Latitude and longitude of each city.
CITIES = {
    "Toronto": (43.65, -79.38),   # high electricity demand
    "Ottawa": (45.42, -75.70),    # high electricity demand
    "Chatham": (42.40, -82.19),   # wind farms
    "Goderich": (43.74, -81.71),  # wind farms
    "Kingston": (44.23, -76.49),  # solar farms
}

# Open-Meteo's names for the forecasts made 48 hours ahead.
TEMPERATURE = "temperature_2m_previous_day2"
WIND_SPEED = "wind_speed_10m_previous_day2"
SOLAR = "shortwave_radiation_previous_day2"


# ---------------------------------------------------------------------------
# STEP 1: DOWNLOAD THE DATA
# ---------------------------------------------------------------------------

def download_weather(start: date, end: date, attempts: int = 5) -> list[dict]:
    """Download hourly forecasts for every city, retrying if the request fails.

    Parameters:
        start: the first day to download.
        end: the last day to download (included).
        attempts: the maximum number of tries (default is 5).

    Returns:
        One dictionary per city, in the same order as CITIES.

    Raises:
        RuntimeError: if every attempt fails.
    """
    # The API accepts several cities at once as comma-separated coordinates.
    params = {
        "latitude": ",".join(str(latitude) for latitude, _ in CITIES.values()),
        "longitude": ",".join(str(longitude) for _, longitude in CITIES.values()),
        "hourly": ",".join([TEMPERATURE, WIND_SPEED, SOLAR]),
        "start_date": start.isoformat(),  # formats the date as YYYY-MM-DD
        "end_date": end.isoformat(),
        "timezone": "GMT",  # same as UTC, so there are no clock changes
    }

    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(BASE_URL, params=params, timeout=120)
            response.raise_for_status()  # Raise an exception for HTTP error codes such as 404.
            return response.json()

        # Catch request errors so the loop can try again.
        except requests.RequestException as error:
            print(f"  attempt {attempt} failed: {error}")
            time.sleep(2 * attempt)  # Wait longer after each failure: 2, 4, 6... seconds.
    raise RuntimeError(f"Could not download weather from {start} to {end}")


# ---------------------------------------------------------------------------
# STEP 2: PARSE (convert JSON data into rows)
# ---------------------------------------------------------------------------

def parse_weather(results: list[dict]) -> list[tuple]:
    """Convert the API response into a list of rows, one per city per hour.

    Parameters:
        results: the list returned by download_weather().

    Returns:
        Tuples of (hour_start, city, temperature_c, wind_speed_kmh,
        solar_radiation). Missing values are None, which PostgreSQL stores as NULL.
    """
    rows = []

    # strict=True raises an error if the number of cities doesn't match.
    for city, result in zip(CITIES, results, strict=True):
        hourly = result["hourly"]

        # Solar is averaged over the PREVIOUS hour: the 13:00 value covers
        # 12:00 to 13:00. [1:] shifts it back so it matches hour_start.
        solar_shifted = hourly[SOLAR][1:]

        # zip() stops at the shortest list, so the final hour is skipped
        # because its solar value isn't in this download.
        for hour, temperature, wind_speed, solar in zip(
            hourly["time"], hourly[TEMPERATURE], hourly[WIND_SPEED], solar_shifted
        ):
            hour_start = datetime.fromisoformat(hour).replace(tzinfo=timezone.utc)
            rows.append((hour_start, city, temperature, wind_speed, solar))

    return rows


# ---------------------------------------------------------------------------
# STEP 3: SAVE TO POSTGRESQL
# ---------------------------------------------------------------------------

def save(rows: list[tuple]) -> None:
    """Insert rows into weather_hourly, updating any that already exist.

    Parameters:
        rows: the list of tuples returned by parse_weather().
    """
    # Upsert: the composite primary key (hour_start, city) finds existing rows.
    query = """
        INSERT INTO weather_hourly
            (hour_start, city, temperature_c, wind_speed_kmh, solar_radiation)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (hour_start, city) DO UPDATE SET
            temperature_c = EXCLUDED.temperature_c,
            wind_speed_kmh = EXCLUDED.wind_speed_kmh,
            solar_radiation = EXCLUDED.solar_radiation
    """

    # "with" commits the changes if the block succeeds and undoes them if it fails.
    with psycopg.connect(DATABASE) as connection:
        with connection.cursor() as cursor:
            cursor.executemany(query, rows)  # run the query once per row


# ---------------------------------------------------------------------------
# RUN EVERYTHING
# ---------------------------------------------------------------------------

def main() -> None:
    """Download, parse, and save the weather one year at a time, up to today."""
    today = datetime.now(timezone.utc).date()

    for year in range(FIRST_DATE.year, today.year + 1):  # +1 because range() stops early
        start = max(FIRST_DATE, date(year, 1, 1))

        # Include January 1 of the next year, so December 31 gets its last solar value.
        end = min(today, date(year + 1, 1, 1))

        rows = parse_weather(download_weather(start, end))
        save(rows)
        print(f"{year}: saved {len(rows)} rows")


# Only run main() when this file is run directly, not when it's imported.
if __name__ == "__main__":
    main()