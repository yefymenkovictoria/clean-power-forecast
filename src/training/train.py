"""Train an XGBoost model to predict green hours and score it.

WHERE THIS FITS
    This is the main step of the Training pipeline (the "T" in FTI).

Process:
    1. train_model() fits XGBoost on the training set.
    2. evaluate() scores it on hours it has never seen, using AUC.
    3. main() compares the score to the best baseline and lists the top features.
"""

import pandas as pd
from sklearn.metrics import roc_auc_score
from xgboost import XGBClassifier

from baselines import score_hour_of_day
from prepare_data import LABEL, load_data, split_by_time

# ---------------------------------------------------------------------------
# SETTINGS
# Chosen with tune.py for a high validation AUC and a small training gap.
# ---------------------------------------------------------------------------

MODEL_SETTINGS = {
    "n_estimators": 300,      # number of trees
    "learning_rate": 0.05,    # how much each tree changes the prediction
    "max_depth": 3,           # maximum number of questions in a row per tree
    "min_child_weight": 50,   # stops trees from making very small groups
    "reg_lambda": 20,         # shrinks each leaf's correction
    "subsample": 0.8,         # each tree sees a random 80% of the hours
    "colsample_bytree": 0.8,  # each tree sees a random 80% of the features
    "random_state": 42,       # gives the same result on every run
}


def get_features(data: pd.DataFrame) -> list[str]:
    """Return the name of every column except the time and the label."""
    return [column for column in data.columns if column not in ("hour_start", LABEL)]


# ---------------------------------------------------------------------------
# STEP 1: TRAIN
# ---------------------------------------------------------------------------

def train_model(train: pd.DataFrame) -> XGBClassifier:
    """Fit XGBoost on the training set.

    Parameters:
        train: the training hours, with features and label.

    Returns:
        The trained model. XGBoost handles missing values by itself.
    """
    model = XGBClassifier(**MODEL_SETTINGS)  # creates an untrained model; "**" unpacks each setting
    model.fit(train[get_features(train)], train[LABEL]) # trains the model on the features and label
    return model


# ---------------------------------------------------------------------------
# STEP 2: EVALUATE
# ---------------------------------------------------------------------------

def evaluate(model: XGBClassifier, data: pd.DataFrame) -> float:
    """Return the model's AUC on a set of hours.

    Parameters:
        model: the trained model.
        data: the hours to score, with features and label.
    """
    # predict_proba() returns two columns: not green and green. [:, 1] keeps green. The model only gets the features (clues) here
    chances = model.predict_proba(data[get_features(data)])[:, 1]
    return roc_auc_score(data[LABEL], chances) # compares the chances to the real answers


# ---------------------------------------------------------------------------
# RUN EVERYTHING
# ---------------------------------------------------------------------------

def main() -> None:
    """Train the model, compare it to the baseline, and show the top features."""
    train, validation, _ = split_by_time(load_data())  # "_": the test set isn't used yet
    model = train_model(train)

    print(f"Features used:  {len(get_features(train))}")
    print(f"Baseline AUC:   {score_hour_of_day(train, validation):.3f}")
    print(f"Training AUC:   {evaluate(model, train):.3f}")
    print(f"Validation AUC: {evaluate(model, validation):.3f}")

    # Importance shows how much each feature helped the trees separate the hours.
    importance = pd.Series(model.feature_importances_, index=get_features(train))
    print("\nTop 5 features:")
    print(importance.nlargest(5).round(3).to_string())


# Only run main() when this file is run directly, not when it's imported.
if __name__ == "__main__":
    main()