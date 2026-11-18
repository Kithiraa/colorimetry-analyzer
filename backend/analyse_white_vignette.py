"""Test existing saved forests under a radial fade towards white at image edges."""
from pathlib import Path
import argparse
import csv
import json
import tempfile
import numpy as np

from analyse_robustness import load_experiment, evaluate, perturb, plot_sensitivity

STRENGTHS = [0, 10, 25, 50, 75, 100]


def run(database, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    # Check the transform has the intended zero-control, centre and corner behaviour.
    probe = np.full((9, 9, 3), 50, dtype=np.uint8)
    rng = np.random.default_rng(42)
    assert np.array_equal(perturb(probe, "white_vignette", 0, rng), probe)
    whitened = perturb(probe, "white_vignette", 100, rng)
    assert np.all(whitened[4, 4] == 50) and np.all(whitened[0, 0] == 255)
    assert np.all(whitened >= probe)
    experiments = {name: load_experiment(database, name) for name in ("hardness", "chlorine")}
    metrics, predictions, baselines = [], [], {}
    with tempfile.TemporaryDirectory() as directory:
        for indicator, experiment in experiments.items():
            for strength in STRENGTHS:
                values = evaluate(experiment, "white_vignette", strength, 0, Path(directory))
                if strength == 0:
                    if not np.isclose(values["mae_ppm"], experiment["report"]["held_out_mae_ppm"], atol=1e-9, rtol=0):
                        raise ValueError("Zero-vignette control differs from saved baseline")
                    baselines[indicator] = values
                metrics.append({"indicator": indicator, "experiment": "white_vignette", "level": strength,
                                "test_images": len(experiment["samples"]), "mae_ppm": values["mae_ppm"],
                                "rmse_ppm": values["rmse_ppm"], "max_error_ppm": values["max_error_ppm"]})
                for sample, predicted in zip(experiment["samples"], values["predicted"]):
                    predictions.append({"indicator": indicator, "strength_percent": strength,
                                        "sample_id": sample["id"], "assigned_ppm": sample["ppm"],
                                        "predicted_ppm": float(predicted),
                                        "absolute_error_ppm": abs(float(predicted)-sample["ppm"])})
                print(indicator, strength, "MAE", round(values["mae_ppm"], 2), flush=True)
    for name, rows in (("white_vignette_metrics.csv", metrics), ("white_vignette_predictions.csv", predictions)):
        with (output/name).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    metadata = {"date": "2026-11-19", "strength_percent": STRENGTHS,
                "definition": "Coordinates u and v each span -1 to 1. alpha = strength/100 * (u^2+v^2)/2. RGB_out = (1-alpha)*RGB_in + alpha*255. Values clip to 0..255 and convert to uint8.",
                "interpretation": "Radial fade towards white, strongest at corners. At 100 percent corners are white; centre is minimally affected. Not global brightness gain.",
                "sampling": "Existing central-half feature extractor retained.",
                "repeats": 1, "deterministic": True,
                "scope": "Existing saved models and original 60 synthetic held-out images per indicator; no fitting.",
                "model_runs": {name: {"id": item["run_id"], "model_sha256": item["model_sha256"]}
                               for name, item in experiments.items()}}
    (output/"white_vignette_experiment.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    plot_sensitivity(metrics, baselines, "white_vignette", output)
    print("Saved white-vignette experiment to", output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent.parent/"docs/ml-results")
    args = parser.parse_args()
    run(args.database, args.output)
