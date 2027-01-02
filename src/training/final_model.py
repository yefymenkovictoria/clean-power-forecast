"""Train the final model, score it once on the test set, and save it.

WHERE THIS FITS
    This is the last step of the Training pipeline (the "T" in FTI). The
    Inference pipeline loads the saved model to make daily predictions.

Process:
    1. Retrain the chosen settings on the training and validation sets together.
    2. Score the model and the baseline on the test set, which was never used
       to choose features or settings.
    3. Log the result to MLflow and save the model to a file.
"""

from pathlib import Path

import mlflow
import pandas as pd

from baselines import score_hour_of_day
from prepare_data import load_data, split_by_time
from train import MODEL_SETTINGS, evaluate, train_model
from tune import TRACKING_URI

MODEL_PATH = Path("models/green_hours.json")


def main() -> None:
    """Train, score and save the final model."""
    train, validation, test = split_by_time(load_data())

    # The settings are already chosen, so validation hours can be used for learning.
    history = pd.concat([train, validation])
    model = train_model(history)

    scores = {
        "test_baseline_auc": score_hour_of_day(history, test),
        "test_auc": evaluate(model, test),
    }

    mlflow.set_tracking_uri(TRACKING_URI)
    mlflow.set_experiment("green-hours")
    with mlflow.start_run(run_name="final model"):
        mlflow.log_params(MODEL_SETTINGS)
        mlflow.log_metrics(scores)

    MODEL_PATH.parent.mkdir(exist_ok=True)  # create the models folder if needed
    model.save_model(MODEL_PATH)

    print(f"Trained on:        {len(history)} hours")
    print(f"Tested on:         {len(test)} hours")
    print(f"Test baseline AUC: {scores['test_baseline_auc']:.3f}")
    print(f"Test AUC:          {scores['test_auc']:.3f}")
    print(f"Model saved to:    {MODEL_PATH}")


# Only run main() when this file is run directly, not when it's imported.
if __name__ == "__main__":
    main()