"""Plot training and validation errors as the initial training dataset grows."""
from pathlib import Path
import argparse
import csv
import hashlib
import io
import json
import sqlite3
import tempfile

import numpy as np
from PIL import Image, ImageOps
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from colorimetry_ml import extract_features
from analyse_robustness import load_experiment, finish_figure


def read_split(database, run_id, split, directory):
    with sqlite3.connect(database) as conn:
        rows = conn.execute("""SELECT rs.snapshot_json,i.content FROM run_samples rs
            JOIN samples s ON s.id=rs.sample_id JOIN images i ON i.id=s.image_id
            WHERE run_id=? AND split=? ORDER BY rs.sample_id""", (run_id, split)).fetchall()
    features, targets, groups = [], [], []
    for index, (encoded, content) in enumerate(rows):
        sample = json.loads(encoded)
        if hashlib.sha256(content).hexdigest() != sample["sha256"]:
            raise ValueError("Image checksum mismatch")
        path = directory/f"{split}-{index}.png"
        with Image.open(io.BytesIO(content)) as image:
            ImageOps.exif_transpose(image).convert("RGB").save(path)
        features.append(extract_features(path, json.loads(sample["roi_json"])))
        targets.append(sample["ppm"])
        groups.append(sample["group_id"])
    return np.array(features), np.array(targets), np.array(groups)


def run(database, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    records = []
    run_ids = {}
    with tempfile.TemporaryDirectory() as directory:
        for indicator in ("hardness", "chlorine"):
            source = load_experiment(database, indicator)
            run_ids[indicator] = source["run_id"]
            X, y, groups = read_split(database, source["run_id"], "training", Path(directory))
            X_validation, y_validation, validation_groups = read_split(database, source["run_id"], "validation", Path(directory))
            if set(groups) & set(validation_groups):
                raise ValueError("Training and validation groups overlap")
            for repeat, seed in enumerate((42, 43, 44)):
                ordered_groups = np.random.default_rng(seed).permutation(np.unique(groups))
                for group_count in (10, 20, 40, 60):
                    if group_count > len(ordered_groups):
                        raise ValueError("This demonstration expects the original 60 training groups")
                    selected = np.isin(groups, ordered_groups[:group_count])
                    candidates = {
                        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=1)),
                        "random_forest": RandomForestRegressor(n_estimators=160, min_samples_leaf=2,
                                                               random_state=seed, n_jobs=-1),
                    }
                    for name, model in candidates.items():
                        model.fit(X[selected], y[selected])
                        records.append({"indicator": indicator, "model": name, "repeat": repeat,
                                        "seed": seed, "training_groups": group_count,
                                        "training_images": int(selected.sum()),
                                        "validation_images": len(y_validation),
                                        "training_mae_ppm": float(np.mean(np.abs(model.predict(X[selected])-y[selected]))),
                                        "validation_mae_ppm": float(np.mean(np.abs(model.predict(X_validation)-y_validation)))})
            print("Learning curves complete for", indicator, flush=True)
    with (output/"learning_curve_metrics.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    (output/"learning_curve_experiment.json").write_text(json.dumps({
        "date": "2026-11-19", "model_run_ids": run_ids, "seeds": [42, 43, 44],
        "training_groups": [10, 20, 40, 60], "validation_groups": 20,
        "scope": "Diagnostic refits using original training groups and original validation groups. Final test data excluded. Saved models unchanged.",
        "bands": "Minimum and maximum MAE across three runs varying group order and forest seed. Not confidence intervals."
    }, indent=2), encoding="utf-8")
    fig, axes = plt.subplots(2, 2, figsize=(11, 7))
    fig.suptitle("Learning curves: training error and validation error", fontsize=15)
    for row, indicator in enumerate(("hardness", "chlorine")):
        for col, model in enumerate(("ridge", "random_forest")):
            ax = axes[row, col]
            subset = [r for r in records if r["indicator"]==indicator and r["model"]==model]
            sizes = sorted({r["training_images"] for r in subset})
            for metric, label, color in (("training_mae_ppm", "Training MAE", "#336C9C"),
                                         ("validation_mae_ppm", "Validation MAE", "#C16A29")):
                values = [[r[metric] for r in subset if r["training_images"]==size] for size in sizes]
                ax.plot(sizes, [np.mean(v) for v in values], "o-", label=label, color=color)
                ax.fill_between(sizes, [min(v) for v in values], [max(v) for v in values], color=color, alpha=.12)
            ax.set(title=f"{indicator.title()} | {'Ridge regression' if model=='ridge' else 'Random forest'}",
                   xlabel="Images used for fitting", ylabel="Average absolute error (ppm)", ylim=(0,None))
            ax.set_xticks(sizes)
            ax.grid(alpha=.2)
            ax.legend(fontsize=8)
    finish_figure(fig, output/"learning_curves.png",
                  "Original 60 validation images per indicator. Shading spans 3 runs. Final 60 test images excluded; saved models unchanged.")
    print("Saved learning curves and measurements to", output, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent.parent/"docs/ml-results")
    args = parser.parse_args()
    run(args.database, args.output)
