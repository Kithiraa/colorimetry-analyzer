"""Local/Colab colour-to-ppm prototype. Synthetic scores do not measure real accuracy."""
from pathlib import Path
import csv
import hashlib
import json
import platform
import argparse
import numpy as np
from PIL import Image, ImageOps, ImageDraw
import joblib
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import mean_absolute_error, mean_squared_error

# Provisional DEMO anchors copied from colorimetry-analyzer c7bebb6,
# frontend/lib/analysis.ts. These are NOT measured calibration data.
REFERENCES = {
    "hardness": [[0,115,140,183], [25,110,128,175], [50,109,119,165],
                 [75,116,109,158], [125,127,100,151], [200,141,91,145],
                 [250,157,83,141], [400,179,75,136], [500,195,70,132]],
    "chlorine": [[0,246,238,228], [10,241,209,213], [50,232,166,185],
                 [100,218,125,160], [150,204,102,147], [200,190,79,135]],
}
FEATURE_VERSION = "central-half-median-chroma-iqr-v1"
FIELDS = ["image", "indicator", "ppm", "group", "origin", "x", "y", "width", "height"]


def reference_rgb(indicator, ppm):
    anchors = np.asarray(REFERENCES[indicator], dtype=float)
    return np.array([np.interp(ppm, anchors[:, 0], anchors[:, c]) for c in (1, 2, 3)])


def generate_synthetic(output, groups_per_indicator=100, variants=3, seed=42):
    """Known synthetic labels + bounded per-channel shifts and modest illumination noise.

    Augmentations of a base sample retain one group, so they cannot leak between splits.
    No photos or chemical experiments are simulated or claimed by this generator.
    """
    if groups_per_indicator < 15 or variants < 1:
        raise ValueError("Use at least 15 base groups per indicator and one variant.")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if (output / "manifest.csv").exists():
        raise ValueError("Dataset already exists; choose a new output directory.")
    rng = np.random.default_rng(seed)
    rows = []
    for indicator, anchors in REFERENCES.items():
        maximum = anchors[-1][0]
        concentrations = np.linspace(0, maximum, groups_per_indicator)
        for index, ppm in enumerate(concentrations):
            group = f"{indicator}-base-{index:04d}"
            base_shift = rng.uniform(-2, 2, 3)
            for variant in range(variants):
                # Same ppm, different synthetic nuisance conditions. No label text in pixels.
                rgb = reference_rgb(indicator, ppm) + base_shift + rng.uniform(-3, 3, 3)
                rgb = rgb * rng.uniform(0.96, 1.04) + rng.uniform(-3, 3)
                yy, xx = np.mgrid[0:96, 0:96]
                shading = ((xx / 95 - .5) * rng.uniform(-5, 5)
                           + (yy / 95 - .5) * rng.uniform(-5, 5))[:, :, None]
                noise = rng.normal(0, rng.uniform(.5, 2), (96, 96, 3))
                pixels = np.clip(rgb + shading + noise, 0, 255).astype(np.uint8)
                relative = Path("images") / f"{group}-v{variant}.png"
                (output / relative).parent.mkdir(exist_ok=True)
                Image.fromarray(pixels).save(output / relative)
                rows.append(dict(zip(FIELDS, [relative.as_posix(), indicator, float(ppm),
                                              group, "synthetic", "", "", "", ""])))
    with (output / "manifest.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    (output / "generation.json").write_text(json.dumps({
        "seed": seed, "groups_per_indicator": groups_per_indicator, "variants": variants,
        "references": REFERENCES, "source": "repository demo anchors, not calibration measurements",
        "assumption": "piecewise-linear interpolation in encoded RGB; concentration labels are synthetic",
        "noise": "base RGB shift +/-2, variant shift +/-3, gain 0.96..1.04, offset +/-3, shading, pixel noise",
    }, indent=2), encoding="utf-8")
    preview(output, rows)
    return output / "manifest.csv"


