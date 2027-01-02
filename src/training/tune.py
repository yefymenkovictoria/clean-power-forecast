"""Compare XGBoost settings and record every experiment in MLflow.

WHERE THIS FITS
    This is part of the Training pipeline (the "T" in FTI). It finds settings
    that score well on new hours without memorizing the training data.

Process:
    1. Train one model for each group of settings in EXPERIMENTS.
    2. Log its settings and AUC scores to MLflow, in the local file mlflow.db.
    3. Print the results, best validation AUC first.
"""

import mlflow
import pandas as pd
from xgboost import XGBClassifier

from prepare_data import LABEL, load_data, split_by_time
from train import evaluate, get_features

# ---------------------------------------------------------------------------
# SETTINGS
# Each experiment changes only the listed settings and keeps the rest.
# ---------------------------------------------------------------------------

TRACKING_URI = "sqlite:///mlflow.db"

# The first model's settings, which every experiment starts from.
START_SETTINGS = {
    "n_estimators": 300,
    "learning_rate": 0.05,
    "max_depth": 4,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": 42,
}

# min_child_weight: higher values stop trees from making very small groups.
# reg_lambda: higher values shrink each leaf's correction.
EXPERIMENTS = {
    "first model": {},
    "deeper trees": {"max_depth": 6},
    "shallower trees": {"max_depth": 3},
    "fewer trees": {"n_estimators": 150},
    "larger groups": {"min_child_weight": 50},
    "larger groups, smaller steps": {"min_child_weight": 50, "reg_lambda": 20},
    "shallow, larger groups": {"max_depth": 3, "min_child_weight": 50, "reg_lambda": 20},
}


def run_experiment(name: str, changes: dict, train: pd.DataFrame, validation: pd.DataFrame) -> dict:
    """Train one model and log its settings and scores to MLflow.

    Parameters:
        name: the name shown in MLflow.
        changes: the settings that differ from START_SETTINGS.
        train: the hours to learn from.
        validation: the hours to score the model on.

    Returns:
        The experiment's name, training AUC, validation AUC and the gap between them.
    """
    settings = START_SETTINGS | changes  # "|" merges the dictionaries; changes win

    # Everything logged inside "with" belongs to the same MLflow run.
    with mlflow.start_run(run_name=name):
        model = XGBClassifier(**settings)
        model.fit(train[get_features(train)], train[LABEL])

        train_auc = evaluate(model, train)
        validation_auc = evaluate(model, validation)
        scores = {"train_auc": train_auc, "validation_auc": validation_auc, "gap": train_auc - validation_auc}

        mlflow.log_params(settings)
        mlflow.log_metrics(scores)

    return {"experiment": name, **scores}


def main() -> None:
    """Run every experiment and print the results."""
    mlflow.set_tracking_uri(TRACKING_URI)
    mlflow.set_experiment("green-hours")

    train, validation, _ = split_by_time(load_data())  # the test set isn't used yet
    results = [run_experiment(name, changes, train, validation) for name, changes in EXPERIMENTS.items()]

    table = pd.DataFrame(results).sort_values("validation_auc", ascending=False)
    print(table.round(3).to_string(index=False))


# Only run main() when this file is run directly, not when it's imported.
if __name__ == "__main__":
    main()