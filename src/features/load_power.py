"""Download Ontario's hourly electricity data and load it into PostgreSQL.

WHERE THIS FITS
    This is the first step of the Feature pipeline (the "F" in FTI).
    It only collects raw data. Building clues for the model comes later.

DATA SOURCE
    IESO "Generator Output by Fuel Type Hourly" report, one XML file per year.

THE FLOW
    download_year()  ->  parse_year()  ->  save()
    get the file         pick out the      put it in
                         numbers           PostgreSQL

Safe to run more than once: existing hours are updated, not duplicated.
"""

import time
import xml.etree.ElementTree as ET  # built-in tool for reading XML files
from datetime import datetime, timedelta, timezone

import psycopg  # lets Python talk to PostgreSQL
import requests  # downloads files from the web

# ---------------------------------------------------------------------------
# SETTINGS
# Values we may want to change later, kept in one place.
# ---------------------------------------------------------------------------

BASE_URL = "https://reports-public.ieso.ca/public/GenOutputbyFuelHourly"
DATABASE = "dbname=clean_power"  # which PostgreSQL database to connect to
FIRST_YEAR = 2015  # the oldest year IESO publishes in this report

# The fuel columns, in the same order as in the power_hourly table.
FUELS = ["nuclear", "gas", "hydro", "wind", "solar", "biofuel", "other"]

# IESO stays on Eastern Standard Time (UTC-5) all year, even in summer.
# Python needs to know this so each hour lines up with the weather data.
EST = timezone(timedelta(hours=-5))


# ---------------------------------------------------------------------------
# STEP 1: DOWNLOAD
# ---------------------------------------------------------------------------

def download_year(year: int, attempts: int = 5) -> bytes:
    """Download one year's XML file.

    What it does:
        Asks the IESO website for the file. If the connection drops, it waits
        a little and tries again, waiting longer each time.

    Parameters:
        year: which year to download, such as 2024.
        attempts: how many times to try before giving up.

    Returns:
        The raw contents of the XML file.
    """
    url = f"{BASE_URL}/PUB_GenOutputbyFuelHourly_{year}.xml"
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, timeout=120)  # give up after 120 quiet seconds
            response.raise_for_status()  # turns errors like "404 not found" into exceptions
            ET.fromstring(response.content)  # fails if the file arrived incomplete
            return response.content
        except (requests.RequestException, ET.ParseError) as error:
            print(f"  attempt {attempt} failed: {error}")
            time.sleep(2 * attempt)  # wait 2 seconds, then 4, then 6...
    raise RuntimeError(f"Could not download {year}")


# ---------------------------------------------------------------------------
# STEP 2: PARSE (turn messy XML into neat rows)
# ---------------------------------------------------------------------------

def parse_year(xml_bytes: bytes) -> list[tuple]:
    """Turn one XML file into a list of rows, one per hour.

    What it does:
        The file is nested like folders: day -> hour -> fuel -> output.
        We open each layer and collect the numbers. The "{*}" in the tag names
        means "ignore the XML namespace", a long prefix on every tag.

    Parameters:
        xml_bytes: the raw file from download_year().

    Returns:
        Rows shaped like (hour_start, nuclear, gas, hydro, ...).
        A fuel that wasn't reported becomes None, which SQL stores as NULL.
    """
    rows = []
    for day in ET.fromstring(xml_bytes).iterfind(".//{*}DailyData"):
        date = datetime.strptime(day.findtext("{*}Day"), "%Y-%m-%d")

        for hour in day.iterfind("{*}HourlyData"):
            # IESO numbers hours 1 to 24. "Hour 1" is midnight to 1 am,
            # so it starts at 0:00. That's why we subtract 1.
            hour_number = int(hour.findtext("{*}Hour"))
            hour_start = (date + timedelta(hours=hour_number - 1)).replace(tzinfo=EST)

            # Collect this hour's output, such as {"gas": 4303.0, "wind": 3269.0}
            output = {}
            for fuel in hour.iterfind("{*}FuelTotal"):
                value = fuel.findtext("{*}EnergyValue/{*}Output")
                if value:
                    output[fuel.findtext("{*}Fuel").strip().lower()] = float(value)

            # Put the values in the same order as FUELS, so they match the table.
            rows.append((hour_start, *(output.get(fuel) for fuel in FUELS)))
    return rows


# ---------------------------------------------------------------------------
# STEP 3: SAVE TO POSTGRESQL
# ---------------------------------------------------------------------------

def save(rows: list[tuple]) -> None:
    """Save rows to the power_hourly table.

    What it does:
        Runs an "upsert": insert the hour if it's new, update it if it exists.
        EXCLUDED is SQL's name for the new row we were trying to insert.
        The %s placeholders are filled in safely by psycopg.

    Parameters:
        rows: the list from parse_year().
    """
    columns = ", ".join(FUELS)
    placeholders = ", ".join(["%s"] * (len(FUELS) + 1))  # +1 is for hour_start
    updates = ", ".join(f"{fuel} = EXCLUDED.{fuel}" for fuel in FUELS)
    query = f"""
        INSERT INTO power_hourly (hour_start, {columns})
        VALUES ({placeholders})
        ON CONFLICT (hour_start) DO UPDATE SET {updates}
    """
    # "with" saves the changes if all goes well and undoes them if something fails.
    with psycopg.connect(DATABASE) as connection:
        with connection.cursor() as cursor:
            cursor.executemany(query, rows)  # run the query once per row


# ---------------------------------------------------------------------------
# RUN EVERYTHING
# ---------------------------------------------------------------------------

def main() -> None:
    """Download, parse, and save every year from FIRST_YEAR until now."""
    current_year = datetime.now(EST).year
    for year in range(FIRST_YEAR, current_year + 1):  # +1 because range() stops early
        rows = parse_year(download_year(year))
        save(rows)
        print(f"{year}: saved {len(rows)} hours")


# Only run main() when this file is run directly, not when it's imported.
if __name__ == "__main__":
    main()