def preview(output, rows):
    sheet = Image.new("RGB", (1000, 440), "white")
    draw = ImageDraw.Draw(sheet)
    draw.text((16, 10), "SYNTHETIC COLOUR GRADIENTS - demo ppm labels, not measured strip colours", fill="black")
    for row_index, indicator in enumerate(REFERENCES):
        top = 40 + row_index * 195
        draw.text((16, top), indicator.upper(), fill="black")
        maximum = REFERENCES[indicator][-1][0]
        ramp = np.array([reference_rgb(indicator, x) for x in np.linspace(0, maximum, 960)], dtype=np.uint8)
        sheet.paste(Image.fromarray(np.repeat(ramp[None], 45, axis=0)), (16, top + 22))
        selected = [row for row in rows if row["indicator"] == indicator][::max(1, len(rows) // 20)][:10]
        for index, row in enumerate(selected):
            with Image.open(Path(output) / row["image"]) as image:
                sheet.paste(image.resize((82, 65)), (16 + index * 97, top + 85))
            draw.text((16 + index * 97, top + 153), f'{row["ppm"]:.1f} ppm', fill="black")
    sheet.save(Path(output) / "synthetic_preview.png")


def extract_features(image_path, roi=None):
    """Supply an already-cropped pad or an explicit ROI in EXIF-oriented pixels.

    Use the central half of each dimension. Keep pale/white pixels: chlorine controls
    can legitimately be pale. This is colour estimation, not automatic pad detection.
    """
    with Image.open(image_path) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
        if roi is not None:
            x, y, width, height = roi
            if min(x, y) < 0 or min(width, height) < 4 or x + width > image.width or y + height > image.height:
                raise ValueError("ROI must fit inside the EXIF-oriented image and be at least 4x4 pixels.")
            image = image.crop((x, y, x + width, y + height))
        if min(image.size) < 4:
            raise ValueError("Image must be at least 4x4 pixels.")
        w, h = image.size
        pixels = np.asarray(image.crop((w//4, h//4, w-w//4, h-h//4))).reshape(-1, 4)
    rgb = pixels[pixels[:, 3] >= 128, :3].astype(float) / 255
    if len(rgb) < 4:
        raise ValueError("Too few opaque pixels in the central sampling region.")
    median = np.median(rgb, axis=0)
    chroma = median / max(float(median.sum()), 1e-8)
    iqr = np.quantile(rgb, .75, axis=0) - np.quantile(rgb, .25, axis=0)
    return np.r_[median, chroma, iqr]


def read_dataset(manifest, indicator):
    manifest = Path(manifest)
    features, targets, groups, origins, records = [], [], [], set(), []
    image_groups, unique_regions = {}, set()
    with manifest.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not set(FIELDS).issubset(reader.fieldnames or []):
            raise ValueError(f"Manifest requires columns: {', '.join(FIELDS)}")
        for line, row in enumerate(reader, 2):
            if row["indicator"] != indicator:
                continue
            try:
                target = float(row["ppm"])
                if not np.isfinite(target) or target < 0 or not row["group"].strip():
                    raise ValueError("Need nonnegative finite ppm and a specimen/session group.")
                if row["origin"] not in ("synthetic", "real"):
                    raise ValueError("origin must be synthetic or real")
                values = [row[key].strip() for key in ("x", "y", "width", "height")]
                if any(values) and not all(values):
                    raise ValueError("Supply all four ROI coordinates or leave all blank.")
                roi = tuple(int(value) for value in values) if all(values) else None
                path = manifest.parent / row["image"]
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                group = row["group"].strip()
                if digest in image_groups and image_groups[digest] != group:
                    raise ValueError("Identical source image assigned to different groups (leakage).")
                region = (digest, roi)
                if region in unique_regions:
                    raise ValueError("Duplicate image/ROI training example.")
                image_groups[digest] = group
                unique_regions.add(region)
                features.append(extract_features(path, roi))
                targets.append(target)
                groups.append(group)
                origins.add(row["origin"])
                records.append({"image": row["image"], "ppm": target, "group": group})
            except (ValueError, OSError) as error:
                raise ValueError(f"Manifest line {line}: {error}") from error
    if len(origins) != 1:
        raise ValueError("Use one nonempty origin per training run; keep real and synthetic evaluations separate.")
    if len(set(groups)) < 15 or len(set(targets)) < 3:
        raise ValueError("Need at least 15 independent groups and three concentration values per indicator.")
    return np.array(features), np.array(targets), np.array(groups), origins.pop(), records


def train(manifest, indicator, output, seed=42):
    X, y, groups, origin, records = read_dataset(manifest, indicator)
    development, test = next(GroupShuffleSplit(n_splits=1, test_size=.2, random_state=seed).split(X, y, groups))
    tr, va = next(GroupShuffleSplit(n_splits=1, test_size=.25, random_state=seed+1).split(
        X[development], y[development], groups[development]))
    training, validation = development[tr], development[va]
    candidates = {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
        "random_forest": RandomForestRegressor(n_estimators=160, min_samples_leaf=2, random_state=seed, n_jobs=-1),
    }
    validation_mae = {}
    for name, model in candidates.items():
        model.fit(X[training], y[training])
        validation_mae[name] = float(mean_absolute_error(y[validation], model.predict(X[validation])))
    selected = min(validation_mae, key=validation_mae.get)
    model = candidates[selected]
    model.fit(X[development], y[development])
    predicted = model.predict(X[test])
    baseline = np.full(len(test), np.mean(y[development]))
    report = {
        "indicator": indicator, "origin": origin, "unit": "ppm", "selected_model": selected,
        "feature_version": FEATURE_VERSION, "seed": seed,
        "rows": len(y), "groups": len(set(groups)), "validation_mae_ppm": validation_mae,
        "split_groups": {name: sorted(set(groups[indices])) for name, indices in
                         [("training", training), ("validation", validation), ("test", test)]},
        "held_out_mae_ppm": float(mean_absolute_error(y[test], predicted)),
        "held_out_rmse_ppm": float(np.sqrt(mean_squared_error(y[test], predicted))),
        "mean_baseline_mae_ppm": float(mean_absolute_error(y[test], baseline)),
        "training_ppm_range": [float(y[development].min()), float(y[development].max())],
        "evaluation_scope": "Synthetic generator only; no evidence of real accuracy" if origin == "synthetic"
                            else "Held-out real groups from this dataset only; review collection coverage",
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__},
        "manifest_sha256": hashlib.sha256(Path(manifest).read_bytes()).hexdigest(),
    }
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    bundle = {"model": model, "report": report,
              "feature_min": X[development].min(axis=0), "feature_max": X[development].max(axis=0)}
    joblib.dump(bundle, output / f"{indicator}.joblib")
    (output / f"{indicator}_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (output / f"{indicator}_test_predictions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["image", "ppm", "group", "predicted_ppm"])
        writer.writeheader()
        writer.writerows([{**records[index], "predicted_ppm": float(value)} for index, value in zip(test, predicted)])
    return bundle


def predict(bundle, image_path, roi=None):
    if bundle["report"]["feature_version"] != FEATURE_VERSION:
        raise ValueError("Model uses a different feature extractor.")
    feature = extract_features(image_path, roi)
    value = float(bundle["model"].predict([feature])[0])
    low, high = bundle["report"]["training_ppm_range"]
    warnings = []
    if bundle["report"]["origin"] == "synthetic":
        warnings.append("Synthetic-only model: real-image ppm is unvalidated.")
    # A limited feature-range check, not a calibrated out-of-distribution detector.
    tolerance = np.maximum((bundle["feature_max"] - bundle["feature_min"]) * .1, .01)
    if np.any(feature < bundle["feature_min"] - tolerance) or np.any(feature > bundle["feature_max"] + tolerance):
        warnings.append("Colour/texture falls outside observed training feature ranges.")
    if not low <= value <= high:
        warnings.append("Prediction is outside the training concentration range; extrapolation is unreliable.")
    return {"indicator": bundle["report"]["indicator"], "predicted_ppm": value,
            "training_origin": bundle["report"]["origin"], "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    generate = sub.add_parser("generate")
    generate.add_argument("output")
    fit = sub.add_parser("train")
    fit.add_argument("manifest")
    fit.add_argument("indicator", choices=REFERENCES)
    fit.add_argument("output")
    infer = sub.add_parser("predict")
    infer.add_argument("model", help="Only load trusted, locally-generated joblib models.")
    infer.add_argument("image", help="Cropped colour pad, or supply --roi.")
    infer.add_argument("--roi", nargs=4, type=int, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    args = parser.parse_args()
    if args.command == "generate":
        print(generate_synthetic(args.output))
    elif args.command == "train":
        print(json.dumps(train(args.manifest, args.indicator, args.output)["report"], indent=2))
    else:
        print(json.dumps(predict(joblib.load(args.model), args.image, args.roi), indent=2))


if __name__ == "__main__":
    main()
