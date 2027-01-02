"""Score simple guesses that the model has to beat.

WHERE THIS FITS
    This is part of the Training pipeline (the "T" in FTI). If XGBoost can't
    beat these baselines, machine learning isn't adding anything.

METRIC
    AUC: how often a random green hour gets a higher score than a random
    non-green hour. 0.5 is a coin flip and 1.0 is perfect.
"""

import pandas as pd
from sklearn.metrics import roc_auc_score

from prepare_data import LABEL, load_data, split_by_time


def score_hour_of_day(train: pd.DataFrame, validation: pd.DataFrame) -> float:
    """Guess using how often each hour of the day was green in the training set.

    Parameters:
        train: the hours to learn the green rates from.
        validation: the hours to make guesses for.

    Returns:
        The AUC on the validation set.
    """
    # The average of a 0/1 label is the fraction of hours that were green.
    green_rate = train.groupby("hour_of_day")[LABEL].mean()
    guesses = validation["hour_of_day"].map(green_rate)
    return roc_auc_score(validation[LABEL], guesses)


def score_past_gas_share(train: pd.DataFrame, validation: pd.DataFrame) -> float:
    """Guess that an hour will be like the same hour 2 days earlier.

    Parameters:
        train: used only to fill in missing gas shares.
        validation: the hours to make guesses for.

    Returns:
        The AUC on the validation set.
    """
    column = "gas_share_48h_ago"
    gas_share = validation[column].fillna(train[column].median())
    return roc_auc_score(validation[LABEL], -gas_share)  # minus: less gas means greener


def main() -> None:
    """Print the size of each set and the score of each baseline."""
    train, validation, test = split_by_time(load_data())

    for name, hours in [("train", train), ("validation", validation), ("test", test)]:
        print(f"{name:10} {len(hours):6} hours, {hours[LABEL].mean():.1%} green")

    # The test set is saved for the final model, so baselines use validation.
    print(f"Hour of day baseline AUC:    {score_hour_of_day(train, validation):.3f}")
    print(f"Past gas share baseline AUC: {score_past_gas_share(train, validation):.3f}")


# Only run main() when this file is run directly, not when it's imported.
if __name__ == "__main__":
    main()