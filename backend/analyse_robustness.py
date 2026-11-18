"""Evaluate saved models under added image perturbations and plot measured errors.

Uses the existing held-out samples. Model fitting is never called by this script.
Only load databases you trust because saved joblib models are executable objects.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import io
import json
import sqlite3
import tempfile

import joblib
import numpy as np
from PIL import Image, ImageOps
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from colorimetry_ml import extract_features, FEATURE_VERSION

COLORS = {"hardness": "#70539C", "chlorine": "#167B70"}
BRIGHTNESS = [-50, -30, -15, 0, 15, 30, 50]
NOISE = [0, 2, 5, 10, 20, 40]
COLOUR_SHIFT = [-20, -10, 0, 10, 20]
SEED = 1001


def load_experiment(database, indicator):
    with sqlite3.connect(database) as conn:
        conn.row_factory = sqlite3.Row
        run = conn.execute("""SELECT r.* FROM training_runs r JOIN datasets d ON d.id=r.dataset_id
            WHERE r.indicator=? AND r.status='complete' AND d.status='active'
            AND d.origin='synthetic' ORDER BY r.created_utc DESC LIMIT 1""", (indicator,)).fetchone()
        if run is None:
            raise ValueError(f"No completed active synthetic model for {indicator}")
        content = run["model"]
        if hashlib.sha256(content).hexdigest() != run["model_sha256"]:
            raise ValueError("Model checksum mismatch")
        bundle = joblib.load(io.BytesIO(content))
        if bundle["report"]["feature_version"] != FEATURE_VERSION:
            raise ValueError("Feature extractor version mismatch")
        rows = conn.execute("""SELECT rs.snapshot_json,i.content FROM run_samples rs
            JOIN samples s ON s.id=rs.sample_id JOIN images i ON i.id=s.image_id
            WHERE rs.run_id=? AND rs.split='test' ORDER BY rs.sample_id""", (run["id"],)).fetchall()
        samples = []
        for row in rows:
            snapshot = json.loads(row["snapshot_json"])
            if hashlib.sha256(row["content"]).hexdigest() != snapshot["sha256"]:
                raise ValueError("Image checksum mismatch")
            with Image.open(io.BytesIO(row["content"])) as image:
                pixels = np.asarray(ImageOps.exif_transpose(image).convert("RGB"), dtype=np.uint8)
            samples.append({"pixels": pixels, "ppm": snapshot["ppm"],
                            "roi": json.loads(snapshot["roi_json"]), "id": snapshot["id"],
                            "group": snapshot["group_id"]})
    if not samples:
        raise ValueError("Training run has no frozen held-out sample records")
    return {"run_id": run["id"], "model_sha256": run["model_sha256"],
            "bundle": bundle, "samples": samples, "report": json.loads(run["report_json"])}


def perturb(pixels, experiment, level, rng):
    values = pixels.astype(float)
    if experiment == "brightness":
        values = values * (1 + level / 100)
    elif experiment == "noise":
        values = values + rng.normal(0, level, values.shape)
    elif experiment == "colour_shift":
        values = values + np.array([level, 0, -level])
    elif experiment == "white_vignette":
        if not 0 <= level <= 100:
            raise ValueError("White vignette strength must be between 0 and 100")
        height, width = values.shape[:2]
        horizontal = np.linspace(-1, 1, width)
        vertical = np.linspace(-1, 1, height)
        radius_squared = (vertical[:, None] ** 2 + horizontal[None, :] ** 2) / 2
        alpha = (level / 100) * radius_squared[:, :, None]
        values = values * (1 - alpha) + 255 * alpha
    elif experiment != "baseline":
        raise ValueError("Unknown experiment")
    return np.clip(values, 0, 255).astype(np.uint8)


def evaluate(experiment_data, experiment, level, repeat, directory):
    rng = np.random.default_rng(SEED + repeat)
    features = []
    for index, sample in enumerate(experiment_data["samples"]):
        pixels = perturb(sample["pixels"], experiment, level, rng)
        path = directory / f"sample-{index}.png"
        Image.fromarray(pixels).save(path)
        features.append(extract_features(path, sample["roi"]))
    target = np.array([sample["ppm"] for sample in experiment_data["samples"]])
    predicted = experiment_data["bundle"]["model"].predict(np.array(features))
    residual = predicted - target
    return {"mae_ppm": float(np.mean(np.abs(residual))),
            "rmse_ppm": float(np.sqrt(np.mean(residual ** 2))),
            "max_error_ppm": float(np.max(np.abs(residual))),
            "target": target, "predicted": predicted}


def finish_figure(fig, destination, note):
    fig.text(.5, .012, note, ha="center", fontsize=8.5, color="#555555")
    fig.tight_layout(rect=(0, .045, 1, .95))
    fig.savefig(destination, dpi=180, facecolor="white")
    plt.close(fig)


def plot_predictions(baselines, output):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.7))
    fig.suptitle("Predictions on held-out synthetic images", fontsize=15)
    for ax, (indicator, values) in zip(axes, baselines.items()):
        maximum = 500 if indicator == "hardness" else 200
        ax.plot([0, maximum], [0, maximum], "--", color="#777777", label="Exact agreement")
        ax.scatter(values["target"], values["predicted"], s=26, alpha=.75,
                   color=COLORS[indicator], label="Model predictions")
        ax.set(title=f"{indicator.title()} | MAE {values['mae_ppm']:.2f} ppm",
               xlabel="Assigned synthetic concentration (ppm)", ylabel="Predicted concentration (ppm)",
               xlim=(-maximum*.03, maximum*1.03), ylim=(-maximum*.03, maximum*1.03))
        ax.legend(fontsize=8)
        ax.grid(alpha=.2)
    finish_figure(fig, output/"prediction_accuracy.png", "60 test images per indicator. Labels and images come from the same assumed colour curve.")


def plot_sensitivity(records, baselines, experiment, output):
    titles = {"brightness": "Sensitivity to added brightness changes",
              "noise": "Sensitivity to added random pixel noise",
              "colour_shift": "Sensitivity to added red-blue colour shifts",
              "white_vignette": "Sensitivity to an added white vignette"}
    labels = {"brightness": "Brightness change (%) | 0 = original test image",
              "noise": "Added noise standard deviation (RGB units, scale 0-255)",
              "colour_shift": "Red offset (RGB units) | blue receives the opposite offset",
              "white_vignette": "White vignette strength (%) | 100 = white corners"}
    note = "Fixed saved models; original 60 held-out images per indicator; no retraining."
    if experiment == "noise":
        note += " Shading shows min-max across 3 noise draws, not a confidence interval."
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.7))
    fig.suptitle(titles[experiment], fontsize=15)
    for ax, indicator in zip(axes, ("hardness", "chlorine")):
        subset = [r for r in records if r["indicator"] == indicator and r["experiment"] == experiment]
        levels = sorted({r["level"] for r in subset})
        errors = [[r["mae_ppm"] for r in subset if r["level"] == level] for level in levels]
        means = [np.mean(values) for values in errors]
        ax.plot(levels, means, "o-", color=COLORS[indicator], label="Average absolute error (MAE)")
        if experiment == "noise":
            ax.fill_between(levels, [min(v) for v in errors], [max(v) for v in errors],
                            color=COLORS[indicator], alpha=.15)
        ax.axhline(baselines[indicator]["mae_ppm"], color="#777777", linestyle="--",
                   label="Original test MAE")
        ax.set(title=indicator.title(), xlabel=labels[experiment], ylabel="Average absolute error (ppm)")
        ax.set_ylim(bottom=0)
        ax.grid(alpha=.2)
        ax.legend(fontsize=8)
    finish_figure(fig, output/f"{experiment}_sensitivity.png", note)


def plot_examples(experiments, output):
    cases = [("Original", "baseline", 0), ("30% darker", "brightness", -30),
             ("30% brighter", "brightness", 30), ("Added noise SD 20", "noise", 20),
             ("Red +20 / blue -20", "colour_shift", 20)]
    fig, axes = plt.subplots(2, 5, figsize=(11, 5))
    fig.suptitle("Examples of the changes used in the sensitivity tests", fontsize=15)
    for row, (indicator, experiment_data) in enumerate(experiments.items()):
        samples = sorted(experiment_data["samples"], key=lambda sample: sample["ppm"])
        sample = samples[len(samples)//2]
        for col, (title, experiment, level) in enumerate(cases):
            ax = axes[row, col]
            ax.imshow(perturb(sample["pixels"], experiment, level, np.random.default_rng(SEED)))
            if row == 0:
                ax.set_title(title, fontsize=9)
            ax.set_xticks([])
            ax.set_yticks([])
            if col == 0:
                ax.set_ylabel(f"{indicator.title()}\n{sample['ppm']:.1f} synthetic ppm", fontsize=9)
    finish_figure(fig, output/"perturbation_examples.png", "The assigned label stays fixed while the pixel values change. Test images already contain generator variation.")


def run(database, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    experiments = {indicator: load_experiment(database, indicator) for indicator in ("hardness", "chlorine")}
    records, predictions, baselines = [], [], {}
    conditions = {"baseline": [0], "brightness": BRIGHTNESS, "noise": NOISE, "colour_shift": COLOUR_SHIFT}
    with tempfile.TemporaryDirectory() as directory:
        temporary = Path(directory)
        for indicator, data in experiments.items():
            for experiment, levels in conditions.items():
                for level in levels:
                    repeats = range(3) if experiment == "noise" else range(1)
                    for repeat in repeats:
                        measured = evaluate(data, experiment, level, repeat, temporary)
                        records.append({"indicator": indicator, "experiment": experiment, "level": level,
                                        "repeat": repeat, "test_images": len(data["samples"]),
                                        "mae_ppm": measured["mae_ppm"], "rmse_ppm": measured["rmse_ppm"],
                                        "max_error_ppm": measured["max_error_ppm"]})
                        if experiment == "baseline":
                            if not np.isclose(measured["mae_ppm"], data["report"]["held_out_mae_ppm"], rtol=0, atol=1e-9):
                                raise ValueError("Recomputed baseline does not match the saved evaluation")
                            baselines[indicator] = measured
                            for sample, predicted in zip(data["samples"], measured["predicted"]):
                                predictions.append({"indicator": indicator, "sample_id": sample["id"],
                                                    "group": sample["group"], "assigned_ppm": sample["ppm"],
                                                    "predicted_ppm": float(predicted),
                                                    "absolute_error_ppm": abs(float(predicted)-sample["ppm"])})
            print(f"Evaluated {indicator}: {len(data['samples'])} held-out images; baseline MAE {baselines[indicator]['mae_ppm']:.2f}", flush=True)
    for filename, rows in (("robustness_metrics.csv", records), ("held_out_predictions.csv", predictions)):
        with (output/filename).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    metadata = {"analysis_date": "2026-11-19", "seed": SEED, "noise_repeats": 3,
                "brightness_percent": BRIGHTNESS, "added_noise_sd": NOISE,
                "red_blue_shifts": COLOUR_SHIFT, "feature_version": FEATURE_VERSION,
                "scope": "Sensitivity of fixed models to added perturbations of their synthetic held-out data",
                "transforms": "Brightness multiplies encoded RGB; noise is independent Gaussian per pixel/channel; colour shift adds [s,0,-s]; all clip to 0..255",
                "model_runs": {name: {"id": item["run_id"], "model_sha256": item["model_sha256"],
                                      "training_versions": item["report"]["versions"]} for name, item in experiments.items()},
                "matplotlib_version": matplotlib.__version__}
    (output/"experiment.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    plot_predictions(baselines, output)
    for experiment in ("brightness", "noise", "colour_shift"):
        plot_sensitivity(records, baselines, experiment, output)
    plot_examples(experiments, output)
    print("Saved metrics, predictions and five plots to", output, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent.parent/"docs/ml-results")
    arguments = parser.parse_args()
    run(arguments.database, arguments.output)
