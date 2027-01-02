"""Load the training data from PostgreSQL and split it by time.

WHERE THIS FITS
    This is the first step of the Training pipeline (the "T" in FTI).
    The baselines and the model both use this split, so their scores are comparable.

Process:
    1. load_data() reads the training_data view into a DataFrame.
    2. split_by_time() divides it into training, validation and test sets.
"""

import pandas as pd
from sqlalchemy import create_engine  # connects pandas to PostgreSQL

# ---------------------------------------------------------------------------
# SETTINGS
# ---------------------------------------------------------------------------

DATABASE_URL = "postgresql+psycopg:///clean_power"
LABEL = "is_green"

# Train: before January 2026. Validation: January to June. Test: July onwards.
VALIDATION_START = "2026-01-01"
TEST_START = "2026-07-01"


# ---------------------------------------------------------------------------
# STEP 1: LOAD THE DATA
# ---------------------------------------------------------------------------

def load_data() -> pd.DataFrame:
    """Read the label and features for every hour, oldest first.

    Returns:
        A DataFrame with one row per hour and hour_start in Ontario time.
    """
    query = "SELECT * FROM training_data ORDER BY hour_start"
    data = pd.read_sql(query, create_engine(DATABASE_URL))

    # Use one time zone for the whole column, so dates compare correctly.
    data["hour_start"] = pd.to_datetime(data["hour_start"], utc=True).dt.tz_convert("America/Toronto")
    return data


# ---------------------------------------------------------------------------
# STEP 2: SPLIT BY TIME
# ---------------------------------------------------------------------------

def split_by_time(data: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split the data into training, validation and test sets by date.

    A random split would put neighbouring hours, which are almost identical,
    in both training and test sets and make the scores look too good.

    Parameters:
        data: the DataFrame returned by load_data().

    Returns:
        The training, validation and test sets, in that order.
    """
    hour = data["hour_start"]
    train = data[hour < VALIDATION_START]
    validation = data[(hour >= VALIDATION_START) & (hour < TEST_START)]
    test = data[hour >= TEST_START]
    return train, validation, test