"""Download Ontario's hourly electricity data and load it into PostgreSQL.

WHERE THIS FITS
    This is the first step of the Feature pipeline (the "F" in FTI), which is ingestion.
    It only collects raw data. Building clues for the model comes later.

DATA SOURCE
    IESO "Generator Output by Fuel Type Hourly" report, one XML file per year.

Process:
    1. download_year() requests the XML file and returns it as bytes.
    2. parse_year() converts the XML into a list of tuples, one per hour.
    3. save() writes those tuples to the power_hourly table.

The script is safe to run more than once: existing hours are updated, not duplicated.
"""

import time
import xml.etree.ElementTree as ET  # built-in XML parser, imported as ET
from datetime import datetime, timedelta, timezone

import psycopg  # connects Python to PostgreSQL and runs SQL
import requests  # sends HTTP requests to download files

# ---------------------------------------------------------------------------
# SETTINGS
# Constants used throughout the file.
# ---------------------------------------------------------------------------

BASE_URL = "https://reports-public.ieso.ca/public/GenOutputbyFuelHourly"
DATABASE = "dbname=clean_power"  # which PostgreSQL database to connect to
FIRST_YEAR = 2015  # earliest year available in this report

# The fuel columns, in the same order as in the power_hourly table.
FUELS = ["nuclear", "gas", "hydro", "wind", "solar", "biofuel", "other"]

# IESO stays on Eastern Standard Time (EST / UTC-5) all year, without daylight savings.
# timedelta sets the offset, and timezone turns it into a time zone object.
EST = timezone(timedelta(hours=-5))


# ---------------------------------------------------------------------------
# STEP 1: DOWNLOAD THE DATA
# ---------------------------------------------------------------------------

def download_year(year: int, attempts: int = 5) -> bytes:
    """Download one year's XML file, retrying if the request fails.

    Parameters:
        year: the year to download, such as 2024.
        attempts: the maximum number of tries (default is 5).

    Returns:
        The contents of the XML file as bytes.

    Raises:
        RuntimeError: if every attempt fails.
    """
    # The f-string inserts the values of BASE_URL and year into the URL.
    url = f"{BASE_URL}/PUB_GenOutputbyFuelHourly_{year}.xml"
    
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, timeout=120)  # Send the request, terminate after 120 seconds of no response.
            response.raise_for_status()  # Raise an exception for HTTP error codes such as 404.
            ET.fromstring(response.content)  # Retry if the file arrived incomplete.
            return response.content

        # Catch request and XML errors so the loop can try again.
        except (requests.RequestException, ET.ParseError) as error:
            print(f"  attempt {attempt} failed: {error}")
            time.sleep(2 * attempt)  # Wait longer after each failure: 2, 4, 6... seconds.
    raise RuntimeError(f"Could not download {year}") # Reached only if every attempt failed.


# ---------------------------------------------------------------------------
# STEP 2: PARSE (convert XML data into rows)
# ---------------------------------------------------------------------------

def parse_year(xml_bytes: bytes) -> list[tuple]:
    """Convert one XML file into a list of rows, one per hour.

    The XML is nested: DailyData > HourlyData > FuelTotal > Output.
    In tag searches, "{*}" ignores the XML namespace (a tag name prefix).

    Parameters:
        xml_bytes: the file returned by download_year().

    Returns:
        Tuples of (hour_start, nuclear, gas, hydro, ...). Missing values are
        None, which PostgreSQL stores as NULL.
    """
    rows = []

    # Loop over every day in the file. ".//" searches all levels of the tree.
    for day in ET.fromstring(xml_bytes).iterfind(".//{*}DailyData"):
        date = datetime.strptime(day.findtext("{*}Day"), "%Y-%m-%d")

        for hour in day.iterfind("{*}HourlyData"):
            # IESO numbers hours 1 to 24. "Hour 1" is midnight to 1 am,
            # so it starts at 0:00. We subtract 1.
            hour_number = int(hour.findtext("{*}Hour"))
            hour_start = (date + timedelta(hours=hour_number - 1)).replace(tzinfo=EST)

            # Store each fuel's output, such as {"gas": 4303.0, "wind": 3269.0}.
            output = {}
            for fuel in hour.iterfind("{*}FuelTotal"):
                value = fuel.findtext("{*}EnergyValue/{*}Output")
                if value: # Skip the missing readings
                    output[fuel.findtext("{*}Fuel").strip().lower()] = float(value) # Clean the name so "GAS" matches "gas" in FUELS.

            rows.append((hour_start, *(output.get(fuel) for fuel in FUELS))) # Build the row in FUELS order. "*" unpacks the values.
    
    return rows


# ---------------------------------------------------------------------------
# STEP 3: SAVE TO POSTGRESQL
# ---------------------------------------------------------------------------

def save(rows: list[tuple]) -> None:
    """Insert rows into power_hourly, updating any hour that already exists.

    Parameters:
        rows: the list of tuples returned by parse_year().
    """
    # Build the parts of the query from FUELS, so the column order matches.
    columns = ", ".join(FUELS)
    placeholders = ", ".join(["%s"] * (len(FUELS) + 1))  # +1 for hour_start
    updates = ", ".join(f"{fuel} = EXCLUDED.{fuel}" for fuel in FUELS)

    # Upsert: insert each row, or update it if hour_start already exists.
    # EXCLUDED refers to the new row that was being inserted.
    query = f"""
        INSERT INTO power_hourly (hour_start, {columns})
        VALUES ({placeholders})
        ON CONFLICT (hour_start) DO UPDATE SET {updates}
    """

    # "with" commits the changes if the block succeeds, undoes them if it
    # fails, and then closes the connection.
    with psycopg.connect(DATABASE) as connection:
        with connection.cursor() as cursor:
            cursor.executemany(query, rows)  # run the query once per row


# ---------------------------------------------------------------------------
# RUN EVERYTHING
# ---------------------------------------------------------------------------

def main() -> None:
    """Download, parse, and save every year from FIRST_YEAR to today."""
    current_year = datetime.now(EST).year

    for year in range(FIRST_YEAR, current_year + 1):  # +1 because range() stops early
        # download_year() runs first, and its result goes into parse_year().
        rows = parse_year(download_year(year))
        save(rows)
        print(f"{year}: saved {len(rows)} hours")


# Only run main() when this file is run directly, not when it's imported.
if __name__ == "__main__":
    main()
