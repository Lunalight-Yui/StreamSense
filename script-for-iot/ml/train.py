"""Latih model regresi risiko kelelahan dari dataset sintetis."""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

BASE_DIR = Path(__file__).resolve().parent
ARTIFACT_DIR = BASE_DIR / "artifacts"
DATASET = ARTIFACT_DIR / "fatigue_dataset.csv"
MODEL = ARTIFACT_DIR / "fatigue_model.joblib"

FEATURES = [
    "session_minutes",
    "avg_temp",
    "avg_humidity",
    "avg_air",
    "avg_noise",
    "posture_alerts",
    "breaks",
]


def main() -> None:
    if not DATASET.exists():
        raise SystemExit(f"Dataset tidak ada: {DATASET}\nJalankan dulu: python -m ml.generate_dataset")

    data = pd.read_csv(DATASET)
    missing = [column for column in FEATURES if column not in data.columns]
    if missing:
        raise SystemExit(f"Kolom dataset kurang: {missing}")

    x = data[FEATURES].to_numpy(dtype=float)
    y = data["fatigue_risk"].to_numpy(dtype=float)
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=0.2, random_state=42
    )

    model = RandomForestRegressor(
        n_estimators=260,
        max_depth=10,
        min_samples_leaf=4,
        random_state=42,
        n_jobs=1,
    )
    model.fit(x_train, y_train)
    prediction = model.predict(x_test)
    mae = mean_absolute_error(y_test, prediction)
    r2 = r2_score(y_test, prediction)

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "features": FEATURES}, MODEL)

    print(f"Model disimpan ke {MODEL}")
    print(f"MAE  : {mae:.2f} poin")
    print(f"R2   : {r2:.3f}")
    print("Feature importance:")
    for name, value in sorted(
        zip(FEATURES, model.feature_importances_), key=lambda item: item[1], reverse=True
    ):
        print(f"  {name:18s} {value:.3f}")


if __name__ == "__main__":
    main()
